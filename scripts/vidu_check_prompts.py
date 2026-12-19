#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""vidu_check_prompts.py —— 提示词结构门（双模板 · 零计费）

认两套模板，自动分派：
  · `_自己人` 散文制式（无 △，镜头权交给模型）
  · `_标准`   逐镜制式（九字段，镜头逐镜写死）

用法
    python scripts/vidu_check_prompts.py --new "<项目>/自己人提示词/第1集.txt"
    python scripts/vidu_check_prompts.py --project "<项目目录>"          # 自动找两套稿子
    python scripts/vidu_check_prompts.py --new 新稿.txt --old 旧稿.txt   # 台词逐字对账
    python scripts/vidu_check_prompts.py --new 稿.txt --asset-dir "<项目>/01_资产库"

查什么
  A 结构：&&start/&&end 配对 · 组号唯一 · 组号格式 · 模板字段齐全
  B 标题：一级标题 `第N集·《…》` 唯一
  C 时长：整数秒 1—16（目标 12—16，<12 只提醒）；标准模板还需「各镜时长之和 = 组时长」
  D 资产：pn 连续且 ≤9 · vm ≤3 · 资产名存在（给了 --asset-dir / --panel-dir 才查）
  E 音色：有独立音色的发言者 ≤3 · vm 与发言角色一致 · 无台词不许有音色块
  F 台词：新旧逐字多重集完全一致（给了 --old 才查）；
          给了 --script 时按本集全文核对原字、标点、说话人、顺序、重复次数
  G 格式：每句台词后紧跟 `<>`，且以「保持<角色名>的音色不变，」开头
  H 正文：无 `《》` 剩余占位 · 无未替换变量 · 不空
  I 规范：无内部工作痕迹（主镜头锚点 / 沿用上一组站位）· 无禁用音色词
  J 音色通道（★ 2026-10-26 新增）：闲时（nopeak）不许挂 vm，必须有【音色文字锁定】；
    normal 必须有 vm。锚点串与音色卡逐字一致 · 同一角色跨组一字不差。

★ 为什么有 J：闲时无法参考音色（实测），角色声线只能靠文字锚点串锁定。
  ⚠ 注意区别：闲时**照样会生成配音**（平台原生配音逐句念台词）。
  这一项拦的是「不该挂参考音频」，⛔ 不是「不该有台词」——把台词删掉同样算错。
  ★ 有【音色文字锁定】却全组无台词 ⇒ **阻断**（防把"不能参考音色"误读成"不能对话"而删台词）。
  给了 --voice-dir 就对着卡文件核，没给就只核「有没有、齐不齐、跨组同不同」。

退出码：0 PASS（告警只呈现）｜2 BLOCK（结构错）｜1 仅 --strict 下告警也算失败
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sys

sys.dont_write_bytecode = True
from work_paths import output_path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import channel_profile as CP  # noqa: E402
from prompt_text import (
    GROUP_ID, TITLE, check_voice, extract_dialogue, load_voice_cards,
    parse_voice_module, read_blocks
)
from prompt_rules import check_group
import prompt_rules as rules


def main():

    ap = argparse.ArgumentParser(description="Vidu 提示词结构门（自己人 / 标准 双模板）")
    ap.add_argument("--new", default="", help="要校验的稿子")
    ap.add_argument("--old", default="", help="改写前的旧稿（台词逐字对账基准）")
    ap.add_argument("--project", default="", help="项目根目录：自动找两套稿子")
    ap.add_argument("--asset-dir", default="", help="资产图目录（给了才查资产是否存在）")
    ap.add_argument("--panel-dir", default="", help="常用符目录（给了才查符是否存在）")
    ap.add_argument("--strict", action="store_true", help="警告也算不过")
    ap.add_argument("--voice-mode", choices=["auto", "nopeak", "normal"], default="auto",
                    help="音色通道：auto=有 vm 行算 normal，没有算 nopeak（默认）")
    ap.add_argument("--voice-dir", default="",
                    help="音色卡目录（…/00_剧本与提示词/_资产提示词）：给了就核锚点串与卡逐字一致")
    ap.add_argument("--index", help="与交接相同的原文对白索引")
    ap.add_argument("--silent", action="store_true", help="经确认本集没有对白")
    ap.add_argument("--storyboard", help="已核对原稿的本集终表，逐组校验发言人、台词、顺序和次数")
    ap.add_argument("--script", default="",
                    help="本集剧本原文，按说话人和原话顺序逐字核对")
    ap.add_argument("--config", default="", help="项目配置.json：读 profile 的提示词上限")
    ap.add_argument("--max-chars", type=int, default=-1, help="覆盖提示词上限；0 = 不设上限")
    ap.add_argument("--json", default="", help="结果另存 JSON")
    a = ap.parse_args()

    cfg_path = a.config or CP.find_config(a.new or a.project or ".")
    if cfg_path and os.path.isfile(cfg_path):
        try:
            p = CP.load_config(cfg_path)
            rules.MIN_SEC = int(p["group_min_s"])
            rules.MAX_SEC = int(p["group_max_s"])
            rules.TARGET_LOW = int((p.get("group_prefer_s") or [rules.MIN_SEC])[0])
            rules.MAX_CHARS = int(p["prompt_max_chars"] or 0)
            rules.MAX_IMAGES = int(p.get("max_images", 9))
        except Exception as e:
            print("⚠ 项目配置读取失败：%s" % e)
    if a.max_chars >= 0:
        rules.MAX_CHARS = a.max_chars

    if not a.voice_dir and a.project:
        cand = os.path.join(a.project, "00_剧本与提示词", "_资产提示词")
        if os.path.isdir(cand):
            a.voice_dir = cand

    files = []
    if a.new:
        files.append(a.new)
    if a.project:
        for rel in ("00_剧本与提示词/自己人提示词/第1集.txt",
                    "00_剧本与提示词/标准提示词/第1集.txt",
                    "00_剧本与提示词/视频提示词/第1集.txt"):
            p = os.path.join(a.project, rel)
            if os.path.isfile(p) and p not in files:
                files.append(p)
    if not files:
        print("[ERROR] 没给稿子。用 --new <文件>，或 --project <项目目录>")
        return 2
    for p in files:
        if not os.path.isfile(p):
            print("[ERROR] 文件不存在：%s" % p)
            return 2

    asset_names, panel_names = None, None
    if a.asset_dir and os.path.isdir(a.asset_dir):
        asset_names = set(os.path.splitext(f)[0] for f in os.listdir(a.asset_dir)
                          if os.path.isfile(os.path.join(a.asset_dir, f)))
    if a.panel_dir and os.path.isdir(a.panel_dir):
        panel_names = set()
        for n in os.listdir(a.panel_dir):
            d = os.path.join(a.panel_dir, n)
            if os.path.isdir(d) and os.path.isfile(os.path.join(d, "panel.png")):
                panel_names.add(n)
            elif n.lower().endswith(".png"):
                panel_names.add(os.path.splitext(n)[0])

    voice_cards = load_voice_cards(a.voice_dir)
    if a.voice_dir and not voice_cards:
        print("⚠ --voice-dir 里没读到 音色-*.txt（%s）" % a.voice_dir)

    script_text = None
    if a.script:
        if not os.path.isfile(a.script):
            print("[ERROR] 剧本原文不存在：%s" % a.script)
            return 2
        script_text = open(a.script, encoding="utf-8-sig", errors="replace").read()
        print("台词对账基准：%s（%d 字）" % (a.script, len(script_text)))

    err, warn_all = [], []
    rows, all_new = [], []
    old_counter = None
    if a.old:
        if not os.path.isfile(a.old):
            print("[ERROR] 旧稿不存在：%s" % a.old)
            return 2
        _r, ob = read_blocks(a.old)
        old_counter = collections.Counter(
            m.group(2).strip() for b in ob for m in re.finditer(r"([^\s：:<>\n]{1,12})：\s*([^<>\n]+?)\s*<", b))

    for path in files:
        raw, blocks = read_blocks(path)
        print("=" * 68)
        print("稿子：%s" % path)
        if not blocks:
            print("  ✗ 一个 &&start…&&end 块都没读到")
            err.append("%s：没有代码块" % path)
            continue
        if raw.count("&&start") != raw.count("&&end"):
            err.append("&&start / &&end 数量不配对：%d / %d"
                       % (raw.count("&&start"), raw.count("&&end")))
        titles = [l for l in raw.split("\n") if TITLE.match(l)]
        if len(titles) != 1:
            err.append("一级标题应恰好 1 个（形如「第1集·《标题》」），实际 %d 个" % len(titles))

        gids = []
        for b in blocks:
            gid = (GROUP_ID.search(b).group(1) if GROUP_ID.search(b) else "?")
            gids.append(gid)
        dup = [k for k, v in collections.Counter(gids).items() if v > 1]
        if dup:
            err.append("组号重复：%s" % "、".join(dup))

        for b in blocks:
            local_err, local_warn = [], []
            info = check_group(
                b, asset_names, panel_names, old_counter,
                lambda m: local_err.append("[%s] %s" % (
                    (GROUP_ID.search(b).group(1) if GROUP_ID.search(b) else "?"), m)),
                lambda m: local_warn.append("[%s] %s" % (
                    (GROUP_ID.search(b).group(1) if GROUP_ID.search(b) else "?"), m)),
                lambda *_: None,
                voice_mode=a.voice_mode, voice_cards=voice_cards)
            if a.voice_dir and info["mode"] == "nopeak" and info["speakers"] and not voice_cards:
                local_err.append("说话角色缺音色卡或锚点串")
            err.extend(local_err)
            warn_all.extend(local_warn)
            rows.append(info)
            all_new.extend(info["dialogue"])

        print("  组 %d ｜ 模板 %s" % (len(blocks),
                                   "/".join(sorted(set(r["tpl"] for r in rows[-len(blocks):])))))

        current = rows[-len(blocks):]
        from dialogue import compare, compare_prompt, original
        try:
            if a.storyboard:
                compare_prompt(a.storyboard, current)
            if a.script:
                expected = original(a.script, a.index, a.silent)
                compare(expected, [(sp, text, r["gid"]) for r in current for sp, text in r["turns"]])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            err.append(str(exc))

    # ── J2 同一角色跨组锚点串必须一字不差
    seen = {}
    for r in rows:
        for sp, anchor in (r.get("anchors") or {}).items():
            seen.setdefault(sp, collections.OrderedDict()).setdefault(anchor, []).append(r["gid"])
    for sp, variants in seen.items():
        if len(variants) > 1:
            detail = "；".join("%s ×%d" % (k, len(v)) for k, v in variants.items())
            err.append("音色锚点跨组不一致（%s）：%s" % (sp, detail))

    # 台词逐字多重集
    if old_counter is not None:
        cn = collections.Counter(all_new)
        if old_counter != cn:
            for k in old_counter:
                if old_counter[k] != cn[k]:
                    err.append("台词不匹配（旧%dx / 新%dx）：%s" % (old_counter[k], cn[k], k))
            for k in cn:
                if k not in old_counter:
                    err.append("新出现台词：%s" % k)
        print("旧台词 %d 条 ｜ 新台词 %d 条" % (sum(old_counter.values()), sum(cn.values())))

    print("")
    print("%-14s %-6s %-5s %-5s %-4s %-4s %-7s %s"
          % ("组号", "模板", "时长", "台词", "字", "图", "通道", "发言"))
    for r in rows:
        print("%-14s %-6s %-5s %-5d %-4d %-4d %-7s %s"
              % (r["gid"], r["tpl"], r["dur"] if r["dur"] is not None else "-",
                 r["lines"], r["chars"], r["pn"],
                 r.get("mode", "-"), "/".join(r["speakers"]) or "—"))

    print("")
    if err:
        print("❌ BLOCK：%d 条结构错误：" % len(err))
        for e in err:
            print("   - %s" % e)
    else:
        print("✅ 结构门全部通过（PASS）")
    if warn_all:
        print("⚠️ 提醒 %d 条：" % len(warn_all))
        for w in warn_all:
            print("   - %s" % w)

    if a.json:
        output_path(a.json)
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"files": files, "groups": rows, "errors": err,
                       "warnings": warn_all}, f, ensure_ascii=False, indent=1)
        print("结果已存：%s" % a.json)

    if err:
        return 2
    if warn_all and a.strict:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
