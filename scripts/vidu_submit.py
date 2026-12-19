from __future__ import annotations

import json
from pathlib import Path
import os
import sys
import time
import vidu_gate  # noqa: E402  额度四态门禁 / 成本预检 / 加速授权（默认不花积分）
from vidu_client import DEFAULT_RATIO, MAX_PROMPT_CHARS, VIDEO_MODEL, Vidu
from vidu_payload import build_video_payload
from vidu_ledger import _led_key, _proj_key, _stamp_jobs, load_ledger, save_ledger
from vidu_account import _mode_label, gate


def cmd_submit(a):
    text = (a.prompt or "").strip()
    if not text and a.prompt_file:
        if not os.path.isfile(a.prompt_file):
            sys.exit("找不到提示词文件：%s" % a.prompt_file)
        text = Path(a.prompt_file).read_text(encoding="utf-8").strip()
    if not text:
        sys.exit("需要 --prompt 或 --prompt-file")
    if len(text) > MAX_PROMPT_CHARS:
        print("⚠ 提示词 %d 字，超过 %d 上限，容易被拒或只记住前半段" % (len(text), MAX_PROMPT_CHARS))

    job = {"id": a.name or "single", "prompt": text,
           "duration": a.duration, "ratio": a.ratio,
           "images": a.image, "audios": a.audio,
           "type": a.type, "model_version": a.model or VIDEO_MODEL,
           "resolution": a.resolution, "count": a.count}
    if a.mode == "nopeak" and a.audio:
        print("[BLOCK] 闲时禁用参考音频，请保留台词和音色文字锁定")
        return 2
    api = None if a.dry_run and a.mode == "nopeak" and not a.accelerate else Vidu(account=a.account)
    accel = bool(getattr(a, "accelerate", False))
    if a.mode != "nopeak" and accel:
        print("⛔ --accelerate 只对 --mode nopeak 有意义")
        return 2
    print("模式：%s" % _mode_label(a.mode, accel))
    if not (a.mode == "nopeak" and not accel):
        _ok, _code = vidu_gate.prepare_cost([job], api, a.mode, accel,
                                            getattr(a, "confirm_credits", False) or a.dry_run)
        if not _ok:
            return _code
    if a.mode == "nopeak" and not a.dry_run and not gate(api, 1, accelerate=accel):
        return 2
    if a.dry_run:
        print("[dry] %s %ss 图%d 音%d 模式%s 比例%s"
              % (job["type"], a.duration, len(a.image), len(a.audio), a.mode, a.ratio))
        for au in a.audio:
            print("      音色参考：%s" % os.path.basename(au))
        print(text[:160].replace("\n", " "))
        return 0
    try:
        payload = build_video_payload(job, api, a.mode, {}, accelerate=accel)
    except RuntimeError as e:
        print("提交失败：%s" % e)
        return 1
    try:
        r = api.submit(payload)
    except RuntimeError as e:
        print("提交失败：%s" % e)
        print("常见原因：时长超界 / 没给图 / 提示词太长 / 音色超 3 条 / 开了 lip_sync 又用闲时")
        return 1
    tid = str(r.get("id"))
    print("task_id = %s" % tid)
    led = load_ledger(a.ledger)
    # 单条提交没有 --jobs ⇒ 用提示词文件所在目录当项目指纹，与 run 同项目时 key 一致
    _pk_src = getattr(a, "jobs", "") or getattr(a, "prompt_file", "") or ""
    led[_led_key(_pk_src, job["id"])] = {"task_id": tid, "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                         "duration": job["duration"]}
    save_ledger(a.ledger, led)
    print("台账已记：%s" % a.ledger)
    return 0


def cmd_batch(a):
    """作业表：组号 / 提示词文件 / 图片(逗号) / 时长 / 音色(逗号，可选)"""
    if not os.path.isfile(a.jobs):
        sys.exit("找不到作业表：%s" % a.jobs)
    rows = []
    for ln, raw in enumerate(Path(a.jobs).read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.rstrip("\r\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        c = line.split("\t") + [""] * 5
        sid, pfile, imgs, dur, auds = (c[0].strip(), c[1].strip(), c[2].strip(),
                                       c[3].strip(), c[4].strip())
        if not sid or not pfile:
            print("⚠ 第 %d 行缺组号或提示词文件，跳过" % ln)
            continue
        rows.append({"id": sid, "prompt_file": pfile,
                     "images": [x.strip() for x in imgs.split(",") if x.strip()],
                     "audios": [x.strip() for x in auds.split(",") if x.strip()],
                     "duration": int(dur or a.duration)})
    if a.mode == "nopeak" and any(r["audios"] for r in rows):
        print("[BLOCK] 闲时禁用参考音频，请保留台词和音色文字锁定")
        return 2
    led = load_ledger(a.ledger)
    todo = [r for r in rows if a.force or _led_key(a.jobs, r["id"]) not in led]
    print("共 %d 条，待提交 %d 条（项目指纹 %s）"
          % (len(rows), len(todo), _proj_key(a.jobs)))
    if not todo:
        print("都提交过了，用 status 看进度")
        return 0

    if len(todo) > 100:
        print("⚠ 同时最多 100 条在跑，本次 %d 条；建议先交 100 条，跑完一批再补" % len(todo))
        if not a.force:
            return 1
    if a.dry_run:
        _accel = bool(getattr(a, "accelerate", False))
        print("模式：%s" % _mode_label(a.mode, _accel))
        if not (a.mode == "nopeak" and not _accel):
            vidu_gate.prepare_cost(todo, Vidu(account=a.account), a.mode, _accel, True)
        for r in todo:
            print("[dry] %s %ss 图%d 音%d" % (r["id"], r["duration"],
                                              len(r["images"]), len(r["audios"])))
        return 0
    api = Vidu(account=a.account)
    accel = bool(getattr(a, "accelerate", False))
    if a.mode != "nopeak" and accel:
        print("⛔ --accelerate 只对 --mode nopeak 有意义")
        return 2
    print("模式：%s" % _mode_label(a.mode, accel))
    if not (a.mode == "nopeak" and not accel):
        _ok, _code = vidu_gate.prepare_cost(todo, api, a.mode, accel,
                                            getattr(a, "confirm_credits", False))
        if not _ok:
            return _code
    if a.mode == "nopeak":
        allowed = gate(api, len(todo), accelerate=accel)
        if not allowed:
            return 2
        if allowed < len(todo):
            print("本轮额度不足，以下组未提交：" + "、".join(j["id"] for j in todo[allowed:]))
            todo = todo[:allowed]

    cache, ok, fail = {}, 0, 0
    for r in todo:
        if not os.path.isfile(r["prompt_file"]):
            print("[%s] ✗ 找不到 %s" % (r["id"], r["prompt_file"]))
            fail += 1
            continue
        job = {"id": r["id"],
               "prompt": Path(r["prompt_file"]).read_text(encoding="utf-8"),
               "duration": r["duration"], "ratio": a.ratio,
               "images": r["images"], "audios": r["audios"], "type": a.type}
        try:
            res = api.submit(build_video_payload(job, api, a.mode, cache, accelerate=accel))
            tid = str(res.get("id"))
            led[_led_key(a.jobs, r["id"])] = {"task_id": tid, "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                              "duration": job["duration"]}
            save_ledger(a.ledger, led)
            ok += 1
            print("[%s] → %s" % (r["id"], tid), flush=True)
        except Exception as e:
            fail += 1
            print("[%s] ✗ %s" % (r["id"], e), flush=True)
        time.sleep(a.pause)
    print("")
    print("提交成功 %d ｜ 失败 %d" % (ok, fail))
    if ok:
        print("接着跑：python scripts/vidu.py status")
    return 0 if not fail else 1


def check_sources(path, source):
    """本包导出的作业单在预演和实投前都复查，跨机器迁移后从新位置重新冻结。"""
    import subprocess
    try:
        bind = json.loads(Path(source["bind"]).read_text(encoding="utf-8"))
        assets = bind["source"]["assets"]
        script = Path(__file__).with_name("bind_check.py")
        return subprocess.run([sys.executable, "-B", script, "--bind", source["bind"],
                               "--assets", assets, "--prompt", source["prompt"],
                               "--jobs", path, "--strict"]).returncode == 0
    except (OSError, KeyError, ValueError, TypeError) as exc:
        print(f"[BLOCK] 请在项目内重新冻结和对账：{exc}")
        return False

def cmd_run(a):
    """作业单 jobs_vidu.json（批量格式）。带台账、带门禁、可续跑。"""
    if not os.path.isfile(a.jobs):
        sys.exit("找不到作业单：%s" % a.jobs)
    d = json.loads(Path(a.jobs).read_text(encoding="utf-8"))
    jobs = d.get("jobs") if isinstance(d, dict) else d
    if not isinstance(jobs, list) or not jobs:
        print("[BLOCK] 作业单为空或缺 jobs")
        return 2
    if ((isinstance(d, dict) and d.get("channel", "vidu-q4") != "vidu-q4")
            or any(j.get("executor", "vidu") != "vidu" for j in jobs)):
        print("[BLOCK] 作业单不是 Vidu 渠道，请按项目配置选择执行器")
        return 2
    if isinstance(d, dict) and ("source" in d or "jobs_build.py" in str(d.get("_note"))):
        if not check_sources(a.jobs, d.get("source")):
            return 2
    if a.job:
        jobs = [j for j in jobs if a.job in (j.get("id"), j.get("src_id"))]
    if not jobs or (a.mode == "nopeak" and any(j.get("audios") for j in jobs)):
        print("[BLOCK] 没有匹配的组，或闲时作业含参考音频。保留对白，按通道核对文字锁定。")
        return 2
    led = load_ledger(a.ledger)
    pk = _proj_key(a.jobs)
    # ★ 作业单自带的 task_id 才是**本项目**的真标识：先灌进台账（带项目分域）。
    #   台账里只有本项目 key 才算"交过了"，别的剧本的同组号记录不再让本剧本误跳过。
    for j in jobs:
        if j.get("task_id"):
            led[_led_key(a.jobs, j["id"])] = {"task_id": str(j["task_id"]),
                                              "at": j.get("task_at") or "", "proj": pk}
    if a.force:
        todo = list(jobs)
    else:
        todo = [j for j in jobs
                if not j.get("task_id") and _led_key(a.jobs, j["id"]) not in led]
    print("作业单 %d 组 ｜ 已提交 %d 组 ｜ 待提交 %d 组（项目指纹 %s）"
          % (len(jobs), len(jobs) - len(todo), len(todo), pk))
    if a.limit:
        todo = todo[:a.limit]
        print("--limit %d ⇒ 本次只交前 %d 组" % (a.limit, len(todo)))
    if not todo:
        print("都提交过了，用 status / pull 收片")
        return 0
    if a.dry_run:
        _accel = bool(getattr(a, "accelerate", False))
        print("模式：%s" % _mode_label(a.mode, _accel))
        if not (a.mode == "nopeak" and not _accel):
            vidu_gate.prepare_cost(todo, Vidu(account=a.account), a.mode, _accel, True)
        for j in todo:
            print("[dry] %-22s %ss %s 图%d 音%d %s"
                  % (j.get("id"), j.get("duration"), j.get("ratio") or DEFAULT_RATIO,
                     len(j.get("images") or []), len(j.get("audios") or []), a.mode))
        return 0
    api = Vidu(account=a.account)
    accel = bool(getattr(a, "accelerate", False))
    if a.mode != "nopeak" and accel:
        print("⛔ --accelerate 只对 --mode nopeak 有意义")
        return 2
    print("模式：%s" % _mode_label(a.mode, accel))
    if not (a.mode == "nopeak" and not accel):
        _ok, _code = vidu_gate.prepare_cost(todo, api, a.mode, accel,
                                            getattr(a, "confirm_credits", False))
        if not _ok:
            return _code
    if a.mode == "nopeak":
        allowed = gate(api, len(todo), accelerate=accel)
        if not allowed:
            return 2
        if allowed < len(todo):
            print("本轮额度不足，以下组未提交：" + "、".join(j["id"] for j in todo[allowed:]))
            todo = todo[:allowed]

    cache, ok, fail = {}, [], []
    for j in todo:
        jid = j.get("id")
        try:
            payload = build_video_payload(j, api, a.mode, cache, accelerate=accel)
            r = api.submit(payload)
            if not r.get("id"):
                raise RuntimeError("平台未返回任务编号，结果未知，核实前禁止重投")
            tid = str(r["id"])
            ok.append((jid, tid))
            at = time.strftime("%Y-%m-%dT%H:%M:%S")
            led[_led_key(a.jobs, jid)] = {"task_id": tid, "at": at,
                                          "duration": j.get("duration"), "proj": pk}
            save_ledger(a.ledger, led)
            # ★ 回写作业单：pull 以它为准，避免多剧本共用全局台账时串台
            if _stamp_jobs(a.jobs, d, jid, tid, at):
                print("%-22s → %s（已回写作业单）" % (jid, tid), flush=True)
            else:
                print("%-22s → %s ⚠ 作业单里没找到该组 id，未能回写" % (jid, tid), flush=True)
        except Exception as e:
            fail.append((jid, str(e)))
            print("%-22s ✗ %s" % (jid, e), flush=True)
        time.sleep(a.pause)
    print("\n提交成功 %d｜失败 %d" % (len(ok), len(fail)))
    for jid, e in fail:
        print("  失败 %s：%s" % (jid, e))
    return 0 if not fail else 1
