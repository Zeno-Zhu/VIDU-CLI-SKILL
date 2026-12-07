#!/usr/bin/env node
import { execFileSync } from "node:child_process";
import { findBrowser, defaultProfileDir } from "./lib/cdp.mjs";

function has(cmd, args = ["-version"]) {
  try {
    execFileSync(cmd, args, { stdio: "ignore", timeout: 8000 });
    return true;
  } catch {
    return false;
  }
}

const major = parseInt(process.versions.node.split(".")[0], 10);
const checks = [
  {
    name: "node>=20",
    ok: major >= 20,
    detail: process.version,
    hint: "升级 Node.js 到 20 或以上（需要内置 WebSocket 与 fetch）",
    blocking: true,
  },
  {
    name: "browser",
    ok: Boolean(findBrowser()),
    detail: findBrowser() || "未找到",
    hint: "安装 Chrome/Edge，或用 CHROME_BIN / --browser 指定",
    blocking: true,
  },
  {
    name: "ffprobe",
    ok: has(process.env.FFPROBE_BIN || "ffprobe", ["-version"]),
    detail: process.env.FFPROBE_BIN || "ffprobe",
    hint: "安装 ffmpeg（含 ffprobe）并加入 PATH",
    blocking: true,
  },
  {
    name: "ffmpeg",
    ok: has("ffmpeg", ["-version"]),
    detail: "ffmpeg",
    hint: "仅 --h264 转码需要",
    blocking: false,
  },
];

const failed = checks.filter((c) => !c.ok && c.blocking);
console.log(
  JSON.stringify(
    {
      ok: failed.length === 0,
      profile_dir: defaultProfileDir(),
      checks,
      blocking_failures: failed.map((c) => c.name),
    },
    null,
    2,
  ),
);
process.exit(failed.length === 0 ? 0 : 1);
