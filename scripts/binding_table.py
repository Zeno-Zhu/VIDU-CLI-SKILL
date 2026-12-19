from __future__ import annotations

import hashlib
import re


HEADER = {
    "gid": ["组号", "组", "分镜组", "分镜组id", "group"],
    "shot": ["分镜", "镜号", "分镜号", "镜头id", "shot"],
    "dur": ["时长", "秒", "duration", "秒数"],
    "line": ["台词", "对白", "语音", "说话", "口播", "旁白"],
    "asset": ["出场资产", "资产", "素材", "参考", "引用"],
}
TYPE_ORDER = {"character": 0, "scene": 1, "prop": 2, "skill": 3}
TYPE_LABEL = {"character": "角色", "scene": "场景", "prop": "道具", "skill": "技能"}


def sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_table(path: str):
    raw = [l for l in open(path, encoding="utf-8-sig").read().splitlines() if l.strip()]
    if not raw:
        raise ValueError("分镜组表是空的")
    rows = [r.split("\t") for r in raw] if "\t" in raw[0] else [r.split(",") for r in raw]
    header = [h.strip() for h in rows[0]]
    low = [h.lower().replace(" ", "") for h in header]
    idx = {}
    for key, names in HEADER.items():
        for i, h in enumerate(low):
            if h in [n.lower().replace(" ", "") for n in names]:
                idx[key] = i
                break
    missing = [k for k in ("gid", "dur", "asset") if k not in idx]
    if missing:
        raise ValueError("表头缺列：%s\n实际表头：%s\n需要「组号 / 时长 / 出场资产」"
                         % ("/".join(missing), " | ".join(header)))
    return rows[1:], idx


def cell(row, idx, key):
    i = idx.get(key)
    return row[i].strip() if i is not None and i < len(row) else ""


def tokens(s: str):
    parts = re.split(r"[,，、;；\s]+", (s or "").strip())
    return [p for p in parts if p]


def split_state(tok: str):
    m = re.match(r"^(.+?)[：:](.+)$", tok)
    return (m.group(1).strip(), m.group(2).strip()) if m else (tok, "")


def speakers(line: str):
    out = []
    for seg in re.split(r"[；;\n]", line or ""):
        m = re.match(r"^\s*([^\s：:<>{}]{1,12})\s*[（(]?(?:VO|画外)?[)）]?\s*[：:]", seg)
        if m:
            out.append(m.group(1).strip())
    return out


def media_hashes(config, groups):
    """按组记录已绑定素材和同名声卡的内容，防止原路径悄悄换版。"""
    from pathlib import Path
    root = Path(config).resolve().parent
    cards = root / "00_剧本与提示词" / "_资产提示词"
    refs = set()
    for group in groups:
        for ref in group["pn"] + group.get("vm", []):
            if ref.get("type") == "skill":
                continue
            refs.add(root / ref["file"])
            if ref.get("type") == "character":
                refs.add(cards / ("音色-" + ref["name"] + ".txt"))
    out = {}
    for path in refs:
        dest = path.resolve()
        if not dest.is_relative_to(root):
            raise ValueError("绑定的素材路径超出项目目录")
        out[str(path.relative_to(root))] = sha(str(dest)) if dest.is_file() else None
    return out
