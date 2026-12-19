#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""分镜组表体检（三种表都认）。

    python scripts/storyboard_check.py "…/EP01_分镜组.tsv"
    python scripts/storyboard_check.py "…/EP01_镜头规划_自己人.tsv" --json out/_体检.json
    python scripts/storyboard_check.py "…/EP01_分镜组.tsv" --strict

认哪三种表：

① **基础九列**（L1）：组号 / 分镜 / 时长 / 景别 / 角度 / 运镜 / 功能 / 内容 / 台词
② **深度八列**（L2）：镜头ID / 剧本单元 / 画面与表演 / 景别 / 机位角度 / 运镜路径 / 视觉落点 / 状态变化
③ **结构三列**（L1 精简）：分镜组ID / 时长 / 原剧本锚点  ← 只能做组级检查，逐镜项自动跳过

判据（唯一口径，见 references/20-渠道参数.md）：
  · 组时长 ≤ 16 秒（硬线）；< 6 秒判碎片；6—12 秒提示「能合就合」（一集最多一两组短组）
  · 单镜 ≥ 1.2 秒（硬下限，无例外）
  · 一组优先 4—8 镜，不设死线（<2 判不成立，>8 看内容撑不撑）
  · 空镜+氛围：单组 > 40% 警告；全片 > 25% 警告
  · 单个无水词氛围镜 > 4.5 秒警告
  · 连续 3 镜同景别 / 同机位 / 同运镜 警告（固定机位不算运镜重复）
  · 全片单一景别 > 55% 警告
  · 台词 > 组时长 × 4 字 警告
  · 站位：有站位列时，组内第一镜必须写全，缺了警告

退出码：0 通过（可有警告）｜1 严格模式告警｜2 结构错误或读表失败
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.dont_write_bytecode = True
from work_paths import output_path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import channel_profile as CP  # noqa: E402
from storyboard_table import build_shots, group_shots, read_cells
from storyboard_rules import check, check_groups_only
import storyboard_rules as rules


def main():

    ap = argparse.ArgumentParser(description="分镜组表体检：时长 / 粒度 / 空镜 / 景别角度 / 运镜 / 出场资产")
    ap.add_argument("table", help="分镜组表（.tsv / .md / .csv）")
    ap.add_argument("--json", default="", help="把体检结果另存成 JSON")
    ap.add_argument("--strict", action="store_true", help="警告也算不过（退出码 1）")
    ap.add_argument("--quiet", action="store_true", help="只打结论，不打每组明细")
    ap.add_argument("--config", default="", help="项目配置.json；不给就向上找")
    ap.add_argument("--max-group", type=float, default=None, help="覆盖单组上限（秒）")
    ap.add_argument("--min-group", type=float, default=None, help="覆盖组最小（秒）")
    ap.add_argument("--prefer-min", type=float, default=None, help="覆盖优先档下限（秒）")
    ap.add_argument("--shot-max", type=int, default=None, help="覆盖镜数建议上限（只告警）")
    ap.add_argument("--assets", default="", help="资产清单.json：给了就核出场资产名")
    ap.add_argument("--require-assets", action="store_true", help="没有出场资产列即判错")
    a = ap.parse_args()

    cfg_path = a.config or CP.find_config(a.table)
    if cfg_path and os.path.isfile(cfg_path):
        p = CP.load_config(cfg_path)
        rules.MAX_GROUP = float(p["group_max_s"])
        rules.HARD_LOW = float(p["group_min_s"])
        rules.TARGET_LOW = float((p.get("group_prefer_s") or [rules.HARD_LOW])[0])
        rules.SHOT_GUIDE_HIGH = int(p.get("shots_soft_max", rules.SHOT_GUIDE_HIGH))
        rules.FIXED_DUR = p.get("fixed_duration_s")
    if a.max_group is not None:
        rules.MAX_GROUP = a.max_group
    if a.min_group is not None:
        rules.HARD_LOW = a.min_group
    if a.prefer_min is not None:
        rules.TARGET_LOW = a.prefer_min
    if a.shot_max is not None:
        rules.SHOT_GUIDE_HIGH = a.shot_max
    if a.assets:
        if not os.path.isfile(a.assets):
            print("[BLOCK] 找不到资产清单：%s" % a.assets)
            return 2
        inv = json.load(open(a.assets, encoding="utf-8"))
        rules.ASSET_NAMES = {x.get("name") for x in inv.get("assets", []) if x.get("name")}
        rules.ASSET_NAMES |= {x.get("id") for x in inv.get("assets", []) if x.get("id")}
    rules.REQUIRE_ASSETS = a.require_assets

    if not os.path.isfile(a.table):
        print("找不到文件：%s" % a.table)
        return 2
    try:
        rows, header, idx, mode, group_only, has_dur = read_cells(a.table)
    except ValueError as e:
        print("[表读不进来] %s" % e)
        return 2

    rules.ASSET_COL = "资产" in idx
    print("分镜组表体检  %s" % a.table)

    if group_only:
        errs, warns, infos, groups = check_groups_only(rows, idx)
        if rules.REQUIRE_ASSETS:
            errs.insert(0, "三列结构表没有「出场资产」列 —— P5 必须写，否则 P6 无法绑定")
        print("组 %d（三列结构表）" % len(groups))
        if not a.quiet:
            print("")
            print("%-12s %-8s %s" % ("组号", "时长", "锚点"))
            for g, d, anchor in groups:
                flag = "  ← 超长" if d > rules.MAX_GROUP else ""
                print("%-12s %-8.1f %s%s" % (g, d, (anchor or "—")[:40], flag))
        total_all = empty_all = 0
        shots = []
    else:
        shots, notes = build_shots(rows, idx)
        if not shots:
            print("没读到有效行。表头是：%s" % " | ".join(header))
            return 2
        errs, warns, infos, groups, total_all, empty_all = check(shots)
        if all(x.dur is not None for x in shots):
            print("组 %d ｜ 分镜 %d ｜ 总时长 %.1fs = %.2f 分 ｜ 空镜+氛围 %.0f%%"
                  % (len(groups), len(shots), total_all, total_all / 60,
                     empty_all / total_all * 100))
        else:
            print("组 %d ｜ 分镜 %d ｜（本表无逐镜时长）" % (len(groups), len(shots)))
        if mode == "md":
            print("（读的是 Markdown 表格）")
        for n in notes[:5]:
            print("  注：%s" % n)
        if not a.quiet:
            print("")
            print("%-8s %-4s %-8s %-8s %s" % ("组号", "镜数", "时长", "空镜%", "景别"))
            for g, ss in groups:
                total = sum(s.dur for s in ss) or 1e-9
                empty = sum(s.dur for s in ss if s.func in ("空镜", "氛围"))
                kinds = "/".join(sorted(set(s.size for s in ss if s.size)))
                flag = "  ← 超长" if total > rules.MAX_GROUP else ""
                print("%-8s %-4d %-8.1f %-8s %s%s"
                      % (g, len(ss), total, "%.0f%%" % (empty / total * 100),
                         kinds or "—", flag))

    if errs:
        print("")
        print("✗ 错误 %d 条（必须改完才能提交）" % len(errs))
        for e in errs:
            print("   - %s" % e)
    if warns:
        print("")
        print("! 警告 %d 条（能不改，但改了更像片子）" % len(warns))
        for w in warns:
            print("   - %s" % w)
    if infos:
        print("")
        for i in infos:
            print("· %s" % i)

    print("")
    if errs:
        print("结论：%d 处结构错误（BLOCK），先改。" % len(errs))
    elif warns and a.strict:
        print("结论：无结构错误，但 %d 条警告；--strict 下判不通过。" % len(warns))
    elif warns:
        print("结论：PASS。%d 条警告可以改，也可以留。" % len(warns))
    else:
        print("结论：PASS，干净。")

    if a.json:
        output_path(a.json)
        payload = {
            "table": os.path.abspath(a.table),
            "mode": "group_only" if group_only else "shot_level",
            "groups": (len(groups) if group_only else len(groups)),
            "shots": len(shots),
            "total_seconds": round(total_all, 2),
            "empty_ratio": (round(empty_all / total_all, 4) if total_all else 0),
            "errors": errs,
            "warnings": warns,
            "per_group": [
                {"组号": g, "镜数": len(ss),
                 "时长": round(sum(s.dur for s in ss), 2),
                 "空镜占比": round(sum(s.dur for s in ss if s.func in ("空镜", "氛围"))
                               / (sum(s.dur for s in ss) or 1e-9), 3)}
                for g, ss in groups
            ] if not group_only else [
                {"组号": g, "时长": d, "锚点": anchor} for g, d, anchor in groups
            ],
        }
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=1)
        print("体检结果已存：%s" % a.json)

    if errs:
        return 2
    if warns and a.strict:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
