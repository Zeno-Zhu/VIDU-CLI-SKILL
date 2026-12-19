# -*- coding: utf-8 -*-
"""init_env.py —— 一次性初始化：查 Python、查配置、连服务器自检。

用法
    python scripts/init_env.py                  # 交互式，一步步来
    python scripts/init_env.py --check          # 只检查，不写任何配置（0=就绪 / 2=未就绪）
    python scripts/init_env.py --token <值>      # 直接写入（本机配置用）
    python scripts/init_env.py --with-browser   # 额外检查网页兜底通道（Edge + websocket-client）
    python scripts/init_env.py --open-login     # 按用户要求打开 Vidu
    python scripts/init_env.py --check --no-browser   # 无人值守：不弹浏览器

★ 环境口径：本包不处理本机配置之外的事情。--check 只读状态，返回 0 就绪 / 2 未就绪；
  未就绪只暂停在线操作。本地数据照常交付，不索取凭据。
  默认用户已经买过会员，绝不引导购买 / 开通 / 升级。
  --no-browser 或 VIDU_NO_BROWSER=1 可完全关掉自动打开浏览器。

配置优先读取已有环境，显式配置只写用户目录：
    · ~/.vidu-cli-skill/token.txt（老版本习惯，兼容保留）
"""
from __future__ import annotations

import argparse
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vidu_environment import (
    BAD, EDGE_CANDIDATES, HERE, OK, ROOT, WARN, current_token, mask, open_login_page, run,
    save_state, say, write_token_file
)


def step_python():
    v = sys.version_info
    ok = (v.major, v.minor) >= (3, 9)
    say("      版本 %d.%d.%d  %s" % (v.major, v.minor, v.micro, "OK" if ok else "太旧，需要 3.9+"))
    say("      位置 %s" % sys.executable)
    if not ok:
        say("      去 python.org 装个新的，勾上 Add python.exe to PATH")
    return ok


def step_browser(no_pip=False):
    say("      （网页兜底通道，可选）")
    try:
        import websocket  # noqa: F401
        say("%s 依赖 websocket-client 已安装" % OK)
    except ImportError:
        say("%s 缺少可选的网页依赖，跳过网页检查" % WARN)
        return False
    edge = next((p for p in EDGE_CANDIDATES if os.path.exists(p)), "")
    if edge:
        say("%s Edge 已安装：%s" % (OK, edge))
        return True
    say("%s 没找到 Edge（不影响直连，只是没有网页兜底）" % WARN)
    return False


def probe(tok):
    sys.path.insert(0, HERE)
    try:
        import vidu
        api = vidu.Vidu(token=tok)
        q = api.quota()
        live = api.inflight()
    except SystemExit:
        raise
    except Exception as e:
        return None, str(e)
    if q.get("credits") is None and not q.get("total"):
        return None, "服务器没返回额度，配置可能不对"
    return {"total": q["total"], "used": q["used"], "left": q["left"],
            "credits": q["credits"], "inflight": len(live)}, ""


def main():
    ap = argparse.ArgumentParser(description="Vidu 统一包 —— 一次性环境自检")
    ap.add_argument("--check", action="store_true", help="只检查，不写任何配置（0=就绪 / 2=未就绪）")
    ap.add_argument("--token", default="", help="直接写入（本机配置用）")
    ap.add_argument("--account", type=int, default=None, help="多账号：用第几个")
    ap.add_argument("--with-browser", action="store_true", help="额外检查网页兜底通道")
    ap.add_argument("--no-browser", action="store_true", help="环境检查时不自动打开浏览器")
    ap.add_argument("--open-login", action="store_true", help="按用户要求打开 Vidu")
    ap.add_argument("--no-pip", action="store_true")
    a = ap.parse_args()

    if a.open_login and not a.check:
        say("  环境检查")
        open_login_page(force=True)
        return 0

    say("=" * 58)
    say("  Vidu 漫剧工作流 —— 环境检查")
    say("  包目录：%s" % ROOT)
    say("=" * 58)
    say()
    say("[1/3] Python")
    ok_py = step_python()
    if not ok_py:
        return 1
    say()

    say("[2/3] 依赖")
    say("      提交/查询/下载/生图只用 Python 标准库，不需要 pip install 任何东西。")
    if a.with_browser:
        step_browser(a.no_pip or a.check)
    say()

    say("[3/3] Token")
    tok = (a.token or "").strip() or current_token()
    if a.token and not a.check:
        say("      已写入 %s" % write_token_file(tok.strip()))
        tok = tok.strip()
    elif tok:
        say("      检测到已有配置。")
    else:
        say("Vidu 通道未就绪，仅暂停在线操作。本地配置、资产、分镜、草稿、作业单和对账可继续。")
        return 2

    say("-" * 58)
    say("连一下服务器看看…")
    q, err = probe(tok)
    if not q:
        say("%s 连不上：%s" % (BAD, err))
        say("     检查网络后重试。")
        if not a.check:
            save_state({"ok": False, "error": err})
        return 1

    say("  账号档位  %s" % ("旗舰版（200 条/天）" if q["total"] >= 100 else
                            ("专业版（20 条/天）" if q["total"] else "未识别")))
    say("  闲时额度  %d/%d（今天还能跑 %d 条）" % (q["used"], q["total"], q["left"]))
    say("  积分余额  %s" % q["credits"])
    say("  进行中    %d 条" % q["inflight"])
    say()
    say("=" * 58)
    say("  Vidu 通道就绪，提交仍须核对授权与额度。")
    say("=" * 58)
    if not a.check:
        save_state({"ok": True, "nopeak_total": q["total"], "nopeak_used": q["used"],
                "credits": q["credits"]})
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
