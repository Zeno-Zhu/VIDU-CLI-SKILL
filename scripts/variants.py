#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""variants.py —— 剧情电商复刻：变量抽签 / 方案卡 / 查重

三件事，全是确定性的，不靠模型发挥：
  1. list   看清骨架与 16 组变量（每组 20 个选项）
  2. roll   抽 N 套组合（核心变量必须换够，组间不许雷同）
  3. card   把选定的一组落成方案卡（md + json）
  4. check  查核心变量换够没有、骨架指纹有没有撞过

用法
    python variants.py list
    python variants.py roll --n 20 --seed 20261109 --out 组合.json
    python variants.py card --pick "V01=2,V04=2,V05=3" --out 方案卡.md
    python variants.py check --plan 方案卡.json --bench 对标.json --record

退出码：0 通过 / 2 不通过（换皮、骨架重复、参数错）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LIB = os.path.join(ROOT, "assets", "电商", "变量库.json")
LEDGER = os.path.join(ROOT, "assets", "电商", "骨架台账.json")
MIN_CORE_DIFF = 4          # 核心变量至少换 4 个
MIN_PAIR_DIFF = 2          # 任意两组核心变量至少差 2 项


def load_lib(path=LIB):
    if not os.path.isfile(path):
        sys.exit("找不到变量库：%s" % path)
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_json(path, default=None):
    if not path:
        return default
    if not os.path.isfile(path):
        if default is not None:
            return default
        sys.exit("找不到文件：%s" % path)
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def norm_pick(lib, raw):
    """把 {'V01': 3} / {'V01': '一饭之恩'} / 'V01=3,V04=7' 统一成 {'V01': '选项文本'}"""
    by_id = {v["id"]: v for v in lib["variables"]}
    if isinstance(raw, str):
        picked = {}
        for part in raw.split(","):
            part = part.strip()
            if not part:
                continue
            if "=" not in part:
                sys.exit("--pick 格式应为 V01=3,V04=7：%s" % part)
            k, v = part.split("=", 1)
            picked[k.strip()] = v.strip()
        raw = picked
    out = {}
    for vid, val in (raw or {}).items():
        if vid not in by_id:
            sys.exit("未知变量：%s" % vid)
        opts = by_id[vid]["options"]
        if isinstance(val, int) or (isinstance(val, str) and val.isdigit()):
            i = int(val) - 1
            if not 0 <= i < len(opts):
                sys.exit("%s 的选项只有 1—%d：%s" % (vid, len(opts), val))
            out[vid] = opts[i]
        else:
            if val not in opts:
                sys.exit("%s 里没有这个选项：%s" % (vid, val))
            out[vid] = val
    return out


def diff_core(lib, a, b):
    core = lib["core_vars"]
    return sum(1 for k in core if a.get(k) and b.get(k) and a[k] != b[k])


def diff_surface(lib, a, b):
    core = set(lib["core_vars"])
    return sum(1 for k, v in a.items() if k not in core and b.get(k) and b[k] != v)


def one_liner(lib, combo):
    g = lambda vid: combo.get(vid, "")
    return "%s当年「%s」，%s如今在%s找回来，最后%s" % (
        g("V02") or "施恩者", g("V01") or "一桩旧恩",
        g("V03") or "受恩者", g("V05") or "某处", g("V14") or "重新走动")


def fingerprint(lib, combo):
    core = lib["core_vars"]
    raw = "|".join("%s=%s" % (k, combo.get(k, "")) for k in core)
    return hashlib.md5(raw.encode("utf-8")).hexdigest()[:12]


# ───────────────────────── list ─────────────────────────
def cmd_list(a):
    lib = load_lib(a.lib)
    print("骨架（顺序不动）")
    for s in lib["skeleton"]:
        print("  %-4s %-8s %s" % (s["id"], s["name"], s["must"]))
    print("\n变量（核心 %d 组 / 表面 %d 组）" % (
        len(lib["core_vars"]), len(lib["variables"]) - len(lib["core_vars"])))
    for v in lib["variables"]:
        mark = "★" if v["id"] in lib["core_vars"] else " "
        print("\n%s %s %s  — %s" % (mark, v["id"], v["name"], v["note"]))
        for i, o in enumerate(v["options"], 1):
            print("   %2d. %s" % (i, o))
    return 0


# ───────────────────────── roll ─────────────────────────
def _gen(lib, rng, bench, tries=4000):
    vs = lib["variables"]
    core = lib["core_vars"]
    for _ in range(tries):
        combo = {v["id"]: rng.choice(v["options"]) for v in vs}
        if bench and diff_core(lib, combo, bench) < MIN_CORE_DIFF:
            continue
        yield combo


def cmd_roll(a):
    lib = load_lib(a.lib)
    bench = norm_pick(lib, load_json(a.bench)) if a.bench else None
    rng = random.Random(a.seed)
    picked, seen = [], set()
    for combo in _gen(lib, rng, bench):
        fp = fingerprint(lib, combo)
        if fp in seen:
            continue
        if any(diff_core(lib, combo, p) < MIN_PAIR_DIFF for p in picked):
            continue
        seen.add(fp)
        picked.append(combo)
        if len(picked) >= a.n:
            break
    if len(picked) < a.n:
        print("[WARN] 只凑到 %d 组（要求 %d），可换 --seed 再抽" % (len(picked), a.n))

    rows = []
    for i, c in enumerate(picked, 1):
        row = {"no": i, "fingerprint": fingerprint(lib, c), "one_liner": one_liner(lib, c),
               "core_diff_vs_bench": diff_core(lib, c, bench) if bench else None,
               "combo": c}
        rows.append(row)
        dc = " 核心差%d" % row["core_diff_vs_bench"] if bench else ""
        print("%2d. %-58s %s%s" % (i, row["one_liner"], row["fingerprint"], dc))

    if a.out:
        json.dump({"lib_version": lib.get("version"), "seed": a.seed, "rows": rows},
                  open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("\n[OK] %d 组 → %s" % (len(rows), a.out))
    return 0


# ───────────────────────── card ─────────────────────────
CARD = """# 方案卡 · 第 {no} 组

## 一句话
{one_liner}

## 骨架
{skeleton}

## 变量取值
{vars_table}

## 与原片差异
- 核心变量差：{core_diff} 项（下限 {min_core}）
- 表面变量差：{surface_diff} 项
- 骨架指纹：`{fp}`

## 三处创新
1. 动作冲突：
2. 信息差：
3. 关系反转 / 结尾回收：

## 风险
（哪一拍最容易写崩，怎么兜）
"""


def cmd_card(a):
    lib = load_lib(a.lib)
    combo = norm_pick(lib, a.pick)
    missing = [v["id"] for v in lib["variables"] if v["id"] not in combo]
    if missing:
        print("[WARN] 这些变量没选，按第一个选项兜底：%s" % ",".join(missing))
        for vid in missing:
            v = next(x for x in lib["variables"] if x["id"] == vid)
            combo[vid] = v["options"][0]
    bench = norm_pick(lib, load_json(a.bench)) if a.bench else None

    sk = "\n".join("%s %s：%s" % (s["id"], s["name"], s["must"]) for s in lib["skeleton"])
    vt = "\n".join("| %s | %s | %s | %s |" % (
        v["id"], v["name"], combo[v["id"]],
        ("同原片" if bench and bench.get(v["id"]) == combo[v["id"]] else ("—" if not bench else "已换"))
    ) for v in lib["variables"])
    body = CARD.format(
        no=a.no, one_liner=one_liner(lib, combo), skeleton=sk,
        vars_table="| ID | 变量 | 取值 | 与原片 |\n|---|---|---|---|\n" + vt,
        core_diff=diff_core(lib, combo, bench) if bench else 0,
        surface_diff=diff_surface(lib, combo, bench) if bench else 0,
        min_core=MIN_CORE_DIFF, fp=fingerprint(lib, combo))
    out_md = a.out or "方案卡_第%s组.md" % a.no
    open(out_md, "w", encoding="utf-8").write(body)
    plan = {"no": a.no, "fingerprint": fingerprint(lib, combo), "combo": combo,
            "core_diff": diff_core(lib, combo, bench) if bench else None,
            "surface_diff": diff_surface(lib, combo, bench) if bench else None}
    json.dump(plan, open(os.path.splitext(out_md)[0] + ".json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("[OK] %s（同时生成同名 .json）" % out_md)
    if bench and plan["core_diff"] < MIN_CORE_DIFF:
        print("[BLOCK] 核心变量只换了 %d 项，少于 %d —— 这是换皮，重选"
              % (plan["core_diff"], MIN_CORE_DIFF))
        return 2
    return 0


# ───────────────────────── check ─────────────────────────
def cmd_check(a):
    lib = load_lib(a.lib)
    plan = load_json(a.plan)
    combo = norm_pick(lib, plan.get("combo") or {})
    bench = norm_pick(lib, load_json(a.bench)) if a.bench else None
    core_diff = diff_core(lib, combo, bench) if bench else None
    surface_diff = diff_surface(lib, combo, bench) if bench else None
    fp = fingerprint(lib, combo)
    errs, warns = [], []

    if bench and core_diff < MIN_CORE_DIFF:
        errs.append("核心变量只换 %d 项（< %d）：名字金额换了不算，换的是梗的质感"
                    % (core_diff, MIN_CORE_DIFF))
    if bench and surface_diff is not None and core_diff is not None and surface_diff > core_diff * 2 \
            and core_diff < MIN_CORE_DIFF:
        warns.append("表面改得多、核心改得少 —— 典型的平均换皮")

    ledger = load_json(LEDGER, []) or []
    hit = [x for x in ledger if x.get("fingerprint") == fp]
    if hit:
        errs.append("骨架指纹撞了：%s（%s 用过，第 %s 组）"
                    % (fp, hit[0].get("at", "?"), hit[0].get("no", "?")))

    print("方案：%s" % (a.plan,))
    print("  指纹 %s｜核心差 %s｜表面差 %s" % (fp, core_diff, surface_diff))
    for w in warns:
        print("[WARN] " + w)
    for e in errs:
        print("[BLOCK] " + e)
    if not errs:
        print("[PASS] 可以进写剧本")
        if a.record:
            ledger.append({"fingerprint": fp, "at": a.date, "no": plan.get("no"),
                           "core": {k: combo[k] for k in lib["core_vars"]}})
            json.dump(ledger, open(LEDGER, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print("[OK] 已登记到 %s" % LEDGER)
        return 0
    return 2


def main():
    ap = argparse.ArgumentParser(description="剧情电商复刻：变量抽签 / 方案卡 / 查重")
    ap.add_argument("--lib", default=LIB, help="变量库路径")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("list", help="列出骨架与变量")
    p.set_defaults(fn=cmd_list)

    p = sub.add_parser("roll", help="抽 N 套组合")
    p.add_argument("--n", type=int, default=20)
    p.add_argument("--seed", default="20261109")
    p.add_argument("--bench", default="", help="对标取值 json（给了就保证核心差 ≥4）")
    p.add_argument("--out", default="", help="组合另存 json")
    p.set_defaults(fn=cmd_roll)

    p = sub.add_parser("card", help="生成方案卡")
    p.add_argument("--pick", required=True, help='例："V01=2,V04=2,V05=3"')
    p.add_argument("--bench", default="")
    p.add_argument("--no", default="1")
    p.add_argument("--out", default="")
    p.set_defaults(fn=cmd_card)

    p = sub.add_parser("check", help="查核心差异与骨架撞车")
    p.add_argument("--plan", required=True, help="方案卡 json")
    p.add_argument("--bench", default="")
    p.add_argument("--record", action="store_true", help="通过后写入骨架台账")
    p.add_argument("--date", default="", help="登记日期，如 2026-11-09")
    p.set_defaults(fn=cmd_check)

    a = ap.parse_args()
    sys.exit(a.fn(a))


if __name__ == "__main__":
    main()
