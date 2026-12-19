from __future__ import annotations

import os
import re


FORCE = ("【强制声明】无背景音乐；画面无字幕/台词文字/水印/Logo/角标/UI；声音：不要配乐，仅保留同期声；"
         "全程无背景音乐，仅保留真实环境音效与动作同期声。")

CJK = re.compile(r"[\u4e00-\u9fff]")
GROUP_ID = re.compile(r"分镜组ID：\s*([^\s\n]+)")
DUR = re.compile(r"分镜组时长：\s*(\d+(?:\.\d+)?)\s*(?:秒|s)?")
TITLE = re.compile(r"^\s*第\s*\d+\s*集\s*[·:：]\s*《[^》]+》\s*$")
DIALOGUE = re.compile(r"([^\s：:<>\n【】]{1,12})：\s*([^<>\n]+?)\s*<([^<>]+)>")
DIRECTION = re.compile(r"^<(.+)>$")
BAD_WORDS = ["主镜头锚点", "沿用上一组站位", "磁性嗓音", "少女音", "御姐音", "烟嗓", "播音腔",
             "气泡音", "贵族腔", "声音变老", "低音炮", "奶音"]
VOICE_MOD_FIELD = "【音色文字锁定】"
VOICE_STRICT_FIELD = "【音色严格规范】"

SELF_FIELDS = ["【基础信息】", "【统一风格模块】", "【强制声明】", "【资产盘点】", "【提示词正文】"]
STD_FIELDS = ["【基础信息】", "【统一风格模块】", "【强制声明】", "【资产盘点】", "【提示词正文】",
              "【质感与一致性】"]
STD_SHOT_FIELDS = ["时长：", "景别：", "拍摄方式与视角：", "运镜：", "构图：",
                   "角色台词：", "音频提示词："]
STD_SHOT_FIELDS_OPT = ["肢体动作", "对标影视特效参考"]




def read_blocks(path):
    raw = open(path, encoding="utf-8-sig").read()
    return raw, re.findall(r"&&start\s*\n(.*?)\n\s*&&end", raw, re.S)


def guess_template(block, gid):
    if gid.endswith("_自己人") or gid.endswith("_自己人B"):
        return "自己人"
    if gid.endswith("_标准"):
        return "标准"
    if "【本提示词对应的信息】" in block or "【导演目标】" in block:
        return "自己人"
    if "【镜号" in block:
        return "标准"
    return "自己人"


SPEAKER = r"[^\s：:<>\n【】，。；！？、…“”\"\'（）()]{1,12}"
DIA = re.compile("(" + SPEAKER + r")：\s*([^<>\n]+?)\s*<([^<>]+)>")


def extract_dialogue(body, tpl, shots=None):
    """返回 [(角色, 台词, <>内容)]。标准模板只看「角色台词：」字段，避免把字段名当角色。"""
    out = []
    if tpl == "标准":
        for name, seg in (shots or []):
            m = re.search(r"角色台词：\s*(.+)", seg)
            if not m:
                continue
            v = m.group(1).strip()
            if v in ("无", "—", "-", ""):
                continue
            for mm in DIA.finditer(v):
                out.append((mm.group(1).strip(), mm.group(2).strip(), mm.group(3).strip()))
            if "<" not in v:
                out.append(("", v, ""))
    else:
        for mm in DIA.finditer(body):
            out.append((mm.group(1).strip(), mm.group(2).strip(), mm.group(3).strip()))
    return out


def cjk(s):
    return len(CJK.findall(s or ""))


# ─────────────────────── 音色通道（J） ───────────────────────
ANCHOR_LINE = re.compile(r"^([^\s：:<>【】《》（）]{1,12})：\s*(.+?)\s*$")


def parse_voice_module(block):
    """取【音色文字锁定】里的 {角色: 锚点串}。"""
    m = re.search(re.escape(VOICE_MOD_FIELD) + r"\s*\n(.*?)(?=\n【|\n&&end|\Z)", block, re.S)
    if not m:
        return {}
    out = {}
    for line in m.group(1).split("\n"):
        s = line.strip()
        if not s or s.startswith(("【", "《", "·", "-", "本组无参考音频")):
            continue
        mm = ANCHOR_LINE.match(s)
        if not mm:
            continue
        name, anchor = mm.group(1).strip(), mm.group(2).strip()
        if "，" in name or "。" in name or "/" in name:
            continue
        out[name] = anchor
    return out


def load_voice_cards(path):
    """读 _资产提示词/音色-*.txt → {角色名: 锚点串}。"""
    cards = {}
    if not path or not os.path.isdir(path):
        return cards
    for fn in os.listdir(path):
        if not fn.startswith("音色-") or not fn.lower().endswith(".txt"):
            continue
        name = os.path.splitext(fn)[0][len("音色-"):].strip()
        txt = open(os.path.join(path, fn), encoding="utf-8", errors="ignore").read()
        m = re.search(r"锚点串[：:]\s*(.+)", txt)
        if m:
            cards[name] = m.group(1).strip()
    return cards


def check_voice(block, dia, mode, cards, bad, warn):
    """J：闲时不许 vm；必须有锚点串；锚点串要对得上卡。返回 {角色: 锚点}"""
    vms = re.findall(r"vm(\d+),\s*([^=@，,\n]+?)\s*=@", block)
    has_vm = bool(vms)
    if has_vm and "人物音色资产：无" in block:
        bad("同时写了「人物音色资产：无」和 vm 行，口径矛盾：二选一")
    speakers = []
    for sp, _t, _d in dia:
        if sp and sp not in speakers:
            speakers.append(sp)
    mod = parse_voice_module(block)

    if mode == "nopeak":
        if has_vm:
            bad("闲时（nopeak）不能挂参考音色：删掉 vm 行，改用【音色文字锁定】"
                "（见 references/音色与配音.md）。⚠ 台词照念，别删台词")
        if speakers and not mod:
            bad("闲时稿必须有【音色文字锁定】：%s 这一组没锁声线" % "/".join(speakers))
        if mod and VOICE_STRICT_FIELD in block:
            bad("【音色严格规范】与【音色文字锁定】不能同时出现（一个走参考音，一个走文字）")
        for sp in speakers:
            if mod and sp not in mod:
                bad("【音色文字锁定】缺发言角色：%s" % sp)
    elif mode == "normal":
        if speakers and not has_vm:
            bad("normal 通道有台词却没登记 vm 行（有参考音色就写 `人物音色资产：vm1,<名>=@`）")
        if mod:
            warn("normal 通道同时出现【音色文字锁定】，确认不是混模板")

    for sp, anchor in mod.items():
        if len(anchor) > 40:
            warn("%s 锚点串 %d 字 > 40，建议压短（每组都要抄一遍）" % (sp, len(anchor)))
        if cards:
            if sp not in cards:
                bad("%s 没有音色卡（--voice-dir 下应有 音色-%s.txt）" % (sp, sp))
            elif anchor != cards[sp]:
                bad("%s 锚点串与音色卡不一致：\n        稿子：%s\n        卡  ：%s"
                    % (sp, anchor, cards[sp]))

    # ★ 2026-10-26：防止把「闲时不能参考音色」误读成「没声音」而删掉台词（阻断，不降级为告警）
    if mod and not speakers:
        bad("本组写了【音色文字锁定】却一句台词都没有 —— 高度怀疑把台词删了；"
            "闲时照样有原生配音，台词不该删。真要纯画面组，把音色模块整块去掉")
    return mod


# ─────────────────────── 校验 ───────────────────────
