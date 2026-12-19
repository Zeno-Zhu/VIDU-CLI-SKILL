# -*- coding: utf-8 -*-
"""vidu.py —— Vidu 统一客户端（纯 Python，零第三方依赖）

激活码：包内带 scripts/license.py 才校验，没有就跳过。

命令
    python scripts/vidu.py check                  # 额度 + 积分 + 档位（授权在线操作前）
    python scripts/vidu.py quota                  # 同上，只打数
    python scripts/vidu.py accounts               # 多账号额度
    python scripts/vidu.py submit --prompt-file G01.txt --image 人物/男主.png --duration 12
    python scripts/vidu.py batch  --jobs jobs.tsv # 作业表批量（带台账，断了能续）
    python scripts/vidu.py run    --jobs jobs_vidu.json   # 作业单批量（带门禁）
    python scripts/vidu.py status                 # 查台账进度
    python scripts/vidu.py pull   --out ./out      # 下载已完成（只认无水印）
    python scripts/vidu.py image  --prompt "…" --name 男主 --tail min
    python scripts/vidu.py card   --name 太极拳 --prompt-file …/prompt.txt
    python scripts/vidu.py lib                    # 符库：内置常用符 + 自己做的
    python scripts/vidu.py lib --show 符-常用运镜

本机配置来源，先找到先用：
    1. 环境变量 VIDU_TOKEN / VIDU_TOKEN_1..N
    2. ~/.vidu-cli-skill/token.txt          （初始化脚本会写这里）

    账号由本机维护。多账户按编号选择。
    不读取项目目录或父目录中的配置。

★ 参数唯一口径：references/20-渠道参数.md
"""
from __future__ import annotations

import argparse
import os
import sys

sys.dont_write_bytecode = True
from work_paths import output_path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vidu_client import load_dotenv, DEFAULT_LEDGER, DEFAULT_RATIO, DEFAULT_RESOLUTION, ROOT, TAILS, Vidu, tokens
from vidu_payload import build_image_payload, build_video_payload
from vidu_ledger import _led_key, cmd_pull, cmd_status, load_ledger
from vidu_account import cmd_accounts, cmd_check, cmd_quota, gate
from vidu_submit import cmd_batch, cmd_run, cmd_submit
from vidu_image import cmd_image
from vidu_cards import cmd_card, cmd_lib


def main():
    # 激活码：包内有 license.py 才校验，没有就跳过
    try:
        from license import ensure_activated  # type: ignore
    except Exception:
        ensure_activated = None
    if ensure_activated and not ensure_activated():
        return 3

    ap = argparse.ArgumentParser(description="Vidu 统一客户端（提交/查询/下载/生图/做符/符库）")
    ap.add_argument("--account", type=int, default=None, help="用哪个账号（环境变量 VIDU_TOKEN_N）")
    ap.add_argument("--ledger", default=DEFAULT_LEDGER, help="台账路径")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("check", help="额度 + 积分 + 档位").set_defaults(fn=lambda a: cmd_check(a))
    sub.add_parser("quota", help="只打额度数字").set_defaults(fn=lambda a: cmd_quota(a))
    sub.add_parser("accounts", help="多账号额度").set_defaults(fn=lambda a: cmd_accounts(a))

    p = sub.add_parser("submit", help="提交一条")
    p.add_argument("--prompt", default="")
    p.add_argument("--prompt-file", default="")
    p.add_argument("--image", action="append", default=[], help="可重复，顺序对应 pn1/pn2…")
    p.add_argument("--audio", action="append", default=[], help="音色参考，可重复（≤3），对应 vm1…")
    p.add_argument("--duration", type=int, default=12, help="1—16 整数秒，目标 12—16")
    p.add_argument("--ratio", default=DEFAULT_RATIO)
    p.add_argument("--resolution", default=DEFAULT_RESOLUTION)
    p.add_argument("--type", default="character2video", choices=["character2video", "img2video"])
    p.add_argument("--mode", choices=["nopeak", "normal"], default="nopeak")
    p.add_argument("--accelerate", action="store_true",
                   help="★★ 闲时加速档（半价积分 settings.nopeak_accelerated）；仅用户明确要求时用，还须 --confirm-credits")
    p.add_argument("--confirm-credits", action="store_true",
                   help="确认本次可以花积分（加速档必填；缺省只报预估成本、不提交）")
    p.add_argument("--model", default="", help="一般不用填（默认 3.4）")
    p.add_argument("--count", type=int, default=1)
    p.add_argument("--name", default="")
    p.add_argument("--ledger", default=argparse.SUPPRESS)
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=lambda a: cmd_submit(a))

    p = sub.add_parser("batch", help="作业表批量（TSV，五列）")
    p.add_argument("--jobs", required=True)
    p.add_argument("--ratio", default=DEFAULT_RATIO)
    p.add_argument("--resolution", default=DEFAULT_RESOLUTION)
    p.add_argument("--type", default="character2video")
    p.add_argument("--mode", choices=["nopeak", "normal"], default="nopeak")
    p.add_argument("--accelerate", action="store_true",
                   help="★★ 闲时加速档（半价积分 settings.nopeak_accelerated）；仅用户明确要求时用，还须 --confirm-credits")
    p.add_argument("--confirm-credits", action="store_true",
                   help="确认本次可以花积分（加速档必填；缺省只报预估成本、不提交）")
    p.add_argument("--duration", type=int, default=12)
    p.add_argument("--pause", type=float, default=1.0)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true", help="已提交过的也重交")
    p.add_argument("--ledger", default=argparse.SUPPRESS)
    p.set_defaults(fn=lambda a: cmd_batch(a))

    p = sub.add_parser("run", help="作业单批量（jobs_vidu.json）")
    p.add_argument("--jobs", required=True)
    p.add_argument("--job", default="", help="只跑某一组")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--mode", choices=["nopeak", "normal"], default="nopeak")
    p.add_argument("--accelerate", action="store_true",
                   help="★★ 闲时加速档（半价积分 settings.nopeak_accelerated）；仅用户明确要求时用，还须 --confirm-credits")
    p.add_argument("--confirm-credits", action="store_true",
                   help="确认本次可以花积分（加速档必填；缺省只报预估成本、不提交）")
    p.add_argument("--pause", type=float, default=1.0)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--ledger", default=argparse.SUPPRESS)
    p.set_defaults(fn=lambda a: cmd_run(a))

    p = sub.add_parser("status", help="查台账进度")
    p.add_argument("--jobs", default="")
    p.add_argument("--ledger", default=argparse.SUPPRESS)
    p.set_defaults(fn=lambda a: cmd_status(a))

    p = sub.add_parser("pull", help="下载已完成（只认无水印）")
    p.add_argument("--out", default=os.path.abspath("out"))
    p.add_argument("--jobs", default="")
    p.add_argument("--suffix", default="", help="落盘后缀，例如 _vidu")
    p.add_argument("--allow-watermark", action="store_true")
    p.add_argument("--ledger", default=argparse.SUPPRESS)
    p.set_defaults(fn=lambda a: cmd_pull(a))

    p = sub.add_parser("image", help="生图（资产图 / 参考图）")
    p.add_argument("--prompt", default="")
    p.add_argument("--prompt-file", default="", help="每行一条；『标题||正文』可指定文件名")
    p.add_argument("--ref", action="append", default=[], help="参考图，可重复（给了就是 r2i）")
    p.add_argument("--name", default="")
    p.add_argument("--out", default=os.path.abspath("out"))
    p.add_argument("--ratio", default=DEFAULT_RATIO)
    p.add_argument("--resolution", default=DEFAULT_RESOLUTION)
    p.add_argument("--model", default="pro",
                   help="别名见 IMG_MODELS：pro(2.6) / fast(2.6) / base / legacy(2.5 回退)")
    p.add_argument("--count", type=int, default=1)
    p.add_argument("--mode", choices=["normal", "nopeak"], default="normal",
                   help="生图默认花积分；r2i 不支持闲时")
    p.add_argument("--tail", default="min", choices=list(TAILS),
                   help="尾缀：min 真人写实（默认）/ mid 带字面板 / full 动漫 / none")
    p.add_argument("--interval", type=float, default=5.0)
    p.add_argument("--timeout", type=int, default=900)
    p.add_argument("--allow-watermark", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=lambda a: cmd_image(a))

    p = sub.add_parser("card", help="做一张符（16:9 能力面板）")
    p.add_argument("--prompt", default="")
    p.add_argument("--prompt-file", default="")
    p.add_argument("--name", default="")
    p.add_argument("--meta", default="", help="meta.json 路径（入库用）")
    p.add_argument("--tag", action="append", default=[])
    p.add_argument("--ref", action="append", default=[])
    p.add_argument("--out", default="")
    p.add_argument("--ratio", default="16:9")
    p.add_argument("--resolution", default=DEFAULT_RESOLUTION)
    p.add_argument("--model", default="pro")
    p.add_argument("--tail", default="mid", choices=list(TAILS),
                   help="带字面板默认 mid；full 会把小字糊掉")
    p.add_argument("--wait", type=int, default=300)
    p.add_argument("--no-lib", action="store_true")
    p.add_argument("--allow-watermark", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=lambda a: cmd_card(a))

    p = sub.add_parser("lib", help="符库：列出 / 搜索 / 详情 / 补录 / 移除")
    p.add_argument("--q", default="")
    p.add_argument("--tag", action="append", default=[])
    p.add_argument("--show", default="")
    p.add_argument("--status", default="", choices=["", "候选", "定稿", "弃用"])
    p.add_argument("--grade", default="", help="按评级筛：S / A+ / A / B / C（A 会带出 A+）")
    p.add_argument("--add", default="")
    p.add_argument("--rm", default="")
    p.set_defaults(fn=lambda a: cmd_lib(a))

    a = ap.parse_args()
    local = a.cmd in ("run", "batch", "submit") and a.dry_run and a.mode == "nopeak" and not a.accelerate
    if not local:
        load_dotenv()
    jobs = getattr(a, "jobs", "")
    if jobs and a.cmd in ("status", "pull"):
        import json
        with open(jobs, encoding="utf-8") as f:
            doc = json.load(f)
        rows = doc.get("jobs", []) if isinstance(doc, dict) else doc
        if ((isinstance(doc, dict) and doc.get("channel", "vidu-q4") != "vidu-q4")
                or any(row.get("executor", "vidu") != "vidu" for row in rows)):
            print("[BLOCK] 请用项目对应的渠道查询或下载")
            return 2
    if not a.ledger:
        folder = os.path.dirname(os.path.abspath(jobs)) if jobs else os.path.abspath("out")
        a.ledger = os.path.join(folder, "_台账.json")
    if a.cmd in ("run", "submit", "batch"):
        output_path(a.ledger)
    if a.cmd == "run" and not a.dry_run:
        output_path(jobs)
    if getattr(a, "out", None):
        output_path(a.out)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main() or 0)
