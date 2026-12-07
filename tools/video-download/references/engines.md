# 三引擎链路与 Gate

<!-- (c) manju-vidu-workflow · MJVID:456f825e54 · 溯源标记请勿删除 -->

入口只有一个：`scripts/dl.py`。它做三件事——选引擎、把可写路径指到用户目录、把三个引擎的结果归一成同一份 JSON。
**下载逻辑不在 `dl.py` 里**，出问题去对应引擎找，别在入口层改。

```
dl.py
 ├─ pick_engine(url)                    按域名分流
 ├─ prepare_core()                      重绑数据目录（不改内核一行）
 └─ run_ytdlp / run_sph / run_sniff
      ├─ ytdlp：core/vdl.py → core/yt-dlp-server/download_server.py → yt-dlp 子进程
      ├─ sph  ：sph/sph.mjs → 元宝会话 → 播放页直链 → blob 下载 → ffprobe
      └─ sniff：sniff.mjs → CDP 抓媒体请求 → 取流 → ffprobe
```

## 公共约定

| 项 | 值 |
|---|---|
| 运行期数据 | `<LOCALAPPDATA>\video-download\`（config / cookies / 日志 / diag） |
| 默认下载目录 | `<用户>\Downloads`（`--dir` 可覆盖） |
| 浏览器 profile | 视频号 `<...>/video-download/chrome-profile`，嗅探 `<...>/chrome-profile-sniff` |
| 调试端口 | 视频号 `9340`，嗅探 `9341`（分开是为了两个引擎能同时跑） |
| 退出码 | `0` 成功｜`1` 下载/解析失败｜`2` 参数错误 |

`prepare_core()` 做的事值得记一笔：内核的 `COOKIES_DIR` / `LOG_FILE` / `DOWNLOAD_DIR` 等常量在 import 时按脚本位置算出来，
默认会落在 Skill 目录里。入口在 import 之后立刻把这些全局重绑到用户目录——所以 **Skill 目录可以只读安装，一行内核代码都不用改**。
升级内核时直接替换 `scripts/core/` 两个文件即可，重绑逻辑不受影响。

## ytdlp 引擎

链路：`dl.py` → `vdl.main()`（复用上游 CLI，不复制逻辑）→ `download_server` → `yt-dlp` 子进程。

四个不能动的点（踩过坑，改回去等于引入 bug）：

1. **分辨率用 `-S res:N`**，不是 `-f "bv*[height<=N]"`。竖屏视频的 720p 档是 `720x1280`，`height<=720` 会掉到 `360x640`。
2. **代理默认 `auto`**：先直连，网络类失败再退回系统代理。Clash TUN 模式下硬套代理会把站点打死；反过来某些站点又必须走代理。
3. **子进程强制 UTF-8**（`PYTHONUTF8=1`），否则 Windows 下中文标题乱码。
4. **排序键保留 `proto:https`**：优先直连格式，避免分片临时文件触发宿主的批量删除保护，导致「文件下完了却报失败」。

Gate：`ok=true` 且 `file_path` 存在、字节数与 `size_mb` 一致。

## sph 引擎（视频号）

链路：`sph.mjs` → 元宝会话（`session.json` 复用）→ 分享链接解析拿 `wx_export_id` → 播放页取直链 → 分块下载 → ffprobe。

四道 Gate，任一不过即失败退出：解析 `code=0`、直链属 `finder.video.qq.com` 且时长 > 0、写入字节数 == blob 字节数、ffprobe 读得出时长。

- 直链**只能由浏览器取回**，禁止改用 curl / requests 直连（TLS 指纹拦截）。
- 会话失效时自动切可见窗口；等待超时返回 `login_needed`，提示用户重跑，不循环重试。
- 视频多为 HEVC，需要兼容播放时加 `--h264`；转码失败不影响原片交付。

## sniff 引擎（快手 / 兜底）

链路：`sniff.mjs` → 打开页面 → `Network.responseReceived` 抓 `video/*` 与 `.m3u8` → 打分选优 → 带 Cookie/Referer 下载 → ffprobe。

选流规则：非 HLS 优先、其次体积最大；同时兜底读一次 `video.currentSrc`（有些站点首帧请求不在 Network 里）。

- 直连 mp4 → Node `fetch` 带 `Cookie` / `Referer` / `UA` 落盘。
- HLS → 交 `ffmpeg -c copy` 拉流（临时文件不进下载目录）。
- 抓不到流返回 `no_media`，提示用户 `--visible` 登录并点一次播放再重跑——**不模拟点击、不绕验证码**。
- 只关自己拉起的浏览器实例（`Browser.close` + 端口探测），不动用户原有的 Chrome。

实测出来的三条硬规则（改之前先读 `references/platforms.md` 的快手一节）：

1. **移动端 UA**：`kuaishou / chenzhongtech / gifshow / kwai / xhslink / xiaohongshu / douyin` 这些域默认套
   iPhone UA + 390x844 移动视口。PC UA 下快手分享页直接判「浏览器版本过低」，播放器不初始化，一个流都抓不到。
2. **排除分片与句柄**：`blob:` / `data:` / `.m4s` / `.ts` / `video/iso.segment` 一律不选，否则会盖掉真正的 m3u8。
3. **时长交叉核对**：页面 `video.duration` 拿到后与下载结果比，小于 80% 判 `partial_preview`——
   快手长视频常只给 15 秒试看，报成功就是骗人。

## login 辅助（一次性登录）

`login.mjs` 不是第四个引擎，是给 ytdlp 引擎补登录态的工具：开一个可见窗口让用户登录，
通过 `Network.getAllCookies` 导出 Netscape 格式到 `cookies/<域名>.txt`，内核按站点后缀自动匹配。

- 与嗅探引擎**共用** `chrome-profile-sniff`，所以登录一次，两个引擎都受益。
- 登录成功判据是站点标记 Cookie（抖音 `sessionid`、小红书 `web_session`、快手 `kuaishou.server.web_st`、B站 `SESSDATA`）。
- 超时也会导出，但 `logged_in=false`，别把它当成已登录。
- 存在的理由：Windows 新版 Chrome 的 Cookie 是 App-Bound 加密的，`--cookies-from-browser` 会报
  `Failed to decrypt with DPAPI`（yt-dlp#10927）。修解密不现实，自己登录导出是可控路径。

## 契约差异

| 字段 | ytdlp | sph | sniff |
|---|---|---|---|
| `platform` | extractor 名（`BiliBili`） | `视频号` | 站点中文名（`快手`） |
| `title` | 视频标题 | 视频文案 | 页面标题 |
| `author` | 上传者 | 视频号作者 | 通常 `null` |
| `duration_sec` | 下载路径可能为 `null`，`--info` 才准 | 有 | 有 |
| `quality_label` | `720p MP4` | `原始流` / `原始流 + H264` | `直连原流` / `HLS 原流` |
