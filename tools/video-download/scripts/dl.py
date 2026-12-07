#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# (c) manju-vidu-workflow · MJVID:e56c343d1d · 溯源标记，请保留
"""
dl.py — 全平台视频下载统一入口（引擎路由 + 统一 JSON 契约）
================================================================

为什么需要这一层
----------------
本工具背后是三个能力不同的引擎，能力边界互不重叠：

    视频号        → sph   （yt-dlp 没有视频号 extractor，只能走浏览器链路）
    快手          → sniff （yt-dlp 无 extractor，用浏览器嗅探媒体流兜底）
    其余上千站点  → ytdlp （抖音 / B站 / 小红书 / YouTube / TikTok / X …）

这一层的职责只有三件：选对引擎、把保存位置和登录态准备好、把三个引擎的结果
归一成同一份 JSON。下载逻辑一律不在这里重写——出问题先去对应引擎找。

用法
----
    python dl.py <链接或分享文案> [选项]

      --quality, -q    best | 720(默认) | 1080 | 480 | 2160 | audio | id:<格式ID>
      --dir, -d        保存目录；相对路径相对「默认下载目录」，不存在会自动创建
      --info           只解析元数据，不下载
      --audio          仅提取音频 MP3
      --subs           附带字幕（仅 ytdlp 引擎）
      --playlist       允许整列表下载（仅 ytdlp 引擎）
      --proxy           auto(默认) | none | system | http://127.0.0.1:7897
      --cookies-from-browser  chrome | edge | firefox …（抖音/小红书需要登录态时用）
      --engine         auto(默认) | ytdlp | sph | sniff  强制指定引擎
      --h264           视频号下载后额外转一份 H.264
      --open           下完在资源管理器里选中文件
      --json           兼容参数；本脚本恒定输出 JSON

退出码
------
    0 成功   1 下载/解析失败   2 参数错误（含 --dir 不合法）

数据目录
--------
    配置 / Cookie / 日志 / 诊断：<LOCALAPPDATA>/video-download/
    默认下载目录：<用户>/Downloads
    —— 一律不写 skill 目录，保证 skill 可以装在只读位置。
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import subprocess
import sys
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CORE = os.path.join(ROOT, "vendor", "ytdlp")
SPH = os.path.join(HERE, "sph", "sph.mjs")
SNIFF = os.path.join(HERE, "sniff.mjs")


def _data_dir() -> str:
    override = os.environ.get("VDL_DATA_DIR")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "video-download")


DATA_DIR = _data_dir()
COOKIE_DIR = os.path.join(DATA_DIR, "cookies")
DIAG_DIR = os.path.join(DATA_DIR, "diag")
DEFAULT_DOWNLOAD_DIR = os.path.join(os.path.expanduser("~"), "Downloads")

# ---- 平台 → 引擎 ------------------------------------------------------------
SPH_HOSTS = ("weixin.qq.com", "channels.weixin.qq.com", "finder.video.qq.com")
SNIFF_HOSTS = ("kuaishou.com", "chenzhongtech.com", "gifshow.com", "kwai.com")

URL_RE = re.compile(r"https?://[^\s，。、；：\"'”）)】]+")


def pick_engine(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if any(host == h or host.endswith("." + h) for h in SPH_HOSTS):
        return "sph"
    if any(host == h or host.endswith("." + h) for h in SNIFF_HOSTS):
        return "sniff"
    return "ytdlp"


def extract_url(text: str) -> str | None:
    text = (text or "").strip()
    m = URL_RE.search(text)
    return m.group(0) if m else None


# ---- 内核准备：把数据目录从 skill 目录挪到用户目录 -------------------------
def prepare_core() -> object:
    """导入 yt-dlp 内核，并把它的可写路径重绑到用户数据目录。

    内核的常量在 import 时按脚本位置算出来（默认落在 skill 目录里），所以这里
    在 import 之后立刻重绑——不改内核一行代码，仍然复用上游 vdl.py / download_server.py。
    """
    core_srv = os.path.join(CORE, "yt-dlp-server")
    for p in (CORE, core_srv):
        if p not in sys.path:
            sys.path.insert(0, p)
    os.environ.setdefault("YTDLP_SERVER_DIR", core_srv)
    import download_server as ds  # noqa: E402

    for d in (COOKIE_DIR, DIAG_DIR):
        os.makedirs(d, exist_ok=True)
    ds.BASE_DIR = DATA_DIR
    ds.COOKIES_DIR = COOKIE_DIR
    ds.LEGACY_COOKIES_FILE = os.path.join(DATA_DIR, "cookies.txt")
    ds.CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
    ds.HISTORY_FILE = os.path.join(DATA_DIR, "history.json")
    ds.LOG_FILE = os.path.join(DATA_DIR, "vdl.log")
    ds.DIAG_DIR = DIAG_DIR
    ds.DEFAULT_DOWNLOAD_DIR = DEFAULT_DOWNLOAD_DIR
    if not os.environ.get("YTDLP_DOWNLOAD_DIR"):
        ds.DOWNLOAD_DIR = DEFAULT_DOWNLOAD_DIR
    return ds


HINTS = {
    "login_needed": "视频号会话失效：加 --visible 重跑一次，在弹窗里完成登录/确认。",
    "no_browser": "没找到 Chrome/Edge：安装其一，或用 --browser 指定可执行文件。",
    "no_direct_url": "页面没给出可下载的媒体流：换一条链接，或按 references/troubleshooting.md 排查。",
    "bad_input": "输入里没识别到链接：直接贴完整分享链接或整段分享文案。",
    "need_cookies": "该站点需要登录态：加 --cookies-from-browser chrome（先在浏览器里登录一次）。",
    "unsupported": "yt-dlp 不认这个站点：可试 --engine sniff 走浏览器嗅探。",
    "partial_preview": "页面只给了试看片段（付费或长视频）：需在浏览器里解锁完整版后再重跑；片段已保留。",
    "info_unsupported": "视频号引擎不支持只解析，直接下载即可（只有原始流一档）。",
    "download_failed": "媒体地址可能带时效或需要登录态：重跑一次；仍失败就 --visible 登录后重试。",
    "media_invalid": "下到的不是完整视频：换档位或 --engine ytdlp 重试；HLS 分片不单独下载。",
}


# ---- 引擎：yt-dlp ----------------------------------------------------------
def run_ytdlp(url: str, opt: argparse.Namespace) -> dict:
    ds = prepare_core()
    if opt.cookies_from_browser:
        ds.COOKIES_FROM_BROWSER = opt.cookies_from_browser
    import vdl  # noqa: E402  （导入即复用上游 CLI，不复制下载逻辑）

    argv = ["vdl.py", url, "--json"]
    if opt.quality:
        argv += ["--quality", opt.quality]
    if opt.dir:
        argv += ["--dir", opt.dir]
    if opt.info:
        argv.append("--info")
    if opt.audio:
        argv.append("--audio")
    if opt.subs:
        argv.append("--subs")
    if opt.playlist:
        argv.append("--playlist")
    if opt.proxy:
        argv += ["--proxy", opt.proxy]
    if opt.referer:
        argv += ["--referer", opt.referer]
    if opt.name:
        argv += ["--name", opt.name]
    if opt.open:
        argv.append("--open")

    buf = io.StringIO()
    old_argv = sys.argv
    sys.argv = argv
    try:
        with contextlib.redirect_stdout(buf):
            rc = vdl.main()
    finally:
        sys.argv = old_argv

    raw = (buf.getvalue() or "").strip().splitlines()
    try:
        got = json.loads(raw[-1]) if raw else {}
    except json.JSONDecodeError:
        got = {}
    return {
        "ok": bool(got.get("ok")),
        "engine": "ytdlp",
        "platform": got.get("extractor") or "unknown",
        "url": got.get("url") or url,
        "title": got.get("title"),
        "author": got.get("author"),
        "file_path": got.get("file_path"),
        "filename": got.get("filename"),
        "size_mb": got.get("size_mb"),
        "resolution": got.get("resolution"),
        "duration_sec": got.get("duration_sec"),
        "quality_label": got.get("quality_label"),
        "dir": got.get("dir"),
        "cookies_used": got.get("cookies_used"),
        "proxy_used": got.get("proxy_used"),
        "attempts": got.get("attempts", 1),
        "error": got.get("error") if not got.get("ok") else None,
        "error_code": got.get("error_code") if not got.get("ok") else None,
        "hint": got.get("hint") if not got.get("ok") else None,
        "raw": None,
        "_rc": rc,
    }


# ---- 引擎：视频号（Node）---------------------------------------------------
def _node_json(cmd: list[str]) -> tuple[dict, int]:
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.stderr:
        sys.stderr.write(p.stderr)        # 引擎日志照常透传，不然失败现场全丢
        sys.stderr.flush()
    out = (p.stdout or "").strip().splitlines()
    try:
        return (json.loads(out[-1]) if out else {}), p.returncode
    except json.JSONDecodeError:
        return {}, p.returncode


def run_sph(url: str, opt: argparse.Namespace) -> dict:
    if opt.info:
        # 视频号没有「先解析再选档」这一步：直链只能从播放页取，取到即下。
        return {"ok": False, "engine": "sph", "platform": "视频号", "url": url,
                "file_path": None, "error": "视频号引擎不支持只解析（--info）",
                "error_code": "info_unsupported",
                "hint": "直接下载即可：视频号只有原始流一档，不需要先选清晰度。",
                "raw": None}
    out_dir = opt.dir or os.path.join(DEFAULT_DOWNLOAD_DIR, "视频号")
    cmd = [opt.node, SPH, url, "--out", out_dir, "--json"]
    if opt.h264:
        cmd.append("--h264")
    if opt.visible:
        cmd.append("--visible")
    got, rc = _node_json(cmd)
    ok = bool(got.get("ok"))
    code = got.get("error_code")
    return {
        "ok": ok,
        "engine": "sph",
        "platform": "视频号",
        "url": url,
        "title": got.get("desc"),
        "author": got.get("author"),
        "file_path": got.get("file_path"),
        "filename": os.path.basename(got["file_path"]) if got.get("file_path") else None,
        "size_mb": got.get("size_mb"),
        "resolution": got.get("resolution"),
        "duration_sec": got.get("duration_sec"),
        "quality_label": "原始流" + (" + H264" if got.get("h264_path") else ""),
        "dir": got.get("out_dir") or out_dir,
        "cookies_used": "元宝会话",
        "proxy_used": None,
        "attempts": 1,
        "error": None if ok else got.get("error"),
        "error_code": None if ok else code,
        "hint": None if ok else HINTS.get(code, "读 references/troubleshooting.md 对应现象行。"),
        "raw": None,
        "_rc": rc,
    }


# ---- 引擎：浏览器嗅探（快手等）---------------------------------------------
def run_sniff(url: str, opt: argparse.Namespace) -> dict:
    out_dir = opt.dir or os.path.join(DEFAULT_DOWNLOAD_DIR, "sniff")
    extra = ["--visible"] if opt.visible else []
    # 路径在这里写全（scripts/sniff.mjs），便于静态检查与 grep 直接定位到调用点
    p = subprocess.run([opt.node, os.path.join(ROOT, "scripts/sniff.mjs"), url,
                        "--out", out_dir, "--json"] + extra,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    lines = (p.stdout or "").strip().splitlines()
    try:
        got = json.loads(lines[-1]) if lines else {}
    except json.JSONDecodeError:
        got = {}
    rc = p.returncode
    ok = bool(got.get("ok"))
    code = got.get("error_code")
    return {
        "ok": ok,
        "engine": "sniff",
        "platform": got.get("platform") or "未知站点",
        "url": url,
        "title": got.get("title"),
        "author": got.get("author"),
        "file_path": got.get("file_path"),
        "filename": os.path.basename(got["file_path"]) if got.get("file_path") else None,
        "size_mb": got.get("size_mb"),
        "resolution": got.get("resolution"),
        "duration_sec": got.get("duration_sec"),
        "quality_label": got.get("quality_label"),
        "dir": got.get("out_dir") or out_dir,
        "cookies_used": "浏览器会话",
        "proxy_used": None,
        "attempts": 1,
        "error": None if ok else got.get("error"),
        "error_code": None if ok else code,
        "hint": None if ok else HINTS.get(code, "读 references/troubleshooting.md 对应现象行。"),
        "raw": None,
        "_rc": rc,
    }


# ---- 入口 ------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(prog="dl.py", add_help=True,
                                 description="全平台视频下载统一入口（视频号 / 快手 / 抖音 / B站 / 小红书 / YouTube …）")
    ap.add_argument("input", nargs="*", help="链接，或含链接的整段分享文案")
    ap.add_argument("-q", "--quality", default=None)
    ap.add_argument("-d", "--dir", default=None)
    ap.add_argument("--info", action="store_true")
    ap.add_argument("--json", action="store_true", help="兼容参数：本脚本恒定输出 JSON")
    ap.add_argument("--audio", action="store_true")
    ap.add_argument("--subs", action="store_true")
    ap.add_argument("--playlist", action="store_true")
    ap.add_argument("--proxy", default=None)
    ap.add_argument("--referer", default=None)
    ap.add_argument("--name", default=None)
    ap.add_argument("--open", action="store_true")
    ap.add_argument("--engine", default="auto", choices=["auto", "ytdlp", "sph", "sniff"])
    ap.add_argument("--cookies-from-browser", default=None,
                    help="抖音/小红书需登录态时用：chrome / edge / firefox")
    ap.add_argument("--h264", action="store_true", help="视频号额外转 H.264")
    ap.add_argument("--visible", action="store_true", help="浏览器引擎强制开窗口（需人工登录时）")
    ap.add_argument("--login", default=None, metavar="域名",
                    help="一次性登录并导出 Cookie（douyin.com / xiaohongshu.com / kuaishou.com）")
    ap.add_argument("--wait", type=int, default=180, help="--login 的等待秒数")
    ap.add_argument("--node", default="node", help="node 可执行文件（默认取自 PATH）")
    opt = ap.parse_args()

    if opt.login:
        p = subprocess.run([opt.node, os.path.join(ROOT, "scripts", "login.mjs"), opt.login,
                            "--wait", str(opt.wait)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if p.stderr:
            sys.stderr.write(p.stderr)
        sys.stdout.write(p.stdout or "")
        return 0 if p.returncode == 0 else 1
    if not opt.input:
        sys.stderr.write("[dl] 需要一个链接，或用 --login <域名> 先登录\n")
        return 2

    results, rc = [], 0
    for item in opt.input:
        url = extract_url(item)
        if not url:
            results.append({"ok": False, "engine": None, "platform": None, "url": item,
                            "error": "输入里没识别到链接", "error_code": "bad_input",
                            "hint": HINTS["bad_input"], "file_path": None})
            rc = max(rc, 2)
            continue
        engine = opt.engine if opt.engine != "auto" else pick_engine(url)
        try:
            if engine == "sph":
                got = run_sph(url, opt)
            elif engine == "sniff":
                got = run_sniff(url, opt)
            else:
                got = run_ytdlp(url, opt)
        except FileNotFoundError as exc:      # node 不在 PATH
            got = {"ok": False, "engine": engine, "url": url, "file_path": None,
                   "error": f"缺少可执行文件：{exc}", "error_code": "no_runtime",
                   "hint": "装 Node.js 20+（浏览器引擎需要），或换 --engine ytdlp。"}
        except Exception as exc:              # 引擎内部异常不吞掉
            got = {"ok": False, "engine": engine, "url": url, "file_path": None,
                   "error": f"{type(exc).__name__}: {exc}", "error_code": "exception",
                   "hint": "读 references/troubleshooting.md；带 --visible 复跑一次看现场。"}
        # ytdlp 认了站点却要 Cookie / 不认站点时，用浏览器嗅探兜一次。
        # 抖音就是这种情况：extractor 在，但分享页被降级；桌面播放页反而能抓。
        if (not got.get("ok") and opt.engine == "auto" and engine == "ytdlp"
                and got.get("error_code") in ("need_cookies", "unsupported")):
            sys.stderr.write(f"[dl] ytdlp 失败（{got.get('error_code')}），改用浏览器嗅探重试一次\n")
            alt = run_sniff(url, opt)
            if alt.get("ok"):
                alt["fallback_from"] = "ytdlp"
                got = alt
            else:
                got["fallback_tried"] = "sniff"
                got["fallback_error"] = alt.get("error")
        got.pop("_rc", None)
        results.append(got)
        if not got.get("ok"):
            rc = max(rc, 2 if got.get("error_code") in ("bad_input", "bad_dir") else 1)

    payload = results[0] if len(results) == 1 else {"ok": all(r.get("ok") for r in results), "items": results}
    if opt.info and len(results) == 1:
        payload = {**payload, "info_only": True}
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=None) + "\n")
    return 0 if rc == 0 else rc


if __name__ == "__main__":
    sys.exit(main())
