from __future__ import annotations

import os
import sys
import time
from vidu_client import DONE, MAX_PROMPT_CHARS, OPEN_LINE, TAILS, TAIL_MIN, Vidu
from vidu_payload import build_image_payload, quote_image
from vidu_ledger import pick_url


def _wrap(text, tail="min"):
    text = (text or "").strip()
    if not text:
        return text
    if not text.startswith(OPEN_LINE):
        text = OPEN_LINE + "\n\n" + text
    t = TAILS.get(tail, TAIL_MIN)
    if t and not text.rstrip().endswith(t):
        text = text.rstrip() + "\n\n" + t
    return text


def _tail_label(tail):
    return TAILS.get(tail, TAIL_MIN) or "无"


def _read_items(a):
    items = []
    if (getattr(a, "prompt", "") or "").strip():
        items.append(((a.name or "").strip(), a.prompt.strip()))
    if getattr(a, "prompt_file", ""):
        if not os.path.isfile(a.prompt_file):
            sys.exit("找不到提示词文件：%s" % a.prompt_file)
        for line in open(a.prompt_file, encoding="utf-8"):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "||" in line:
                t, body = line.split("||", 1)
                items.append((t.strip(), body.strip()))
            else:
                items.append(("", line))
    if not items:
        sys.exit("需要 --prompt 或 --prompt-file")
    return items


def _safe(s, n=60):
    s = "".join(ch for ch in (s or "image") if ch not in '\\/:*?"<>|\r\n\t').strip()
    return (s[:n] or "image").strip(".")


def cmd_image(a):
    api = Vidu(account=a.account)
    items = _read_items(a)
    mode = a.mode
    if a.ref and mode == "nopeak":
        print("⚠ 参考图生图不支持闲时（平台 403）⇒ 本条强制走 normal（花积分）")
        mode = "normal"
    os.makedirs(a.out, exist_ok=True)
    cache, ok, fail = {}, 0, 0
    for idx, (nm, text) in enumerate(items, 1):
        wrapped = _wrap(text, a.tail)
        if len(wrapped) > MAX_PROMPT_CHARS:
            print("⚠ 提示词 %d 字，超过 %d 易被拒；压到 1500 内更稳"
                  % (len(wrapped), MAX_PROMPT_CHARS))
        job = {"prompt": wrapped, "refs": a.ref, "model": a.model, "ratio": a.ratio,
               "resolution": a.resolution, "count": a.count}
        try:
            payload = build_image_payload(job, api, mode, cache)
        except Exception as e:
            print("[%d/%d] ✗ 组装失败：%s" % (idx, len(items), e))
            fail += 1
            continue
        q = quote_image(api, payload)
        cost, left = q.get("cost_credits"), q.get("current_credits")
        tag = "%s/%s" % (payload["type"], payload["settings"]["model_version"])
        if a.dry_run:
            print("[dry] %-16s %-24s %s 积分（余额 %s）｜%s 字"
                  % (nm or "image", tag, cost, left, len(wrapped)))
            continue
        print("[%d/%d] %-16s %-24s 预计 %s 积分（余额 %s）"
              % (idx, len(items), nm or "image", tag, cost, left), flush=True)
        try:
            r = api.submit(payload)
        except Exception as e:
            print("      ✗ 提交失败：%s" % e)
            fail += 1
            continue
        tid = str(r.get("id"))
        print("      task_id = %s" % tid, flush=True)
        st, waited = "created", 0
        while waited < a.timeout:
            st = (api.task(tid) or {}).get("state") or st
            if st in DONE:
                break
            time.sleep(a.interval)
            waited += a.interval
        if st != "success":
            print("      ✗ %s（%s）" % (st, (api.task(tid) or {}).get("err_code") or ""))
            fail += 1
            continue
        cs = api.creations(tid)
        got = 0
        for i, c in enumerate(cs):
            url = pick_url(c, a.allow_watermark)
            if not url:
                continue
            base = _safe(nm or text)
            name = base + (".png" if len(cs) == 1 else "_%d.png" % (i + 1))
            dest = os.path.join(a.out, name)
            api.download(url, dest)
            got += 1
            print("      ✅ %s（%.1f MB）" % (dest, os.path.getsize(dest) / 1048576))
        if got:
            ok += 1
        else:
            print("      ⚠ success 但拿不到无水印地址（中间态）⇒ 稍后重跑同一命令即可")
            fail += 1
    if a.dry_run:
        print("\n[dry] 共 %d 条，未提交" % len(items))
        return 0
    print("\n出图成功 %d｜失败 %d" % (ok, fail))
    return 0 if not fail else 1


# ─────────────────────── 命令：符（做 / 库）───────────────────────
