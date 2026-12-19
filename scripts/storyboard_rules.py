from __future__ import annotations

import re
from storyboard_table import CJK, group_shots, norm_move, to_float


MAX_GROUP = 16.0
TARGET_LOW = 12.0
HARD_LOW = 4.0
MIN_SHOT = 1.2
SHOT_GUIDE_LOW = 4      # 建议线，不是死线
SHOT_GUIDE_HIGH = 10    # 建议线，不是死线
EMPTY_RATIO_GROUP = 0.40
EMPTY_RATIO_ALL = 0.25
EMOTION_MAX = 4.5
SIZE_DOMINANT = 0.55
# 运镜分布（全片统计）：大量固定 / 大量推 = 不合理（见 references/31-分镜组审核.md）
MOVE_STATIC_MAX = 0.50    # 固定镜头占比上限
MOVE_PUSH_MAX = 0.40      # 推镜（推 + 微推）占比上限
MOVE_DOMINANT = 0.60      # 单一运镜垄断线
# ── 中文台词时长口径──────────────
# 组级：需要秒 = 汉字数 ÷ RATE_PLAN + (段数−1) × SEG_GAP + 段数 × SEG_HEADTAIL
# 段 = 同一说话人连续台词合并成一段；换人就 +1（见 references/30-分镜组.md §三）
RATE_PLAN = 4.5          # 规划速率（字/秒）= 成片有声段实测净语速 4.4~5.3 取下沿
SEG_GAP = 0.30           # 段间静音
SEG_HEADTAIL = 0.15      # 每段裁静音后保留的头尾
DENSITY_LO = 3.3         # 组级密度下限：低于此 = 档位给多了（不合格）
DENSITY_TARGET = (3.6, 4.2)   # 目标区间
SPEED_LIMIT = 4.2        # 超速红线：高于此 = 念不完
CHARS_PER_SEC = RATE_PLAN  # 兼容旧名（别处引用）

ASSET_NAMES = set()
REQUIRE_ASSETS = False
ASSET_COL = False
FIXED_DUR = None
def check_groups_only(rows, idx):
    """三列表：只查组时长与组号。"""
    errs, warns, infos = [], [], []
    groups = []
    for n, cells in enumerate(rows, start=2):
        def get(k):
            i = idx.get(k)
            return cells[i].strip() if i is not None and i < len(cells) else ""

        g = get("组号")
        dur = to_float(get("时长"))
        if not g and dur is None:
            continue
        if not g or dur is None:
            errs.append("第 %d 行缺组号或时长" % n)
            continue
        groups.append((g, dur, get("锚点")))

    ids = [g for g, _, _ in groups]
    dup = sorted(set(x for x in ids if ids.count(x) > 1))
    if dup:
        errs.append("组号重复：%s" % "/".join(dup))

    total = sum(d for _, d, _ in groups) or 1e-9
    for g, d, anchor in groups:
        if FIXED_DUR and abs(d - float(FIXED_DUR)) > 1e-6:
            errs.append("组 %s：%.1fs ≠ 固定 %.0fs（本渠道固定档）" % (g, d, float(FIXED_DUR)))
        if d > MAX_GROUP + 1e-6:
            errs.append("组 %s：%.1fs 超过 %.0fs 上限 —— 拆组，别硬压" % (g, d, MAX_GROUP))
        elif d < HARD_LOW:
            errs.append("组 %s：%.1fs 太短 —— 低于 %.0fs 判碎片" % (g, d, HARD_LOW))
        elif d < TARGET_LOW - 1e-6:
            warns.append("组 %s：%.1fs 低于优先档 %.0fs —— 一集最多一两组短组" % (g, d, TARGET_LOW))
        if not anchor:
            warns.append("组 %s：没写原剧本锚点 —— 后面改词无法回溯" % g)
    if groups:
        infos.append("平均每组 %.1fs，共 %d 组，合计 %.1fs" % (total / len(groups), len(groups), total))
        infos.append("★ 三列表没有逐镜信息：单镜时长 / 景别 / 运镜 / 空镜占比这几项没查；"
                     "要出片前建议补 L2 镜头规划")
    return errs, warns, infos, groups
def check(shots):
    errs, warns, infos = [], [], []
    if REQUIRE_ASSETS and not ASSET_COL:
        errs.append("表头没有「出场资产」列 —— P5 必须写出场资产，否则 P6 无法绑定")
    groups = group_shots(shots)
    has_move = any(s.move is not None for s in shots)
    has_block = any(s.block is not None for s in shots)
    has_dur = all(s.dur is not None for s in shots)

    total_all = sum(s.dur or 0 for s in shots) or 1e-9
    empty_all = sum((s.dur or 0) for s in shots if s.func in ("空镜", "氛围"))

    size_dur = {}
    for s in shots:
        if s.size and s.dur:
            size_dur[s.size] = size_dur.get(s.size, 0.0) + s.dur

    for g, ss in groups:
        total = sum(s.dur or 0 for s in ss)
        tag = "组 %s" % g

        if ASSET_COL:
            used = []
            for s in ss:
                for tok in re.split(r"[,，、;；\s]+", (s.assets or "").strip()):
                    if tok and tok not in used:
                        used.append(tok)
            if not used:
                errs.append("%s：出场资产列为空 —— 每组必填（角色 / 场景 / 道具）" % tag)
            for tok in used:
                base = re.split(r"[：:]", tok)[0]
                if ASSET_NAMES and base not in ASSET_NAMES:
                    errs.append("%s：出场资产「%s」不在资产清单里" % (tag, base))
        elif REQUIRE_ASSETS:
            pass

        if has_dur:
            if FIXED_DUR and abs(total - float(FIXED_DUR)) > 1e-6:
                errs.append("%s：%.1fs ≠ 固定 %.0fs（本渠道固定档）" % (tag, total, float(FIXED_DUR)))
            if total > MAX_GROUP + 1e-6:
                errs.append("%s：组时长 %.1fs 超过 %.0fs 上限 —— 拆组，别硬压" % (tag, total, MAX_GROUP))
            elif total < HARD_LOW:
                errs.append("%s：组时长 %.1fs 太短 —— 低于 %.0fs 判碎片" % (tag, total, HARD_LOW))
            elif total < TARGET_LOW - 1e-6:
                warns.append("%s：组时长 %.1fs 低于优先档 %.0fs —— 一集最多一两组短组" % (tag, total, TARGET_LOW))
        else:
            total = 1e-9

        if len(ss) < 2:
            errs.append("%s：只有 1 个分镜 —— 一组至少 2 镜" % tag)
        elif len(ss) < SHOT_GUIDE_LOW:
            warns.append("%s：只有 %d 个分镜，偏少（建议 4 镜以上）—— 若是短组或一镜到底可以留，"
                         "否则看看能不能补反应镜" % (tag, len(ss)))
        elif len(ss) > SHOT_GUIDE_HIGH:
            avg = (total / len(ss)) if total > 1 else 0
            warns.append("%s：%d 个分镜，超过建议上限 %d（平均 %.1fs 一镜）—— "
                         "确认每镜都有独立信息，不是为碎而碎" % (tag, len(ss), SHOT_GUIDE_HIGH, avg))

        names = [s.name for s in ss]
        dup = set(n for n in names if names.count(n) > 1)
        if dup:
            warns.append("%s：分镜号重复 %s" % (tag, "/".join(sorted(dup))))

        if has_dur:
            for s in ss:
                if s.dur < MIN_SHOT - 1e-9:
                    errs.append("%s/%s：分镜 %.2fs 低于 %.1fs 下限 —— 并进相邻镜或加时长"
                                % (tag, s.name, s.dur, MIN_SHOT))
                if s.func in ("空镜", "氛围") and not s.line.strip() and s.dur > EMOTION_MAX:
                    warns.append("%s/%s：%.1fs 的纯情绪/空镜且无台词 —— 压到 %.1fs 内，或加动作落点"
                                 % (tag, s.name, s.dur, EMOTION_MAX))

            empty = sum(s.dur for s in ss if s.func in ("空镜", "氛围"))
            if total and empty / total > EMPTY_RATIO_GROUP:
                warns.append("%s：空镜+氛围占 %.0f%%（>%.0f%%）—— 换一个反应镜或动作镜进来"
                             % (tag, empty / total * 100, EMPTY_RATIO_GROUP * 100))

        run_func, run_size, run_angle = 1, 1, 1
        for i in range(1, len(ss)):
            run_func = run_func + 1 if ss[i].func == ss[i - 1].func else 1
            run_size = run_size + 1 if ss[i].size and ss[i].size == ss[i - 1].size else 1
            run_angle = run_angle + 1 if ss[i].angle and ss[i].angle == ss[i - 1].angle else 1
            if run_func >= 3 and ss[i].func in ("空镜", "氛围"):
                warns.append("%s/%s：连续 3 镜都是%s —— 这一段会显得没戏" % (tag, ss[i].name, ss[i].func))
                run_func = 1
            if run_size >= 3:
                warns.append("%s/%s：连续 3 镜同一个景别（%s）—— 中间跳一档" % (tag, ss[i].name, ss[i].size))
                run_size = 1
            if run_angle >= 3:
                warns.append("%s/%s：连续 3 镜机位没变（%s）—— 换个轴侧或反打" % (tag, ss[i].name, ss[i].angle))
                run_angle = 1

        if has_move:
            miss = [s.name for s in ss if not (s.move or "").strip()]
            if miss:
                warns.append("%s：%s 没写运镜 —— 固定也要写「机位固定」" % (tag, "/".join(miss)))
            run_move = 1
            for i in range(1, len(ss)):
                same = ss[i].move and ss[i].move == ss[i - 1].move
                run_move = run_move + 1 if same and ss[i].move != "固定" else 1
                if run_move >= 3:
                    warns.append("%s/%s：连续 3 镜同一个运镜（%s）—— 中间换一个，或改固定"
                                 % (tag, ss[i].name, ss[i].move))
                    run_move = 1

        if has_block:
            # 站位预演：组内第一镜必须写全（谁在哪、朝哪、机位在哪侧），后面可只写变化
            if not (ss[0].block or "").strip():
                warns.append("%s/%s：组内第一镜没写站位 —— 先做站位预演（谁在哪、朝哪、机位在轴线哪侧）"
                             % (tag, ss[0].name))
            miss = [s.name for s in ss[1:] if not (s.block or "").strip()]
            if miss and len(miss) == len(ss) - 1:
                warns.append("%s：整组只有第一镜有站位 —— 后面每镜至少写「变了什么」" % tag)

        kinds = set(s.size for s in ss if s.size)
        if len(kinds) < 2 and len(ss) >= 3:
            warns.append("%s：%d 个分镜只用了一种景别 —— 至少给一个反差镜" % (tag, len(ss)))

        if has_dur:
            chars = sum(len(CJK.findall(s.line)) for s in ss)
            if chars:
                # 段数 = 有台词的分镜数（同镜多句算一段，偏保守）
                segs = sum(1 for s in ss if CJK.search(s.line or ""))
                need = chars / RATE_PLAN + max(segs - 1, 0) * SEG_GAP + segs * SEG_HEADTAIL
                density = chars / total if total > 0 else 0
                if need > total + 0.05:
                    warns.append("%s：台词 %d 字／%d 段，需要 %.1fs，本组只有 %.1fs —— 装不下，拆组保留原话"
                                 "（⛔ 不靠加速语速硬塞）" % (tag, chars, segs, need, total))
                elif density < DENSITY_LO:
                    warns.append("%s：台词密度 %.2f 字/秒（<%.1f）—— 档位给多了；能并组就并，"
                                 "或补反应镜／动作落点，⛔ 不靠拉长语速填" % (tag, density, DENSITY_LO))
                elif density > SPEED_LIMIT:
                    warns.append("%s：台词密度 %.2f 字/秒（>%.1f）—— 超速，念不完；拆组保留原话"
                                 % (tag, density, SPEED_LIMIT))
                elif density < DENSITY_TARGET[0]:
                    infos.append("%s：密度 %.2f 字/秒，落在偏松区 %.1f~%.1f，能并组就并回来"
                                 % (tag, density, DENSITY_LO, DENSITY_TARGET[0]))

    if has_dur:
        if empty_all / total_all > EMPTY_RATIO_ALL:
            warns.append("全片：空镜+氛围占 %.0f%%（>%.0f%%）—— 空镜多了会像 MV，不像剧"
                         % (empty_all / total_all * 100, EMPTY_RATIO_ALL * 100))
        if size_dur:
            top, topd = max(size_dur.items(), key=lambda kv: kv[1])
            if topd / total_all > SIZE_DOMINANT:
                warns.append("全片：%s 占 %.0f%%（>%.0f%%）—— 单一景别过重，注意拉远或推近"
                             % (top, topd / total_all * 100, SIZE_DOMINANT * 100))

        # 运镜分布：大量固定 / 大量推，都是「没设计」的表现
        if has_move:
            mv = {}
            for s in shots:
                k = norm_move(s.move)
                if k:
                    mv[k] = mv.get(k, 0) + 1
            n_mv = sum(mv.values())
            if n_mv:
                static_r = mv.get("固定", 0) / n_mv
                push_r = (mv.get("推", 0) + mv.get("微推", 0)) / n_mv
                if static_r > MOVE_STATIC_MAX:
                    warns.append("全片：固定镜头占 %.0f%%（>%.0f%%）—— 像 PPT 不像戏；"
                                 "该动的地方给推/跟/移，或换角度" % (static_r * 100, MOVE_STATIC_MAX * 100))
                if push_r > MOVE_PUSH_MAX:
                    warns.append("全片：推镜（推+微推）占 %.0f%%（>%.0f%%）—— 只会推；"
                                 "补拉/摇/移/跟，或干脆切固定" % (push_r * 100, MOVE_PUSH_MAX * 100))
                top_m, top_n = max(mv.items(), key=lambda kv: kv[1])
                if n_mv >= 10 and top_m != "固定" and top_n / n_mv > MOVE_DOMINANT:
                    warns.append("全片：%s 一种运镜占 %.0f%%（>%.0f%%）—— 运镜语汇太单一"
                                 % (top_m, top_n / n_mv * 100, MOVE_DOMINANT * 100))

    if len(groups) > 1 and has_dur:
        infos.append("平均每组 %.1fs，共 %d 组" % (total_all / len(groups), len(groups)))
    if not has_dur:
        infos.append("★ 本次没有逐镜时长：单镜下限 / 组时长 / 空镜占比 / 台词密度均未查")

    return errs, warns, infos, groups, total_all, empty_all
