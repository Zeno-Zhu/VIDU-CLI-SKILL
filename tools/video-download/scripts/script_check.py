#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# (c) manju-vidu-workflow · MJVID:c5fd59fb76 · 溯源标记，请保留
"""剧本质检：按正式剧本的硬结构逐行校验，可选与转写原文做台词回对。

硬结构（唯一标准）：
    第X集·集名
    X-X：[日/夜] 场景名称 内/外
    人物：角色A、角色B
    △动作
    角色A（括注）：台词

用法：
    python scripts/script_check.py <剧本.md> [--asr <_剧本全文.txt>] [--json]

退出码：0 通过（可带 WARN）｜1 有 ERROR｜2 参数错或读不到文件。
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys

EP_RE = re.compile(r"^#{0,6}\s*第\s*([0-9一二三四五六七八九十]+)\s*集\s*[·•.\-—]\s*(.+?)\s*$")
SCENE_RE = re.compile(
    r"^(\d+)\s*-\s*(\d+)\s*[：:]\s*[\[【]?\s*(日|夜|黄昏|清晨|傍晚|白天|凌晨)\s*[\]】]?\s*(.+?)\s*(内|外)\s*$")
CAST_RE = re.compile(r"^人物\s*[：:]\s*(.+?)\s*$")
LINE_RE = re.compile(r"^([^：:]{1,12}?)\s*(（[^）]*）)?\s*[：:]\s*(.+?)\s*$")

CAMERA_WORDS = ("特写", "推近", "推镜", "推拉", "拉远", "摇镜", "切至", "景别",
                "BGM", "花字", "慢镜头", "升格", "降格", "空镜", "分屏", "叠化", "闪白", "字幕特效")
NAME_PUNCT = set("，。？！、；：△#·")
SKIP_PREFIX = ("#", ">", "|", "-", "*", "_", "`", "====", "![")


def clean(t):
    return re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", "", t)


def body_range(lines):
    """圈定正文：从第一个集头，到其后第一个二级标题或文件尾。"""
    eps = [i for i, l in enumerate(lines) if EP_RE.match(l.strip())]
    if not eps:
        return None, None
    start = eps[0]
    end = len(lines)
    for i in range(eps[-1] + 1, len(lines)):
        if re.match(r"^##\s", lines[i].strip()):
            end = i
            break
    return start, end


def check(path, asr_path=None):
    errs, warns = [], []
    raw = open(path, encoding="utf-8-sig").read().replace("\r\n", "\n")
    lines = raw.split("\n")

    start, end = body_range(lines)
    if start is None:
        return {"ok": False, "errors": [{"line": 0, "msg": "没有找到集头（第N集·集名）"}],
                "warnings": [], "stats": {}}
    body = [(i + 1, lines[i]) for i in range(start, end)]

    episodes, dialogues, cur_ep, cur_scene = [], [], None, None
    scene_actions, scene_cast, expect_cast = 0, False, False

    for ln, text in body:
        s = text.strip()
        if not s:
            continue
        if s.startswith("---"):
            continue

        m = EP_RE.match(s)
        if m:
            cur_ep = {"no": m.group(1), "name": m.group(2), "line": ln, "scenes": 0, "chars": 0}
            episodes.append(cur_ep)
            cur_scene, expect_cast = None, False
            if not m.group(2).strip():
                errs.append({"line": ln, "msg": "集头缺集名（应为「第1集·集名」）"})
            continue

        m = SCENE_RE.match(s)
        if m:
            if cur_ep is None:
                errs.append({"line": ln, "msg": "场次出现在任何集头之前"})
            if cur_scene and not scene_actions:
                errs.append({"line": cur_scene["line"], "msg": f"场次 {cur_scene['id']} 没有 △ 动作行"})
            if cur_scene and not scene_cast:
                errs.append({"line": cur_scene["line"], "msg": f"场次 {cur_scene['id']} 缺人物栏"})
            cur_scene = {"id": f"{m.group(1)}-{m.group(2)}", "line": ln,
                         "ep": int(m.group(1)), "no": int(m.group(2))}
            if cur_ep:
                cur_ep["scenes"] += 1
            if m.group(1) != str(len(episodes)):
                warns.append({"line": ln, "msg": f"场次编号 {m.group(1)} 与该集实际序号 {len(episodes)} 不一致"})
            scene_actions, scene_cast, expect_cast = 0, False, True
            continue

        m = CAST_RE.match(s)
        if m:
            if cur_scene is None:
                errs.append({"line": ln, "msg": "人物栏不在任何场次里"})
            scene_cast = True
            expect_cast = False
            if not m.group(1).strip("、， "):
                errs.append({"line": ln, "msg": "人物栏是空的"})
            continue

        if expect_cast:
            errs.append({"line": ln, "msg": "场次行之后应紧跟「人物：」", "text": s[:30]})
            expect_cast = False

        if s.startswith("△"):
            scene_actions += 1
            if len(s) <= 1:
                errs.append({"line": ln, "msg": "空的 △ 行"})
            continue

        m = LINE_RE.match(s)
        if m:
            name, _, text_ = m.group(1).strip(), m.group(2), m.group(3).strip()
            if re.fullmatch(r"\d+\s*-\s*\d+", name):
                errs.append({"line": ln, "msg": "场次行格式不对：应为「X-X：[日/夜] 地点 内/外」，"
                                                "时段只能是 日/夜/黄昏/清晨，且行尾必须是 内 或 外", "text": s[:40]})
                continue
            if any(c in NAME_PUNCT for c in name) or re.search(r"[0-9]", name):
                errs.append({"line": ln, "msg": f"角色名不规范：{name}"})
            if not text_:
                errs.append({"line": ln, "msg": "对白台词为空"})
            dialogues.append({"line": ln, "who": name, "text": text_})
            if cur_ep:
                cur_ep["chars"] += len(text_)
            continue

        if s.startswith(SKIP_PREFIX):
            continue
        errs.append({"line": ln, "msg": "裸写行：既不是集头/场次/人物/动作/对白", "text": s[:40]})

    if cur_scene and not scene_actions:
        errs.append({"line": cur_scene["line"], "msg": f"场次 {cur_scene['id']} 没有 △ 动作行"})

    # C6 镜头语言
    for ln, text in body:
        for w in CAMERA_WORDS:
            if w in text:
                errs.append({"line": ln, "msg": f"出现镜头语言词「{w}」，剧本里不写运镜/景别/BGM"})

    # C10 场号连续
    seq = {}
    for ln, text in body:
        m = SCENE_RE.match(text.strip())
        if m:
            seq.setdefault(int(m.group(1)), []).append(int(m.group(2)))
    for epno, nos in seq.items():
        if nos != list(range(1, len(nos) + 1)):
            warns.append({"line": 0, "msg": f"第{epno}集场号不连续：{nos}"})

    # C9 时长估算（短剧语速按 4.0 字/秒；仅作参考，超 150s 才提示）
    for ep in episodes:
        est = round(ep["chars"] / 4.0, 1)
        ep["est_sec"] = est
        if est > 150:
            warns.append({"line": ep["line"], "msg": f"第{ep['no']}集台词估算 {est}s，明显超长，考虑拆集"})
        elif est < 30:
            warns.append({"line": ep["line"], "msg": f"第{ep['no']}集台词估算 {est}s，偏短"})

    # C8 台词回对：看「原文被覆盖了多少」（recall），不惩罚剧本里声明的增量
    recall = precision = None
    missing = []
    if asr_path:
        if not os.path.isfile(asr_path):
            errs.append({"line": 0, "msg": f"读不到转写原文：{asr_path}"})
        else:
            asr_raw = open(asr_path, encoding="utf-8-sig").read()
            timed = [l.split("] ", 1)[1] for l in asr_raw.splitlines() if re.match(r"^\[\d", l)]
            asr_text = "\n".join(timed) if timed else asr_raw
            a, d = clean(asr_text), clean("".join(x["text"] for x in dialogues))
            if a and d:
                sm = difflib.SequenceMatcher(None, a, d, autojunk=False)
                match = sum(b.size for b in sm.get_matching_blocks())
                recall, precision = round(match / len(a), 3), round(match / len(d), 3)
                for tag, i1, i2, j1, j2 in sm.get_opcodes():
                    if tag in ("delete", "replace") and (i2 - i1) >= 3:
                        missing.append({"asr": a[i1:i2], "script": d[j1:j2]})
                if recall < 0.92:
                    errs.append({"line": 0, "msg": f"原文覆盖率 {recall}，低于 0.92（有台词漏掉或被改）"})
                if precision < 0.95:
                    warns.append({"line": 0, "msg": f"剧本里有 {round((1 - precision) * 100, 1)}% 的文字在原文中找不到，"
                                                    f"确认是声明的增补（如 CTA）还是改错"})

    stats = {
        "episodes": len(episodes),
        "scenes": sum(e["scenes"] for e in episodes),
        "dialogues": len(dialogues),
        "dialogue_chars": sum(len(x["text"]) for x in dialogues),
        "recall": recall,
        "precision": precision,
        "episode_detail": [{"no": e["no"], "name": e["name"], "scenes": e["scenes"],
                            "chars": e["chars"], "est_sec": e["est_sec"]} for e in episodes],
        "unmatched": missing[:10],
    }
    return {"ok": not errs, "errors": errs, "warnings": warns, "stats": stats}


def main():
    ap = argparse.ArgumentParser(description="剧本硬结构校验")
    ap.add_argument("script", help="剧本 md 或目录（目录则取 剧本.md）")
    ap.add_argument("--asr", help="转写原文，做台词回对")
    ap.add_argument("--json", action="store_true", help="只输出 JSON")
    args = ap.parse_args()

    path = args.script
    if os.path.isdir(path):
        cand = os.path.join(path, "剧本.md")
        path = cand if os.path.exists(cand) else path
    if not os.path.isfile(path):
        print(json.dumps({"ok": False, "errors": [{"line": 0, "msg": f"读不到剧本：{path}"}]},
                         ensure_ascii=False, indent=2))
        return 2

    res = check(path, args.asr)
    res["file"] = os.path.abspath(path)

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        st = res["stats"]
        print(f"剧本：{res['file']}")
        for e in st.get("episode_detail", []):
            print(f"  第{e['no']}集·{e['name']}  {e['scenes']} 场 · {e['chars']} 字 · 约 {e['est_sec']}s")
        print(f"合计：{st.get('episodes', 0)} 集 / {st.get('scenes', 0)} 场 / "
              f"{st.get('dialogues', 0)} 条对白 / {st.get('dialogue_chars', 0)} 字")
        if st.get("recall") is not None:
            print(f"台词回对：原文覆盖率 {st['recall']}（阈值 0.92）｜剧本精度 {st['precision']}")
            for u in st.get("unmatched", []):
                print(f"  · 原文「{u['asr']}」→ 剧本「{u['script'] or '（缺）'}」")
        print("---")
        for e in res["errors"]:
            print(f"ERROR 行{e['line']:>4}：{e['msg']}" + (f"｜{e.get('text', '')}" if e.get("text") else ""))
        for w in res["warnings"]:
            print(f"WARN  行{w['line']:>4}：{w['msg']}")
        print("---")
        print("结论：" + ("通过" if res["ok"] else f"未通过（{len(res['errors'])} 个 ERROR）"))

    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
