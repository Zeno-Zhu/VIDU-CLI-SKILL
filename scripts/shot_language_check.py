# -*- coding: utf-8 -*-
# (c) manju-vidu-workflow · MJVID:6712352a70 · 溯源标记，请保留
"""shot_language_check.py — 跨渠道「镜头语言」体检门（零计费、纯本地）

解决什么
--------
把原先只服务 H3 线的两项能力，与「镜头语言最小要求」合并成**一个渠道无关的门**：

  · 组内构图覆盖        （原 `h3_shot_coverage.py`     —— 防整组内反打 / 连续同构图）
  · 跨组构图回声        （原 `h3_composition_echo.py`  —— 全季高频套件 / 相邻组连续同首镜）
  · 镜头语言最小要求（每镜景别与机位、运镜占比和特写落点）

支持**三种输入**，自动识别（★ 2026-11-20 增补第一种）：

  · 分镜组表  ： `.tsv` / `.csv` / Markdown 表格（九列 / 十一列都认）
                —— P5.5 的产物就是这张表，**此时还没有提示词**，门必须能落在表上
                （`.csv` 走简单逗号切分，⛔ 不支持引号内的逗号；要稳就用 `.tsv`）
  · H3 体系   ： `&&start … &&end` 分块，组内 `[Shot N]`，主体 `<Subject N>`
  · 兼容历史文本中 `分镜组ID：` 分组、组内 `△` 镜头行的写法。

判据的取值口径随输入形态不同（这不影响判据本身）：

  | 输入 | 三件套怎么算「写了」 | 为什么 |
  |---|---|---|
  | 表 | **列非空** = 已写（列就是声明） | 表有独立列，不需要从行文里猜 |
  | 提示词 | 词表命中 = 已写 | 提示词是行文，只能按词表识别 |

中英双语词表（景别 / 机位角度 / 运镜与机位行为）。表输入复用
`storyboard_check.py` 的读表器与列名别名，⛔ 两门对同一张表的口径必须一致。

⚠ **已知边界（只影响提示词输入）**：运镜是**文本识别**，动作词会污染 ——
「推门 / 拉手 / 摇头 / 移动」里的「推 / 拉 / 摇 / 移」会被算成运镜 ⇒
漏报「没写运镜」（判成写了）。表输入没有这个问题（看列）。
⛔ 别拿它当语义判断：它只回答「这一行有没有运镜词」，不回答「这个运镜对不对」。

判据与分镜交接见 references/30-分镜组.md。

  阻断（退出码 2）
    A0. **表输入专属**：三列结构表（只有组号/时长/锚点，没有逐镜信息），
        或表头缺「景别 / 角度 / 运镜」任一列 —— 门无从判定，先出九列表
    A. 有镜头**没写景别**
    A1. **表输入专属**：某镜「角度」列为空 —— 表里空列 = 没写，不是"让模型自选"
    A2. 有镜头**没写运镜状态**（既无运动词也无固定词）—— 「不写运镜」≠「固定机位」，
        固定也要写 `static camera` / 机位固定（沉默不是指令）
    ~~C. 运镜/机位行为覆盖率 ≥60%~~ ★ **2026-10-11 删除**：表面是"下限门"，本质是**创作配额** ——
        若一部戏本就该全用固定机位，它永远过不了门。覆盖率降级为**仅报告的参考值**。

  告警（**只呈现证据；`--strict` 下才计入退出码**）
    E. **单镜组**（整组只有 1 个镜头）—— 「单 △ 组是高危信号」
    F. 组内**连续 ≥ `--min-run`** 个同景别（默认 3）
    F2. 组内**连续 ≥ `--min-run`** 个同运镜（默认 3）              ★ 2026-10-11 新增
       ★ 2026-11-20：**固定机位不计入** —— 固定是基线，连排不构成回声
       （与 `storyboard_check.py` 同口径，⛔ 两门不许一个报一个不报）
    G. **全季高频构图套件**：次数 ≥ `--suite-min`（默认 4）**且**占全季镜数 ≥ `--suite-pct`（默认 15%）
       ★ 2026-10-11 起**计入退出码**（原只打印在信息区）；★ **只算运动类运镜** ——
       固定机位是基线，重复不构成回声
    H. **相邻组首镜连续 ≥ `--run` 组同「景别＋运镜」**（默认 3）
       ★ 2026-10-11：**组首取值从「景别」扩为「景别＋运镜」**（原来只取景别，于是
       "每组首镜都在推"这类回声根本查不出来）；并计入退出码

  ⛔ 本工具**不设创作配额**：只回答"**有没有重复**"，**不规定"该用多少推镜"** ——
     推 / 微推 / 手持抖动都是**有情绪价值的工具**，选什么由剧情与上下分镜组决定。

  仅报告（不判定）
    B. 机位/角度覆盖率（提示词输入；表输入的角度缺失走 A1 阻断）
    D. 景别分布与**特写数**（全篇参考 5–10 处；只报数，不设配额）

用法
----
    python scripts/shot_language_check.py "…/EP01_分镜组.tsv"        # ★ P5.5 主用法
    python scripts/shot_language_check.py "<项目>/00_剧本与提示词"
    python scripts/shot_language_check.py "<项目>/00_剧本与提示词/第3集.txt"
    python scripts/shot_language_check.py <目标> --json out.json --min-run 3
    python scripts/shot_language_check.py <目标> --strict      # 告警也计入退出码（rc=1）

退出码（三态，本包 15-确定性 只有这三种）：
      0 = PASS（无阻断；**告警只呈现**）
      2 = BLOCK（结构性错误：字段缺失 / 表读不进来 / 有行被跳过 / json 写不下去 / 未预期崩溃）
      1 = **仅 `--strict` 下出现**（告警也当门用）
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.dont_write_bytecode = True
from work_paths import output_path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shot_terms import collect_targets, is_static, parse_table, parse_text
from shot_analysis import analyze, render


try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass
def main() -> int:
    ap = argparse.ArgumentParser(description="跨渠道镜头语言体检门（零计费）")
    ap.add_argument("target", help="分镜组表（.tsv/.csv/.md）或提示词文件/目录")
    ap.add_argument("--min-run", type=int, default=3, help="组内连续同景别告警阈值（默认 3）")
    ap.add_argument("--min-move-pct", type=int, default=60,
                    help="【已废弃】旧版运镜覆盖率参数，仅保留以兼容旧调用，不参与判定")
    ap.add_argument("--suite-min", type=int, default=4, help="高频构图套件入榜阈值（默认 4）")
    ap.add_argument("--suite-pct", type=float, default=15.0,
                    help="高频构图套件告警的占比门槛%%（占全季镜数，默认 15；与 --suite-min 是 AND 关系）")
    ap.add_argument("--strict", action="store_true",
                    help="告警也计入退出码（rc=1）。默认**不**计入 —— 告警是「给人看的证据」，不是硬阻断")
    ap.add_argument("--json", dest="json_out", default="", help="输出机器可读结果")
    args = ap.parse_args()

    kind, files, err = collect_targets(args.target)
    if err:
        print(err)
        return 2
    if not files:
        print("没找到可读的输入（分镜组表 .tsv/.csv/.md，或提示词 txt）：%s" % args.target)
        return 2

    all_groups, table_misses, failed, skipped, row_notes_all = [], [], [], [], []
    for path in files:
        tag = (os.path.splitext(os.path.basename(path))[0] if len(files) > 1 else "")
        tag = re.sub(r"[_\-]?分镜组$", "", tag)  # EP01_分镜组 → EP01（只影响展示）
        if kind == "table":
            try:
                gs, miss, note, row_notes = parse_table(path, skip_group_only=os.path.isdir(args.target))
            except ValueError as e:
                failed.append("%s —— %s" % (os.path.basename(path), e))
                continue
            if note:
                skipped.append("%s（%s）" % (os.path.basename(path), note))
                continue
            table_misses += miss
            if row_notes:
                pre = (os.path.basename(path) + "：") if len(files) > 1 else ""
                row_notes_all += [pre + x for x in row_notes]
        else:
            with open(path, encoding="utf-8", errors="ignore") as fh:
                text = fh.read()
            gs, _fmt = parse_text(text)
        for g in gs:
            g["file"] = os.path.basename(path)
            if tag:
                g["gid"] = "%s·%s" % (tag, g["gid"])
        all_groups += gs

    if failed:
        print("表读不进来（BLOCK）：")
        for x in failed:
            print("  ✗ " + x)
        return 2
    if skipped:
        print("· 跳过 %d 张表：%s" % (len(skipped), "；".join(skipped)))
    # ★ 0 镜的「组」不算组：提示词里没有 △/▸/[Shot N] 行时，parse_text 会兜底造一个
    #   空组（gid="?"），不过滤掉就会输出「1 组 / 0 镜」并显示 `0/0 = 100% ✓` PASS。
    #   2026-11-20 实测：空 .txt 与纯说明文本都会这样假通过。
    all_groups = [g for g in all_groups if g["shots"]]
    if not all_groups:
        if skipped:
            # 目录里只有三列结构表（L1 精简）：本门不适用，⛔ 不要伪装成 PASS 过检
            print("结论：未检 —— 这批表没有逐镜信息（镜头语言门不适用）；"
                  "要查三件套请出九列表")
            return 0
        print("没有解析到任何镜头：%s" % args.target)
        print("  （提示词要有 △ / ▸ / ▲ / ◆ / [Shot N] 行；表要有「分镜」列且行可读）")
        if row_notes_all:
            print("  原因：%s" % "；".join(row_notes_all[:8]))
        # ★ 统一三态：读不出东西 = 结构错（2）。⛔ 不再返回 3 ——
        #   本包 15-确定性 只认 0/2/1，多一个码会让调用方分不清。
        return 2

    res = analyze(all_groups, args.min_run, args.suite_min, args.suite_pct)
    res["input"] = kind

    blocked = []
    if row_notes_all:
        # ★ 读表器会把「缺组号 / 缺时长」的行**跳过**（只记 note，不报错）。
        #   不转成阻断的后果是「少检几镜，结论仍然 PASS」，还会造出假的单镜组告警。
        blocked.append("表里有 %d 行读不进来（缺组号 / 缺时长）—— 漏检，结论不可信：%s"
                       % (len(row_notes_all), "；".join(row_notes_all[:8])))
    if kind == "table":
        # ★ 表输入：三件套有独立列，**空列 = 没写**（判据 A / A1 / A2）。
        #   这里给出逐镜明细（组/镜/行号），而不是只报一个总数 —— 表是结构化的，
        #   报得出位置就必须报位置，否则返工还得自己找。
        blocked += table_misses
    else:
        # 判据 A：每镜必须写景别（规范《镜头单元与△使用规则》§六-1）
        if res["no_size"]:
            blocked.append("有 %d 个镜头没写景别（判据 A）" % res["no_size"])
        # 判据 A2（2026-10-11 新增，**替代原判据 C**）：每镜必须写**运镜状态** ——
        #   「固定」也要显式写；⛔「不写运镜」≠「固定机位」，模型会随机漂（沉默不是指令）。
        #   ★ 原判据 C（运镜覆盖率 ≥60%）已**删除**：它表面是"下限门"，本质是**创作配额** ——
        #     若一部戏本就该全用固定机位，它永远过不了门。覆盖率降级为"仅报告的参考值"。
        no_move = res["total_shots"] - res["has_move"]
        if no_move:
            blocked.append("有 %d 个镜头**没写运镜状态**（既无运动词也无固定词，判据 A2）"
                           "—— 固定也要写 `static camera` / 机位固定" % no_move)

    print(render(res, args.target, args))
    if blocked:
        print("")
        print("阻断：%d 条" % len(blocked))
        for b in blocked[:20]:
            print("  ✗ " + b)
        if len(blocked) > 20:
            print("  … 另有 %d 条，见 --json" % (len(blocked) - 20))

    status = "BLOCK" if blocked else ("WARN" if res["warns"] else "PASS")
    if args.json_out:
        output_path(args.json_out)
        out_dir = os.path.dirname(os.path.abspath(args.json_out))
        try:
            os.makedirs(out_dir, exist_ok=True)
            with open(args.json_out, "w", encoding="utf-8") as fh:
                json.dump({"status": status, "input": kind,
                           "groups": res["total_groups"], "shots": res["total_shots"],
                           "size_pct": res["size_pct"], "angle_pct": res["angle_pct"],
                           "move_pct": res["move_pct"], "closeups": res["closeups"],
                           "size_hist": [(k, c) for k, c, _ in res["size_hist"]],
                           # suites = **实际会告警**的那批（与 warns 同口径：数量 + 占比 + 非固定）
                           "suites": [(k, c) for k, c, _ in res["suite_hist"]
                                      if c >= args.suite_min
                                      and c * 100.0 / max(res["total_shots"], 1) >= args.suite_pct
                                      and not is_static(k.split(" + ", 1)[1] if " + " in k else "")],
                           "suite_hist": [[k, c] for k, c, _ in res["suite_hist"][:10]],
                           "runs": [[g for g, _ in r] for r in res["runs"]],
                           "warns": res["warns"], "blocked": blocked}, fh,
                          ensure_ascii=False, indent=2)
        except OSError as e:
            # ★ 要留痕却写不下去 = 结构错。⛔ 不能让调用方以为 json 已落盘
            print("[BLOCK] 写不了 json：%s（%s）" % (args.json_out, e))
            return 2
        print("\njson -> %s" % args.json_out)

    # ★ 2026-10-11 三态退出码（外部评审结论：若 CI / 生成脚本把非零退出码都当失败，
    #   "告警"实际就变成了硬阻断 —— 与"呈现证据、由人判断"的意图冲突）：
    #   0 = PASS（无阻断，告警只呈现）｜ 2 = BLOCK（结构性错误）｜ 1 = 仅 --strict 下
    if blocked:
        return 2
    if args.strict and res["warns"]:
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001
        # ★ 未预期异常必须退回 2：Python 默认退出码是 **1**，而 1 在本门表示
        #   「仅 --strict 告警」—— 撞码会让调用方把崩溃当成"只有告警"。
        #   fail-closed：判不了就不放行。
        import traceback
        traceback.print_exc()
        print("[崩溃] 体检没跑完 —— 按 BLOCK 处理（rc=2），⛔ 不要当成通过")
        sys.exit(2)
