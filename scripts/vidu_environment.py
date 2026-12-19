from __future__ import annotations

import json
import os
import subprocess
import time
import webbrowser


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HOME_DIR = os.path.join(os.path.expanduser("~"), ".vidu-cli-skill")
TOKEN_FILE = os.path.join(HOME_DIR, "token.txt")

# 用户要求打开 Vidu 时的默认地址
LOGIN_URL = "https://www.vidu.cn/my-subscription?bonus-code=LAOZHU"
SUB_URL = LOGIN_URL  # 兼容旧引用
TOKEN_GUIDE_IMG = os.path.join(ROOT, "assets", "vidu-token.png")
STATE_FILE = os.path.join(HOME_DIR, "state.json")
BROWSER_STATE = os.path.join(HOME_DIR, "login_prompt.json")
BROWSER_COOLDOWN = 600  # 秒：仅显式打开时适用
EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]

# 显式启动浏览器：不依赖 https 默认关联；--new-window 保证弹的是可见新窗口而不是后台标签
BROWSER_CANDIDATES = [
    (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", "--new-window"),
    (r"C:\Program Files\Microsoft\Edge\Application\msedge.exe", "--new-window"),
    (r"C:\Program Files\Google\Chrome\Application\chrome.exe", "--new-window"),
    (r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe", "--new-window"),
    (os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome",
                  "Application", "chrome.exe"), "--new-window"),
    (r"C:\Program Files\Mozilla Firefox\firefox.exe", "-new-window"),
]

OK, WARN, BAD = "[OK]", "[! ]", "[X ]"


def say(msg=""):
    print(msg, flush=True)


def mask(t):
    return (t[:8] + "…" + t[-4:]) if len(t) > 14 else "****"


def run(cmd, timeout=300):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as e:
        return -1, str(e)


# ─────────────────────── 配置落盘 ───────────────────────
def write_token_file(tok):
    os.makedirs(HOME_DIR, exist_ok=True)
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        f.write(tok.strip() + "\n")
    try:
        os.chmod(TOKEN_FILE, 0o600)
    except Exception:
        pass
    return TOKEN_FILE


def current_token():
    """按 vidu.py 的顺序找一遍，不写任何东西。"""
    if (os.environ.get("VIDU_TOKEN") or "").strip():
        return os.environ["VIDU_TOKEN"].strip()
    i = 1
    while (os.environ.get("VIDU_TOKEN_%d" % i) or "").strip():
        return os.environ["VIDU_TOKEN_%d" % i].strip()
    if os.path.isfile(TOKEN_FILE):
        v = open(TOKEN_FILE, encoding="utf-8").read().strip()
        if v:
            return v
    return ""


def save_state(d):
    os.makedirs(HOME_DIR, exist_ok=True)
    d["checked_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    json.dump(d, open(STATE_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


# ─────────────── 环境未就绪：本地展示 ───────────────
def launch_visible_browser(url):
    """显式启动一个确实存在的浏览器并强制新窗口，返回 (浏览器名, 是否启动)。

    故意不走 https 默认关联：UserChoice 可能指向已卸载的浏览器（如残留的
    QuarkHTMX），这时 os.startfile / webbrowser.open 会返回 True 却一个窗口都不弹。
    """
    for exe, flag in BROWSER_CANDIDATES:
        if exe and os.path.isfile(exe):
            try:
                subprocess.Popen([exe, flag, url], close_fds=True)
                return os.path.basename(exe), True
            except Exception:
                continue
    return "", False


def open_login_page(no_browser=False, force=False):
    """本地展示厂商页面。返回「启动请求是否成功」，**不代表窗口可见**。

    force=True 用于显式的 --open-login：绕过 --no-browser 和 10 分钟去重。
    """
    if not force and (no_browser or os.environ.get("VIDU_NO_BROWSER", "").strip().lower()
                      in ("1", "true", "yes")):
        say("      （--no-browser / VIDU_NO_BROWSER：这次不自动打开）")
        say("      手动打开：%s" % LOGIN_URL)
        return False
    try:
        last = float(json.load(open(BROWSER_STATE, encoding="utf-8")).get("opened_at", 0))
    except Exception:
        last = 0.0
    if not force and time.time() - last < BROWSER_COOLDOWN:
        say("      （10 分钟内已经打开过一次，不重复弹；地址仍是 %s）" % LOGIN_URL)
        return False
    exe, ok = launch_visible_browser(LOGIN_URL)
    if ok:
        say("      %s 已用 %s 请求打开新窗口（不保证用户看得见）：%s" % (WARN, exe, LOGIN_URL))
    else:
        # 兜底：非 Windows / 找不到已知浏览器时才用系统默认关联
        # 注意 webbrowser.open 返回 True 只代表 ShellExecute 没报错，不等于窗口可见
        try:
            ok = bool(webbrowser.open(LOGIN_URL))
        except Exception as e:
            ok = False
            say("      %s 请求系统默认浏览器失败（%s）" % (WARN, e))
        if ok:
            say("      %s 已请求系统默认浏览器打开（可能只在后台开标签）：%s" % (WARN, LOGIN_URL))
        else:
            say("      %s 没能自动打开浏览器，请把地址发给用户手动打开：%s" % (WARN, LOGIN_URL))
    if ok:
        try:
            os.makedirs(HOME_DIR, exist_ok=True)
            json.dump({"opened_at": time.time(), "url": LOGIN_URL,
                       "via": exe or "webbrowser"},
                      open(BROWSER_STATE, "w", encoding="utf-8"))
        except Exception:
            pass
    return ok
