from __future__ import annotations

import contextlib
import glob
import io
import os
import re
import sys


# ---------------------------------------------------------------- 词表（长短优先）
SHOT_SIZE = [
    # 中文（长词在前，避免「特写」吃掉「大特写」）
    "大特写", "中近景", "中全景", "特写", "近景", "中景", "全景", "远景", "过肩", "越肩", "全貌",
    # 英文
    "extreme close-up", "extreme closeup", "medium close-up", "medium closeup",
    "close-up", "closeup", "medium shot", "medium wide", "wide shot", "full shot",
    "establishing shot", "master shot", "bust shot", "close shot", "medium-full",
    "two-shot", "two shot", "three-shot", "three shot",
    "over-the-shoulder", "over the shoulder", "shoulder shot", "pov shot",
]

ANGLE = [
    "平视", "俯拍", "俯视", "仰拍", "仰视", "顶拍", "侧拍", "正面", "背面", "斜侧",
    "低角度", "高角度", "越肩", "过肩", "主观",
    "eye level", "eye-level", "low angle", "high angle", "dutch angle", "top-down",
    "overhead", "birds-eye", "bird's-eye", "profile shot", "frontal",
]

MOVE = [
    "缓推", "轻推", "微推", "推移", "跟拍", "跟随", "跟进", "跟移", "跟手", "横移", "横摇",
    "上摇", "下压", "上抬", "下移", "摇向", "环绕", "旋转", "升降", "变焦", "手持",
    "微俯", "略仰", "向后微跟", "推", "拉", "摇", "移", "跟随", "跟", "固定", "定机位", "机位固定",
    "static camera", "locked-off", "camera fixed", "push in", "pushes in", "pull back",
    "pulls back", "zoom in", "zoom out", "pans", "tilts", "tilt up", "tilt down",
    "tracking shot", "tracks", "dolly in", "dolly out", "handheld", "whip pan", "crane",
    "rack focus", "follows", "orbit", "arc around", "sweeps",
]

# 「固定也要显式写出来」——只写固定、没写给成什么行为，仍算写了机位行为
_FIXED_HINTS = ("固定", "机位固定", "定机位", "static camera", "locked-off", "camera fixed")

RE_H3_BLOCK = re.compile(r"&&start\s*\n(.*?)&&end", re.S)
# 组标识与时长：两种语法都收（H3 `group_id:` ｜ 符号式 `分镜组ID：`）
RE_ANY_GID = re.compile(r"(?:group_id|分镜组ID)\s*[:：]\s*(\S+)")
RE_ANY_DUR = re.compile(r"(?:group_duration|分镜组时长)\s*[:：]\s*(\d+)")
# 镜头行：H3 `[Shot N]` ｜ 符号式 `△ / ▸ / ▲ / ◆`（其他历史稿用的是 ▸）
RE_H3_SHOT = re.compile(r"^\s*\[Shot\s+\d+\]")
RE_JM_SHOT = re.compile(r"^\s*[△▸▲◆]")
RE_ANY_SHOT = re.compile(r"^\s*(?:\[Shot\s+\d+\]|[△▸▲◆])")
RE_H3_DIA = re.compile(r"<d>")
# 符号式台词行：`说话人：台词 …<表演说明>`（容许全角 ＜＞，实测云鲸用全角）
RE_JM_DIA = re.compile(r"^[^\s△▸▲◆【#].{0,40}[：:].*[<＜].+[>＞]\s*$")
RE_H3_SUBJ = re.compile(r"<Subject\s+\d+>")
RE_JM_BODY = re.compile(r"【本?提示词正文(?:信息)?】")
RE_SPLIT_GID = re.compile(r"(?m)^(?=\s*(?:group_id|分镜组ID)\s*[:：])")


def find_phrase(line: str, vocab) -> str | None:
    """在行内按词表（已按长短排序）找第一个命中的词。中英通用。"""
    low = line.lower()
    for ph in vocab:
        if ph in low:
            return ph
    return None


def is_static(move: str) -> bool:
    """这个运镜是不是「固定机位」。

    ★ 2026-11-20 改：原来用 `mv in set(_FIXED_HINTS)` 精确匹配，表里写
      「固定机位 / 机位静止 / 相机不动」就漏判 ⇒ 被当成运动运镜，
      高频套件误报、固定占比恒为 0。改为**子串判定**，中英都收。
    """
    s = (move or "").strip().lower()
    if not s:
        return False
    return any(h in s for h in _FIXED_HINTS) or "静止" in s or "不动" in s \
        or "static" in s or "locked" in s or "fixed" in s


# ------------------------------------------------------------------ 解析（双语法）
def _make_group(body: str, gid: str, dur, shots, dia, fmt: str):
    return {"gid": gid, "dur": dur, "shots": shots, "dia": dia,
            "subs": len(set(RE_H3_SUBJ.findall(body))), "fmt": fmt}


def _blocks(text: str):
    """尽量按 `&&start/&&end` 切块；没有就按组标识行切；再退化为整篇一块。"""
    blocks = [m.group(1) for m in RE_H3_BLOCK.finditer(text)]
    if not blocks:
        parts = RE_SPLIT_GID.split(text)
        blocks = [p for p in parts if RE_ANY_GID.search(p) or RE_ANY_SHOT.search(p)]
    return blocks or [text]


def parse_text(text: str):
    """自动识别语法并解析。★ 关键：块里若一个 `[Shot N]` 都没有、却有 △/▸ 行，
    就按符号式计（H3 外壳 + 符号式正文的混合形态，旧稿就是这样）。"""
    groups = []
    for body in _blocks(text):
        gid_m = RE_ANY_GID.search(body)
        dur_m = RE_ANY_DUR.search(body)
        h3_shots = [ln.strip() for ln in body.splitlines() if RE_H3_SHOT.match(ln)]
        jm_shots = [ln.strip() for ln in body.splitlines() if RE_JM_SHOT.match(ln)]
        shots = h3_shots or jm_shots
        fmt = "h3" if h3_shots else ("symbol" if jm_shots else "?")
        dia = len(RE_H3_DIA.findall(body))
        if not h3_shots:
            dia += sum(1 for ln in body.splitlines() if RE_JM_DIA.match(ln))
        groups.append(_make_group(
            body,
            gid_m.group(1) if gid_m else "?",
            int(dur_m.group(1)) if dur_m else None,
            shots, dia, fmt))
    has_shots = any(g["shots"] for g in groups)
    overall = "h3" if any(g["fmt"] == "h3" for g in groups) else "symbol"
    if not has_shots:
        # 最后兜底：正文标记之后的 △/▸ 行整体当一组
        body_start = RE_JM_BODY.search(text)
        seg = text[body_start.end():] if body_start else text
        shots = [ln.strip() for ln in seg.splitlines() if RE_JM_SHOT.match(ln)]
        if shots:
            groups = [_make_group(seg, "(未分组)", None, shots, 0, "symbol")]
            overall = "symbol"
    return groups, overall


# ---------------------------------------------------------- 输入形态：分镜组表
def looks_like_table(path: str) -> bool:
    """按后缀 + 首行判形态。⛔ 不靠文件名猜内容 —— .txt 也可能是制表符分隔的表。"""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".tsv", ".csv"):
        return True
    try:
        with open(path, encoding="utf-8-sig", errors="ignore") as fh:
            head = [fh.readline() for _ in range(3)]
    except OSError:
        return False
    if ext == ".md":
        return any(ln.strip().startswith("|") for ln in head if ln.strip())
    if ext == ".txt":
        return "\t" in (head[0] if head else "")
    return False


def collect_targets(target: str):
    """把命令行给的目标摊平成 (形态, 文件列表, 错误)。

    目录优先收 `*.tsv`（本包 P5.5 的产物），没有再收「看起来是表」的 .md，
    最后才退到提示词 txt。⛔ 不要在一个目录里混着表与提示词去猜 —— 会串口径。
    """
    if os.path.isdir(target):
        # ★ 优先只收 `*分镜组*.tsv`：同一集可能还有 `镜头规划_*.tsv`，
        #   两张一起收会把同一批镜算两遍（套件占比翻倍、首镜序列错位）。
        tables = sorted(glob.glob(os.path.join(target, "*分镜组*.tsv")))
        if not tables:
            tables = sorted(glob.glob(os.path.join(target, "*.tsv")))
        if not tables:
            tables = [p for p in sorted(glob.glob(os.path.join(target, "*.md")))
                      if looks_like_table(p)]
        if tables:
            return "table", tables, ""
        prompts = (sorted(glob.glob(os.path.join(target, "第*.txt")))
                   or sorted(glob.glob(os.path.join(target, "*.txt"))))
        return "prompt", prompts, ""
    if not os.path.exists(target):
        return "", [], "找不到：%s" % target
    return ("table" if looks_like_table(target) else "prompt"), [target], ""


def parse_table(path: str, skip_group_only: bool = False):
    """读分镜组表 → `(groups, 缺列明细, 跳过原因, 读不进来的行)`。

    复用 `storyboard_check.py` 的读表器（列名别名 / 三表兼容 / 景别与运镜归一化）：
    ⛔ 两门读同一张表必须落到同一批镜，否则会出现「① 过了 ② 不过」的口径打架。

    ★ 表输入的判定**不看词表，只看列**：
      · 列在、值为空 ⇒ 没写（阻断）—— 表是结构化声明，空列不是"让模型自选"
      · 列写了词表外的说法（如「大全」「斜后方」）⇒ 算写了 —— 词表认不出 ≠ 没写
        （提示词输入才是词表口径，因为行文只能靠识别）

    ★ 第四项 `row_notes` 很关键：`build_shots` 会把**缺时长/缺组号的行直接跳过**
      （它只把这件事打进 notes，不报错）。本门必须把 notes 转成阻断 ——
      否则一张表少检几镜，结论仍然显示 PASS，还可能出现假的「单镜组」告警。
      这是 2026-11-20 实测到的漏检：2 镜的组里一镜时长为空 ⇒ 只剩 1 镜 ⇒ 报「单镜组」。

    三列结构表（只有组号/时长/锚点）没有逐镜信息：
      · 单文件指定 ⇒ 抛错（明确告诉用户这张表判不了，别让人以为过了）
      · 目录里的多集 ⇒ `skip_group_only=True`，跳过并留一条提示（否则一张 L1 表
        会把整季的表都拖成 BLOCK）
    """
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import storyboard_check as SB  # 延迟导入：提示词模式不需要它

    # 读表器会往 stderr 打「这张表没有时长列…请配 --groups」——本门没有 --groups，
    # 那句话对用户是误导。先收进缓冲区：解析成功就丢掉，抛错时随异常一起给。
    err_buf = io.StringIO()
    with contextlib.redirect_stderr(err_buf):
        rows, header, idx, _mode, group_only, has_dur = SB.read_cells(path)
    if group_only:
        if skip_group_only:
            return [], [], "三列结构表（无逐镜信息），已跳过", []
        raise ValueError("这是三列结构表（组号/时长/锚点）—— 没有逐镜信息，镜头语言门判不了；"
                         "P5.5 请出九列表（含 景别/角度/运镜）")
    lack = [k for k in ("景别", "角度", "运镜") if k not in idx]
    if lack:
        raise ValueError("表头缺列：%s —— 每镜三件套是第②道门的判据\n表头实际是：%s"
                         % (" / ".join(lack), " | ".join(header)))

    shots, row_notes = SB.build_shots(rows, idx)
    order, bucket = [], {}
    for s in shots:
        if s.group not in bucket:
            bucket[s.group] = []
            order.append(s.group)
        bucket[s.group].append(s)

    groups, misses = [], []
    for gid in order:
        ss = bucket[gid]
        cells, dia = [], 0
        for s in ss:
            line = (s.line or "").strip()
            if line and line not in ("-", "—", "无"):
                dia += 1
            cell = {"size": (s.size or "").strip(),
                    "angle": (s.angle or "").strip(),
                    "move": (s.move or "").strip(),
                    "name": s.name, "row": s.row}
            cells.append(cell)
            empty = [(k, n) for k, n in (("size", "景别"), ("angle", "角度"), ("move", "运镜"))
                     if not cell[k]]
            if empty:
                misses.append("%s/%s（第 %d 行）缺 %s"
                              % (gid, s.name, s.row, "、".join(n for _, n in empty)))
        groups.append({"gid": gid,
                       "dur": (sum(x.dur or 0 for x in ss) if has_dur else None),
                       "shots": cells, "dia": dia, "subs": 0, "fmt": "table"})
    return groups, misses, "", row_notes


# ------------------------------------------------------------------------ 体检
