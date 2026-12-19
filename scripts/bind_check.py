#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""四方对账（L3 硬门）：分镜组表 / 绑定表 / 提示词 / 作业单。

    python scripts/bind_check.py \
      --bind "…/EP01_资产绑定.json" \
      --prompt "…/EP01_提示词_自己人.txt" \
      --jobs "…/EP01_jobs.json" \
      --assets "…/资产清单.json" --strict

按组检查冻结来源、pn / vm 名称、位置、文件路径与实际提交正文。
退出码：0 PASS｜2 BLOCK｜1 仅 --strict 下告警也算失败
"""
from __future__ import annotations

import argparse
from pathlib import Path
import json
import os
import re
import sys
sys.dont_write_bytecode = True

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from binding_table import sha
from bind_assets import build_groups
from channel_profile import load_config


def same_path(left, right):
    return bool(left and right) and Path(left).resolve() == Path(right).resolve()

def strip_suffix(gid: str) -> str:
    return re.sub(r"_(自己人B?|标准|H3|B|C)$", "", gid.strip())


def prompt_blocks(text: str):
    out = {}
    for b in re.findall(r"&&start(.*?)&&end", text, re.S):
        m = re.search(r"分镜组ID[:：]\s*([^\s\n]+)", b)
        if not m:
            continue
        gid = strip_suffix(m.group(1))
        pn = [(int(n), nm.strip()) for n, nm in re.findall(r"pn(\d+),\s*([^=@，,\n]+)\s*=\s*@", b)]
        vm = [(int(n), nm.strip()) for n, nm in re.findall(r"vm(\d+),\s*([^=@，,\n]+)\s*=\s*@", b)]
        out[gid] = {"pn": pn, "vm": vm, "body": b}
    return out


def fmt(seq):
    return " ".join("%d:%s" % (n, nm) for n, nm in seq) or "（空）"


def main() -> int:
    ap = argparse.ArgumentParser(description="表 / 绑定 / 提示词 / 作业单 四方对账")
    ap.add_argument("--bind", required=True)
    ap.add_argument("--prompt", default="")
    ap.add_argument("--jobs", default="")
    ap.add_argument("--assets", default="")
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args()

    if not os.path.isfile(a.bind):
        print("[BLOCK] 找不到绑定表：%s" % a.bind)
        return 2
    bind = json.load(open(a.bind, encoding="utf-8"))
    groups = {g["gid"]: g for g in bind.get("groups", [])}
    errs, warns = [], []

    if not groups or len(groups) != len(bind["groups"]):
        errs.append("绑定表为空或组号重复")
    for gid, group in groups.items():
        for field in ("pn", "vm"):
            nums = [p["n"] for p in group.get(field, [])]
            if nums != list(range(1, len(nums)+1)):
                errs.append(f"{gid} {field} 编号不连续")
    # hash
    src = bind.get("source") or {}
    if src:
        for key in ("storyboard", "assets", "config", "receipt"):
            if key == "receipt" and key not in src:
                continue
            path = src.get(key)
            if not path or not os.path.isfile(path):
                errs.append(f"冻结来源不存在：{key}")
            elif (key != "config" or "config_sha256" in src) and sha(path) != src.get(key+"_sha256"):
                errs.append(f"冻结来源已变化：{key}")
        if a.assets and not same_path(src.get("assets"), a.assets):
            errs.append("指定清单与冻结来源不一致")
        if a.strict and not errs:
            try:
                expected, _ = build_groups(src["storyboard"], src["assets"], bind["episode"],
                                           load_config(src["config"]))
                from binding_table import media_hashes
                if "media_sha256" in src and media_hashes(src["config"], expected) != src["media_sha256"]:
                    errs.append("参考素材或音色卡内容已变，请重新核定和冻结")
                if expected != bind["groups"]:
                    errs.append("按原表和清单重算的资产、状态、路径或顺序与绑定不符")
            except (OSError, ValueError, KeyError, TypeError) as exc:
                errs.append(f"无法按原表重算绑定：{exc}")
        if "receipt" in src:
            from storyboard_delivery import verify_bound
            try:
                verify_bound(src["receipt"], src["storyboard"], src["assets"], src["config"])
            except (OSError, ValueError, KeyError, TypeError) as exc:
                errs.append(f"分镜交接失效：{exc}")
    elif a.strict:
        errs.append("缺冻结来源，请用 --freeze 重新绑定")
    project = os.path.dirname(src.get("config") or "")

    # 资产状态 + 文件
    if a.assets:
        if not os.path.isfile(a.assets):
            errs.append("找不到资产清单：%s" % a.assets)
        else:
            inv = {x["id"]: x for x in json.load(open(a.assets, encoding="utf-8")).get("assets", [])}
            project = project or os.path.dirname(os.path.dirname(os.path.abspath(a.assets)))
            for g in groups.values():
                for p in g.get("pn", []):
                    it = inv.get(p["id"])
                    if not it:
                        errs.append("组 %s：pn%d 的 id %s 不在资产清单" % (g["gid"], p["n"], p["id"]))
                        continue
                    if it.get("status") not in ("final", "builtin"):
                        errs.append("组 %s：pn%d「%s」状态是 %s，不是 final"
                                    % (g["gid"], p["n"], p["name"], it.get("status")))
                    if it.get("name") != p["name"]:
                        errs.append(f"清单与绑定名不同：{p['name']}")
                    fp = p.get("file", "")
                    if fp and it.get("type") != "skill":
                        full = os.path.join(project, fp)
                        if not os.path.isfile(full) or os.path.getsize(full) < 1024:
                            errs.append("组 %s：pn%d 文件不存在或 <1KB：%s" % (g["gid"], p["n"], full))

    blocks = {}
    # 提示词
    if a.prompt:
        if not os.path.isfile(a.prompt):
            errs.append("找不到提示词：%s" % a.prompt)
        else:
            text = Path(a.prompt).read_text(encoding="utf-8")
            blocks = prompt_blocks(text)
            if list(blocks) != list(groups) or text.count("&&start") != len(blocks):
                errs.append("提示词组数、顺序或编号与绑定不一致")
            for gid, g in groups.items():
                if gid not in blocks:
                    errs.append("提示词缺组：%s" % gid)
                    continue
                want = [(p["n"], p["name"]) for p in g.get("pn", [])]
                got = blocks[gid]["pn"]
                if want != got:
                    errs.append("组 %s pn 顺序不一致\n    绑定：%s\n    提示词：%s"
                                % (gid, fmt(want), fmt(got)))
                wvm = [(v["n"], v["name"]) for v in g.get("vm", [])]
                gvm = blocks[gid]["vm"]
                if wvm != gvm:
                    errs.append("组 %s vm 顺序不一致\n    绑定：%s\n    提示词：%s"
                                % (gid, fmt(wvm), fmt(gvm)))
            for gid in blocks:
                if gid not in groups:
                    warns.append("提示词有绑定表里没有的组：%s" % gid)

    # 作业单
    if a.jobs:
        if not os.path.isfile(a.jobs):
            errs.append("找不到作业单：%s" % a.jobs)
        else:
            j = json.load(open(a.jobs, encoding="utf-8"))
            source = j.get("source", {})
            if a.strict and not errs:
                prof = load_config(src["config"])
                if j.get("channel") != prof["channel"]:
                    errs.append("作业单渠道与项目配置不符")
                for row in j.get("jobs", []):
                    if any(row.get(k) != prof[v] for k, v in (
                            ("executor", "executor"), ("ratio", "aspect"),
                            ("resolution", "resolution"), ("model", "label"))):
                        errs.append("作业单执行器、画幅、分辨率或模型与配置不符")
            for key, path in (("bind", a.bind), ("prompt", a.prompt)):
                if path and source and (not same_path(path, source.get(key)) or
                        (key + "_sha256" in source and (not os.path.isfile(path) or sha(path) != source[key + "_sha256"]))):
                    errs.append(f"作业单来源已变化：{key}，请重新生成")
            jobs = {strip_suffix(x.get("id", "")): x for x in j.get("jobs", [])}
            if list(jobs) != list(groups) or len(jobs) != len(j["jobs"]):
                errs.append("作业单缺组、多组、重号或顺序不一致")
            for gid, g in groups.items():
                if gid not in jobs:
                    errs.append("作业单缺组：%s" % gid)
                    continue
                job = jobs[gid]
                if a.strict and job.get("src_id") != gid:
                    errs.append(f"组 {gid} 作业单原始组号不符")
                if gid in blocks and job.get("prompt") != blocks[gid]["body"].strip():
                    errs.append(f"组 {gid} 作业单正文不是已核终稿")
                if job.get("duration") != g.get("duration"):
                    errs.append(f"组 {gid} 作业单时长不一致")
                for field, media in (("pn", "images"), ("vm", "audios")):
                    for item, actual in zip(g.get(field, []), job.get(media, [])):
                        expected = Path(project) / item["file"]
                        if item.get("type") == "skill":
                            root = Path(__file__).resolve().parents[1] / "assets" / "常用符"
                            expected = root / (item["name"] + ".png")
                            if not expected.is_file():
                                expected = root / item["name"] / "panel.png"
                        if not same_path(expected, actual.get("path")) or not expected.is_file():
                            errs.append(f"组 {gid} {media}[{item['n']-1}] 路径与绑定不符或缺文件")
                want = [p["name"] for p in g.get("pn", [])]
                got = [x.get("name") for x in jobs[gid].get("images", [])]
                if want != got:
                    errs.append("组 %s images 顺序不一致\n    绑定：%s\n    作业单：%s"
                                % (gid, " ".join(want) or "（空）", " ".join([str(x) for x in got])))
                wvm = [v["name"] for v in g.get("vm", [])]
                gvm = [x.get("name") for x in jobs[gid].get("audios", [])]
                if wvm != gvm:
                    errs.append("组 %s audios 顺序不一致\n    绑定：%s\n    作业单：%s"
                                % (gid, " ".join(wvm) or "（空）", " ".join([str(x) for x in gvm])))

    for w in warns:
        print("[WARN] " + w)
    for e in errs:
        print("[BLOCK] " + e)
    if not errs:
        print(("[PASS] %d 组｜" + ("pn/vm 四方一致，差异 0" if a.jobs and a.prompt and a.assets else "已核提供项") + "%s") % (len(groups), "（有告警）" if warns else ""))
        return 1 if (a.strict and warns) else 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
