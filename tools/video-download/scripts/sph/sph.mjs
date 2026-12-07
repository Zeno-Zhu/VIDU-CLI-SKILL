#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import {
  findBrowser,
  defaultProfileDir,
  httpJson,
  ensureBrowser,
  connect,
  newTab,
  closeTab,
} from "./lib/cdp.mjs";
import {
  normalizeShareUrl,
  findYuanbaoTab,
  resolveShare,
  waitVideoSrc,
  fetchBlobSize,
  downloadBlobToFile,
  YUANBAO_HOME,
} from "./lib/pipeline.mjs";
import { loadJar, saveJar, exportCookies, importCookies, hasSessionCookie } from "./lib/session.mjs";
import { probeMedia, transcodeH264 } from "./lib/media.mjs";
import { EXIT, parseArgs, buildName } from "./lib/cli.mjs";

const args = parseArgs(process.argv.slice(2));

const log = (msg) => process.stderr.write(`[sph] ${msg}\n`);
const emit = (obj, code) => {
  if (args.json) process.stdout.write(JSON.stringify(obj) + "\n");
  else if (obj.file_path) process.stdout.write(obj.file_path + "\n");
  process.exit(code);
};

const input = args._[0];
const target = normalizeShareUrl(input);
if (!target) {
  emit({ ok: false, error: "无法从输入中识别视频号链接", error_code: "bad_input" }, EXIT.BAD_INPUT);
}

const port = parseInt(args.port || "9340", 10);
const profileDir = args.profile || defaultProfileDir();
const outDir = path.resolve(args.out || path.join(process.cwd(), "out", target.code));
const waitLoginSec = parseInt(args["wait-login"] || "240", 10);

fs.mkdirSync(outDir, { recursive: true });
const state = { code: target.code, share_url: target.url, out_dir: outDir, steps: [] };
const mark = (step, status, detail) => {
  state.steps.push({ step, status, detail, at: new Date().toISOString() });
};

const exe = args.browser || findBrowser();
if (!exe) {
  emit({ ok: false, error: "未找到 Chrome/Edge，请用 --browser 指定可执行文件", error_code: "no_browser" }, EXIT.NO_BROWSER);
}

let keep = Boolean(args["keep-browser"]);

let spawnedPid = null;

// 只关闭本进程拉起的浏览器实例，避免误杀用户自己的 Chrome
async function killBrowser() {
  try {
    const v = await httpJson(port, "/json/version");
    if (v && v.webSocketDebuggerUrl) {
      const conn = await connect(v.webSocketDebuggerUrl);
      await conn.send("Browser.close");
      conn.close();
      await new Promise((r) => setTimeout(r, 1200));
      return;
    }
  } catch {
    /* fall through */
  }
  if (spawnedPid) {
    try {
      execFileSync("taskkill", ["/F", "/PID", String(spawnedPid), "/T"], { stdio: "ignore" });
    } catch {
      /* ignore */
    }
  }
}

async function openYuanbao(headless) {
  const info = await ensureBrowser({ exe, profileDir, port, headless });
  if (info.spawned && info.pid) spawnedPid = info.pid;
  let tab = await findYuanbaoTab(port);
  if (!tab) {
    tab = await newTab(port, YUANBAO_HOME);
    await new Promise((r) => setTimeout(r, 2500));
  }
  const conn = await connect(tab.webSocketDebuggerUrl);
  await conn.send("Network.enable");
  await conn.send("Runtime.enable");
  return { tab, conn };
}

async function readCookies(conn) {
  const r = await conn.send("Network.getAllCookies");
  return ((r && r.cookies) || []).filter((c) => String(c.domain).includes("tencent.com"));
}

try {
  const jar = loadJar(profileDir);
  const headless = args.visible ? false : args.headless === true || (args.headless === undefined && Boolean(jar));
  log(jar ? "检测到已保存的元宝会话，无窗口启动…" : "启动浏览器…");

  let opened = await openYuanbao(headless);
  let ybTab = opened.tab;
  let ybConn = opened.conn;
  mark("browser", "ok", jar ? "复用已保存会话" : "已启动");

  // ---- S2 会话 Gate：优先注入历史 Cookie，失效再回退到人工登录 ----
  if (jar) {
    const injected = await importCookies(ybConn, jar.cookies);
    await ybConn.send("Page.navigate", { url: YUANBAO_HOME });
    await new Promise((r) => setTimeout(r, 2500));
    log(`已注入 ${injected} 条历史 Cookie`);
  }

  let cookies = await readCookies(ybConn);
  if (!hasSessionCookie(cookies)) {
    if (headless) {
      log("历史会话已失效，切换到可见窗口…");
      ybConn.close();
      await killBrowser();
      await new Promise((r) => setTimeout(r, 1500));
      opened = await openYuanbao(false);
      ybTab = opened.tab;
      ybConn = opened.conn;
      cookies = await readCookies(ybConn);
    }
    if (!hasSessionCookie(cookies)) {
      log("请在弹出的浏览器窗口里登录元宝…");
      const deadline = Date.now() + waitLoginSec * 1000;
      while (!hasSessionCookie(cookies) && Date.now() < deadline) {
        await new Promise((r) => setTimeout(r, 2000));
        cookies = await readCookies(ybConn);
      }
    }
    if (!hasSessionCookie(cookies)) {
      mark("session", "failed", "会话 Cookie 缺失");
      emit(
        {
          ok: false,
          error: `需要登录元宝：请在弹出的浏览器里打开 ${YUANBAO_HOME} 完成登录后重试（登录一次即可长期复用）`,
          error_code: "login_needed",
          profile_dir: profileDir,
        },
        EXIT.LOGIN_NEEDED,
      );
    }
    log("登录成功，已保存会话供下次复用");
  }
  const jarFile = saveJar(profileDir, await exportCookies(ybConn));
  mark("session", "ok", `${cookies.length} 条 Cookie`);

  // ---- S3 解析 ----
  log("解析分享链接…");
  const meta = await resolveShare(ybConn, target.url);
  mark("resolve", "ok", meta.wx_export_id);
  log(`作者：${meta.author}｜${String(meta.desc).slice(0, 40)}`);
  saveJar(profileDir, await exportCookies(ybConn));

  // 无副作用预检：只验证会话与解析，不下载
  if (args["dry-run"]) {
    mark("dry_run", "ok", "仅解析，未下载");
    const brief = {
      ok: true,
      dry_run: true,
      code: target.code,
      author: meta.author,
      desc: meta.desc,
      playable_url: meta.playable_url,
      out_dir: outDir,
    };
    fs.writeFileSync(path.join(outDir, "meta.json"), JSON.stringify({ ...brief, steps: state.steps }, null, 2), "utf8");
    if (!keep) await killBrowser();
    log("预检通过（未下载）");
    emit(brief, EXIT.OK);
  }

  // ---- S4 取直链 ----
  log("打开播放页，等待视频流…");
  const feedTab = await newTab(port, meta.playable_url);
  const feedConn = await connect(feedTab.webSocketDebuggerUrl);
  await feedConn.send("Runtime.enable");
  let info;
  try {
    info = await waitVideoSrc(feedConn, parseInt(args.timeout || "45", 10) * 1000);
  } catch (e) {
    mark("direct_url", "failed", e.message);
    emit({ ok: false, error: e.message, error_code: "no_direct_url", meta }, EXIT.NO_DIRECT_URL);
  }
  mark("direct_url", "ok", `${info.w}x${info.h} ${Math.round(info.dur)}s`);
  log(`直链就绪：${info.w}x${info.h}，${Math.round(info.dur)} 秒`);

  // ---- S5 下载 ----
  log("下载中…");
  const total = await fetchBlobSize(feedConn, info.src);
  const safeName = args.name ? String(args.name) : buildName(meta.author, meta.desc, target.code);
  const filePath = path.join(outDir, `${safeName}.mp4`);
  let lastPct = -1;
  const { written } = await downloadBlobToFile(feedConn, filePath, {
    onProgress: (done, all) => {
      const pct = Math.floor((done / all) * 100);
      if (pct >= lastPct + 20) {
        lastPct = pct;
        log(`  ${pct}% (${(done / 1048576).toFixed(1)}/${(all / 1048576).toFixed(1)} MB)`);
      }
    },
  });
  if (written !== total) {
    mark("download", "failed", `${written} != ${total}`);
    emit({ ok: false, error: `写入字节数不一致 ${written}/${total}`, error_code: "download_mismatch" }, EXIT.DOWNLOAD_MISMATCH);
  }
  mark("download", "ok", `${written} bytes`);

  // ---- S6 校验 ----
  let probe = null;
  try {
    probe = probeMedia(filePath);
  } catch (e) {
    mark("validate", "failed", e.message);
    emit({ ok: false, error: `ffprobe 校验失败: ${e.message}`, error_code: "media_invalid", file_path: filePath }, EXIT.MEDIA_INVALID);
  }
  mark("validate", "ok", `${probe.format.duration}s`);

  const result = {
    ok: true,
    code: target.code,
    author: meta.author,
    desc: meta.desc,
    cover_url: meta.cover_url,
    wx_export_id: meta.wx_export_id,
    file_path: filePath,
    size_mb: Number((written / 1048576).toFixed(2)),
    duration_sec: Math.round(parseFloat(probe.format.duration)),
    resolution: `${info.w}x${info.h}`,
    codec: (probe.streams || []).map((s) => s.codec_name).filter(Boolean).join("+"),
    out_dir: outDir,
  };

  // ---- 可选转码 ----
  if (args.h264) {
    const h264Path = filePath.replace(/\.mp4$/i, "_H264.mp4");
    log("转码 H.264…");
    try {
      transcodeH264(filePath, h264Path);
      result.h264_path = h264Path;
      mark("transcode", "ok", h264Path);
    } catch (e) {
      mark("transcode", "failed", e.message);
      result.h264_error = e.message;
    }
  }

  fs.writeFileSync(path.join(outDir, "meta.json"), JSON.stringify({ ...result, steps: state.steps }, null, 2), "utf8");
  await closeTab(port, feedTab.id);
  if (!args["keep-tabs"]) await closeTab(port, ybTab.id);
  if (!keep) await killBrowser();
  log("完成");
  emit(result, EXIT.OK);
} catch (e) {
  if (!keep) await killBrowser();
  emit({ ok: false, error: e.message, error_code: "exception", steps: state.steps }, EXIT.RESOLVE_FAILED);
}
