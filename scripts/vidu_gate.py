# -*- coding: utf-8 -*-
"""vidu_gate.py —— 闲时额度门禁 ＋ 成本预检（★ 默认不花积分）

从 CLI 主文件抽出（2026-12-05；本仓 `vidu_cli.py` / 渠道包 `vidu.py` 同一份）：
那支文件加上这层逻辑就破硬线，而"要不要提交"的判据本身是**纯规则**，
和 HTTP / CLI 装配无关，适合独立成模块，也便于三个包共用同一口径。

═══ 三条口径（用户 2026-12-05 定，⛔ 不许放宽）═══
① **默认一律不花积分**：只走 `nopeak` 0 积分档；⛔ 不做"额度用尽自动切半价加速"。
② **宁停不投**：`exhausted` / `noqual` / `unknown` 三种都停车（退出码 2），
   读不到额度也不交给平台兜底（那等于允许静默按 normal 计费）。
③ **加速档要两道确认**：`--accelerate` + `--confirm-credits`，且先打印预估总积分。

`gate_check` / `prepare_cost` 都是纯判据（只读报价，不建单），可直接单测 —— 见 `tests/test_quota_gate.py`。
"""
from __future__ import annotations

STATE_LABEL = {"ok": "有资格", "exhausted": "当天耗尽",
               "noqual": "无闲时资格", "unknown": "读不到额度"}


def _state(q):
    """兼容两套键名：本仓 `nopeak_state` / 简版渠道包的 `state`。"""
    return q.get("nopeak_state") or q.get("state") or "unknown"


def _left(q):
    return int(q.get("nopeak_left", q.get("left")) or 0)


def _used(q):
    return int(q.get("nopeak_used", q.get("used")) or 0)


def _total(q):
    return int(q.get("nopeak_total", q.get("total")) or 0)


def gate_check(q, need, accelerate=False):
    """★ 提交前的额度门 —— 返回 {ok, allow, code, msg}。

    · 有资格有余量 → 放行，按条投（能投几条投几条）
    · 当天耗尽 / 没有资格 / 读不到额度 → **停车**（code 2）
    · 只有 `accelerate=True`（用户当次明确要求）才允许走半价积分档

    ★ `q` 来自 `Vidu.quota()`，四态见 `nopeak_state`；`accelerate` 只该来自命令行开关。
    """
    st = _state(q)
    left = _left(q)
    if accelerate:
        return {"ok": True, "allow": int(need), "code": 0,
                "msg": "加速档（半价积分，不走闲时额度）：预算由成本预检卡"}
    if st == "unknown":
        return {"ok": False, "allow": 0, "code": 2,
                "msg": "读不到闲时额度 ⇒ 不投（默认不花积分，⛔ 不把判断交给平台兜底）"}
    if st == "noqual":
        return {"ok": False, "allow": 0, "code": 2,
                "msg": "该账号没有闲时资格（total=0，不是「窗口外」）⇒ 停车"}
    if st == "exhausted" or left <= 0:
        return {"ok": False, "allow": 0, "code": 2,
                "msg": "今日闲时额度已用尽（%d/%d）⇒ 停车" % (_used(q), _total(q))}
    return {"ok": True, "allow": min(left, int(need)), "code": 0, "msg": ""}


def stop_panel(q, need, why):
    """停车面板：三选一，⛔ 不替用户选、⛔ 不自动切加速。"""
    print("=" * 66)
    print(" 停车：%s" % why)
    print("=" * 66)
    print(" 闲时：%d/%d（状态：%s）　本次需要：%d 条"
          % (_used(q), _total(q), STATE_LABEL.get(_state(q), _state(q)), need))
    print(" 积分余额：%s" % q.get("credits"))
    print("")
    print(" 可选（都要用户点头，脚本不替你选）：")
    print("   A. 换账号：--account N（先 accounts 看谁有闲时资格）")
    print("   B. 等次日 0 点重置后用同一条命令续跑（台账已投的会自动跳过）")
    print("   C. 用积分加速（半价）：--accelerate --confirm-credits")
    print("      ⇒ 会先打印本次预估总积分，再提交")
    print("=" * 66)


def quote_cost(cli, job, mode, accelerate=False):
    """只读报价（不建单、不扣费）。读不到返回 None。"""
    typ = job.get("type") or "character2video"
    path = ("/vidu/v1/tasks/credits?type=%s&settings.duration=%d&settings.resolution=%s"
            "&settings.aspect_ratio=%s&settings.model_version=%s&settings.sample_count=1"
            "&settings.schedule_mode=%s"
            % (typ, int(job.get("duration") or 5), job.get("resolution") or "1080p",
               job.get("ratio") or "9:16", job.get("model_version") or "3.4", mode))
    if accelerate:
        path += "&settings.nopeak_accelerated=true"
    _, j = cli.jget(path)
    if isinstance(j, dict) and j.get("cost_credits") is not None:
        return int(j.get("cost_credits") or 0)
    return None


def preflight_cost(jobs, cli, mode, accelerate=False):
    """按「时长 × 条数」只读报价，打印本次预估总积分。返回 (total, unknown)。

    0 积分档（nopeak 且不加速）不发请求 —— 成本恒为 0，没必要打接口。
    """
    if mode == "nopeak" and not accelerate:
        return 0, 0
    stat = {}
    for j in jobs:
        k = (int(j.get("duration") or 5), j.get("resolution") or "1080p")
        stat[k] = stat.get(k, 0) + 1
    tag = "加速档（半价）" if accelerate else "normal（全价）"
    rows, total, unknown = [], 0, 0
    head = jobs[0] if jobs else {}
    for (dur, res), n in sorted(stat.items()):
        one = quote_cost(cli, {"duration": dur, "resolution": res,
                               "ratio": head.get("ratio"),
                               "model_version": head.get("model_version"),
                               "type": head.get("type")}, mode, accelerate)
        if one is None:
            unknown += n
            rows.append("  %2ds × %-4d → ⚠ 报价读不到" % (dur, n))
            continue
        total += one * n
        rows.append("  %2ds × %-4d → %d 积分/条" % (dur, n, one))
    print("★ 预估成本（%s）：%d 条，合计约 %d 积分" % (tag, len(jobs), total))
    for r in rows:
        print(r)
    return total, unknown


def prepare_cost(jobs, cli, mode, accelerate, confirm):
    """成本预检 + 授权门（★ 默认不花积分）。返回 (ok, code)：False 表示不投。"""
    if mode == "nopeak" and not accelerate:
        return True, 0
    total, unknown = preflight_cost(jobs, cli, mode, accelerate)
    if unknown:
        print("⛔ 有 %d 条读不到报价 ⇒ 不投（价格不明就不花钱）" % unknown)
        return False, 2
    credits = cli.quota().get("credits")
    if credits is not None and total > int(credits):
        print("⛔ 预估 %d 积分 > 余额 %d ⇒ 不投（降条数或换账号）" % (total, int(credits)))
        return False, 2
    if accelerate and not confirm:
        print("⛔ 加速档要花积分（预估 %d 积分），未给 --confirm-credits ⇒ 只报成本、不提交" % total)
        print("  ⇒ 确认要花就重跑并加 --confirm-credits；不想花钱就换有闲时资格的账号 / 等次日")
        return False, 2
    return True, 0
