#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# (c) manju-vidu-workflow · MJVID:4a2385fd37 · 溯源标记，请保留
"""
doctor.py — 环境自检（装完 / 换机器 / 任何环境类报错先跑这个）

    python doctor.py            # 人看
    python doctor.py --json     # 机器读

检查项：Python / yt-dlp / Node / ffmpeg / ffprobe / 浏览器 / 数据目录可写。
阻塞项（blocking=true）不通过时，对应引擎一定跑不起来；非阻塞项只影响可选功能。
退出码：0 全部通过｜1 有阻塞项失败。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(os.path.dirname(HERE), "vendor", "ytdlp")
sys.path.insert(0, HERE)

PLATFORMS = [
    ("视频号", "sph", "必需：Chrome/Edge + Node 20+；首次要确认元宝会话"),
    ("快手", "sniff", "浏览器嗅探兜底；部分内容需登录（--visible 登录一次）"),
    ("抖音", "ytdlp", "分享链接可直下；高清/部分内容需登录态（--cookies-from-browser）"),
    ("小红书", "ytdlp", "视频笔记；图文笔记没有视频流"),
    ("B站", "ytdlp", "直下；大会员清晰度需登录态"),
    ("YouTube / TikTok / X 等", "ytdlp", "yt-dlp 支持的上千站点"),
]


def _run(cmd, timeout=20):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        return p.returncode == 0, (p.stdout or "").strip() or (p.stderr or "").strip()
    except Exception as exc:                      # noqa: BLE001
        return False, str(exc)


def check_python():
    v = sys.version_info
    ok = (v.major, v.minor) >= (3, 9)
    return {"name": "python>=3.9", "ok": ok, "blocking": True,
            "detail": f"{v.major}.{v.minor}.{v.micro}",
            "hint": "装 Python 3.9+ 并把 python 放进 PATH"}


def check_ytdlp():
    if CORE not in sys.path:
        sys.path.insert(0, CORE)
    core_srv = os.path.join(CORE, "yt-dlp-server")
    if core_srv not in sys.path:
        sys.path.insert(0, core_srv)
    os.environ.setdefault("YTDLP_SERVER_DIR", core_srv)
    try:
        import download_server as ds
        cmd = ds.find_ytdlp()
    except Exception as exc:                      # noqa: BLE001
        return {"name": "yt-dlp", "ok": False, "blocking": True,
                "detail": f"内核导入失败：{exc}", "hint": "确认 scripts/core/ 完整"}
    if not cmd:
        return {"name": "yt-dlp", "ok": False, "blocking": True, "detail": "未找到",
                "hint": "pip install -U yt-dlp（或用 winget / scoop 装 yt-dlp.exe）"}
    ok, out = _run(cmd + ["--version"])
    return {"name": "yt-dlp", "ok": ok, "blocking": True,
            "detail": out.splitlines()[0] if out else "", "hint": "升级：pip install -U yt-dlp"}


def check_node():
    exe = shutil.which("node")
    if not exe:
        return {"name": "node>=20", "ok": False, "blocking": False, "detail": "未找到",
                "hint": "视频号/快手引擎需要 Node 20+；只下其它站点可以不管"}
    ok, out = _run([exe, "--version"])
    major = 0
    if out.startswith("v"):
        try:
            major = int(out[1:].split(".")[0])
        except ValueError:
            major = 0
    return {"name": "node>=20", "ok": ok and major >= 20, "blocking": False,
            "detail": out, "hint": "升到 Node 20+（内置 fetch 与 WebSocket）"}


def check_bin(name, env_var, blocking, hint):
    exe = os.environ.get(env_var) or shutil.which(name)
    if not exe:
        return {"name": name, "ok": False, "blocking": blocking, "detail": "未找到", "hint": hint}
    ok, out = _run([exe, "-version"])
    return {"name": name, "ok": ok, "blocking": blocking,
            "detail": (out.splitlines()[0] if out else "")[:60], "hint": hint}


def check_browser():
    cands = [
        os.environ.get("CHROME_BIN"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/usr/bin/google-chrome",
    ]
    for p in cands:
        if p and os.path.isfile(p):
            return {"name": "browser", "ok": True, "blocking": False, "detail": p,
                    "hint": "视频号/快手需要 Chrome 或 Edge"}
    return {"name": "browser", "ok": False, "blocking": False, "detail": "未找到",
            "hint": "装 Chrome/Edge，或用 CHROME_BIN 指定路径"}


def check_data_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    d = os.path.join(base, "video-download")
    try:
        os.makedirs(d, exist_ok=True)
        probe = os.path.join(d, ".write_probe")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe)
        return {"name": "data_dir", "ok": True, "blocking": True, "detail": d, "hint": ""}
    except OSError as exc:
        return {"name": "data_dir", "ok": False, "blocking": True, "detail": str(exc),
                "hint": "可用 VDL_DATA_DIR 指定一个可写目录"}


def main() -> int:
    checks = [check_python(), check_ytdlp(), check_node(),
              check_bin("ffmpeg", "FFMPEG_BIN", False, "只有 H.264 转码 / 快手 HLS 需要"),
              check_bin("ffprobe", "FFPROBE_BIN", True, "媒体校验必需，装 ffmpeg 时一并带上"),
              check_browser(), check_data_dir()]
    blocking_fail = [c["name"] for c in checks if c["blocking"] and not c["ok"]]
    result = {
        "ok": not blocking_fail,
        "blocking_failures": blocking_fail,
        "checks": checks,
        "platforms": [{"platform": p, "engine": e, "note": n} for p, e, n in PLATFORMS],
    }
    if "--json" in sys.argv:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for c in checks:
            flag = "OK  " if c["ok"] else ("FAIL" if c["blocking"] else "WARN")
            print(f"[{flag}] {c['name']:<14} {c['detail']}")
            if not c["ok"] and c["hint"]:
                print(f"         → {c['hint']}")
        print("\n平台 → 引擎：")
        for p, e, n in PLATFORMS:
            print(f"  {p:<22} {e:<6} {n}")
        print("\n结论：" + ("可以开始下载" if not blocking_fail else "先修阻塞项：" + "、".join(blocking_fail)))
    return 0 if not blocking_fail else 1


if __name__ == "__main__":
    sys.exit(main())
