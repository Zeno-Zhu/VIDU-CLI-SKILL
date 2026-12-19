from __future__ import annotations

import re
from prompt_text import (
    BAD_WORDS, DUR, FORCE, GROUP_ID, SELF_FIELDS, STD_FIELDS, STD_SHOT_FIELDS,
    STD_SHOT_FIELDS_OPT, VOICE_MOD_FIELD, check_voice, cjk, extract_dialogue, guess_template
)


MIN_SEC, MAX_SEC, TARGET_LOW = 1, 16, 12
MAX_IMAGES, MAX_AUDIOS, MAX_CHARS = 9, 3, 8000
def check_self(block, bad, warn):
    for k in SELF_FIELDS:
        if k not in block:
            bad("缺模块 %s" % k)
    body = block.split("【提示词正文】", 1)[1] if "【提示词正文】" in block else ""
    if not body.strip():
        bad("【提示词正文】为空")
    # 散文制式：不应出现逐镜标记
    if re.search(r"^【镜号", body, re.M):
        bad("自己人版出现【镜号】—— 自己人是散文制式，逐镜标记属于标准模板")
    if "△" in body:
        warn("自己人版正文出现 △（散文制式不需要 △，确认没混模板）")
    return body


def check_std(block, bad, warn):
    for k in STD_FIELDS:
        if k not in block:
            bad("缺模块 %s" % k)
    body = block.split("【提示词正文】", 1)[1] if "【提示词正文】" in block else ""
    if not body.strip():
        bad("【提示词正文】为空")
        return body, []
    shots = re.findall(r"【镜号([^】]+)】\s*\n(.*?)(?=\n【镜号|\n【质感与一致性】|\Z)", body, re.S)
    if not shots:
        bad("标准版没有一个【镜号X】")
        return body, []
    total = 0.0
    for name, seg in shots:
        for f in STD_SHOT_FIELDS:
            if f not in seg:
                bad("镜号%s 缺字段 %s" % (name, f.rstrip("：")))
        for f in STD_SHOT_FIELDS_OPT:
            if f not in seg:
                warn("镜号%s 缺「%s」（建议补，没有也能出片）" % (name, f))
        m = re.search(r"时长：\s*(\d+(?:\.\d+)?)", seg)
        if not m:
            bad("镜号%s 没写时长" % name)
        else:
            d = float(m.group(1))
            total += d
            if d < 1.2 - 1e-9:
                bad("镜号%s 时长 %.1fs < 1.2s 硬下限" % (name, d))
    return body, shots, total


def check_group(block, asset_names, panel_names, old_counter, bad, warn, note,
                voice_mode="auto", voice_cards=None):
    gid_m = GROUP_ID.search(block)
    if not gid_m:
        bad("缺 分镜组ID")
        gid = "?"
    else:
        gid = gid_m.group(1).strip()

    if not re.match(r"^(?:\d+_\d+|G\d+)_(自己人|标准|自己人B|B)$", gid):
        bad("组号格式不合规（应形如 1_1_自己人 / 1_1_标准 / G01_自己人 / 1_1_B）：%s" % gid)

    tpl = guess_template(block, gid)
    note(gid, tpl)

    if FORCE not in block:
        bad("【强制声明】未原文输出")
    if "大词层：" not in block:
        bad("【统一风格模块】缺 大词层")
    if "小词层：" not in block:
        bad("【统一风格模块】缺 小词层")

    # 时长
    dm = DUR.search(block)
    if not dm:
        bad("分镜组时长格式异常（应写「分镜组时长：14秒」）")
        dur = None
    else:
        raw = float(dm.group(1))
        if abs(raw - round(raw)) > 1e-9:
            warn("组时长写了小数 %.2f，提交前会取整" % raw)
        dur = int(round(raw))
        if dur > MAX_SEC or dur < MIN_SEC:
            bad("组时长 %ds 超界（%d—%d 秒）" % (dur, MIN_SEC, MAX_SEC))
        elif dur < TARGET_LOW:
            warn("组时长 %ds 低于目标 12s —— 能合就合" % dur)

    # 模板专属
    if tpl == "自己人":
        body = check_self(block, bad, warn)
    else:
        body = check_std(block, bad, warn)[0]
        # 各镜时长之和 vs 组时长（check_std 已算过一遍，这里重算避免重复告警）
        shots = re.findall(r"【镜号([^】]+)】\s*\n(.*?)(?=\n【镜号|\n【质感与一致性】|\Z)", body, re.S)
        total = 0.0
        for _n, seg in shots:
            m = re.search(r"时长：\s*(\d+(?:\.\d+)?)", seg)
            if m:
                total += float(m.group(1))
        if dur and shots and abs(total - dur) > 1e-6:
            bad("各镜时长之和 %.1fs ≠ 组时长 %ds" % (total, dur))

    # 台词 + <> 绑定
    shots = (re.findall(r"【镜号([^】]+)】\s*\n(.*?)(?=\n【镜号|\n【质感与一致性】|\Z)", body, re.S)
             if tpl == "标准" else None)
    dia = extract_dialogue(body, tpl, shots)
    for sp, tx, d in dia:
        if not sp:
            bad("台词「%s」缺 <> 绑定（标准模板每一句都要跟在「角色台词：」后面并带 <>）" % tx[:12])
        elif not d.startswith("保持%s的音色不变，" % sp):
            bad("台词「%s」的 <> 未以「保持%s的音色不变，」开头" % (tx[:12], sp))
    # 正文里出现「角色：台词」但没有 <> 的，单独抓
    for line in body.split("\n"):
        s = line.strip()
        if not s or s.startswith(("【", "△", "场景：", "时间：", "节奏提示词：", "#")):
            continue
        if re.match(r"^[^\s：:<>{]{1,12}：", s) and "<" not in s and "保持" not in s:
            # 白名单：字段行
            if not re.match(r"^(时长|景别|拍摄方式与视角|运镜|构图|角色台词|音频提示词|"
                            r"肢体动作|对标影视特效参考|故事背景|关键情绪和冲突|环境时空基准|"
                            r"空间站位说明|光影调度|同期声说明|大词层|小词层|画幅)[:：]", s):
                warn("疑似台词行没有 <> 绑定：%s" % s[:30])

    speakers = []
    for sp, _tx, _d in dia:
        if sp and sp not in speakers:
            speakers.append(sp)

    # 资产
    pns = [int(x) for x in re.findall(r"pn(\d+),", block)]
    if pns:
        if sorted(set(pns)) != list(range(1, len(set(pns)) + 1)):
            bad("pn 编号不连续：%s" % sorted(set(pns)))
        if max(pns) > MAX_IMAGES:
            bad("图片 %d 张 > %d 上限" % (max(pns), MAX_IMAGES))
    names = [n.strip() for n in re.findall(r"pn\d+,\s*([^=@，,\n]+)\s*=@", block)]
    known = set(asset_names or []) | set(panel_names or [])
    if known:
        for n in names:
            if n not in known:
                bad("资产不存在于磁盘：%s" % n)
    vms = [int(x) for x in re.findall(r"vm(\d+),", block)]
    if vms:
        if sorted(set(vms)) != list(range(1, len(set(vms)) + 1)):
            bad("vm 编号不连续：%s" % sorted(set(vms)))
        if len(vms) > MAX_AUDIOS:
            bad("音色 %d 条 > %d 上限" % (len(vms), MAX_AUDIOS))
    if len(speakers) > MAX_AUDIOS:
        bad("有台词的角色 %d 名 > %d（平台只给 3 条音色）：%s"
            % (len(speakers), MAX_AUDIOS, speakers))
    if not dia and "人物音色资产" in block and "人物音色资产：无" not in block:
        bad("无台词却登记了人物音色资产")
    if not dia and "【音色严格规范】" in block:
        bad("无台词却输出了【音色严格规范】")
    if not dia and VOICE_MOD_FIELD in block:
        bad("无台词却输出了【音色文字锁定】")

    # J 音色通道
    if voice_mode == "auto":
        eff_mode = ("normal" if (re.search(r"vm\d+,", block) and "人物音色资产：无" not in block)
                    else "nopeak")
    else:
        eff_mode = voice_mode
    anchors = check_voice(block, dia, eff_mode, voice_cards, bad, warn)

    # 正文体量
    if dur and MAX_CHARS and len(body) > MAX_CHARS:
        bad("正文 %d 字 > %d 上限" % (len(body), MAX_CHARS))
    if "《" in body or "》" in body:
        bad("正文残留《》占位")
    for w in BAD_WORDS:
        if w in block:
            bad("出现禁用词/内部痕迹：%s" % w)

    # 台词逐字对账
    if old_counter is not None:
        pass  # 由外层统一比对

    return {"gid": gid, "tpl": tpl, "dur": dur, "lines": len(dia),
            "chars": sum(cjk(t) for _s, t, _d in dia), "pn": len(set(pns)),
            "vm": len(vms), "speakers": speakers, "mode": eff_mode,
            "anchors": anchors,
            "turns": [(sp, t) for sp, t, _d in dia],
            "dialogue": [t for _s, t, _d in dia]}
