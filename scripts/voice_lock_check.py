#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# (c) manju-vidu-workflow · MJVID:b02c7be960 · 溯源标记，请保留
"""voice_lock_check.py —— 人物音色卡门禁（零计费 · 零依赖）

为什么有这个脚本
    ★ 2026-10-26 实测：Vidu **闲时（nopeak）无法参考音色**。
    ⇒ 角色声线只能靠文字锁：每个角色一份《人物音色卡》，逐组抄一行「锚点串」。
    卡写歪了，成片就是「全员一个嗓子 / 一集换一个人」，后期救不回来。本脚本只管卡。
    ⚠ 但「无法参考音色」≠「没有配音」：闲时平台照样会用原生配音逐句念台词。
      卡管的是"像不像同一个人"，⛔ 不是"有没有声音"；别据此删台词或砍对白。

查什么
    A 完整：九维是否写全（基准音域 / 基频区间 / 虚实占比 / 语速 / 停顿模式 /
            重音习惯 / 语调曲线 / 微观质感 / 齿音强度）
    B 合法：基频是**数字区间**且在人体范围内；语速区间合法；虚实比例能读懂
    C 锚点：每张卡有「锚点串」（≤40 字）和「禁用」一行
    D 禁词：卡里不许出现会**重造声线**的词（磁性嗓音 / 烟嗓 / 播音腔…）
    E 互斥：任意两角色基频区间不重叠（重叠 ≤10 Hz 时语速必须分开）；锚点串不许雷同
    F 命名：文件名 = 音色-<资产名>.txt，且与卡内角色名一致

    G 人设卡片（--card）：九维标签齐不齐 · 卡上「基频区间」的数字与音色卡是否一致 ·
      有没有质量尾缀与负面要求

用法
    python scripts/voice_lock_check.py --dir "<项目>/00_剧本与提示词/_资产提示词"
    python scripts/voice_lock_check.py --file 音色-林桂芳.txt        # 只查一张
    python scripts/voice_lock_check.py --card 人设卡-万集.txt --dir …  # 只查人设卡片
    python scripts/voice_lock_check.py --dir … --json out.json

退出码：0 通过｜1 有错误｜2 输入有问题
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import sys

sys.dont_write_bytecode = True
from work_paths import output_path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from voice_cards import check_card, check_one, check_pairs, fmt_hz, fmt_sp, overlap, read_card


def main():
    ap = argparse.ArgumentParser(description="人物音色卡门禁（闲时通道唯一手段）")
    ap.add_argument("--dir", default="", help="音色卡目录（_资产提示词）")
    ap.add_argument("--file", action="append", default=[], help="单张卡，可重复")
    ap.add_argument("--card", action="append", default=[], help="人设卡片提示词，可重复")
    ap.add_argument("--json", default="", help="结果另存 JSON")
    ap.add_argument("--strict", action="store_true", help="警告也算不过")
    a = ap.parse_args()

    paths = list(a.file)
    if a.dir:
        if not os.path.isdir(a.dir):
            print("[ERROR] 目录不存在：%s" % a.dir)
            return 2
        paths += [os.path.join(a.dir, f) for f in sorted(os.listdir(a.dir))
                  if f.startswith("音色-") and f.lower().endswith(".txt")]
    paths = [p for p in dict.fromkeys(paths) if os.path.isfile(p)]
    cards = [p for p in dict.fromkeys(a.card) if os.path.isfile(p)]
    if len(cards) != len(a.card):
        print("[ERROR] 人设卡片不存在：%s" % "、".join(set(a.card) - set(cards)))
        return 2
    if not paths and not cards:
        print("[ERROR] 没找到音色卡（--dir <…/_资产提示词> 或 --file 音色-<名>.txt）")
        print("        一张卡都没有 ⇒ 这部剧没人锁过声线，闲时出片会一集换一个人。")
        return 2

    err, warn_all, rows, card_rows = [], [], [], []
    for p in paths:
        c = read_card(p)
        check_one(c, lambda m: err.append(m), lambda m: warn_all.append(m),
                  lambda d: rows.append(d))

    if rows:
        print("=" * 72)
        print(" 人物音色卡门禁 · %d 张" % len(rows))
        print("=" * 72)
        print("%-12s %-16s %-16s %s" % ("角色", "基频", "语速", "锚点串"))
        for r in rows:
            print("%-12s %-16s %-16s %s" % (r["name"], fmt_hz(r["hz"]), fmt_sp(r["speed"]),
                                            r["anchor"] or "—"))

        check_pairs(rows, lambda m: err.append(m), lambda m: warn_all.append(m))
        if len(rows) >= 2:
            pairs = [(overlap(x["hz"], y["hz"]), x["name"], y["name"])
                     for x, y in itertools.combinations(rows, 2)]
            pairs = [p for p in pairs if p[0] > -900]
            if pairs:
                worst = min(pairs, key=lambda t: t[0])
                if worst[0] > 0:
                    print("\n最近的一对：%s vs %s，基频重叠 %g Hz" % (worst[1], worst[2], worst[0]))
                else:
                    print("\n最近的一对：%s vs %s，区间差 %g Hz" % (worst[1], worst[2], -worst[0]))

    if cards:
        print("")
        print("=" * 72)
        print(" 人设卡片门禁 · %d 张" % len(cards))
        print("=" * 72)
        for p in cards:
            check_card(p, a.dir, lambda m: err.append(m), lambda m: warn_all.append(m),
                       lambda n, hz: card_rows.append({"name": n, "hz": hz}))
        if card_rows:
            print("%-12s %-16s %s" % ("角色", "卡上基频", "来源"))
            for r in card_rows:
                print("%-12s %-16s %s" % (r["name"], fmt_hz(r["hz"]), "已与音色卡核对"))

    print("")
    if err:
        print("❌ 错误 %d 条：" % len(err))
        for e in err:
            print("   - %s" % e)
    else:
        print("✅ 全部通过（音色卡%s）" % ("／人设卡片" if cards else ""))
    if warn_all:
        print("⚠️ 提醒 %d 条：" % len(warn_all))
        for w in warn_all:
            print("   - %s" % w)

    if a.json:
        output_path(a.json)
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"cards": [{"name": r["name"], "hz": r["hz"], "speed": r["speed"],
                                  "anchor": r["anchor"]} for r in rows],
                       "errors": err, "warnings": warn_all}, f, ensure_ascii=False, indent=1)
        print("结果已存：%s" % a.json)

    if err:
        return 1
    if warn_all and a.strict:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
