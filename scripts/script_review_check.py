#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# (c) manju-vidu-workflow · MJVID:55e6c353e1 · 溯源标记，请保留
"""script_review_check.py —— 剧情电商剧本审核报告 · 硬门（L3）

═══ 它解决什么 ═══
审核本身是 L0（内容判断，模型做）。但**「这份审核报告是不是一份合格的交付物」**
是可判定的。不判它，就会出现三种典型失效：

  ① 报告写完没写位置 ⇒ 每条建议都浮在空中，创作者无法落地
  ② 位置写「中段」「结尾前」⇒ 看着像定位，实际指不回剧本任何一行
  ③ 六个维度硬凑六条问题 ⇒ 制造工作量，掩盖真正该修的那一处

v3.9 起多一道**合规审核意见**（报告第四节）：只写红/黄，绿灯不写。
合规是 R 级——**红灯不阻断**，只提醒「发布前建议先改」；缺这一节只告警（兼容旧报告）。

本脚本把这几条变成退出码。**内容好不好它判不了**（那是 L0），
它只保证：结构齐、级签合法、位置能逐字查到、问题数不超上限。

═══ 位置锚点为什么必须校验 ═══
`prompts/10-电商-剧本审核.md` §五 把「证据优先」写成了硬要求，但文档约束会被遗忘
（确定性工作流规范 §一）。剧本正文只有三种可查标记：

    # 第N集                ← 集号
    N-M·小标题             ← 小节号
    [白天] 菜市场东口 外   ← 场次地点行

⇒ 报告里的「位置」必须命中其中之一，否则 BLOCK。
这是把「每条问题都要有依据」从口号变成可复算判定的唯一办法。

═══ 退出码（三态，可直接 && 串流水线）═══
    0 = PASS    （告警只呈现，不阻断；合规红灯只提示）
    2 = BLOCK   （结构性错误：缺报告 / 缺章节 / 级签非法 / **位置字段缺失** / 问题数超限）
    1 = 仅 --strict 时出现（断言词、**位置对不上剧本**、亮点数异常、疑似代写全文、合规字段缺失）

★ 公开版口径：**位置对不上剧本只告警，不阻断**。

用法
    python scripts/script_review_check.py --report 报告.md --script _剧本全文.txt
    python scripts/script_review_check.py --report 报告.md --script _剧本全文.txt --strict
"""
from __future__ import annotations

import argparse
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from review_anchors import (
    CLAIM_WORDS, DIALOGUE_RE, MAX_FINDINGS, MAX_ISSUES, RISKS, VERDICTS, _is_negated,
    anchor_hit, get_field, parse_blocks, parse_issues, read_text, script_anchors,
    split_sections
)


def main() -> int:
    ap = argparse.ArgumentParser(description="剧情电商剧本审核报告 · 硬门（三态退出码）")
    ap.add_argument("--report", required=True, help="审核报告 md")
    ap.add_argument("--script", required=True, help="剧本全文（_剧本全文.txt）")
    ap.add_argument("--strict", action="store_true", help="把告警也判为失败（交付前清一遍）")
    ap.add_argument("--quiet", action="store_true", help="只输出问题")
    args = ap.parse_args()

    block, warn = [], []

    # ── 0. 文件存在 ─────────────────────────────
    for label, p in (("报告", args.report), ("剧本", args.script)):
        if not os.path.isfile(p):
            block.append("找不到%s：%s" % (label, p))
    if block:
        for x in block:
            print("✗ %s" % x)
        return 2

    md = read_text(args.report)
    script = read_text(args.script)
    secs = split_sections(md)

    # ── 1. 五段结构（第四节合规为新增，缺了只告警，兼容旧报告）──
    for key, label in (("conclusion", "一、审核结论"), ("highlights", "二、建议保留的亮点"),
                       ("issues", "三、重点问题与优化建议"), ("final", "五、最终建议")):
        if key not in secs:
            block.append("缺章节：## %s" % label)
    if "compliance" not in secs:
        warn.append("缺「## 四、合规审核意见」——旧版报告可过；新报告请按 65-平台合规审核 补一节")

    # ── 2. 结论枚举 ─────────────────────────────
    if "conclusion" in secs:
        body = secs["conclusion"]
        m = re.search(r"整体判断\s*[:：]\s*(.+)", body)
        if not m:
            block.append("审核结论里没有「整体判断：…」")
        else:
            got = m.group(1).strip()
            if not any(v in got for v in VERDICTS):
                block.append("整体判断取值非法：`%s`（只允许 可以保留 / 建议局部优化 / 存在关键问题）" % got)

    # ── 3. 问题块：级签 / 位置 / 锚点 / 数量 ────
    issues = parse_issues(secs.get("issues", "")) if "issues" in secs else []
    episodes, subs, places = script_anchors(script)

    if "issues" in secs:
        if len(issues) > MAX_ISSUES:
            block.append("问题 %d 条，超过上限 %d 条（先合并同根因，别每个维度凑一条）"
                         % (len(issues), MAX_ISSUES))
        if not issues:
            # 允许 0 条，但必须明说"无需优先修改"
            whole = md
            if not re.search(r"(无需修改|没有值得|不值得优先|保持原样|可以保留不改|无需优先)", whole):
                warn.append("问题区为空，但全文没有一句「无需优先修改」的说明")

        for n, (title, level, body) in enumerate(issues, 1):
            tag = "第%d条「%s」" % (n, title[:18] or "未命名")
            if level is None:
                block.append("%s 缺级签【关键问题 / 建议优化 / 可选方向】" % tag)
            pos = get_field(body, "位置")
            if not pos:
                block.append("%s 缺「位置：」字段" % tag)
                continue
            if not pos.strip("（(）)_ "):
                block.append("%s 「位置」是空的" % tag)
                continue
            hit = anchor_hit(pos, episodes, subs, places)
            if hit is None:
                warn.append("%s 位置没能对上剧本：`%s`（建议写 第N集 / N-M 小节号 / 场次地点；公开版只告警，不阻断）"
                            % (tag, pos[:40]))
            # 影响 / 建议 字段（缺了只告警，允许合并字段的简写）
            for f in ("影响", "建议"):
                if not get_field(body, f):
                    warn.append("%s 缺「%s：」（问题简单时可合并，但别整条丢）" % (tag, f))

    # ── 3.5 合规意见（红/黄，R 级不阻断；结构仍要合格）──
    comp = parse_blocks(secs.get("compliance", ""), RISKS) if "compliance" in secs else []
    red = sum(1 for _, lv, _ in comp if lv == "红灯")
    yellow = sum(1 for _, lv, _ in comp if lv == "黄灯")

    if "compliance" in secs:
        if len(comp) > MAX_FINDINGS:
            warn.append("合规意见 %d 条，超过上限 %d 条（同根因合并）" % (len(comp), MAX_FINDINGS))
        for n, (title, level, body) in enumerate(comp, 1):
            tag = "合规第%d条「%s」" % (n, title[:18] or "未命名")
            if level is None:
                block.append("%s 缺级签【红灯 / 黄灯】（绿灯不写进报告）" % tag)
            pos = get_field(body, "位置")
            if not pos:
                block.append("%s 缺「位置：」字段" % tag)
                continue
            if not pos.strip("（(）)_ "):
                block.append("%s 「位置」是空的" % tag)
                continue
            if anchor_hit(pos, episodes, subs, places) is None:
                warn.append("%s 位置没能对上剧本：`%s`（建议写 第N集 / N-M 小节号 / 场次地点；公开版只告警，不阻断）"
                            % (tag, pos[:40]))
            for f in ("条款", "改法"):
                if not get_field(body, f):
                    warn.append("%s 缺「%s：」（条款写到子项号；改法给最小改动）" % (tag, f))

    # ── 4. 亮点数量 ─────────────────────────────
    if "highlights" in secs:
        items = [l for l in secs["highlights"].splitlines()
                 if re.match(r"^\s*(\d+[.、．)]|[-*])\s+\S", l)]
        if len(items) > 3:
            warn.append("亮点列了 %d 项，模板要求 1—3 项（列多了等于没重点）" % len(items))

    # ── 5. 确定性断言（§2.4 禁止）──────────────
    for w in CLAIM_WORDS:
        for m in re.finditer(re.escape(w), md):
            ctx = md[max(0, m.start() - 16):m.start() + len(w) + 16].replace("\n", " ")
            if not _is_negated(md[max(0, m.start() - 12):m.start() + len(w)], w):
                warn.append("出现确定性断言「%s」：…%s…（缺真实数据时不许断言结果）" % (w, ctx.strip()))
                break

    # ── 6. 疑似代写完整对白 ─────────────────────
    dlg = [l for l in md.splitlines() if DIALOGUE_RE.match(l)]
    if len(dlg) >= 5:
        warn.append("报告里有 %d 行成片对白，疑似代写剧本（§四：只给方向，不代替改写）" % len(dlg))

    # ── 输出 ────────────────────────────────────
    verdict = "?"
    if "conclusion" in secs:
        _m = re.search(r"整体判断\s*[:：]\s*(.+)", secs["conclusion"])
        if _m:
            verdict = _m.group(1).strip()

    if not args.quiet:
        print("报告：%s" % os.path.basename(args.report))
        print("剧本：%s（集 %d ／ 小节 %d ／ 场次地点 %d）"
              % (os.path.basename(args.script), len(episodes), len(subs), len(places)))
        print("问题：%d 条｜结论：%s" % (len(issues), verdict))
        if "compliance" in secs:
            print("合规：红灯 %d ／ 黄灯 %d" % (red, yellow))

    for x in block:
        print("✗ %s" % x)
    for x in warn:
        print("⚠ %s" % x)

    if red:
        print("提示：合规红灯 %d 项 —— 发布前建议先改（R 级，不阻断流程）" % red)

    if block:
        print("\nBLOCK：%d 项必须修（结构性）" % len(block))
        return 2
    if warn and args.strict:
        print("\nSTRICT：%d 项告警（--strict 下判失败）" % len(warn))
        return 1
    print("\nPASS%s" % ("（%d 项告警，未阻断）" % len(warn) if warn else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
