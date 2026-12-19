from __future__ import annotations

import os
from vidu_client import (
    DEFAULT_RATIO, DEFAULT_RESOLUTION, IMG_MODEL, IMG_MODELS, MAX_AUDIOS, MAX_IMAGES,
    VIDEO_MODEL, VIDU_MAX_SECONDS, VIDU_MIN_SECONDS, Vidu
)


def _path_of(x):
    return x.get("path") if isinstance(x, dict) else x


def _name_of(x, default=""):
    if isinstance(x, dict):
        return (x.get("name") or os.path.basename(_path_of(x) or "")).strip() or default
    return os.path.basename(x or "") or default


def _up(api, path, cache, kind="image", fresh=False):
    if not path or not os.path.isfile(path):
        raise RuntimeError("素材不存在：%s" % path)
    st = os.stat(path)
    k = "%s|%d|%d|%s" % (os.path.abspath(path), st.st_size, int(st.st_mtime), kind)
    if fresh or k not in cache:
        cache[k] = api.upload(path, kind=kind)
    return cache[k]


def build_video_payload(job, api, mode, cache, accelerate=False):
    """作业 → 报文。`accelerate=True` 时加 `settings.nopeak_accelerated`（半价积分档）。

    ★ 这个开关**不接受作业单覆盖**（见下方检查）：花积分必须用户当场授权，
      只能从命令行 `--accelerate --confirm-credits` 传进来。
    """
    dur = int(job.get("duration") or 0)
    if not (VIDU_MIN_SECONDS <= dur <= VIDU_MAX_SECONDS):
        raise RuntimeError("时长 %s 超界（参考生视频 %d—%d 秒）"
                           % (dur, VIDU_MIN_SECONDS, VIDU_MAX_SECONDS))
    imgs = job.get("images") or []
    auds = job.get("audios") or []
    # ★ 2026-10-26 实测：闲时（nopeak）无法参考音色 —— 在提交前就拦，别等排完队才发现没生效
    #   ⚠ 拦的是「参考音色」，不是「配音」：台词照样会被平台原生配音念出来，别顺手把台词删了
    if auds and mode == "nopeak":
        raise RuntimeError(
            "闲时（nopeak）无法参考音色：本组登记了 %d 条音色（%s）。"
            "二选一：① 删掉 audios，把声线写进【音色文字锁定】（锚点串抄自 音色-<角色名>.txt）；"
            "② 确需参考音色就改 --mode normal（花积分）。"
            "⚠ 只是不能指定声线，台词仍会由平台原生配音念出来，不要把台词删掉。"
            % (len(auds), "、".join(str(_name_of(x) or _path_of(x) or "?") for x in auds)))
    if len(imgs) > MAX_IMAGES:
        raise RuntimeError("图片 %d 张 > %d 上限" % (len(imgs), MAX_IMAGES))
    if len(auds) > MAX_AUDIOS:
        print("⚠ 音色 %d 条超过上限 %d，只取前 %d 条" % (len(auds), MAX_AUDIOS, MAX_AUDIOS))
        auds = auds[:MAX_AUDIOS]

    settings = {
        "duration": dur,
        "model_version": job.get("model_version") or VIDEO_MODEL,
        "resolution": job.get("resolution") or DEFAULT_RESOLUTION,
        "aspect_ratio": job.get("ratio") or DEFAULT_RATIO,
        "sample_count": int(job.get("count") or 1),
        "schedule_mode": mode,
        "codec": "h265",
        "movement_amplitude": "auto",
        "use_trial": False,
    }
    # ★★ 加速档（2026-12-05 平台新增）：闲时任务半价积分加速（5s=15 / 12s=36 / 16s=48）。
    #    ⛔ 作业单里写这个键直接报错 —— 花钱的开关不能来自数据文件。
    if (job.get("settings") or {}).get("nopeak_accelerated"):
        raise RuntimeError(
            "⛔ 作业单里不许写 settings.nopeak_accelerated：加速档会花积分，"
            "只能由用户当场同意后用 --accelerate --confirm-credits 开启")
    if accelerate:
        if mode != "nopeak":
            raise RuntimeError("accelerate 只对 mode=nopeak 有意义（normal 本来就是全价积分）")
        settings["nopeak_accelerated"] = True
    prompts = [{"type": "text", "content": job["prompt"]}]
    for img in imgs:
        prompts.append({"type": "image", "content": _up(api, _path_of(img), cache, "image")})
    for au in auds:
        p = _path_of(au)
        prompts.append({"type": "audio", "content": _up(api, p, cache, "audio"),
                        "name": _name_of(au) or os.path.basename(p)})
    return {"type": job.get("type") or "character2video",
            "input": {"prompts": prompts, "editor_mode": "normal", "enhance": True},
            "settings": settings}


def build_image_payload(job, api, mode, cache):
    """无 ref ⇒ text2image；有 ref ⇒ reference2image。

    ★ r2i 的每张参考图要**上传两次**：`content`（裁剪图）+ `src_imgs[0]`（原图），
      两个必须是**不同的 upload id**（复用同一个会丢参考）。
    """
    refs = job.get("refs") or []
    mv = IMG_MODELS.get(job.get("model") or "pro", job.get("model") or IMG_MODEL)
    settings = {
        "duration": 0,
        "resolution": job.get("resolution") or DEFAULT_RESOLUTION,
        "aspect_ratio": job.get("ratio") or "16:9",
        "sample_count": int(job.get("count") or 1),
        "movement_amplitude": "auto",
        "schedule_mode": mode,
        "model_version": mv,
        "use_trial": True,
        "image_count": max(1, len(refs)),
        "codec": "h265",
    }
    prompts = [{"type": "text", "content": job["prompt"]}]
    for i, p in enumerate(refs, 1):
        a = _up(api, p, cache, "image")
        b = api.upload(p, "image")            # ★ 不复用缓存，必须另一个 id
        w, h = _wh(p)
        prompts.append({"type": "image", "content": a, "src_imgs": [b],
                        "selected_region": {"top_left": {"x": 0, "y": 0},
                                            "bottom_right": {"x": w, "y": h}},
                        "name": "图%d" % i})
    return {"type": "reference2image" if refs else "text2image",
            "input": {"prompts": prompts, "editor_mode": "normal", "enhance": True},
            "settings": settings}


def _wh(path):
    o = Vidu._probe(path, "stream=width,height").replace(",", "x").split("x")
    try:
        return int(o[0]), int(o[1])
    except Exception:
        return 1024, 1024


def quote_image(api, payload):
    s = payload["settings"]
    q = ("/vidu/v1/tasks/credits?type=%s&settings.duration=0&settings.resolution=%s"
         "&settings.aspect_ratio=%s&settings.model_version=%s&settings.schedule_mode=%s"
         "&settings.sample_count=%d&settings.image_count=%d"
         % (payload["type"], s["resolution"], s["aspect_ratio"], s["model_version"],
            s["schedule_mode"], s["sample_count"], s["image_count"]))
    c, j = api.jget(q)
    return j if isinstance(j, dict) else {}


# ─────────────────────── 台账 ───────────────────────
