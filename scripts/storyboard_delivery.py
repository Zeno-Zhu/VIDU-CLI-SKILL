#!/usr/bin/env python3
"""交表时 --seal 回执，接收时 --verify 同一回执。非零退出不得交付。"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

sys.dont_write_bytecode = True
from dialogue import compare, original, read_table
from storyboard_table import read_cells, build_shots
from channel_profile import load_config
from work_paths import output_path

SCRIPTS = Path(__file__).resolve().parent


def snapshot(args):
    files = {}
    for key in ("table", "script", "assets", "config", "changes", "index", "before"):
        path = getattr(args, key)
        if path:
            data = path.read_bytes()
            if not data.strip():
                raise ValueError(f"空文件 {path}")
            files[key] = {"path": str(path.resolve()), "sha256": hashlib.sha256(data).hexdigest()}
    return files


def verify_bound(receipt, table, assets, config):
    data = json.loads(Path(receipt).read_text(encoding="utf-8"))
    files = data["files"]
    for key, path in (("table", table), ("assets", assets), ("config", config)):
        if Path(files[key]["path"]) != Path(path).resolve():
            raise ValueError(f"{key} 与分镜回执指定路径不一致")
    if "script" not in files:
        raise ValueError("回执缺原稿")
    for key, item in files.items():
        if hashlib.sha256(Path(item["path"]).read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError(f"{key} 与签收版本不一致，禁止使用旧回执")

def check_notes(path, shots):
    text = path.read_text(encoding="utf-8-sig").strip()
    if text == "无改动":
        return set()
    listed = set()
    ids = {f"{s.group}/{s.name}" for s in shots}
    for line in text.splitlines():
        fields = re.fullmatch(r"- (\S+) (.+)", line.strip())
        if not fields or fields[1] not in ids:
            raise ValueError(f"清单位置不存在或格式不对：{line}")
        listed.add(fields[1])
        if re.search(r"警告|打分|评分|占比|密度|通过率|检查项|退出码|统计|[％%]|\d\s*/\s*\d|\d+\s*[组镜次处]|G\d+\b", fields[2]):
            raise ValueError("清单只写实际改动，检查记录和统计留在内部")

    return listed


def table_rows(path):
    rows, header, keys, *_ = read_cells(str(path))
    shots, _ = build_shots(rows, keys)
    data = {(s.group, s.name): row for s, row in zip(shots, rows)}
    if len(data) != len(rows):
        raise ValueError("修前表缺行或重号，不能自动对照，请核实修前原件")
    return header, data


def check_revision(args, listed):
    header, before = table_rows(args.before)
    new_header, after = table_rows(args.table)
    allowed = set(args.allow_group)
    if not allowed or not args.changes or header != new_header:
        raise ValueError("局部修表须给允许改动的组和清单，保持原表头")
    protected = lambda data: [(k, r) for k, r in data.items() if k[0] not in allowed]
    if protected(before) != protected(after):
        raise ValueError("改动超出指定范围，受保护组须逐字、按原序保留")
    changed = {g for g in allowed if [(k, r) for k, r in before.items() if k[0] == g] !=
                                    [(k, r) for k, r in after.items() if k[0] == g]}
    if changed != {name.split("/", 1)[0] for name in listed}:
        raise ValueError("清单与实际改动组不符，按终表位置同步清单")
    for name in listed:
        key = tuple(name.split("/", 1))
        if before.get(key) == after.get(key) and all(k in after for k in before if k[0] == key[0]):
            raise ValueError(f"清单指向未改镜头：{name}")


def gate(name, *args):
    proc = subprocess.run([sys.executable, "-B", SCRIPTS / name, *args],
                          capture_output=True, encoding="utf-8", errors="replace",
                          env={**os.environ, "PYTHONUTF8": "1"})
    if proc.returncode:
        raise ValueError(f"{name} 未通过\n{proc.stdout}{proc.stderr}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("table", "script", "assets", "config"):
        parser.add_argument("--" + field, type=Path, required=True)
    parser.add_argument("--changes", type=Path, help="改动清单，新制或修表必传")
    parser.add_argument("--before", type=Path, help="局部修订前的只读分镜表")
    parser.add_argument("--allow-group", action="append", default=[], help="允许修改的组号，可重复")
    parser.add_argument("--index", type=Path, help="经原文复核的对白索引")
    parser.add_argument("--silent", action="store_true", help="已确认整集无对白")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--seal", type=Path, help="写入新的交接回执")
    action.add_argument("--verify", type=Path, help="只读复验回执")
    a = parser.parse_args()
    inputs = snapshot(a)
    if a.verify:
        receipt = json.loads(a.verify.read_text(encoding="utf-8"))
        if receipt.get("files") != inputs:
            raise ValueError("原稿、终表、清单或依赖已变，退回同一成员重新交接")
    load_config(str(a.config))
    if not json.loads(a.assets.read_text(encoding="utf-8")).get("assets"):
        raise ValueError("资产清单为空")
    shots, groups = read_table(a.table)
    compare(original(a.script, a.index, a.silent), [turn for group in groups.values() for turn in group])
    listed = check_notes(a.changes, shots) if a.changes else set()
    if a.before:
        check_revision(a, listed)
    elif a.allow_group:
        raise ValueError("修订范围需与 --before 一同提供")
    gate("storyboard_check.py", a.table, "--config", a.config, "--assets", a.assets, "--require-assets")
    gate("shot_language_check.py", a.table)
    if snapshot(a) != inputs:
        raise ValueError("核对期间文件有变化，请等待成员写完后复验")
    seconds = sum(Decimal(str(s.dur)) for s in shots)
    result = dict(files=inputs, groups=len(groups), shots=len(shots), total_seconds=float(seconds))
    if a.before:
        result["allow_group"] = sorted(set(a.allow_group))
    if a.verify:
        if receipt != result:
            raise ValueError("回执统计与终表不一致")
    else:
        dest = output_path(a.seal)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("x", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"{len(groups)} 组 / {len(shots)} 镜 / {seconds} 秒")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        print(f"[BLOCK] {e}", file=sys.stderr)
        sys.exit(2)
