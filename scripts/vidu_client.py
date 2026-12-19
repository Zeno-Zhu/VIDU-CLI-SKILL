from __future__ import annotations

import json
import math
import mimetypes
import os
import subprocess
import sys
import urllib.request


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import vidu_gate  # noqa: E402  额度四态门禁 / 成本预检 / 加速授权（默认不花积分）
ROOT = os.path.dirname(HERE)
HOME_DIR = os.path.join(os.path.expanduser("~"), ".vidu-cli-skill")

# ── 参数口径（改这里一处，全包跟着变）─────────────────────────
VIDU_MAX_SECONDS = 16          # 参考生视频 1—16；图生视频 3—16
VIDU_MIN_SECONDS = 1
TARGET_LOW, TARGET_HIGH = 12, 16
MAX_IMAGES, MAX_AUDIOS, MAX_PROMPT_CHARS = 9, 3, 8000

DEFAULT_RATIO = "9:16"
DEFAULT_RESOLUTION = "1080p"
VIDEO_MODEL = "3.4"
# ★ 生图型号唯一真源（2026-11-18 切 2.6：服务端已上线，1080p 促销 6 积分/张）。
#   ⚠ 官方 vidu-cli 至 v0.2.39 的 MODEL_VERSIONS 白名单仍无 2.6（本地即拦），本包直连 HTTP 不经那层。
IMG_MODELS = {"fast": "3.2_image_2_6_fast",
              "pro": "3.2_image_2_6_pro",       # ★ 默认
              "base": "3.2_image_2",
              "legacy": "3.2_image_2_5_pro",    # 仅回退（1080p 恒 10 积分）
              "legacy-fast": "3.2_image_2_5_fast"}
IMG_MODEL = IMG_MODELS["pro"]

INFLIGHT = ("created", "queueing", "preparation", "scheduling", "processing")
DONE = ("success", "failed", "canceled", "error")

# ── 生图的两句固定话（正文一个字不改）───────────────────────
OPEN_LINE = ("请一字不改严格按照以下中文提示词生成图片，"
             "不要翻译、不要改写、不要添加内容：")
TAIL_FULL = "归约细节灭高频冗余，软泛焦均质简谐流"
TAIL_MID = "归约细节，灭高频冗余"
TAIL_MIN = "归约细节"
TAILS = {"full": TAIL_FULL, "mid": TAIL_MID, "min": TAIL_MIN, "none": ""}

DEFAULT_LEDGER = None


# ─────────────────────── 配置 ───────────────────────
def load_dotenv():
    """保留旧接口。只读取由用户预先配置的专用环境变量。"""
    return None


def base_url():
    return "https://service.vidu.cn"


def tokens():
    """{序号: token}；0 = 未编号的单账号。"""
    out = {}
    if (os.environ.get("VIDU_TOKEN") or "").strip():
        out[0] = os.environ["VIDU_TOKEN"].strip()
    i = 1
    while (os.environ.get("VIDU_TOKEN_%d" % i) or "").strip():
        out[i] = os.environ["VIDU_TOKEN_%d" % i].strip()
        i += 1
    if out:
        return out
    # 文件兜底（先看用户目录，再看包内）
    cands = [os.path.join(HOME_DIR, "token.txt")]
    for p in cands:
        if os.path.isfile(p):
            v = open(p, encoding="utf-8").read().strip()
            if v:
                return {0: v}
    return {}


def need_token(account=None):
    t = tokens()
    if not t:
        print("Vidu 通道未就绪，仅暂停在线操作。可继续本地制作、对账和预演。")
        sys.exit(2)
    if account is not None and account in t:
        return t[account]
    if 0 in t:
        return t[0]
    k = int(os.environ.get("VIDU_DEFAULT_ACCOUNT", "1"))
    return t.get(k) or t[sorted(t)[0]]


# ─────────────────────── 客户端 ───────────────────────
class Vidu:
    def __init__(self, token=None, account=None):
        self.token = token or need_token(account)
        self.h = {"Authorization": "Token " + self.token,
                  "Content-Type": "application/json",
                  "User-Agent": "vidu-unified-cli/2.0"}

    def req(self, method, path, payload=None, timeout=180):
        data = json.dumps(payload).encode() if payload is not None else None
        url = path if path.startswith("http") else base_url() + path
        r = urllib.request.Request(url, data=data, method=method, headers=self.h)
        try:
            with urllib.request.urlopen(r, timeout=timeout) as resp:
                return resp.status, resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")
        except Exception as e:
            return -1, repr(e)

    def jget(self, path):
        c, b = self.req("GET", path)
        try:
            return c, json.loads(b)
        except Exception:
            return c, {"_raw": b[:300]}

    def quota(self):
        """★ 闲时额度 = 资格制（2026-12-05 实测重写）。

        `nopeak_quota.total = 0` 的唯一解释是**该账号没有闲时资格**，
        ⛔ 不是"不在闲时窗口"、⛔ 不是"额度用完"、⛔ 等到夜里也不会变。
        ⇒ state 四态：ok / exhausted / noqual / unknown（读不到就不投）。
        """
        c, q = self.jget("/vidu/v1/tasks/quota")
        nq = (q.get("nopeak_quota") if isinstance(q, dict) else None)
        ok = c == 200 and isinstance(nq, dict)
        total = int((nq or {}).get("total") or 0)
        used = int((nq or {}).get("used") or 0)
        if not ok:
            state, left = "unknown", 0
        elif total <= 0:
            state, left = "noqual", 0
        elif used >= total:
            state, left = "exhausted", 0
        else:
            state, left = "ok", total - used
        _, me = self.jget("/credit/v1/credits/me")
        return {"total": total, "used": used, "left": left, "state": state,
                "credits": (me.get("credits") if isinstance(me, dict) else None),
                "concurrency": (me.get("concurrency") if isinstance(me, dict) else None)}

    def history(self, pagesz=100, pages=1, types=None):
        """最新优先。★ offset = pagesz × page，page=0 才是第一页（2026-10-24 实测）。"""
        seen, out = set(), []
        for pg in range(0, max(1, pages)):
            q = "/vidu/v1/tasks/history/me?pager.pagesz=%d&pager.page=%d" % (min(pagesz, 100), pg)
            if types:
                q += "&types=" + types
            _, j = self.jget(q)
            ts = j.get("tasks") or []
            for t in ts:
                tid = str(t.get("id"))
                if tid not in seen:
                    seen.add(tid)
                    out.append(t)
            if len(ts) < pagesz:
                break
        return out

    def inflight(self):
        return [t for t in self.history(100, 2) if t.get("state") in INFLIGHT]

    @staticmethod
    def _probe(path, entries):
        try:
            r = subprocess.run(["ffprobe", "-v", "quiet", "-show_entries", entries,
                                "-of", "csv=p=0", path],
                               capture_output=True, text=True, timeout=20)
            return (r.stdout or "").strip()
        except Exception:
            return ""

    def upload(self, path, kind="image"):
        if not os.path.isfile(path):
            raise RuntimeError("找不到素材：%s" % path)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        if kind == "audio":
            d = self._probe(path, "format=duration")
            try:
                secs = max(1, int(math.ceil(float(d))))
            except (TypeError, ValueError):
                secs = 1
            meta = {"duration": str(secs)}          # ★ 字段名必须是 duration
        else:
            wh = self._probe(path, "stream=width,height").replace(",", "x").split("x")
            meta = {"image-width": wh[0] if wh[0].isdigit() else "1024",
                    "image-height": wh[1] if len(wh) > 1 and wh[1].isdigit() else "1024"}
        c, b = self.req("POST", "/tools/v1/files/uploads", {"metadata": meta, "scene": "vidu"})
        if c != 200:
            raise RuntimeError("建上传失败 %s: %s" % (c, b[:200]))
        j = json.loads(b)
        uid, put = str(j.get("id") or ""), j.get("put_url") or ""
        if not uid or not put:
            raise RuntimeError("建上传返回异常：%s" % b[:200])
        ph = dict(j.get("headers") or {})
        if not any(k.lower() == "content-type" for k in ph):
            ph["Content-Type"] = mime
        with open(path, "rb") as f:
            blob = f.read()
        r = urllib.request.Request(put, data=blob, method="PUT", headers=ph)
        try:
            with urllib.request.urlopen(r, timeout=300) as resp:
                etag = resp.headers.get("ETag") or resp.headers.get("Etag") or ""
        except urllib.error.HTTPError as e:
            raise RuntimeError("上传失败 %s: %s" % (e.code, e.read()[:150]))
        c, b = self.req("PUT", "/tools/v1/files/uploads/%s/finish" % uid, {"etag": etag, "id": uid})
        if c != 200:
            raise RuntimeError("上传收尾失败 %s: %s" % (c, b[:150]))
        return "ssupload:?id=%s" % uid

    def submit(self, payload):
        c, b = self.req("POST", "/vidu/v1/tasks", payload)
        if c != 200:
            raise RuntimeError("%s %s" % (c, b[:300]))
        return json.loads(b)

    def task(self, tid):
        return self.jget("/vidu/v1/tasks/%s" % tid)[1]

    def creations(self, tid):
        j = self.task(tid)
        cs = j.get("creations") or []
        if isinstance(j.get("creation"), dict):
            cs = [j["creation"]] + list(cs)
        return cs

    def download(self, url, dest, tries=3):
        os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
        part = dest + ".part"
        for _ in range(tries):
            try:
                r = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                n = 0
                with urllib.request.urlopen(r, timeout=300) as resp, open(part, "wb") as f:
                    while True:
                        b = resp.read(1 << 16)
                        if not b:
                            break
                        f.write(b)
                        n += len(b)
                if n < 1024:
                    raise RuntimeError("文件太小")
                os.replace(part, dest)
                return n
            except Exception:
                if os.path.exists(part):
                    try:
                        os.remove(part)
                    except Exception:
                        pass
        raise RuntimeError("下载失败：%s" % url[:80])


# ─────────────────────── 请求体 ───────────────────────
