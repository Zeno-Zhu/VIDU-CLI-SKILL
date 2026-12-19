"""本集原文、分镜与成稿共用的逐字回对。仅忽略排版，不丢标点。"""
import json
import re
from itertools import zip_longest
from pathlib import Path

from storyboard_table import read_cells, build_shots

SPEECH = re.compile(r"^([^\s：:【】△●#|，。？！]{1,24})\s*[：:]\s*(.+)$")
META = {"片名", "标题", "剧名", "场景", "地点", "时间", "场次", "人物", "出场人物",
        "画面", "动作", "转场", "时长", "音效", "道具", "环境", "镜头", "集数"}


def speech(value):
    s = re.sub(r"^(?:[-*>#]+\s+)+", "", value.strip())
    if s.startswith("**") and s.endswith("**") and s.count("**") == 2:
        s = s[2:-2]
    match = SPEECH.fullmatch(s)
    if not match:
        return None
    speaker, text = match.groups()
    if speaker.startswith("**") and not speaker.endswith("**") and text.startswith("**"):
        text = text[2:].lstrip()
    speaker = speaker.strip("*")
    if speaker in META or re.fullmatch(r"(?:第[一二三四五六七八九十百\d]+[集场]|\d+[-－.]\d+)", speaker):
        return None
    return speaker, text


def original(path, index=None, silent=False):
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    if not any(x.strip() for x in lines):
        raise ValueError("本集剧本为空")
    direct = {i: pair for i, s in enumerate(lines, 1) if (pair := speech(s))}
    # 标准台词保留整行。叙述体的明显引语不能因为同段有标准台词就漏过。
    quoted = {}
    for n, raw in enumerate(lines, 1):
        if n not in direct:
            parts = re.findall(r'(?:说|喊|问|答|道|叫|嚷|吼|念|回|笑|低语|回应|回答)(?:着|道)?[，,:：\s]*[“「"]([^”」"]+)[”」"]', raw)
            if parts:
                quoted[n] = parts
    if quoted and not index:
        raise ValueError(f"第 {min(quoted)} 行有引语，请逐行核全后提供对白索引")
    if index:
        rows = json.loads(Path(index).read_text(encoding="utf-8-sig"))
        if not isinstance(rows, list):
            raise ValueError("对白索引应为数组")
        selected = {}
        prev = cursor = 0
        for row in rows:
            n, sp, text = row["line"], row["speaker"], row["text"]
            if type(n) is not int or not 1 <= n <= len(lines) or n < prev:
                raise ValueError("对白索引行号越界或倒序")
            if not all(isinstance(v, str) and v.strip() for v in (sp, text)):
                raise ValueError(f"第 {n} 行索引缺少发言人或台词")
            raw = lines[n - 1]
            start = raw.find(sp, cursor if n == prev else 0)
            pos = raw.find(text, start + len(sp))
            if start < 0 or pos < 0:
                raise ValueError(f"第 {n} 行发言人、原话或先后顺序与原文不符")
            prev, cursor = n, pos + len(text)
            selected.setdefault(n, []).append((sp, text))
        for n, pair in direct.items():
            if selected.get(n) != [pair]:
                raise ValueError(f"索引遗漏或改变第 {n} 行台词")
        for n, phrases in quoted.items():
            turns = iter(t for _, t in selected.get(n, []))
            if not all(t in turns for t in phrases):
                raise ValueError(f"索引遗漏或改变第 {n} 行引语")
        direct = selected
    else:
        direct = {n: [pair] for n, pair in direct.items()}
    if not direct and not silent:
        raise ValueError("未识别到原文台词，请按原文核对白索引。确无对白才用 --silent")
    if direct and silent:
        raise ValueError("剧本含台词，不可跳过核对")
    return [(sp, text, f"原文第 {n} 行") for n, turns in direct.items() for sp, text in turns]


def read_table(path):
    rows, _, keys, _, summary, timed = read_cells(str(path))
    if summary or not timed or not {"台词", "站位", "资产"} <= keys.keys():
        raise ValueError("交接需要含时长、台词、站位、出场资产的逐镜表")
    shots, notes = build_shots(rows, keys)
    if not shots or len(shots) != len(rows):
        raise ValueError(f"分镜不可为空或跳行：{notes[:2]}")
    ids = set()
    grouped = {}
    for shot in shots:
        place = f"{shot.group}/{shot.name}"
        if place in ids or (shot.group in grouped and next(reversed(grouped)) != shot.group):
            raise ValueError(f"{place} 组号不连续或镜号重复")
        if not shot.block or not shot.assets or not shot.dur or re.search(r"\bpn\d+", shot.assets, re.I):
            raise ValueError(f"{place} 站位、时长或出场资产无效")
        ids.add(place)
        group = grouped.setdefault(shot.group, [])
        if shot.line in ("", "-", "—", "无"):
            continue
        for line in re.split(r"[；;]\s*(?=[^\s：:；;]{1,12}[：:])", shot.line):
            pair = speech(line)
            if not pair:
                raise ValueError(f"{place} 台词需写发言人和原话")
            group.append((*pair, place))
    return shots, grouped


def characters(turns):
    for sp, text, loc in turns:
        for char in text:
            yield (sp, char), loc


def compare(expected, actual):
    """同一说话人可跨镜拆句。重复台词按出现次数消费。"""
    end = (None, "结束")
    for (left, ref), (right, pos) in zip_longest(characters(expected), characters(actual), fillvalue=end):
        if left != right:
            raise ValueError(f"台词不一致：{ref} {left}，{pos} {right}。查漏句、增改、归属和顺序")


def compare_prompt(path, rows):
    _, grouped = read_table(path)
    ids = [re.sub(r"_(自己人B?|标准|H3|B|C)$", "", row["gid"]) for row in rows]
    if list(grouped) != ids:
        raise ValueError("提示词组号、顺序或组数与终表不符")
    for gid, row in zip(ids, rows):
        compare(grouped[gid], [(sp, text, gid) for sp, text in row["turns"]])
