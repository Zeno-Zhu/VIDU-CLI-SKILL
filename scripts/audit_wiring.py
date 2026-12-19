#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工具落位审计 —— 「这个脚本，有入口在调它吗？」

═══ 它解决什么 ═══
包里最容易烂掉的东西不是写错的脚本，是**写对了但没人用**的脚本：
文档不提、别的脚本也不 import，它就这么躺着，而流程表还写着「四道门全绿」。
L0–L4 回答的是「这一步能不能机械判定」；它没回答「这个判定有没有被触发」。

═══ 本包的落位形态（与代码型 skill 不同）═══
本包的执行入口是**文档里的命令**，不是 import。所以「落位」分四种：

| 形态 | 判据 | 要求 |
|---|---|---|
| `door` | 出现在 `references/00-流程总表.md` | 必须有用法文档（同段出现命令） |
| `doc` | 被其他 md 提到 | 通过 |
| `internal` | 被其他脚本 import / 调用 | 通过（不必写用法） |
| `manual` | 都没有，但在 `95-工具落位.json` 里显式登记 | 通过（运维/一次性工具） |
| **孤儿** | 都没有，也没登记 | **BLOCK** |

⛔ 不许「没文档先放着」——放着的结局就是下次没人知道它存在。

退出码：0 通过｜2 有孤儿。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
sys.dont_write_bytecode = True
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
FLOW = ROOT / "references" / "00-流程总表.md"
MANIFEST = ROOT / "references" / "95-工具落位.json"


def md_files():
    out = []
    for p in ROOT.rglob("*.md"):
        s = str(p).replace("\\", "/")
        if "jianying-editor" in s or s.startswith("script/"):
            continue
        # 95 是**登记表**本身、CHANGELOG 是**流水账** —— 都不算「有用法文档」，
        # 否则「登记一下」或「在变更日志里提一句」就把孤儿洗白了。
        if p.name.startswith("95-工具落位") or p.name == "CHANGELOG.md":
            continue
        out.append(p)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="工具落位审计")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    names = sorted(p.stem for p in SCRIPTS.glob("*.py"))
    texts = {}
    for p in md_files():
        try:
            texts[p] = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            pass
    flow_text = FLOW.read_text(encoding="utf-8") if FLOW.is_file() else ""
    py_texts = {}
    for p in SCRIPTS.glob("*.py"):
        try:
            py_texts[p.stem] = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            pass

    manual, doors = {}, {}
    if MANIFEST.is_file():
        try:
            payload = json.loads(MANIFEST.read_text(encoding="utf-8")) or {}
            manual = payload.get("manual") or {}
            doors = payload.get("doors") or {}
        except Exception:  # noqa: BLE001
            print("[BLOCK] 落位清单解析失败：%s" % MANIFEST)
            return 2

    rows, orphans, issues = [], [], []
    for n in names:
        pat = re.compile(rf"\b{re.escape(n)}\b")
        in_flow = bool(pat.search(flow_text))
        docs = [p.name for p, t in texts.items() if pat.search(t)]
        imported = [o for o, t in py_texts.items()
                    if o != n and (re.search(rf"(?:import|from)\s+{re.escape(n)}\b", t)
                                   or re.search(rf"\b{re.escape(n)}\.", t))]
        # 子进程调用（"vidu_xxx.py"）
        spawned = [o for o, t in py_texts.items() if o != n and re.search(rf"{re.escape(n)}\.py", t)]

        if in_flow:
            state = "door"
            entry = doors.get(n)
            if not entry:
                issues.append("%s：是流程总表里的门，但没登记入口矩阵（阶段/时机/命令/失败处置）" % n)
            else:
                lack = [k for k in ("phase", "when", "cmd", "on_fail")
                        if not str(entry.get(k, "")).strip()]
                if lack:
                    issues.append("%s：入口矩阵缺字段 %s" % (n, "/".join(lack)))
        elif docs:
            state = "doc"
        elif imported or spawned:
            state = "internal"
        elif n in manual:
            state = "manual"
        else:
            state = "ORPHAN"
            orphans.append(n)
        rows.append((n, state, docs[:2], (imported or spawned)[:2], manual.get(n, "")))

    if args.verbose:
        for n, st, docs, imp, note in rows:
            tail = (" ← " + (imp[0] if imp else (docs[0] if docs else note or ""))) if st != "ORPHAN" else ""
            print("  %-16s %-9s%s" % (n, st, tail))

    door_stems = {n for n, st, *_ in rows if st == "door"}
    stale = sorted(set(doors) - door_stems)
    for n in stale:
        if n not in names:
            issues.append("%s：入口矩阵里登记了，但 scripts/ 下已没有这个脚本 —— 清单过期" % n)
        else:
            issues.append("%s：入口矩阵里登记为门，但 00-流程总表 已不再提它 —— 要么补回流程，要么降级" % n)

    counts = {}
    for _, st, *_ in rows:
        counts[st] = counts.get(st, 0) + 1
    print("[落位] 脚本 %d 个 ｜ 门 %d（已登记入口矩阵 %d）｜ 有文档 %d ｜ 内部模块 %d ｜ 手动登记 %d ｜ **孤儿 %d**"
          % (len(rows), counts.get("door", 0), len(door_stems & set(doors)),
             counts.get("doc", 0), counts.get("internal", 0),
             counts.get("manual", 0), counts.get("ORPHAN", 0)))

    if orphans:
        print("\n✗ 这些脚本没人调、文档不提、也没登记：")
        for n in orphans:
            print("    %s.py —— 要么补一行用法，要么在 references/95-工具落位.json 登记角色，要么删掉" % n)
    if issues:
        print("\n✗ 入口矩阵不完整：")
        for x in issues:
            print("    %s" % x)
    return 2 if (orphans or issues) else 0

if __name__ == "__main__":
    raise SystemExit(main())
