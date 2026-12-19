from __future__ import annotations

from collections import Counter
from shot_terms import ANGLE, MOVE, SHOT_SIZE, find_phrase, is_static


def shot_profile(line):
    """一行/一格 → (景别, 角度, 运镜)。

    表输入传的是 dict（列值已是声明），直接取原文；
    提示词输入传的是字符串，按词表识别。
    """
    if isinstance(line, dict):
        return (line.get("size") or "", line.get("angle") or "", line.get("move") or "")
    size = find_phrase(line, SHOT_SIZE)
    angle = find_phrase(line, ANGLE)
    move = find_phrase(line, MOVE)
    return size, angle, move


def analyze(groups, min_run: int = 3, suite_min: int = 4, suite_pct: float = 15.0):
    size_hist, move_hist, suite_hist = Counter(), Counter(), Counter()
    suite_sample, size_sample = {}, {}
    total_shots = 0
    no_size, has_angle, has_move, closeups = 0, 0, 0, 0
    blocks, warns = [], []
    first_sizes = []

    for g in groups:
        seq, sizes, moves = [], [], []
        for line in g["shots"]:
            total_shots += 1
            size, angle, move = shot_profile(line)
            if size:
                size_hist[size] += 1
                size_sample.setdefault(size, [])
                if len(size_sample[size]) < 3 and g["gid"] not in size_sample[size]:
                    size_sample[size].append(g["gid"])
            else:
                no_size += 1
            if angle:
                has_angle += 1
            if move:
                has_move += 1
                move_hist[move] += 1
            if size and ("特写" in size or "close" in size.lower()):
                closeups += 1
            key = "%s + %s" % (size or "?", move or "无运镜")
            suite_hist[key] += 1
            suite_sample.setdefault(key, [])
            if len(suite_sample[key]) < 3 and g["gid"] not in suite_sample[key]:
                suite_sample[key].append(g["gid"])
            seq.append(size or "(缺景别)")
            sizes.append(size)
            moves.append(move)
        # ★ 2026-10-11：组首取值从「景别」扩为「景别＋运镜」（原来只取 sizes[0]，
        #   于是"每组首镜都在推"这类回声根本查不出来）
        first_sizes.append((g["gid"], ("%s + %s" % (sizes[0] or "?", moves[0] or "无运镜")) if sizes else "(无镜头)"))

        n = len(seq)
        issues = []
        # E 单镜组
        if n == 1:
            issues.append("单镜组" + ("（有 %d 句台词）" % g["dia"] if g["dia"] else ""))
            warns.append("%s 整组只有 1 个镜头%s"
                         % (g["gid"], "，台词 %d 句" % g["dia"] if g["dia"] else ""))
        # F 组内连续同景别
        run = 1
        for i in range(1, n):
            run = run + 1 if seq[i] == seq[i - 1] else 1
            if run == min_run and seq[i] not in ("(无景别)",):
                issues.append("连续%d镜同景别(%s)" % (min_run, seq[i]))
                warns.append("%s 连续 %d 个镜头都是 %s" % (g["gid"], min_run, seq[i]))
        # F2 组内连续同运镜（★ 2026-10-11 新增）
        #   ★ 2026-11-20：**固定机位不计入** —— 固定是基线，连排不构成回声。
        #   与 `storyboard_check.py` 同口径（那边用 `ss[i].move != "固定"`），
        #   ⛔ 两门不许一个报一个不报。
        run_m = 1
        for i in range(1, n):
            same_m = bool(moves[i]) and moves[i] == moves[i - 1] and not is_static(moves[i])
            run_m = run_m + 1 if same_m else 1
            if run_m == min_run:
                warns.append("%s 连续 %d 个镜头都是 %s（组内运镜回声）" % (g["gid"], min_run, moves[i]))
        # 时长下限：每镜 ≥1.2s
        if g["dur"] and n and n * 1.2 > g["dur"] + 1e-9:
            issues.append("镜数×1.2 > 时长(%ss)" % g["dur"])
            warns.append("%s %d 镜 × 1.2s > 声明 %ss" % (g["gid"], n, g["dur"]))
        blocks.append({"gid": g["gid"], "n": n, "dur": g["dur"], "dia": g["dia"],
                       "seq": seq, "issues": issues})

    # H 相邻组首镜连续同景别
    runs, cur = [], []
    for gid, comp in first_sizes:
        if cur and cur[-1][1] == comp and comp != "(无镜头)":
            cur.append((gid, comp))
        else:
            if len(cur) >= 3:
                runs.append(cur)
            cur = [(gid, comp)]
    if len(cur) >= 3:
        runs.append(cur)
    # H / 高频套件 ★ 2026-10-11：从"信息区"升级为**告警**（原来只打印、不计退出码，等于不拦）
    # ⚠ 但**固定机位类**首镜的连排降级为信息（不告警）：固定是基线，
    #   连续用同一种固定开场 ≠ 模板化（外部评审：「固定机位多 ≠ 差」）。只对**运动类**首镜连排告警。
    for r in runs:
        mv = r[0][1].split(" + ", 1)[1] if " + " in r[0][1] else "无运镜"
        if is_static(mv):
            continue
        warns.append("相邻组首镜连续 %d 组同「景别＋运镜」：%s（首镜均为 %s）"
                     % (len(r), "、".join(gid for gid, _ in r), r[0][1]))
    # ★ 2026-10-11 修：原来这里另写了一份只有英文的集合，**漏了中文「固定 / 机位固定 / 定机位」**
    #   ⇒ 中文稿子里"固定"被当成**运动运镜**：高频套件误报、固定机位占比恒为 0。
    #   ★ 2026-11-20：统一走 `is_static()`（子串判定），⛔ 不再维护第二份定点集合。
    shots_safe = max(total_shots, 1)
    for k, c in suite_hist.most_common(20):
        # ★ 双条件：既要有数量、又要占全季镜数 ≥ suite_pct% —— 避免"小项目漏报 / 大项目误报"
        #   （只报"运动类运镜"的高频套件：固定机位是基线，重复不构成回声）
        if c < suite_min or c * 100.0 / shots_safe < suite_pct:
            continue
        mv = k.split(" + ", 1)[1] if " + " in k else "无运镜"
        if is_static(mv):
            continue
        sample = suite_sample.get(k, [])
        warns.append("高频构图套件「%s」出现 %d 次（占全季 %.0f%%，组：%s%s）"
                     % (k, c, c * 100.0 / shots_safe, "、".join(sample[:3]), " 等" if c > 3 else ""))

    total = max(total_shots, 1)
    # ★ 分布指标（2026-10-11 补）：固定机位是**基线**，不是例外；但**不设配额** ——
    #   配额会把"微推表现不安"这类正当用法一起禁掉（见 references/镜头语言.md §三）。
    static_shots = sum(c for k, c in move_hist.items() if is_static(k))
    moves_only = [(k, c) for k, c in move_hist.items() if not is_static(k)]
    top_move, top_n = max(moves_only, key=lambda x: x[1]) if moves_only else ("", 0)
    # 极宽安全网（**告警、不阻断**）：只抓"整篇一镜未停"这种极端，不做比例门槛
    if len(groups) >= 10 and static_shots == 0 and has_move > 0:
        warns.append("全篇 %d 组**没有一个固定机位镜头**（固定是基线，不是例外）"
                     "—— 疑似每镜都在动、平均用力；对照 `镜头语言.md` §三 / §五 复核" % len(groups))

    return {
        "total_shots": total_shots, "total_groups": len(groups),
        "static_shots": static_shots, "static_pct": static_shots * 100.0 / total,
        "top_move": top_move, "top_move_n": top_n, "top_move_pct": top_n * 100.0 / total,
        "size_hist": [(k, c, size_sample.get(k, [])) for k, c in size_hist.most_common()],
        "move_hist": move_hist.most_common(15),
        "suite_hist": [(k, c, suite_sample.get(k, [])) for k, c in suite_hist.most_common(20) if c >= 1],
        "no_size": no_size, "has_angle": has_angle, "has_move": has_move, "closeups": closeups,
        "move_pct": has_move * 100.0 / total, "angle_pct": has_angle * 100.0 / total,
        "size_pct": (total - no_size) * 100.0 / total,
        "blocks": blocks, "warns": warns, "runs": runs,
    }


def render(res, src, args) -> str:
    kind = res.get("input")
    label = {"table": "分镜组表", "prompt": "提示词"}.get(kind, "—")
    L = ["=" * 78, "镜头语言体检 ｜ 输入：%s ｜ 来源：%s" % (label, src),
         "规模：%d 组 / %d 镜" % (res["total_groups"], res["total_shots"]), "=" * 78, ""]
    for b in res["blocks"]:
        tag = ("  <== " + " / ".join(b["issues"])) if b["issues"] else ""
        dur = "%ss" % b["dur"] if b["dur"] else "--"
        print_n = " ".join(b["seq"])
        L.append("  %-12s %2d镜 %-5s %s%s" % (b["gid"], b["n"], dur, print_n, tag))
    L += ["", "-" * 78, "【核心指标】",
          "  写景别的镜头      %d/%d = %.0f%%   %s" % (res["total_shots"] - res["no_size"], res["total_shots"],
                                                        res["size_pct"], "✓" if res["no_size"] == 0 else "✗ 有镜头没写景别"),
          "  写机位/角度的镜头  %d/%d = %.0f%%" % (res["has_angle"], res["total_shots"], res["angle_pct"]),
          "  写运镜/机位行为的  %d/%d = %.0f%%   （**参考值**，⛔ 不作门 —— 是否写全是 A2 的事，是否运动是创作自由）"
          % (res["has_move"], res["total_shots"], res["move_pct"]),
          ("  未写机位/角度的    %d 个                （★ 表输入：空列 = 阻断，见下）"
           if kind == "table" else
           "  未写机位/角度的    %d 个                （建议补：只写景别，模型会自选且整组不换；不阻断）")
          % (res["total_shots"] - res["has_angle"]),
          "  特写镜头           %d 处            （全篇参考 5–10 处）" % res["closeups"],
          "  固定机位镜头       %d/%d = %.0f%%   （固定是**基线**，不是例外；⛔ 不设配额）"
          % (res["static_shots"], res["total_shots"], res["static_pct"]),
          "  最高频运动运镜     %s %d/%d = %.0f%%   （运镜是戏剧任务的函数，见 镜头语言.md §三）"
          % (res["top_move"] or "—", res["top_move_n"], res["total_shots"], res["top_move_pct"]), ""]
    L.append("【景别分布】")
    if res["size_hist"]:
        for k, c, smp in res["size_hist"]:
            L.append("  %-14s %4d  (%.0f%%)   组：%s" % (k, c, c * 100.0 / max(res["total_shots"], 1), "、".join(smp)))
    else:
        L.append("  （一个景别词都没识别到）")
    L.append("")
    L.append("【运镜分布（前 15）】")
    if res["move_hist"]:
        for k, c in res["move_hist"]:
            L.append("  %-20s %4d" % (k, c))
    else:
        L.append("  （未识别到任何运镜词 —— 全篇可能都是固定机位，对照避坑条 2）")
    L.append("")
    L.append("【高频构图套件（景别+运镜，≥%d 次）】" % args.suite_min)
    hits = [(k, c, s) for k, c, s in res["suite_hist"] if c >= args.suite_min]
    if hits:
        for k, c, smp in hits:
            L.append("  %-30s ×%d   组：%s" % (k, c, "、".join(smp)))
    else:
        L.append("  （无超阈值套件）")
    L.append("")
    L.append("【相邻组首镜连续同「景别＋运镜」（≥3 组）】")
    if res["runs"]:
        for r in res["runs"]:
            L.append("  %s   （首镜均为 %s）" % ("、".join(g for g, _ in r), r[0][1]))
    else:
        L.append("  （无）")
    L.append("")
    L.append("【告警汇总】%d 处" % len(res["warns"]))
    for w in res["warns"]:
        L.append("  ! " + w.strip())
    return "\n".join(L)
