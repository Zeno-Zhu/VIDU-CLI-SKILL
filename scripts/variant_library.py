from __future__ import annotations

import hashlib
import json
import os
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LIB = os.path.join(ROOT, "assets", "电商-变量库.json")
LEDGER = os.path.abspath("骨架台账.json")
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
