#!/usr/bin/env node
/**
 * sniff.mjs — 通用「浏览器嗅探」兜底引擎
 * ============================================================
 * 用途：yt-dlp 没有 extractor 的站点（当前是快手），或者解析失败时，
 *       用真实浏览器打开页面，监听网络请求把媒体地址抓出来，再带
 *       Cookie / Referer 下载并校验。
 *
 * 它不是爬虫：不模拟点击、不绕验证码、不改 DOM。用户能正常打开并播放的页面
 * 才可能成功；需要登录的站点由用户在同一个浏览器窗口里登录一次（--visible）。
 *
 * 用法：
 *   node sniff.mjs <url> --out <目录> [--json] [--visible] [--timeout 45] [--port 9341]
 *
 * 退出码：0 成功｜2 输入无法识别｜3 无浏览器｜6 没抓到媒体流｜7 字节不一致｜8 媒体校验失败
 */

import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import {
  findBrowser,
  ensureBrowser,
  connect,
  newTab,
  closeTab,
  evalIn,
  httpJson,
} from "./sph/lib/cdp.mjs";

const EXIT = { OK: 0, BAD_INPUT: 2, NO_BROWSER: 3, NO_MEDIA: 6, MISMATCH: 7, MEDIA_INVALID: 8 };

const argv = process.argv.slice(2);
const args = { _: [] };
const FLAGS = ["json", "visible", "keep-browser"];
for (let i = 0; i < argv.length; i++) {
  const a = argv[i];
  if (!a.startsWith("--")) { args._.push(a); continue; }
  const k = a.slice(2);
  if (FLAGS.includes(k)) args[k] = true;
  else args[k] = argv[++i];
}

const log = (m) => process.stderr.write(`[sniff] ${m}\n`);
const finish = (obj, code) => {
  if (args.json) process.stdout.write(JSON.stringify(obj) + "\n");
  else if (obj.file_path) process.stdout.write(obj.file_path + "\n");
  process.exit(code);
};

const input = (args._[0] || "").trim();
const m = input.match(/https?:\/\/[^\s"'，。；）)]+/);
if (!m) finish({ ok: false, error: "输入里没识别到链接", error_code: "bad_input" }, EXIT.BAD_INPUT);
const pageUrl = m[0];

const host = (() => { try { return new URL(pageUrl).hostname.toLowerCase(); } catch { return ""; } })();
const PLATFORMS = [
  [/kuaishou|chenzhongtech|gifshow/, "快手"],
  [/douyin/, "抖音"],
  [/xiaohongshu|xhslink/, "小红书"],
  [/bilibili|b23\.tv/, "B站"],
  [/weixin|qq\.com/, "视频号"],
];
const platform = (PLATFORMS.find(([re]) => re.test(host)) || [null, host || "未知站点"])[1];

const isMedia = (u, mime) => {
  const s = (u || "").toLowerCase();
  const t = (mime || "").toLowerCase();
  // blob:/data: 是播放器内部句柄，取不出来，必须排除（否则会盖掉真正的 m3u8）
  if (s.startsWith("blob:") || s.startsWith("data:")) return false;
  // HLS/DASH 的分片不是完整视频，单独下下来只会得到一个坏文件
  if (t.includes("iso.segment") || t.includes("mp2t") || /\.(m4s|ts)(\?|$)/.test(s)) return false;
  if (t.startsWith("video/") || t.includes("mpegurl")) return true;
  return /\.(mp4|m4v|mov|webm|flv)(\?|$)/.test(s) || /\.m3u8(\?|$)/.test(s);
};

// 这些站点的分享页按移动端设计，PC UA 会被判「浏览器版本过低」而不初始化播放器
const MOBILE_HOSTS = /kuaishou|chenzhongtech|gifshow|kwai|xhslink|xiaohongshu/;
const MOBILE_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1";

const port = parseInt(args.port || "9341", 10);
const timeoutSec = parseInt(args.timeout || "45", 10);
const dataBase = process.env.LOCALAPPDATA || path.join(process.env.HOME || ".", ".cache");
const profileDir = path.join(dataBase, "video-download", "chrome-profile-sniff");
const outDir = path.resolve(args.out || path.join(process.cwd(), "out"));
fs.mkdirSync(outDir, { recursive: true });

const exe = process.env.CHROME_BIN || findBrowser();
if (!exe) finish({ ok: false, platform, error: "未找到 Chrome/Edge", error_code: "no_browser" }, EXIT.NO_BROWSER);

await ensureBrowser({ exe, profileDir, port, headless: !args.visible });

// 只关自己拉起来的那个浏览器实例；用户原有的 Chrome 不动
const killMine = async () => {
  if (args["keep-browser"]) return;
  try {
    const v = await httpJson(port, "/json/version");
    if (v && v.webSocketDebuggerUrl) {
      const c = await connect(v.webSocketDebuggerUrl);
      await c.send("Browser.close");
      c.close();
    }
  } catch { /* 已经关了 */ }
};

const tab = await newTab(port, "about:blank");
const conn = await connect(tab.webSocketDebuggerUrl);

const found = new Map();
// 抖音短链会 302 到 iesdouyin 分享页，而分享页在 web 端已降级成「请尝试在抖音内观看」；
// 标准播放页 www.douyin.com/video/<id> 仍然正常，且直接给 mp4。所以先把 id 解出来。
const DESKTOP_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
async function resolveDouyin(StringOrUrl) {
  try {
    const r = await fetch(StringOrUrl, { redirect: "follow", headers: { "User-Agent": DESKTOP_UA } });
    const m = (r.url || "").match(/(?:video|note|share\/video|share\/note)\/(\d{6,})/);
    return m ? m[1] : null;
  } catch { return null; }
}

let ua = "";
conn.on((msg) => {
  if (msg.method !== "Network.responseReceived") return;
  const r = msg.params.response || {};
  const mime = r.mimeType || r.headers?.["content-type"] || r.headers?.["Content-Type"] || "";
  if (!isMedia(r.url, mime)) return;
  if (found.has(r.url)) return;
  const len = parseInt(r.headers?.["content-length"] || r.headers?.["Content-Length"] || "0", 10) || 0;
  found.set(r.url, { url: r.url, mime, size: len, hls: /\.m3u8/i.test(r.url) || String(mime).includes("mpegurl") });
});

await conn.send("Network.enable");
await conn.send("Page.enable");
const useMobile = args.mobile || (MOBILE_HOSTS.test(host) && !args["no-mobile"]);
if (useMobile) {
  await conn.send("Network.setUserAgentOverride", { userAgent: MOBILE_UA, platform: "iPhone" });
  await conn.send("Emulation.setDeviceMetricsOverride",
    { width: 390, height: 844, deviceScaleFactor: 3, mobile: true });
  log("移动端 UA（分享页在 PC UA 下不初始化播放器）");
}
let startUrl = pageUrl;
if (/douyin/.test(host)) {
  const id = await resolveDouyin(pageUrl);
  if (id) startUrl = `https://www.douyin.com/video/${id}`;
  log(`抖音短链解析：${id ? "aweme " + id : "没解出 id，按原链接试"} → 桌面播放页`);
}
log(`打开 ${platform}：${startUrl}${args.visible ? "（可见窗口）" : ""}`);
await conn.send("Page.navigate", { url: startUrl });

const deadline = Date.now() + timeoutSec * 1000;
let domSrc = "";
let pageDur = 0;
while (Date.now() < deadline) {
  if (!ua) {
    try { ua = await evalIn(conn, "navigator.userAgent"); } catch { /* 页面还没就绪 */ }
  }
  try {
    domSrc = await evalIn(conn, "(() => { const v = document.querySelector('video'); return v ? (v.currentSrc || v.src || '') : ''; })()");
    // 页面自报时长：用来交叉核对下到的是全文还是试看片段
    pageDur = await evalIn(conn, "(() => { const v = document.querySelector('video'); return v && isFinite(v.duration) ? v.duration : 0; })()") || 0;
    if (domSrc && isMedia(domSrc, "") && !found.has(domSrc)) {
      found.set(domSrc, { url: domSrc, mime: "video/mp4", size: 0, hls: /\.m3u8/i.test(domSrc), fromDom: true });
    }
  } catch { /* 忽略导航期间的中断 */ }
  // 有流还不够：时长为 0 时无法判断拿到的是全文还是试看，再等一会儿（最多多等 20s）
  if (found.size && pageDur > 0) break;
  if (found.size && Date.now() - (deadline - timeoutSec * 1000) > 20000) break;
  await new Promise((r) => setTimeout(r, 800));
}

const all = [...found.values()];
if (!all.length) {
  await closeTab(port, tab.id);
  await killMine();
  finish({
    ok: false, platform, url: pageUrl, error_code: "no_media",
    error: `等了 ${timeoutSec}s 没抓到媒体流：页面可能要求登录、需要播放，或用了加密流`,
    hint: "先加 --visible 在弹窗里登录并点一次播放，再重跑；仍不行说明该站点需要专用解析。",
  }, EXIT.NO_MEDIA);
}

// 选最优：有体积的 mp4 优先 → 非 HLS 优先 → 体积最大
// 选最优：非 HLS 优先 → 体积大优先 → 视频 CDN（vod / video/tos）优先 → 静态资源(static)降权
const score = (c) =>
  (c.hls ? 0 : 1e13) + (c.size || 0)
  + (/douyinvod|douyinpic|\/video\/tos\/|vod-|ndcimgs|kwaicdn/.test(c.url) ? 1e11 : 0)
  - (/\/static\/|static\./.test(c.url) ? 1e13 : 0);
const best = all.sort((a, b) => score(b) - score(a))[0];
log(`候选 ${all.length} 个，选中 ${best.hls ? "HLS" : "直连"} ${best.size ? (best.size / 1048576).toFixed(1) + "MB" : "未知大小"}`);

const cookies = (await conn.send("Network.getCookies", { urls: [pageUrl] })).cookies || [];
const cookieHeader = cookies.map((c) => `${c.name}=${c.value}`).join("; ");
const pageMeta = await evalIn(conn, `(() => {
  const pick = (sel) => { const el = document.querySelector(sel); return el ? (el.content || '') : ''; };
  return { og: pick('meta[property="og:title"]'), desc: pick('meta[name="description"]'), doc: document.title || '' };
})()`).catch(() => ({}));
const GENERIC = new Set(["", "快手", "抖音", "小红书", "哔哩哔哩", "bilibili"]);
// 标题兜底：站点名当标题没意义，用内容 id 拼一个可辨认的名字
const idInUrl = new URL(pageUrl).searchParams.get("photoId")
  || new URL(pageUrl).pathname.split("/").filter(Boolean).pop() || "";
const title = [pageMeta.og, GENERIC.has((pageMeta.doc || "").trim()) ? "" : pageMeta.doc, pageMeta.desc]
  .map((s) => String(s || "").trim()).find((s) => s && !GENERIC.has(s))
  || `${platform}_${idInUrl || Date.now()}`;
// 文件名：去掉话题标签与 @提及（否则一篇文案能拼出一百多字的文件名），再按长度收口
const cleanTitle = String(title)
  .replace(/\s*[-|_]\s*(抖音|快手|小红书|哔哩哔哩|bilibili)\s*$/i, "")
  .replace(/[#@][^\s#@]*/g, " ")
  .replace(/[\\/:*?"<>|\r\n\t]/g, " ")
  .replace(/\s+/g, " ").trim();
const safe = (cleanTitle || "video").slice(0, 48).trim() || "video";
const ext = best.hls ? "mp4" : (/\.(\w{2,4})(\?|$)/.exec(best.url)?.[1] || "mp4");
const filePath = path.join(outDir, `${safe}.${ext}`);

const probe = (f) => {
  const p = spawnSync(process.env.FFPROBE_BIN || "ffprobe",
    ["-v", "error", "-show_entries", "format=duration,size", "-show_entries", "stream=width,height,codec_name", "-of", "json", f],
    { encoding: "utf8" });
  if (p.status !== 0) throw new Error((p.stderr || "ffprobe 失败").slice(0, 200));
  return JSON.parse(p.stdout);
};

const headers = { Referer: pageUrl, "User-Agent": ua || "Mozilla/5.0", Accept: "*/*" };
if (cookieHeader) headers.Cookie = cookieHeader;

if (best.hls) {
  const h = `Referer: ${pageUrl}\r\n${cookieHeader ? `Cookie: ${cookieHeader}\r\n` : ""}`;
  log("HLS 流，交给 ffmpeg 拉取…");
  const p = spawnSync(process.env.FFMPEG_BIN || "ffmpeg",
    ["-y", "-v", "error", "-headers", h, "-user_agent", headers["User-Agent"], "-i", best.url, "-c", "copy", filePath],
    { encoding: "utf8" });
  if (p.status !== 0) {
    finish({ ok: false, platform, url: pageUrl, error_code: "download_failed",
      error: `ffmpeg 拉流失败：${(p.stderr || "").slice(0, 300)}` }, EXIT.MISMATCH);
  }
} else {
  log("下载中…");
  const resp = await fetch(best.url, { headers });
  if (!resp.ok) {
    finish({ ok: false, platform, url: pageUrl, error_code: "download_failed",
      error: `HTTP ${resp.status}：媒体地址可能已过期，重跑一次` }, EXIT.MISMATCH);
  }
  const buf = Buffer.from(await resp.arrayBuffer());
  fs.writeFileSync(filePath, buf);
  if (best.size && best.size !== buf.length && Math.abs(best.size - buf.length) > 1024) {
    log(`提示：声明 ${best.size}B，实收 ${buf.length}B（可能被 CDN 压缩或分块）`);
  }
}

let meta;
try {
  meta = probe(filePath);
} catch (e) {
  finish({ ok: false, platform, url: pageUrl, file_path: filePath, error_code: "media_invalid",
    error: `下载完成但媒体校验失败：${e.message}` }, EXIT.MEDIA_INVALID);
}

const st = (meta.streams || []).find((s) => s.width) || {};
const sizeMb = Number((fs.statSync(filePath).size / 1048576).toFixed(2));
const gotDur = parseFloat(meta.format?.duration || 0);

// 交叉核对：页面自报 9 分钟、下到 15 秒，就是试看片段，不能报成功
if (pageDur > 0 && gotDur > 0 && gotDur < pageDur * 0.8) {
  await closeTab(port, tab.id).catch(() => {});
  await killMine();
  finish({
    ok: false, platform, url: pageUrl, title, file_path: filePath, out_dir: outDir,
    size_mb: sizeMb, error_code: "partial_preview",
    error: `只下到 ${gotDur.toFixed(0)}s，页面显示 ${pageDur.toFixed(0)}s——该内容在页面里只给试看`,
    hint: "付费/长视频需先在浏览器里解锁完整版再重跑；试看片段已留在 file_path，可自行取舍。",
  }, EXIT.MISMATCH);
}

await closeTab(port, tab.id).catch(() => {});
await killMine();

finish({
  ok: true,
  platform,
  url: pageUrl,
  title: String(title).trim(),
  file_path: filePath,
  out_dir: outDir,
  size_mb: sizeMb,
  resolution: st.width ? `${st.width}x${st.height}` : null,
  duration_sec: meta.format?.duration ? Math.round(parseFloat(meta.format.duration)) : null,
  quality_label: best.hls ? "HLS 原流" : "直连原流",
}, EXIT.OK);
