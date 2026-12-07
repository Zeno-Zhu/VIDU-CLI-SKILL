#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# (c) manju-vidu-workflow · MJVID:2c58a29b7b · 溯源标记，请保留
"""剧前处理：把下载好的视频拆成「剧本转写」的原料。

产出（全部落在 --out 目录）：
  audio.mp3      16k 单声道，喂宿主语音转写
  frames/*.jpg   按镜头切换抽的关键帧（≤ --max-frames 张），判断角色与场景
  prep.json      时长 / 分辨率 / 切镜数 / 有无音轨 / drama_score / verdict

只做机械判定，不替 agent 下「是不是剧情演绎」的结论——verdict 只是候选信号。
判据与格式见 references/script-format.md。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys

TIMEOUT = 1200
MIN_DRAMA, DRAMA_LINE = 60, 0.72
SCAN_CAP = 240.0          # 超过 10 分钟的视频只扫前 4 分钟估切镜频率
LONG_VIDEO = 1800.0       # 超过 30 分钟直接判 unlikely_drama
SCENE_THRESHOLD = 0.12    # 切镜阈值。AI 生成画面切换偏平滑，0.3 以上经常一个都不过


def _run(cmd, timeout=TIMEOUT):
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout)
        return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")
    except FileNotFoundError:
        return 127, "", "not found"
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"


def _bin(name):
    return shutil.which(name)


def probe(path):
    rc, out, _ = _run([_bin("ffprobe"), "-v", "error", "-print_format", "json",
                       "-show_format", "-show_streams", path], 180)
    if rc != 0:
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return None


def scene_scores(path, scan_sec):
    """逐帧吐出 (时间, scene 分数)。一次扫描拿到全部分布，阈值在后面自适应。"""
    cmd = [_bin("ffmpeg"), "-hide_banner", "-nostats", "-i", path,
           "-filter:v", "select='gte(scene,0)',metadata=print:file=-", "-an"]
    if scan_sec:
        cmd += ["-t", f"{scan_sec:.1f}"]
    cmd += ["-f", "null", "-"]
    rc, out, _ = _run(cmd)
    if rc not in (0, 1):
        return []
    pairs, t = [], None
    for line in out.splitlines():
        m = re.search(r"pts_time:([0-9.]+)", line)
        if m:
            t = float(m.group(1))
            continue
        m = re.search(r"scene_score=([0-9.]+)", line)
        if m and t is not None:
            pairs.append((t, float(m.group(1))))
    return pairs


def pick_cuts(scores):
    """按固定阈值取切镜点。分数尺度因片而异，不做阶梯猜测，统一口径才可比。"""
    thr = SCENE_THRESHOLD
    return [t for t, s in scores if s >= thr and t > 0.05], thr


def pick_times(cuts, duration, n):
    """优先取切镜点，不够就按时间均匀补。"""
    if len(cuts) >= n:
        step = len(cuts) / n
        return [round(cuts[min(int(i * step), len(cuts) - 1)], 2) for i in range(n)]
    times = list(cuts)
    need = n - len(times)
    times += [round(duration * (i + 1) / (need + 1), 2) for i in range(need)]
    return sorted({t for t in times if t < duration})


def extract_frames(path, times, outdir, width=480):
    os.makedirs(outdir, exist_ok=True)
    for old in os.listdir(outdir):
        if old.endswith(".jpg"):
            os.remove(os.path.join(outdir, old))
    made = []
    for i, t in enumerate(times):
        dst = os.path.join(outdir, f"f{i + 1:02d}_{t:.1f}s.jpg")
        rc, _, _ = _run([_bin("ffmpeg"), "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", path,
                         "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "3", dst], 120)
        if rc == 0 and os.path.exists(dst) and os.path.getsize(dst) > 500:
            made.append(dst)
    return made


def extract_audio(path, dst):
    rc, _, _ = _run([_bin("ffmpeg"), "-y", "-v", "error", "-i", path, "-vn",
                     "-ac", "1", "-ar", "16000", "-c:a", "libmp3lame", "-b:a", "64k", dst])
    if rc == 0 and os.path.exists(dst) and os.path.getsize(dst) > 1024:
        return dst
    return None


def score(duration, cpm, has_audio):
    """返回 (分数, 依据列表)。权重只表达「像短剧」的先验，不是结论。"""
    s, why = 0.0, []
    if LONG_VIDEO < duration:
        return 0.0, [f"时长 {duration / 60:.0f} 分钟，超出单集短剧范围"]
    if duration >= MIN_DRAMA:
        s += 0.25
        why.append(f"时长 {duration:.0f}s，符合单条短剧体量")
    elif duration >= 20:
        s += 0.10
        why.append(f"时长 {duration:.0f}s，偏短，可能只是片段")
    else:
        why.append(f"时长仅 {duration:.0f}s，太短")
    if cpm >= 15:
        s += 0.40
        why.append(f"切镜 {cpm:.1f} 次/分钟，镜头语言密集")
    elif cpm >= 8:
        s += 0.30
        why.append(f"切镜 {cpm:.1f} 次/分钟，有叙事剪辑")
    elif cpm >= 3:
        s += 0.15
        why.append(f"切镜 {cpm:.1f} 次/分钟，偏固定机位")
    else:
        why.append(f"切镜 {cpm:.1f} 次/分钟，基本一个机位到底")
    if has_audio:
        s += 0.20
        why.append("有音轨，可做语音转写")
    else:
        why.append("无音轨，只能拉片")
    return round(min(s, 1.0), 2), why


def verdict_of(s, duration, has_audio):
    """只有「明显不像」才判 unlikely；其余一律 uncertain，交给 agent 看帧定论。"""
    if duration < 20 or not has_audio or duration > LONG_VIDEO:
        return "unlikely_drama"
    return "likely_drama" if s >= DRAMA_LINE else "uncertain"


def fail(msg, code, hint, **extra):
    payload = {"ok": False, "error": msg, "error_code": code, "hint": hint}
    payload.update(extra)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 1


def main():
    ap = argparse.ArgumentParser(description="剧前处理：抽音频、抽关键帧、算切镜信号")
    ap.add_argument("video", help="本地视频路径")
    ap.add_argument("--out", required=True, help="产出目录（任务目录下的 script/）")
    ap.add_argument("--max-frames", type=int, default=12, help="关键帧上限，默认 12")
    ap.add_argument("--frame-width", type=int, default=480, help="抽帧宽度，默认 480")
    args = ap.parse_args()

    src = os.path.abspath(args.video)
    if not os.path.isfile(src):
        return fail(f"找不到视频：{src}", "bad_input", "确认路径存在，且是文件不是目录")
    if not (_bin("ffmpeg") and _bin("ffprobe")):
        return fail("没有 ffmpeg / ffprobe", "no_ffmpeg", "装 ffmpeg 并确保在 PATH 里，或跑 scripts/doctor.py")

    out = os.path.abspath(args.out)
    try:
        os.makedirs(out, exist_ok=True)
    except OSError as e:
        return fail(f"产出目录建不了：{e}", "bad_dir", "换一个有写权限的目录")

    info = probe(src)
    if not info:
        return fail("ffprobe 读不出这个文件", "decode_fail", "确认是完整视频文件，不是下载了一半的 .part")
    fmt = info.get("format", {})
    vstream = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    duration = float(fmt.get("duration") or vstream.get("duration") or 0)
    width, height = int(vstream.get("width") or 0), int(vstream.get("height") or 0)
    has_audio = any(s.get("codec_type") == "audio" for s in info.get("streams", []))

    scan = SCAN_CAP if duration > 600 else None
    cuts, thr = pick_cuts(scene_scores(src, scan))
    base = scan or duration or 1.0
    cpm = round(len(cuts) / (base / 60), 1) if base else 0.0
    s, signals = score(duration, cpm, has_audio)
    signals.append(f"切镜按固定阈值 {thr} 统计，识别 {len(cuts)} 次")
    if scan:
        signals.append(f"切镜只扫了前 {scan:.0f}s，频率为估算值")

    times = pick_times(cuts, duration or 1.0, max(int(args.max_frames), 1)) if duration else []
    frames = extract_frames(src, times, os.path.join(out, "frames"), args.frame_width)
    audio = extract_audio(src, os.path.join(out, "audio.mp3")) if has_audio else None

    payload = {
        "ok": bool(audio),
        "video": src,
        "duration_sec": round(duration, 1),
        "width": width, "height": height,
        "orientation": "portrait" if height > width else "landscape",
        "has_audio": has_audio,
        "audio_path": audio,
        "frames": frames,
        "frames_count": len(frames),
        "scene_cuts": len(cuts),
        "scene_threshold": thr,
        "cuts_per_min": cpm,
        "scan_partial": bool(scan),
        "drama_score": s,
        "verdict": verdict_of(s, duration, has_audio),
        "signals": signals,
        "out_dir": out,
        "error": None, "error_code": None, "hint": None,
    }
    if not audio:
        payload["error"] = "没有可用音轨，无法转写台词"
        payload["error_code"] = "no_audio"
        payload["hint"] = "关键帧已抽好，只能做画面拉片；要剧本得换一条有声的视频"

    with open(os.path.join(out, "prep.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
