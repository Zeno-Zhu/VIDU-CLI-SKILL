import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import os from "node:os";

const CANDIDATES = [
  process.env.CHROME_BIN,
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "/usr/bin/google-chrome",
  "/usr/bin/chromium",
];

export function findBrowser() {
  for (const p of CANDIDATES) {
    if (p && fs.existsSync(p)) return p;
  }
  return null;
}

export function defaultProfileDir() {
  const base = process.env.LOCALAPPDATA || path.join(os.homedir(), ".cache");
  return path.join(base, "video-download", "chrome-profile");
}

export async function httpJson(port, urlPath, init) {
  const r = await fetch(`http://127.0.0.1:${port}${urlPath}`, init);
  const text = await r.text();
  try {
    return JSON.parse(text);
  } catch {
    return { raw: text };
  }
}

export async function waitCdp(port, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const v = await httpJson(port, "/json/version");
      if (v && v.Browser) return v;
    } catch {
      /* not up yet */
    }
    await new Promise((r) => setTimeout(r, 400));
  }
  return null;
}

export async function ensureBrowser({ exe, profileDir, port, headless }) {
  const alive = await waitCdp(port, 800);
  if (alive) return { spawned: false };

  fs.mkdirSync(profileDir, { recursive: true });
  const args = [
    `--remote-debugging-port=${port}`,
    `--user-data-dir=${profileDir}`,
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-blink-features=AutomationControlled",
    "--window-size=1200,900",
  ];
  if (headless) args.push("--headless=new");
  args.push("about:blank");

  const child = spawn(exe, args, { detached: true, stdio: "ignore" });
  child.unref();

  const ok = await waitCdp(port, 20000);
  if (!ok) throw new Error("浏览器调试端口未就绪，可能被安全软件拦截");
  return { spawned: true, pid: child.pid };
}

export async function connect(wsUrl) {
  const ws = new WebSocket(wsUrl);
  let seq = 0;
  const pending = new Map();
  const listeners = [];
  const send = (method, params = {}) =>
    new Promise((res, rej) => {
      const id = ++seq;
      pending.set(id, { res, rej });
      ws.send(JSON.stringify({ id, method, params }));
    });
  ws.addEventListener("message", (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const p = pending.get(msg.id);
      pending.delete(msg.id);
      msg.error ? p.rej(new Error(JSON.stringify(msg.error))) : p.res(msg.result);
      return;
    }
    for (const fn of listeners) fn(msg);
  });
  await new Promise((res, rej) => {
    ws.addEventListener("open", res);
    ws.addEventListener("error", () => rej(new Error("WebSocket 连接失败")));
  });
  return {
    send,
    on: (fn) => listeners.push(fn),
    close: () => ws.close(),
  };
}

export async function newTab(port, url) {
  const created = await httpJson(port, `/json/new?${encodeURIComponent(url)}`, { method: "PUT" });
  if (!created || !created.webSocketDebuggerUrl) throw new Error("无法新建标签页");
  return created;
}

export async function closeTab(port, id) {
  try {
    await httpJson(port, `/json/close/${id}`);
  } catch {
    /* ignore */
  }
}

export async function evalIn(conn, expression, { awaitPromise = true } = {}) {
  const r = await conn.send("Runtime.evaluate", {
    expression,
    awaitPromise,
    returnByValue: true,
  });
  if (r.exceptionDetails) {
    const msg =
      (r.exceptionDetails.exception && r.exceptionDetails.exception.description) ||
      JSON.stringify(r.exceptionDetails);
    throw new Error(String(msg).slice(0, 400));
  }
  return r.result ? r.result.value : undefined;
}

export async function pollEval(conn, expression, { timeoutMs, intervalMs = 600, label }) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    try {
      last = await evalIn(conn, expression);
      if (last) return last;
    } catch (e) {
      last = `ERR ${e.message}`;
    }
    await new Promise((r) => setTimeout(r, intervalMs));
  }
  throw new Error(`${label} 超时（${Math.round(timeoutMs / 1000)}s）；最后结果: ${last}`);
}
