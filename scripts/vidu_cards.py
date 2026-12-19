from __future__ import annotations

import json
import os
from work_paths import output_path
import sys
import time
from vidu_client import DONE, ROOT, Vidu
from vidu_payload import build_image_payload, quote_image
from vidu_ledger import pick_url
from vidu_image import _read_items, _safe, _tail_label, _wrap


BUILTIN_CARD_ROOT = os.path.join(ROOT, "assets", "常用符")
USER_CARD_ROOT = os.path.abspath(os.getenv("VIDU_CARD_ROOT") or os.path.join("out", "符"))


def card_roots():
    roots = []
    env = os.environ.get("VIDU_CARD_ROOT")
    if env:
        roots.append(env)
    for r in (BUILTIN_CARD_ROOT, USER_CARD_ROOT):
        if os.path.isdir(r) and r not in roots:
            roots.append(r)
    return roots


def _card_index(root):
    p = os.path.join(root, "_库.json")
    if os.path.isfile(p):
        try:
            j = json.load(open(p, encoding="utf-8-sig"))
            if isinstance(j, dict) and isinstance(j.get("cards"), list):
                return j
        except Exception:
            print("⚠ 符库索引坏了（%s），这次当空库用" % p)
    return {"version": 1, "cards": []}


def save_card_index(root, lib):
    output_path(root).mkdir(parents=True, exist_ok=True)
    lib["version"] = 1
    lib["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    with open(os.path.join(root, "_库.json"), "w", encoding="utf-8") as f:
        json.dump(lib, f, ensure_ascii=False, indent=1)


def all_cards():
    """内置常用符 + 用户自建，一起返回（带 _root / _builtin）。"""
    out = []
    for root in card_roots():
        lib = _card_index(root)
        builtin = os.path.abspath(root) == os.path.abspath(BUILTIN_CARD_ROOT)
        for c in lib.get("cards") or []:
            c = dict(c)
            c["_root"] = root
            c["_builtin"] = builtin
            out.append(c)
    return out


def _tags(v):
    if isinstance(v, str):
        s = v
        for ch in (",", "，", "、", "/", "|", ";"):
            s = s.replace(ch, " ")
        v = s.split()
    return [str(t).strip() for t in (v or []) if str(t).strip()]


def _strs(v):
    """字符串列表原样保留，不像 _tags 那样按标点拆开（锁/禁都是整句）。"""
    if isinstance(v, str):
        return [v.strip()] if v.strip() else []
    return [str(x).strip() for x in (v or []) if str(x).strip()]


def _read_meta(path):
    if not path or not os.path.isfile(path):
        if path:
            print("⚠ 找不到 meta：%s，按文件夹名入库" % path)
        return {}
    try:
        j = json.load(open(path, encoding="utf-8-sig"))
        return j if isinstance(j, dict) else {}
    except Exception as e:
        print("⚠ meta 不是合法 JSON（%s）" % e)
        return {}


def _card_entry(folder, meta):
    cid = _safe(os.path.basename(os.path.normpath(folder)), 60)
    return {
        "id": cid,
        "name": (meta.get("name") or cid).strip(),
        "type": (meta.get("type") or "未分类").strip(),
        "intro": (meta.get("intro") or "").strip(),
        "call": (meta.get("prompt") or "").strip(),
        "tags": _tags(meta.get("tags")),
        "status": (meta.get("status") or "候选").strip(),
        "parent": (meta.get("parent") or "").strip(),
        "file": os.path.relpath(os.path.join(folder, "panel.png"), USER_CARD_ROOT).replace("\\", "/"),
        "created": meta.get("created") or time.strftime("%Y-%m-%d"),
        # ── 参数卡字段（有就带，没有不影响老符）──
        "chain": (meta.get("chain") or "").strip(),
        "locks": _strs(meta.get("locks")),
        "variables": _strs(meta.get("variables")),
        "negatives": _strs(meta.get("negatives")),
        "defer": _strs(meta.get("defer")),
        "grade": (meta.get("grade") or "").strip(),
        "grade_basis": (meta.get("grade_basis") or "").strip(),
        "score_total": (sum(v for v in (meta.get("score") or {}).values()
                            if isinstance(v, (int, float)))
                        if isinstance(meta.get("score"), dict) else 0),
    }


def cmd_card(a):
    """做一张符：16:9 能力面板。存 out/符/符-<名字>/，出完自动入库。"""
    items = _read_items(a)
    _, text = items[0]
    wrapped = _wrap(text, a.tail)
    raw = (a.name or "").strip() or time.strftime("符-%m%d-%H%M")
    name = _safe(raw, 60)
    if not name.startswith("符"):
        name = "符-" + name
    out = a.out or os.path.join(USER_CARD_ROOT, name)

    if a.dry_run:
        print("[dry] %s ｜ %d 字 ｜ 尾缀：%s ｜ → %s"
              % (a.ratio, len(wrapped), _tail_label(a.tail), os.path.join(out, "panel.png")))
        print(wrapped[:160].replace("\n", " "))
        return 0
    output_path(out).mkdir(parents=True, exist_ok=True)
    api = Vidu(account=a.account)
    job = {"prompt": wrapped, "refs": a.ref, "model": a.model, "ratio": a.ratio,
           "resolution": a.resolution, "count": 1}
    payload = build_image_payload(job, api, "normal", {})
    q = quote_image(api, payload)
    print("预计 %s 积分（余额 %s）" % (q.get("cost_credits"), q.get("current_credits")))
    open(os.path.join(out, "prompt.txt"), "w", encoding="utf-8").write(wrapped)

    r = api.submit(payload)
    tid = str(r.get("id"))
    print("生图任务 %s，等它出…（尾缀：%s）" % (tid, _tail_label(a.tail)))
    st, waited = "created", 0
    while waited < a.wait:
        st = (api.task(tid) or {}).get("state") or st
        if st in DONE:
            break
        time.sleep(3)
        waited += 3
    if st != "success":
        print("失败：%s %s" % ((api.task(tid) or {}).get("err_code"),
                              (api.task(tid) or {}).get("err_msg")))
        return 1
    dest = os.path.join(out, "panel.png")
    url = None
    for c in api.creations(tid):
        url = pick_url(c, a.allow_watermark)
        if url:
            break
    if not url:
        print("success 但还没有无水印地址（中间态）⇒ 稍后重跑同一条命令")
        return 1
    api.download(url, dest)
    print("符出好了：%s（%d KB）" % (dest, os.path.getsize(dest) // 1024))
    print("错字就改 %s 再跑一遍，别重画整段。" % os.path.join(out, "prompt.txt"))

    if not a.no_lib:
        mp = a.meta or os.path.join(out, "meta.json")
        meta = dict(_read_meta(mp)) if os.path.isfile(mp) else {}
        meta["tail"] = _tail_label(a.tail)
        if a.tag:
            meta["tags"] = a.tag
        json.dump(meta, open(os.path.join(out, "meta.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        root = USER_CARD_ROOT
        lib = _card_index(root)
        e = _card_entry(out, meta)
        old = next((c for c in lib["cards"] if c.get("id") == e["id"]), {})
        if old.get("created"):
            e["created"] = old["created"]
        if old.get("tags") and not e["tags"]:
            e["tags"] = old["tags"]
        lib["cards"] = [c for c in lib["cards"] if c.get("id") != e["id"]] + [e]
        save_card_index(root, lib)
        print("入库：%s ｜ 状态 %s ｜ 库里现在 %d 张"
              % (e["name"], e["status"], len(lib["cards"])))
        if e["status"] == "候选":
            print("   现在是候选。用户点头后把 meta.json 的 status 改成「定稿」，再 lib --add 一次。")
        if not meta:
            print("   ⚠ 没给 --meta，这张符在库里只有名字。补一个：lib --add %s" % out)
    return 0


def cmd_lib(a):
    cards = all_cards()

    if a.rm:
        root = USER_CARD_ROOT
        lib = _card_index(root)
        hit = [c for c in lib["cards"] if a.rm in (c.get("id"), c.get("name"))]
        if not hit:
            sys.exit("库里没这个符（内置符不可移除）：%s" % a.rm)
        for c in hit:
            print("移出库：%s（图没删）" % c.get("name"))
        lib["cards"] = [c for c in lib["cards"] if c not in hit]
        save_card_index(root, lib)
        print("库里现在 %d 张（不含内置）。" % len(lib["cards"]))
        return 0

    if a.add:
        p = os.path.abspath(a.add)
        folder = os.path.dirname(p) if os.path.isfile(p) else p
        if not os.path.isdir(folder):
            sys.exit("找不到目录：%s" % folder)
        if not os.path.isfile(os.path.join(folder, "panel.png")):
            print("⚠ 这个目录里没有 panel.png，入库了也用不了")
        meta = _read_meta(os.path.join(folder, "meta.json"))
        if a.tag:
            meta["tags"] = a.tag
        e = _card_entry(folder, meta)
        if os.path.abspath(folder) != os.path.abspath(BUILTIN_CARD_ROOT) and \
                not os.path.abspath(folder).startswith(os.path.abspath(USER_CARD_ROOT)):
            print("⚠ 这张符不在 out/符 底下，库只记相对路径，换机器会找不到")
        root = USER_CARD_ROOT
        lib = _card_index(root)
        lib["cards"] = [c for c in lib["cards"] if c.get("id") != e["id"]] + [e]
        save_card_index(root, lib)
        print("补录：%s ｜ 库里现在 %d 张" % (e["name"], len(lib["cards"])))
        return 0

    if not cards:
        print("库里还没有符。")
        print("  · 内置库在 assets/常用符/（随包附带时这里有东西）；")
        print("  · 自己做一张：python scripts/vidu.py card --name 太极拳 --prompt-file …/prompt.txt")
        return 0

    q = (a.q or "").strip().lower()
    if q:
        cards = [c for c in cards if q in json.dumps(c, ensure_ascii=False).lower()]
    if a.tag:
        want = [t.lower() for t in a.tag]
        cards = [c for c in cards
                 if all(t in [str(x).lower() for x in (c.get("tags") or [])] for t in want)]
    if a.status:
        cards = [c for c in cards if (c.get("status") or "候选") == a.status]
    if getattr(a, "grade", ""):
        cards = [c for c in cards if (c.get("grade") or "").startswith(a.grade)]

    if a.show:
        c = next((x for x in all_cards() if a.show in (x.get("id"), x.get("name"))), None)
        if not c:
            sys.exit("库里没这个符：%s" % a.show)
        print("ID　　：%s" % c.get("id"))
        print("名字　：%s" % c.get("name"))
        print("类型　：%s" % c.get("type"))
        print("管什么：%s" % (c.get("intro") or "（没写）"))
        print("何时调：%s" % (c.get("call") or "（没写）"))
        print("状态　：%s%s" % (c.get("status") or "候选", " ［内置］" if c.get("_builtin") else ""))
        print("父系　：%s" % (c.get("parent") or "（无）"))
        print("称号　：%s" % {"main": "主符（可直接当主符）",
                              "aux": "辅符（给主符打补丁）"}.get(c.get("chain"), "（未标）"))
        grade = c.get("grade") or ""
        if grade:
            print("评级　：%s  %d/100 ｜ %s" % (grade, c.get("score_total") or 0,
                                            c.get("grade_basis") or "设计评级"))
        else:
            print("评级　：（未评）")
        for k, label in (("locks", "锁（不可改）"), ("variables", "变（必须给）"),
                         ("negatives", "禁（本符专属）"), ("defer", "让（交给下游）")):
            v = c.get(k) or []
            print("%-6s：%s" % (label, ("；".join(v) if v else "（未填）")))
        print("标签　：%s" % (" / ".join(c.get("tags") or []) or "（没打标签）"))
        f = os.path.join(c["_root"], c.get("file") or "")
        print("图　　：%s%s" % (f, "" if os.path.isfile(f) else "  ⚠ 图丢了"))
        return 0

    print("库里 %d 张符（内置 %d ｜ 自建 %d）"
          % (len(cards), len([c for c in cards if c.get("_builtin")]),
             len([c for c in cards if not c.get("_builtin")])))
    print("")
    for c in cards:
        f = os.path.join(c["_root"], c.get("file") or "")
        mark = "［内置］" if c.get("_builtin") else ""
        print("%s ｜ %s ［%s］%s%s" % (c.get("id"), c.get("name"),
                                       c.get("status") or "候选", mark,
                                       ("  " + c["grade"]) if c.get("grade") else ""))
        print("   %s" % (c.get("intro") or "（没写简介）"))
        print("   何时调：%s" % (c.get("call") or "（没写）"))
        if not os.path.isfile(f):
            print("   ⚠ 图丢了：%s" % f)
        print("")
    print("看详情：lib --show <ID>")
    return 0


# ─────────────────────── main ───────────────────────
