# -*- coding: utf-8 -*-
"""镜头语言门回归：表 / 提示词两种输入 + 三态退出码。

跑法：python -m unittest tests.test_shot_language -v

为什么值得单独测：这道门曾出过两次问题 ——
  ① B 包同步时整个文件漏拷（发布质检判「内置文件缺失」）；
  ② 文件在、但只认提示词 txt，而它写在 P5.5（那时还没有提示词）⇒ 有门没入口。
这两个都不是「逻辑写错」，靠读代码看不出来，只能靠跑。
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "shot_language_check.py")
HEADER = ["组号", "分镜", "时长", "景别", "角度", "运镜", "功能", "内容", "台词", "站位", "出场资产"]

ROWS = [
    ["G01", "A1", 5, "中景", "平视", "机位固定", "叙事", "她推门进来", "", "门内", "CH01,SC01"],
    ["G01", "A2", 2, "特写", "平视", "微推", "反应", "手停在门把上", "", "同前", "CH01"],
    ["G01", "A3", 5, "近景", "平视", "机位固定", "对白", "她开口", "你回来了", "同前", "CH01"],
    ["G02", "A1", 6, "全景", "俯拍", "横移", "叙事", "灶台前的两个人", "", "灶台左", "CH01,CH02,SC02"],
    ["G02", "A2", 2, "特写", "仰拍", "机位固定", "反应", "她抬眼", "", "同前", "CH02"],
    ["G02", "A3", 4, "中景", "平视", "跟", "对白", "他转身", "先吃饭", "同前", "CH01,CH02"],
]


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def tsv(header, rows):
    lines = ["\t".join(str(c) for c in header)]
    lines += ["\t".join(str(c) for c in r) for r in rows]
    return "\n".join(lines) + "\n"


class ShotLanguageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, *args):
        return subprocess.run([sys.executable, SCRIPT] + list(args),
                              capture_output=True, text=True, encoding="utf-8")

    def table(self, rows, name="EP01_分镜组.tsv"):
        path = os.path.join(self.p, name)
        write(path, tsv(HEADER, rows))
        return path

    def test_clean_table_passes(self):
        r = self.run_script(self.table(ROWS))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("输入：分镜组表", r.stdout)

    def test_blank_cell_blocks_and_reports_location(self):
        rows = [list(x) for x in ROWS]
        rows[4][4] = ""                      # G02/A2 角度空
        r = self.run_script(self.table(rows))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("缺 角度", r.stdout)
        self.assertIn("G02/A2", r.stdout)    # 必须报得出组/镜，否则返工还得自己找

    def test_missing_move_column_blocks(self):
        header = [c for c in HEADER if c != "运镜"]
        rows = [[c for i, c in enumerate(r) if i != 5] for r in ROWS]
        path = os.path.join(self.p, "EP01_分镜组.tsv")
        write(path, tsv(header, rows))
        r = self.run_script(path)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("表头缺列", r.stdout)

    def test_three_column_table_blocks_when_named_explicitly(self):
        header = ["组号", "时长", "原剧本锚点"]
        rows = [["G01", 12, "推门"], ["G02", 12, "吃饭"]]
        path = os.path.join(self.p, "EP01_分镜组.tsv")
        write(path, tsv(header, rows))
        r = self.run_script(path)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("三列结构表", r.stdout)

    def test_prompt_input_still_works(self):
        text = ("【提示词正文】\n"
                "分镜组ID：G01\n分镜组时长：12\n"
                "△中景，平视，机位固定，她推门进来\n"
                "△特写，平视，微推，手停在门把上\n"
                "△近景，平视，跟拍，她开口\n")
        path = os.path.join(self.p, "EP01_提示词.txt")
        write(path, text)
        r = self.run_script(path)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("输入：提示词", r.stdout)

    def test_prompt_missing_move_blocks(self):
        # ⚠ 动作别用「推门 / 拉手」这类含运镜字的词 —— 提示词是文本识别，
        #   「推」会被 MOVE 词表吃成推镜（已知边界，见脚本 docstring）。
        text = ("分镜组ID：G01\n分镜组时长：12\n"
                "△中景，平视，她进屋来\n"
                "△特写，平视，微推，手停在门把上\n")
        path = os.path.join(self.p, "EP01_提示词.txt")
        write(path, text)
        r = self.run_script(path)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("没写运镜状态", r.stdout)

    def test_no_shot_lines_blocks(self):
        """空文件 / 纯说明文本不能假通过 —— 曾输出「1 组 0 镜、0/0=100%」并 rc=0。"""
        for body in ("", "这是一段说明，没有任何 △ 或 [Shot 1] 行。\n"):
            path = os.path.join(self.p, "EP01_提示词.txt")
            write(path, body)
            r = self.run_script(path)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("没有解析到任何镜头", r.stdout)

    def test_single_shot_is_warning_until_strict(self):
        rows = [["G01", "A1", 12, "中景", "平视", "机位固定", "对白", "一镜到底", "我不饿", "同前", "CH01"]]
        path = self.table(rows)
        r = self.run_script(path)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("单镜组", r.stdout)
        r2 = self.run_script(path, "--strict")
        self.assertEqual(r2.returncode, 1, r2.stdout + r2.stderr)

    def test_fixed_moves_are_not_an_echo(self):
        """连续 3 镜固定机位不该报「运镜回声」—— 固定是基线。"""
        rows = []
        for i in range(3):
            rows.append(["G01", "A%d" % (i + 1), 4, "中景", "平视", "机位固定",
                         "叙事", "同一个机位", "", "同前", "CH01"])
        r = self.run_script(self.table(rows))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("组内运镜回声", r.stdout)

    def test_skipped_row_blocks(self):
        """缺时长的行会被读表器跳过 —— 必须转成 BLOCK，⛔ 不能少检一镜还判 PASS。"""
        rows = [list(x) for x in ROWS]
        rows[4][2] = ""                       # G02/A2 时长空 ⇒ build_shots 会跳过这一镜
        r = self.run_script(self.table(rows))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("读不进来", r.stdout)

    def test_json_written_into_missing_dir(self):
        """--json 指到不存在的目录：要自己建，不能崩（崩溃的 rc=1 会被当成只有告警）。"""
        out = os.path.join(self.p, "sub", "dir", "_镜头语言.json")
        rows = [list(x) for x in ROWS]
        rows[4][4] = ""
        r = self.run_script(self.table(rows), "--json", out)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertTrue(os.path.isfile(out), r.stdout + r.stderr)
        with open(out, encoding="utf-8") as fh:
            payload = json.load(fh)
        self.assertEqual(payload["status"], "BLOCK")

    def test_json_status_pass(self):
        out = os.path.join(self.p, "_镜头语言.json")
        r = self.run_script(self.table(ROWS), "--json", out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(out, encoding="utf-8") as fh:
            payload = json.load(fh)
        self.assertEqual(payload["status"], "PASS")
        self.assertEqual(payload["input"], "table")


if __name__ == "__main__":
    unittest.main()
