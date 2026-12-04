# -*- coding: utf-8 -*-
"""闲时额度门禁（四态）＋ 加速档授权（2026-12-05 口径）

口径（用户定，⛔ 不许放宽）：
  · **默认一律不花积分**：只走 `schedule_mode=nopeak`（0 积分）
  · 加速档 `nopeak_accelerated=true`（半价）**只在用户当次明确要求时**用；
    ⛔ 不做「额度用尽自动切半价加速」这类隐式升级
  · `nopeak_quota.total = 0` = 该账号**没有闲时资格**（不是「不在窗口」）；
    `used == total` = 当天耗尽；两种都停车（退出码 2）
  · 读不到额度 ⇒ 也不投（⛔ 不把判断交给平台兜底）

本文件只测纯判据（不发网络请求）。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import vidu_gate  # noqa: E402


def q(state, used=0, total=0, left=0, credits=1000):
    return {"state": state, "used": used, "total": total,
            "left": left, "credits": credits}


class GateTest(unittest.TestCase):
    def test_ok_allow_is_min_of_left_and_need(self):
        g = vidu_gate.gate_check(q("ok", used=3, total=200, left=197), 250)
        self.assertTrue(g["ok"])
        self.assertEqual(g["allow"], 197)

    def test_exhausted_stops(self):
        self.assertFalse(vidu_gate.gate_check(q("exhausted", used=200, total=200), 10)["ok"])

    def test_noqual_stops_even_at_night(self):
        """total=0 = 没有资格；⛔ 旧口径「等夜里」会让人整夜空转。"""
        g = vidu_gate.gate_check(q("noqual"), 10)
        self.assertFalse(g["ok"])
        self.assertEqual(g["code"], 2)
        self.assertIn("资格", g["msg"])

    def test_unknown_stops_instead_of_platform_fallback(self):
        self.assertFalse(vidu_gate.gate_check(q("unknown"), 10)["ok"])

    def test_default_never_auto_accelerates(self):
        """★ 核心红线：额度没了也必须停，⛔ 不能自己切加速。"""
        for st in ("exhausted", "noqual", "unknown"):
            self.assertFalse(vidu_gate.gate_check(q(st), 10, accelerate=False)["ok"], st)

    def test_accelerate_is_opt_in_only(self):
        self.assertTrue(vidu_gate.gate_check(q("noqual"), 10, accelerate=True)["ok"])

    def test_compat_nopeak_keys(self):
        """本仓用 nopeak_* 键、简版包用 total/used/left —— 两套都要认。"""
        g = vidu_gate.gate_check({"nopeak_state": "noqual", "nopeak_total": 0,
                                 "nopeak_used": 0, "nopeak_left": 0}, 5)
        self.assertFalse(g["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
