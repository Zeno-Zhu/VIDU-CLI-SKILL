from __future__ import annotations

import hashlib
import json
from pathlib import Path
import os
import sys
from vidu_client import Vidu


def _proj_key(jobs_path):
    """作业单目录分域。显式共用台账时，避免不同项目的同名组互相覆盖。"""
    if not jobs_path:
        return "global"
    d = os.path.dirname(os.path.abspath(jobs_path))
    return "%s@%s" % (os.path.basename(d) or "root",
                      hashlib.md5(d.encode("utf-8")).hexdigest()[:6])


def _led_key(jobs_path, jid):
    return "%s::%s" % (_proj_key(jobs_path), jid)


def _strip_key(k):
    """台账 key → 给人看的组号（去掉项目前缀）。"""
    return k.split("::", 1)[1] if "::" in k else k


def load_ledger(path):
    if path and os.path.isfile(path):
        try:
            return json.loads(Path(path).read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_ledger(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def _stamp_jobs(path, data, jid, tid, at):
    """原子回写本项目的 task_id，查询、下载以作业单为准。"""
    jobs = data.get("jobs") if isinstance(data, dict) else data
    if not isinstance(jobs, list):
        return False
    hit = False
    for j in jobs:
        if isinstance(j, dict) and j.get("id") == jid:
            j["task_id"] = str(tid)
            j["task_at"] = at
            hit = True
            break
    if not hit:
        return False
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    return True


def pick_url(c, allow_watermark=False):
    """★ 只认无水印：download_uri / nomark_uri。只有 uri = 中间态，继续等。"""
    for k in ("download_uri", "nomark_uri"):
        if c.get(k):
            return str(c[k])
    if allow_watermark and c.get("uri"):
        print("⚠ 显式允许水印版：这张/这段会带「Vidu AI 生成」角标")
        return str(c["uri"])
    return None


# ─────────────────────── 命令：查 ───────────────────────
def _resolve_tasks(a):
    """归属解析（status / pull 共用，避免两处逻辑漂移）。返回 {组号: {task_id, from}}。

    ★★ 谁能证明"这个 task_id 属于本剧本"，只认三者之一：
        ① 作业单自带的 task_id（提交时回写，最强，按剧本隔离）
        ② 本项目分域的台账 key（<项目指纹>::G01）
        ⛔ 全局台账里**别的剧本**的同组号记录 —— 一律不参与（这正是串台的来源）
    """
    led = load_ledger(a.ledger)
    plan = {}
    if a.jobs:
        pk = _proj_key(a.jobs)
        for k, rec in led.items():
            if k.startswith(pk + "::") and rec.get("task_id"):
                plan[_strip_key(k)] = {"task_id": rec["task_id"], "from": "ledger"}
        if os.path.isfile(a.jobs):
            d = json.loads(Path(a.jobs).read_text(encoding="utf-8"))
            n = 0
            for j in (d.get("jobs") if isinstance(d, dict) else d):
                if j.get("task_id"):
                    plan[j["id"]] = {"task_id": str(j["task_id"]), "from": "jobs"}
                    n += 1
            if n:
                print("★ 以作业单 task_id 为准：%d 组（按剧本隔离，不读别的剧本的台账）" % n)
    else:
        for k, rec in led.items():
            if rec.get("task_id"):
                plan[_strip_key(k)] = {"task_id": rec["task_id"], "from": "ledger-global"}
        if plan:
            print("⚠ 未传 --jobs：task_id 取自**全局台账**，两个剧本并行时会把对方成片下过来。")
            print("  ⇒ 正确用法：--jobs <本剧本 jobs.json>")

    # ★ 旧格式台账（v2.8.2 之前，key 是纯组号、没有项目分域）：
    #   无法证明属于哪个剧本 ⇒ 不参与归属，但**必须说清楚**，否则用户会以为"记录丢了"。
    legacy = sorted(k for k in led if "::" not in k and (led[k] or {}).get("task_id"))
    if legacy and a.jobs:
        print("⚠ 台账里有 %d 条**旧格式**记录（纯组号、无项目分域）：%s%s"
              % (len(legacy), ", ".join(legacy[:8]), " …" if len(legacy) > 8 else ""))
        print("   它们分不清属于哪个剧本 ⇒ 本次不参与下载。两条路：")
        print("   · 已交过的组：把它的 task_id 手工补进作业单对应组（提交时也会自动回写）")
        print("   · 不确定归属：先核对本项目作业单、回执和平台记录，未确认前不要重交")
    return plan


def cmd_status(a):
    api = Vidu(account=a.account)
    plan = _resolve_tasks(a)
    if not plan:
        sys.exit("没有可查的记录：%s（先 run --jobs 提交）" % a.ledger)
    stat = {}
    for sid, rec in plan.items():
        d = api.task(rec["task_id"])
        st = d.get("state", "?")
        stat[st] = stat.get(st, 0) + 1
        extra = ""
        if st == "failed":
            extra = " %s %s" % (d.get("err_code") or "", d.get("err_msg") or "")
        print("%-16s %s%s" % (sid, st, extra))
    print("")
    print("汇总：" + " ｜ ".join("%s %d" % (k, v) for k, v in sorted(stat.items())))
    return 0


def cmd_pull(a):
    api = Vidu(account=a.account)
    plan = _resolve_tasks(a)
    if not plan:
        sys.exit("没有可下载的记录：%s（先 run --jobs 提交，或补 --jobs 指定作业单）" % a.ledger)

    os.makedirs(a.out, exist_ok=True)
    got = 0
    for sid, rec in plan.items():
        dst = os.path.join(a.out, "%s%s.mp4" % (sid, a.suffix))
        if os.path.isfile(dst) and os.path.getsize(dst) > 1024:
            continue
        d = api.task(rec["task_id"])
        if d.get("state") != "success":
            continue
        try:
            cs = api.creations(rec["task_id"])
            total, n = len(cs), 0
            for i, c in enumerate(cs):
                url = pick_url(c, a.allow_watermark)
                if not url:
                    continue
                one = dst if total == 1 else os.path.join(
                    a.out, "%s%s_%d.mp4" % (sid, a.suffix, i + 1))
                api.download(url, one)
                n += 1
            if not n:
                print("[%s] success 但还没有无水印地址（中间态）⇒ 稍后重跑同一条命令" % sid)
                continue
            got += n
            print("[%s] ✓ %.1f MB" % (sid, os.path.getsize(dst) / 1048576), flush=True)
        except Exception as e:
            print("[%s] ✗ %s" % (sid, e))
    print("")
    print("新下载 %d 个，目录 %s" % (got, a.out))
    return 0


# ─────────────────────── 命令：生图 ───────────────────────
