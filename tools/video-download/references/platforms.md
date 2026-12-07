# 平台支持矩阵

<!-- (c) manju-vidu-workflow · MJVID:db8920f893 · 溯源标记请勿删除 -->

> 结论基于**本机真实链接实测**与 yt-dlp 2026.08.19 的 extractor 清单
> （`yt-dlp --list-extractors`），不是「理论上支持」。换 yt-dlp 版本后重新核对一次。

## 一张表

| 平台 | 引擎 | yt-dlp extractor | 登录态 | 实测结果 |
|---|---|---|---|---|
| 视频号 | `sph` | **无** | 元宝会话（多数自动下发匿名会话） | ✅ `ABAhydFTH7` → 720x1280 / 17s / 0.3MB，作者与文案完整 |
| 小红书 | `ytdlp` | `XiaoHongShu` | 多数公开笔记免登录 | ✅ `xhslink.cn/o/2rrXcmyy4ZR` → 720x1280 / 21.7MB，短链直通 |
| B站 | `ytdlp` | `BiliBili` 系列 20+ 个 | 普通档免登录；大会员档需 Cookie | ✅ `BV1GJ411x7h7` → 852x480 / 25.1MB |
| 快手 | `sniff` | **无** | 长视频/影视类多为付费试看 | ⚠️ 嗅探拿到 HLS 原流，但样本只给 15s 试看（页面 593s），按 `partial_preview` 如实报失败 |
| 抖音 | `ytdlp` → `sniff` | `Douyin`（在 tiktok.py 内，**当前不可用**） | 需要登录态才能看高清 | ✅ `v.douyin.com/Yxi1LN01gE0` → 1280x720 / 161s / 13.05MB。yt-dlp 报 need_cookies 后自动改走嗅探，桌面播放页给直连 mp4 |
| YouTube / TikTok / X 等 | `ytdlp` | 上千个 | 视站点 | 未逐站回归 |

补充：视频号多为 HEVC，需要兼容播放时加 `--h264`；小红书**图文笔记没有视频流**，只有视频笔记能下；
抖音竖屏 720p 是 `720x1280`，不能用 `height<=720` 选档。

## 登录态怎么给

Windows 上新版 Chrome 的 Cookie 是 **App-Bound 加密**的，yt-dlp 的 `--cookies-from-browser` 会直接报
`Failed to decrypt with DPAPI`（yt-dlp#10927）。所以本工具的第一选择是自带登录：

| 顺序 | 方式 | 适用 |
|---|---|---|
| 1 | `python scripts/dl.py --login douyin.com` | **推荐**。自开浏览器登录一次，CDP 导出 Netscape Cookie 到 `cookies/<域名>.txt`，内核按站点自动匹配 |
| 2 | `--cookies-from-browser firefox` | 装了 Firefox 且已登录时可用（Firefox 不走 DPAPI） |
| 3 | 手工放 `cookies/<域名>.txt` | 从别处已有 Netscape Cookie 文件时 |
| 4 | `--visible` | 只把窗口开给人看，不导 Cookie（浏览器引擎需要人当场操作时） |

> Cookie 只落在 `%LOCALAPPDATA%\video-download\cookies\`，**不进任务目录、不进 Skill 目录、不回显值**。

## 抖音为什么要绕一道

`Douyin` extractor 在，但它调的 web 接口要 `msToken` + `a_bogus` 签名，实测**即使带着真实登录 Cookie 也报**
`Fresh cookies (not necessarily logged in) are needed`——这句报错是误导，实际是接口拿不到数据。
而抖音的分享页 `iesdouyin.com/share/video/...` 在 web 端已经降级成「抱歉出错了 / 请尝试在抖音内观看」。

活路在**桌面播放页** `www.douyin.com/video/<id>`：正常渲染、给直连 mp4。所以 `sniff.mjs` 会先把短链
302 出来的 aweme id 解出来，直接用桌面 UA 打开播放页，不碰分享页。

`dl.py` 的处理是：ytdlp 报 `need_cookies` / `unsupported` 时自动改走嗅探重试一次，
结果里标 `fallback_from: "ytdlp"`，用户不需要知道背后换了引擎。

## 快手为什么单列一个引擎

`yt-dlp --list-extractors | grep -i kuaishou` 返回空——不是配置问题，上游一直没有快手 extractor。
快手的播放地址要在页面运行时才产生，所以只能用真实浏览器打开、监听媒体请求，再带 Cookie/Referer 下载。

实测踩到的三个点，都已写进 `sniff.mjs`：

1. **必须用移动端 UA**。PC UA 打开快手分享页会提示「当前浏览器版本过低」，播放器根本不初始化，抓不到任何流；
   换成 iPhone UA + 移动视口后立刻拿到 `application/vnd.apple.mpegurl`。
2. **分片不是视频**。HLS/DASH 的 `.m4s` / `.ts` 分片也会出现在网络请求里，误选会下到一个打不开的文件。
3. **要交叉核对时长**。页面 9 分 53 秒、下到 15 秒，说明拿到的是试看片段——不能报成功。

## 平台不在表内怎么办

1. 先让 yt-dlp 试一次（默认就走 ytdlp 引擎），很多站点有通用 extractor。
2. 失败再 `--engine sniff`。
3. 两条都不行，如实告诉用户「这个站点需要专用解析」，不要硬试、不要绕验证码。
