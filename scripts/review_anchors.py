from __future__ import annotations

import re


# 结论只允许三值（与 prompts/10 §六 一致）
VERDICTS = ("可以保留", "建议局部优化", "存在关键问题")
LEVELS = ("关键问题", "建议优化", "可选方向")
RISKS = ("红灯", "黄灯")
MAX_ISSUES = 5
MAX_FINDINGS = 5

# 按标题文字匹配，不绑章节序号 —— 兼容旧版四段报告
SECTIONS = {
    "conclusion": r"^##\s*(?:[一二三四五六七八九十][、.．]\s*)?审核结论",
    "highlights": r"^##\s*(?:[一二三四五六七八九十][、.．]\s*)?建议保留的亮点",
    "issues": r"^##\s*(?:[一二三四五六七八九十][、.．]\s*)?重点问题与优化建议",
    "compliance": r"^##\s*(?:[一二三四五六七八九十][、.．]\s*)?合规审核意见",
    "final": r"^##\s*(?:[一二三四五六七八九十][、.．]\s*)?最终建议",
}

# §2.4 明确禁止的确定性断言（否定语境由 _is_negated 放过）
CLAIM_WORDS = ("必然爆款", "必然转化", "保证提升", "一定能火", "必然提高",
               "转化率提升", "爆款率", "一定能涨", "必定爆")

# 疑似代写：报告里成片的对白行「角色（…）：台词」
DIALOGUE_RE = re.compile(r"^\s*[\u4e00-\u9fa5A-Za-z ]{1,8}[（(][^）)]{0,20}[）)]\s*[:：].{6,}")


def read_text(path):
    for enc in ("utf-8-sig", "utf-8", "gbk"):
        try:
            with open(path, encoding=enc) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def split_sections(md):
    """按二级标题切块，返回 {key: text}。"""
    lines = md.splitlines()
    idx, heads = [], []
    for i, ln in enumerate(lines):
        for key, pat in SECTIONS.items():
            if re.search(pat, ln):
                heads.append((i, key))
    if not heads:
        return {}
    heads.sort()
    out = {}
    for n, (i, key) in enumerate(heads):
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        out[key] = "\n".join(lines[i + 1:end])
    return out


def parse_blocks(text, levels):
    """切成 [(title, level, body)]。标题形如 `### 1. 名字【建议优化】` / `【红灯】`。"""
    blocks = re.split(r"^###\s+", text, flags=re.M)[1:]
    alt = "|".join(levels)
    out = []
    for b in blocks:
        first, _, body = b.partition("\n")
        m = re.search(r"[【\[]\s*(%s)\s*[】\]]" % alt, first)
        level = m.group(1) if m else None
        title = re.sub(r"[【\[]\s*(%s)\s*[】\]]" % alt, "", first)
        title = re.sub(r"^\s*\d+\s*[.、．)]\s*", "", title).strip()   # 去掉 `1. ` 序号
        out.append((title, level, body))
    return out


def parse_issues(text):
    """创作维度问题块（三值级签）。"""
    return parse_blocks(text, LEVELS)


def get_field(body, name):
    """取 `- 位置：xxx` / `位置：xxx`（含续行到下一项）。空值或误吞下一项 ⇒ 返回空串。"""
    m = re.search(r"^[\s\-*]*%s\s*[:：]\s*(.*)$" % re.escape(name), body, flags=re.M)
    if not m:
        return None
    val = m.group(1).strip()
    if re.match(r"^[-*]\s", val):      # 模板没填，命中了下一项
        return ""
    return val


def script_anchors(script):
    """抽出剧本里的可查标记：集号集合、小节号集合、场次地点集合。"""
    episodes, subs, places = set(), set(), set()
    for ln in script.splitlines():
        s = ln.strip()
        m = re.match(r"^#\s*第\s*(\d+)\s*集", s)
        if m:
            episodes.add(int(m.group(1)))
            continue
        m = re.match(r"^(\d+)\s*-\s*(\d+)\s*[·\.、]", s)
        if m:
            subs.add((int(m.group(1)), int(m.group(2))))
            continue
        # 场次行：[白天] 菜市场东口 外
        m = re.match(r"^[\[【][^\]】]*[\]】]\s*(.+)$", s)
        if m:
            places.add(m.group(1).strip())
    return episodes, subs, places


def anchor_hit(pos, episodes, subs, places):
    """位置字段里能找到任一可验证锚点就返回命中的描述，否则 None。"""
    # ① 集号
    for m in re.finditer(r"第\s*(\d+)\s*集", pos):
        if int(m.group(1)) in episodes:
            return "集号 第%s集" % m.group(1)
    # ② 小节号 3-2
    for m in re.finditer(r"(?<!\d)(\d+)\s*[-—]\s*(\d+)(?!\d)", pos):
        if (int(m.group(1)), int(m.group(2))) in subs:
            return "小节号 %s-%s" % (m.group(1), m.group(2))
    # ③ 地点：位置里出现的片段是否落在某个场次行里
    for seg in re.split(r"[/／、,，;；\s]+", pos):
        seg = seg.strip("（）()【】[]「」《》·。 ")
        if len(seg) < 2 or re.fullmatch(r"第?\d+[集场秒]?", seg):
            continue
        for pl in places:
            if seg and seg in pl:
                return "地点 %s" % seg
    return None


def _is_negated(text, word):
    """简单否定语境判断：词前 12 字内出现「不/无/非/没有/别」即视为否定用法。"""
    i = text.find(word)
    if i < 0:
        return False
    return bool(re.search(r"[不无非没别]|不要|不能", text[max(0, i - 12):i]))
