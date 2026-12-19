from __future__ import annotations

import re
import sys


HEADER_ALIAS = {
    "组号": ["组号", "组", "分镜组", "分镜组id", "group", "组id"],
    "分镜": ["分镜", "镜号", "分镜号", "镜头id", "shot", "镜", "shotid"],
    "时长": ["时长", "秒", "duration", "时长(s)", "时长（s）", "秒数"],
    "景别": ["景别", "大小", "shot_size", "镜别大小"],
    "角度": ["角度", "机位", "机位角度", "视角", "拍摄角度", "方位", "机位/角度"],
    "运镜": ["运镜", "镜头运动", "摄影机运动", "摄像机运动", "运镜路径"],
    "功能": ["功能", "类型", "镜别", "用途"],
    "内容": ["内容", "画面", "画面内容", "描述", "剧情", "画面与表演"],
    "台词": ["台词", "对白", "语音", "说话", "口播", "旁白"],
    "资产": ["出场资产", "资产", "素材", "参考", "引用"],
    "站位": ["站位", "走位", "调度", "人物位置", "blocking"],
    "落点": ["视觉落点", "落点"],
    "锚点": ["原剧本锚点", "锚点", "剧本锚点"],
    "状态": ["状态变化", "状态"],
}

FUNC_MAP = {
    "叙事": "叙事", "动作": "叙事", "情节": "叙事", "事件": "叙事",
    "对白": "对白", "台词": "对白", "对话": "对白",
    "反应": "反应", "表情": "反应", "微表情": "反应",
    "空镜": "空镜", "环境": "空镜", "环境镜": "空镜", "景物": "空镜", "大全景空镜": "空镜",
    "氛围": "氛围", "情绪": "氛围", "纯情绪": "氛围", "抒情": "氛围", "表演": "氛围",
    "转场": "转场", "过渡": "转场",
}

SIZE_ORDER = ["大远景", "远景", "全景", "中全景", "中景", "中近景", "近景", "特写", "大特写"]
SIZE_ALIAS = {"拉开": "全景", "全身": "全景", "过肩": "中近景", "半身": "中景",
              "脸部": "特写", "细节": "特写", "局部": "特写", "双人中景": "中景"}

CJK = re.compile(r"[\u4e00-\u9fff]")
SHOT_ID = re.compile(r"^(\d+)_(\d+)_(\d+)$")

MOVE_RULES = [
    ("微推", ["微推", "轻推", "缓推", "slow push"]),
    ("固定", ["机位固定", "固定", "静止", "不动", "static", "locked", "fixed"]),
    ("手持", ["手持", "handheld"]),
    ("环绕", ["环绕", "绕拍", "orbit"]),
    ("升降", ["升降", "升起", "下降", "crane", "俯仰", "tilt"]),
    ("推", ["推", "push", "zoom in"]),
    ("拉", ["拉", "pull", "zoom out"]),
    ("跟", ["跟", "follow", "tracking"]),
    ("移", ["平移", "横移", "移", "track", "dolly"]),
    ("摇", ["摇", "pan"]),
]


def norm_move(raw):
    s = (raw or "").strip().replace(" ", "").lower()
    if not s:
        return ""
    for canon, keys in MOVE_RULES:
        for k in keys:
            if k in s:
                return canon
    return (raw or "").strip()


class Shot(object):
    def __init__(self, group, name, dur, size, angle, func, content, line, assets, row,
                 move=None, block=""):
        self.group = group
        self.name = name
        self.dur = dur
        self.size = size
        self.angle = angle
        self.func = func
        self.content = content
        self.line = line
        self.assets = assets
        self.row = row
        self.move = move
        self.block = block


def to_float(v):
    if v is None:
        return None
    s = re.sub(r"[^\d.]", "", str(v).strip())
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def norm_func(raw, line, assets):
    if raw:
        k = str(raw).strip().replace(" ", "")
        if k in FUNC_MAP:
            return FUNC_MAP[k], None
        for key, val in FUNC_MAP.items():
            if key in k:
                return val, None
        return "叙事", "未知功能「%s」，按叙事处理" % raw
    if line and line.strip() and line.strip() not in ("-", "—", "无"):
        return "对白", None
    if assets is not None and not assets.strip():
        return "空镜", None
    return "叙事", None


def norm_size(raw):
    s = (raw or "").strip().replace(" ", "")
    if not s:
        return ""
    for k in SIZE_ORDER:
        if k in s:
            return k
    for k, v in SIZE_ALIAS.items():
        if k in s:
            return v
    return s


def read_cells(path):
    raw = open(path, encoding="utf-8-sig").read().splitlines()
    lines = [l for l in raw if l.strip()]
    if not lines:
        raise ValueError("文件是空的")

    if "\t" in lines[0]:
        mode, cells = "tsv", [l.split("\t") for l in lines]
    elif lines[0].strip().startswith("|"):
        mode, cells = "md", []
        for l in lines:
            s = l.strip()
            if not s.startswith("|"):
                continue
            parts = [c.strip() for c in s.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c or "") for c in parts):
                continue
            cells.append(parts)
    else:
        mode, cells = "csv", [[c.strip() for c in l.split(",")] for l in lines]

    header = [h.strip() for h in cells[0]]
    low = [h.lower().replace(" ", "") for h in header]
    idx = {}
    for key, names in HEADER_ALIAS.items():
        for i, h in enumerate(low):
            if h in [n.lower().replace(" ", "") for n in names]:
                idx[key] = i
                break

    group_only = ("分镜" not in idx) and ("组号" in idx) and ("时长" in idx)
    has_dur = "时长" in idx

    if group_only:
        return cells[1:], header, idx, mode, True, True

    if "分镜" not in idx:
        raise ValueError(
            "表头缺列：分镜\n表头实际是：%s\n"
            "期望三种之一：\n"
            "  ① 组号 分镜 时长 景别 角度 运镜 功能 内容 台词\n"
            "  ② 镜头ID 剧本单元 画面与表演 景别 机位角度 运镜路径 视觉落点 状态变化\n"
            "  ③ 分镜组ID 时长 原剧本锚点"
            % " | ".join(header))
    if "组号" not in idx and not SHOT_ID.match((cells[1][idx["分镜"]] if len(cells) > 1 else "").strip()):
        raise ValueError("表头既没有「组号」，分镜号也不是 1_1_3 这种格式，无法归组：%s"
                         % " | ".join(header))
    if not has_dur:
        print("· 这张表没有「时长」列（典型：5.3 八列镜头规划）⇒ 时长类检查跳过；"
              "要查时长请配 --groups 指向 5.1 三列表", file=sys.stderr)
    return cells[1:], header, idx, mode, False, has_dur


def build_shots(rows, idx):
    shots, notes = [], []
    has_move = "运镜" in idx
    has_group = "组号" in idx
    for n, cells in enumerate(rows, start=2):
        def get(k):
            i = idx.get(k)
            return cells[i].strip() if i is not None and i < len(cells) else ""

        name = get("分镜")
        g = get("组号")
        if not g and SHOT_ID.match(name):
            m = SHOT_ID.match(name)
            g = "%s_%s" % (m.group(1), m.group(2))
        dur = to_float(get("时长")) if "时长" in idx else None
        if not g and not name:
            continue
        if not g or not name:
            notes.append("第 %d 行缺组号或分镜号，已跳过" % n)
            continue
        if "时长" in idx and dur is None:
            notes.append("第 %d 行缺时长，已跳过" % n)
            continue
        line = get("台词")
        assets = get("资产") if "资产" in idx else None
        func, note = norm_func(get("功能"), line, assets)
        if note:
            notes.append("第 %d 行：%s" % (n, note))
        shots.append(Shot(g, name, dur, norm_size(get("景别")), get("角度"),
                          func, get("内容"), line, assets, n,
                          norm_move(get("运镜")) if has_move else None,
                          get("站位") if "站位" in idx else None))
    return shots, notes
def group_shots(shots):
    order, bucket = [], {}
    for s in shots:
        if s.group not in bucket:
            bucket[s.group] = []
            order.append(s.group)
        bucket[s.group].append(s)
    return [(g, bucket[g]) for g in order]
