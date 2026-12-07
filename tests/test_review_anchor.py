# -*- coding: utf-8 -*-
"""剧本审核报告门（公开版口径：位置锚点降级为告警）

口径：
  · 结构性错误（缺章节 / 级签非法 / **缺位置字段** / 问题超限）⇒ 退出码 2
  · 位置写不出、或对不上剧本 ⇒ **只告警**（退出码 1），不阻断
    —— 强锚点硬门是付费包的强化，公开包不给

本文件只测退出码与告警口径，不测内容判据（那是模型的事）。
"""
from __future__ import annotations

import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "script_review_check.py"

PLAY = """第1集
1-1：日 内 客厅
人物：林桂芳、小陈
△林桂芳把洗洁精放在桌上。
林桂芳：这一桶能兑三瓶。
"""

REPORT_GOOD = """# 《测试》剧本审核报告

## 一、审核结论

整体判断：建议局部优化

合规概况：红灯 0 项 / 黄灯 0 项

## 二、建议保留的亮点

1. **开场** —— 物件先入画。

## 三、重点问题与优化建议

### 1. 中段原地打转【建议优化】

- 位置：第1集 / 1-1 / 客厅
- 问题：商品出现后没有新信息
- 影响：观众会快进
- 建议：加一次价格异议

## 五、最终建议

主体结构保留，只改中段。
"""

REPORT_BAD_ANCHOR = REPORT_GOOD.replace("第1集 / 1-1 / 客厅", "第9集 / 9-9 / 火星")
REPORT_NO_POS = REPORT_GOOD.replace("- 位置：第1集 / 1-1 / 客厅\n", "")


def run(report: str, play: str = PLAY, strict: bool = False) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory() as d:
        rp, sp = Path(d) / "报告.md", Path(d) / "剧本.txt"
        io.open(rp, "w", encoding="utf-8").write(report)
        io.open(sp, "w", encoding="utf-8").write(play)
        cmd = [sys.executable, str(SCRIPT), "--report", str(rp), "--script", str(sp)]
        if strict:
            cmd.append("--strict")
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


class ReviewGateTest(unittest.TestCase):
    def test_good_anchor_passes(self):
        r = run(REPORT_GOOD)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_bad_anchor_does_not_block(self):
        """★ 公开版红线：位置对不上不得阻断（旧版是 BLOCK）。"""
        r = run(REPORT_BAD_ANCHOR)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("位置没能对上", r.stdout)
        self.assertNotIn("BLOCK", r.stdout)

    def test_bad_anchor_fails_only_under_strict(self):
        r = run(REPORT_BAD_ANCHOR, strict=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)

    def test_missing_position_still_blocks(self):
        r = run(REPORT_NO_POS)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
