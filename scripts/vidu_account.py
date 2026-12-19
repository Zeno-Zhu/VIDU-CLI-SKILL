from __future__ import annotations

import vidu_gate  # noqa: E402  额度四态门禁 / 成本预检 / 加速授权（默认不花积分）
from vidu_client import Vidu, tokens


def cmd_check(a):
    api = Vidu(account=a.account)
    q = api.quota()
    total = q["total"]
    if not total:
        tier = "查不到闲时额度"
    elif total >= 100:
        tier = "旗舰版（200 条/天）"
    elif total <= 30:
        tier = "专业版（20 条/天）"
    else:
        tier = "自定义额度（%d 条/天）" % total
    print("账号版本：%s" % tier)
    print("闲时额度：%d/%d（今天还能跑 %d 条）" % (q["used"], total, q["left"]))
    print("积分余额：%s" % q["credits"])
    print("进行中任务：%d 条（并发上限 100）" % len(api.inflight()))
    print("")
    print("单组时长 1—16 秒（目标 12—16）；默认只走闲时，不扣积分。")
    return 0


def cmd_quota(a):
    api = Vidu(account=a.account)
    q = api.quota()
    print("闲时 %d/%d（余 %d）｜状态 %s｜积分 %s｜进行中 %d"
          % (q["used"], q["total"], q["left"],
             vidu_gate.STATE_LABEL.get(q["state"], q["state"]),
             q["credits"], len(api.inflight())))
    if q["state"] == "noqual":
        print("  ⚠ total=0 = 该账号没有闲时资格（不是「不在闲时窗口」）；等多久都不会变成有额度")
        print("  ⇒ 换有资格的账号；或用户明确同意后用 --accelerate --confirm-credits（半价）")
    elif q["state"] == "unknown":
        print("  ⛔ 读不到额度 ⇒ 批量会被门禁拦住（默认不花积分）")
    return 0


def cmd_accounts(a):
    t = tokens()
    if not t:
        print("未配置任何账号")
        return 1
    for n in sorted(t):
        try:
            q = Vidu(token=t[n]).quota()
            print("账号%-2s 闲时 %d/%d（余 %d）　%-6s  积分 %s"
                  % (n or "-", q["used"], q["total"], q["left"],
                     vidu_gate.STATE_LABEL.get(q["state"], q["state"]), q["credits"]))
        except Exception as e:
            print("账号%-2s ✗ %s" % (n or "-", e))
    return 0


def gate(api, need, quiet=False, accelerate=False):
    """提交前的额度门禁（★ 四态，宁停不投）：有资格有余量才放行。

    · 耗尽 / **无闲时资格** / 读不到额度 → 一律停（返回 False，调用方 exit 2，成功返回允许条数）
    · `accelerate=True` 只该来自命令行 `--accelerate`（用户当次明确要求）
    ⛔ 不做「额度用尽自动切半价加速」这类隐式升级。
    """
    q = api.quota()
    g = vidu_gate.gate_check(q, need, accelerate)
    if not g["ok"]:
        vidu_gate.stop_panel(q, need, g["msg"])
        return False
    if not quiet and not accelerate:
        print("闲时可用 %d，本轮计划 %d，允许 %d" % (q["left"], need, g["allow"]))
    return g["allow"]


def _mode_label(mode, accel):
    """一句话说清这次走的是哪一档 —— ★ 回复里也必须写明。"""
    if accel:
        return "nopeak + 加速（★★ 半价积分，仅用户明确要求时使用）"
    return ("nopeak（闲时创作，0 积分）" if mode == "nopeak"
            else "normal（★★ 消耗积分｜仅用户明确要求时使用）")


# ─────────────────────── 命令：提交 ───────────────────────
