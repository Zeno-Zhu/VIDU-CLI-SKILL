---
name: video-download
display_name: 全平台视频下载
display_name_en: Universal Video Downloader
description: 给一个视频链接或整段分享文案就下载到本地（默认 720p MP4、优先 H.264，横屏竖屏都自动选对档位）。覆盖视频号、抖音、快手、小红书、B站、YouTube、TikTok、X 等上千站点。下载完如果这条片是剧情演绎类，还能把它还原成正式剧本（分集 / 场次 / 人物 / △ 动作 / 原文台词）。当用户发来视频链接并说「下载 / 存下来 / 扒下来 / 保存这个视频 / 存到本地」，或要求指定清晰度、只要音频、附带字幕、下载整个合集、先看有哪些清晰度，或者说「把这条视频转成剧本 / 转写剧本 / 扒台词 / 还原成分镜脚本」时使用。
description_zh: 全平台视频下载 + 剧本转写。一条链接存成本地 MP4，覆盖视频号、抖音、快手、小红书、B站、YouTube 等；默认 720p 且横竖屏自动选对档位，支持指定清晰度、提取音频、下载字幕、整列表下载、保存到指定文件夹。剧情演绎类视频可继续还原成正式剧本：自动分集、分场、认角色、把原文台词逐字落进去，并用脚本卡住格式。
description_en: Universal video downloader for WeChat Channels (视频号), Douyin, Kuaishou, XiaoHongShu, Bilibili, YouTube, TikTok, X and thousands more sites. Use when the user pastes a video link or share text and wants it saved locally as MP4, at a specific quality, as MP3 audio, with subtitles, as a full playlist, or into a named folder. For scripted drama videos it can also rebuild a production script (episodes, scenes, cast, action beats, verbatim dialogue).
version: 2.2.0
author: 老朱
allowed-tools: Read, Write, Edit, Bash, Glob, Grep, ViewImage
---

<!-- (c) manju-vidu-workflow · MJVID:50eb25173f · 溯源标记请勿删除 -->

# 全平台视频下载 · 剧本转写

## 目标与边界

输入：一条视频链接，或含链接的整段分享文案（抖音/快手/小红书的复制文案都能直接贴）。

交付一（下载）：`<保存目录>/<标题> [<ID>].<ext>`，以及一份 stdout JSON（成败、绝对路径、分辨率、体积、用了哪个引擎）。**判断成败只看 `ok`**。

交付二（可选，仅剧情演绎类）：一份可投喂分镜的正式剧本 `剧本.md` + 分集 `第N集.md`，结构固定为
`第X集·集名` → `X-X：[日/夜] 地点 内/外` → `人物：` → `△动作` → `角色（括注）：原文台词`，由 `scripts/script_check.py` 卡死。

三个引擎，能力边界互不重叠，入口按域名自动选：

> ★★ **本包（公开版）的引擎口径**：`ytdlp` 是默认；`sniff` 只做兜底；**`sph`（视频号）属实验性**，
> 需要本机浏览器 + 登录态，⛔ **不设默认**，必须显式 `--engine sph` 才走。mac / Linux 上只有 `ytdlp` 可用。

| 平台 | 引擎 | 说明 |
|---|---|---|
| 视频号 | `sph`（实验性） | yt-dlp 没有视频号 extractor，只能走浏览器链路；需登录态，失败就停，⛔ 不反复重试 |
| 快手 | `sniff` | yt-dlp 无 extractor，用浏览器嗅探媒体流兜底 |
| 抖音 / 小红书 / B站 / YouTube / TikTok / X / 上千站点 | `ytdlp` | 主引擎，能力最全 |
| 抖音（yt-dlp 报 need_cookies 时） | `ytdlp` → `sniff` 自动兜底 | 分享页在 web 端已降级，改走桌面播放页；结果标 `fallback_from` |
| 其它没有 extractor 的站点 | `sniff`（手动 `--engine sniff`） | 用户能在浏览器里正常播放，通常就能抓下来 |

约束：

- **运行平台：Windows**（浏览器路径、`%LOCALAPPDATA%` 数据目录按 Windows 约定）。macOS / Linux 未联调。
- 依赖：Python 3.9+（必需）、yt-dlp（必需）、ffprobe（必需）、ffmpeg（转码/HLS 需要）、Node 20+ 与 Chrome/Edge（仅 `sph` / `sniff` 引擎需要）。
- 已授权范围：本机启动/关闭**自己拉起**的浏览器实例、读写下载目录与 `<LOCALAPPDATA>/video-download/` 下的配置与 Cookie、调用本机 yt-dlp / ffmpeg / ffprobe。关闭浏览器只关自己启动的那一个。
- 用户保留的决定：是否提供登录态（`--login` 需本人扫码/输密码）、是否转码、批量下载的频率与范围、最终保存位置。
- **只下载用户有权保存的内容**；不绕验证码、不破解加密流、不模拟登录。

## 自适应智能体工作原则

以用户真实目标（拿到能播放、内容正确的视频文件）为导向，在必要边界内保留判断空间。

- 固定的是平台路由、Gate 判据与输出契约；开放的是保存位置、档位选择、批量编排与失败后的人工协商。
- 环境或登录异常时先跑 `scripts/doctor.py` 取得事实，再决定是否需要用户介入，不靠猜测改参数。
- 优先复用本 Skill 已有的三个引擎；不要为单个站点临时写解析脚本，也不要把浏览器插件那套流程照搬进来。
- 需要判断「清晰度够不够、要不要转码、要不要拆成多个任务」时按内容长度与目标播放器决定，并在交付时说明选择。
- 新出现的失败现象先复现、定位到具体引擎与步骤，再决定是改脚本、改文档还是记为踩坑；不边猜边改。

## Load First

进入任务只读本文件与当前步骤需要的资源，不预读后续步骤。

| 条件 | 资源 |
|---|---|
| 首次使用、换机器、任何环境类报错 | `scripts/doctor.py`（直接执行，读 JSON 结果） |
| 要看某平台的支持度、Cookie 策略、已知限制 | `references/platforms.md` |
| 要理解引擎链路、Gate、错误码 | `references/engines.md` |
| 要转写剧本（格式、判定、分集口径、质检项） | `references/script-format.md`（**唯一标准**） |
| 执行报错、解析失败、文件不可播 | `references/troubleshooting.md` 对应现象行 |

## 执行流程

主入口（`--json` 恒定输出，无需额外加）：

```bash
python scripts/dl.py "<链接或分享文案>" [--dir "<保存目录>"] [--quality 720]
```

| Step ID | 进入/跳过条件 | Required Reads | Action | Output | Gate | Failure Route |
|---|---|---|---|---|---|---|
| S01 | 条件：本机首次、换机器、或任何环境类报错 | `scripts/doctor.py`(full) | 执行环境自检，读阻塞项 | 终端 JSON：`ok` 与 `blocking_failures` | 机械检查：`ok=true` 才继续 | `ok=false` → 按 `hint` 补依赖后重跑 S01，不进入 S02 |
| S02 | 必做 | `references/platforms.md`(对应平台行) | 从链接判平台（`--engine auto` 内置），确认该平台是否需要登录态 | 选定引擎 + 是否需要 `--cookies-from-browser` | 机械检查：链接能抽出 URL；平台在支持表内 | 平台不在表内 → 试 `--engine sniff`；仍不行按 `references/troubleshooting.md` 报错，不硬试 |
| S03 | 条件：用户描述与标题可能不符，或需要挑清晰度 | 无（`--info` 直接给） | 只解析不下载，拿标题/作者/时长/清晰度清单 | JSON：`title` `duration_sec` `formats` | 人工判断：与用户描述一致 | 不一致 → 回报候选让用户确认；用户已明确「就是这个」则跳过本步 |
| S04 | 必做 | `references/engines.md`(对应引擎节) | 一步执行：解析 → 取流 → 下载 → 校验 | `<保存目录>/<文件名>` + JSON | L1：引擎内置 Gate（`ok=true`、字节数一致、ffprobe 有时长） | 退出码 1/2 → 读 `references/troubleshooting.md` 对应行；不可重试的错误不循环重跑 |
| S05 | 条件：用户要求可直接播放（视频号为 HEVC），或目标播放器不认 HEVC | `references/engines.md`(§sph) | 视频号加 `--h264` 转码并复核 | `*_H264.mp4` | 机械检查：ffprobe 读到 `h264` | 转码失败不影响原片交付，在结果里标注 `h264_error` 并告知用户 |
| S06 | 条件：用户明确要「转剧本 / 扒台词 / 还原分镜」，或下载完发现是剧情演绎类且已与用户确认 | `references/script-format.md`(全文) | 预处理 → 转写 → 写剧本 → 质检 四步 | `script/` 目录：`剧本.md`、`第N集.md`、`_剧本全文.txt`、`存疑清单.md` | 机械检查：`script_check.py` 退出码 0，且原文覆盖率 ≥ 0.92 | 格式报错逐条改；覆盖率低先查漏句；`no_audio` 则只能拉片不能转剧本 |

- Locked：平台→引擎的路由规则、Gate 判据、输出契约、不绕验证码与加密流。
- Open：保存目录、清晰度档位、是否转码、批量编排、失败后的人工协商。
- Forbidden：跳过校验直接报成功；把浏览器 Cookie 写进任务目录或输出；下载无权保存的内容。

### 输出契约（`ok` 是唯一判据）

```jsonc
{"ok": true, "engine": "ytdlp|sph|sniff", "platform": "BiliBili", "url": "...",
 "title": "...", "author": "...", "file_path": "<保存目录>/xxx.mp4", "filename": "xxx.mp4",
 "size_mb": 25.1, "resolution": "852x480", "duration_sec": 212, "quality_label": "480p MP4",
 "dir": "<保存目录>", "cookies_used": null, "proxy_used": null, "attempts": 1,
 "error": null, "error_code": null, "hint": null}
```

- `ok=true` 时 `error` / `error_code` / `hint` 一定为 `null`。
- 失败时读 `error_code`（`bad_input` / `bad_dir` / `no_browser` / `login_needed` / `need_cookies` / `no_media` / `unsupported` / `no_runtime` / `info_unsupported` / `partial_preview`），`hint` 是给用户看的处置建议。
- 退出码：`0` 成功｜`1` 下载或解析失败｜`2` 参数错误（含 `--dir` 非法）。
- `duration_sec` 与 `author` 在下载路径可能为 `null`（引擎契约差异）；要准确的元数据先跑 `--info`。

### 常用变体

| 用户说法 | 参数 |
|---|---|
| 要 1080p / 4K / 最好 | `--quality 1080` / `--quality 2160` / `--quality best` |
| 只要音频 / 提取 MP3 | `--audio` |
| 顺便下字幕 | `--subs`（仅 ytdlp 引擎） |
| 存到指定文件夹 | `--dir "%USERPROFILE%\Videos\教程"`；相对名 `--dir 教程` 落到默认目录下 |
| 下整个合集 | `--playlist`（默认只下一个） |
| 先看看是什么 | `--info` |
| 抖音/小红书要登录 | `--cookies-from-browser chrome`（先在浏览器登录一次） |
| 视频号要兼容播放 | `--h264` |
| 没有 extractor 的站点 | `--engine sniff` |
| 让用户自己登录（一次性） | `--login douyin.com`（打开窗口登录，Cookie 存到本机数据目录，之后自动带上） |
| 只是把浏览器窗口开给用户看 | `--visible`（浏览器引擎强制开窗口，不导 Cookie） |

### S06 剧本转写（只对剧情演绎视频）

> ★ **只做"还原成文本"这一步**：转写稿是给人看的参考，也是给 ⑤ 剧情电商的输入。
> ⛔ 本包**不**把"下载 → 转写 → 自动出 20 组方案 → 自动写剧本"串成一条龙 ——
> 中间必须有人确认"这条片值得复刻、哪些是商品、要换什么"，再进 `references/60-剧情电商.md` 的 ⑤。

完整规范在 `references/script-format.md`，这里只给执行骨架。

**先判是不是剧情演绎**——三条同时成立才转，缺一条就不转，按普通下载交付：

1. 有对白或旁白在**推动叙事**（不是纯音乐、纯单人口播）；
2. 存在**角色关系 + 事件推进**（有人做了某事，导致后面某件事）；
3. 画面里有**可指认的角色**在演（看 ≥4 张关键帧能说出「这是谁、在干什么」）。

`script_prep.py` 的 `verdict` 只是候选信号（切镜频率、时长、有无音轨），**口播测评的切镜也很密，会误判**——
`uncertain` 或两条判据勉强成立时，问用户一句，别替他决定。

```bash
# 1. 预处理：抽音频、按切镜抽关键帧、算信号
python scripts/script_prep.py "<视频路径>" --out "<任务目录>/script"

# 2. 转写：把 prep.json 的 audio_path 交给宿主语音转写
#    WorkBuddy 用内置 AudioTranscribe；没有该能力的宿主用等价 ASR
#    原始输出存 script/asr.txt，逐字落成 script/_剧本全文.txt（唯一真相，一个字不改）

# 3. 写剧本：读 frames + 转写，按 references/script-format.md 第二节的结构写
#    剧本.md（剧本信息 / 细纲 / 角色设定 / 分集正文）+ 第N集.md + 存疑清单.md

# 4. 质检：格式 + 台词回对
python scripts/script_check.py "<任务目录>/script/剧本.md" --asr "<任务目录>/script/_剧本全文.txt"
```

四个 Gate：

| 子步 | Gate | 不过怎么办 |
|---|---|---|
| 1 | `prep.json` 的 `ok=true`，`audio_path` > 1KB | `no_audio` → 没有音轨，只能拉片，不能转剧本 |
| 2 | 转写非空，字数 ≥ 片长 × 1.2 | 空 → 重新抽音频；仍空 → 报「无人声」 |
| 3 | 三条判据全部成立 | 不成立就停，按普通下载交付 |
| 4 | `script_check.py` 退出码 0，覆盖率 ≥ 0.92 | 逐条改，不许跳过；改不动的写进交付说明 |

**台词零容错**：只允许断句、换行、换归属；只允许改「转写明显听错、不改就读不通」的字，且必须逐条进 `存疑清单.md`
（原始转写 / 采用 / 依据）。补写的 CTA、增补的过场，要在交付说明里单独标明「这是加的」。

## 验收

成果可用的判据（缺一不可）：

1. JSON `ok=true`，且 `file_path` 指向的文件存在、字节数与 `size_mb` 相符。
2. ffprobe 能读出时长与分辨率；`resolution` 与用户要求的档位一致（竖屏应为 `720x1280` 这类，不是 `360x640`）。
3. 引擎为 `sph` 时 `meta.json` 与视频同目录，`size_mb` 与磁盘一致。
4. `--h264` 时 H.264 版本能被系统默认播放器打开。
5. **时长对得上**：下载结果与页面自报时长差超过 20% 时按 `partial_preview` 判失败，不当成功交付（快手付费长视频常见）。
6. 涉及创作复用时，抽一帧核对画面与文案是否相符（纯归档可省）。
7. **转剧本时**：`script_check.py` 退出码 0（格式 ERROR 为 0），原文覆盖率 ≥ 0.92，`存疑清单.md` 存在（无校正也要写「无」）。

## 工作区硬规则

本 Skill 只提供可复用能力，不是任务工作区。先识别目标项目目录，在其中创建名称清晰的新任务文件夹（如 `tasks/dl-<平台>-<短码>/`）；输入父目录明确是项目时直接用，无法可靠判断再询问。

所有中间文件、元数据、日志与最终视频都进任务目录或用户明确指定的保存目录；**任务产物绝不写入 Skill 目录**。脚本一律接收显式输出路径（`--dir` / `--out`），脚本内的默认目录只服务人工随手试跑，不作为落盘约定。

运行期数据固定放 `<LOCALAPPDATA>\video-download\`（配置、Cookie、日志、诊断），不放进任何项目目录；可用 `VDL_DATA_DIR` 覆盖。

## 复盘与迭代

任务目录保存请求原文、关键输出、验收结论与失败原因。只沉淀有迁移价值的经验：换一条链接仍然成立的现象才进 `references/troubleshooting.md`；单次个例留在任务目录。

一次只改一个目标文件。改动前先跑 `--info` 做等价 dry-run 预检（不产生下载），确认解析与路由仍通；改动后用同一链接回归。

维护一组不参与日常调试的留出集（一条长视频、一条竖屏、一条需登录、一条可能失效的旧链接），只在改动提交前跑，避免用调试样本自证有效。

候选改动先暂存：跑完差异审阅与留出集回归，证据齐了再采用（adopt）；用户明确要求优化时可直接采用，但要保留原版备份与验收证据。

## 工具索引

| 阶段/Step | 工具 | 用途 | 输入 | 输出 | 调用时机 / 失败处理 | 触发方式 | 调用方 / 实现锚点 | 接线证据 |
|---|---|---|---|---|---|---|---|---|
| S01 | `scripts/doctor.py` | 环境自检（Python / yt-dlp / Node / ffmpeg / 浏览器 / 数据目录） | 无 | 终端 JSON | 首次或环境报错时执行；`ok=false` 先补依赖 | 手动 | `./scripts/doctor.py:132` | `./README.md:27` |
| S02 | `scripts/login.mjs` | 一次性登录并导出 Cookie（内核按站点自动匹配） | 域名、`--wait` | `cookies/<域名>.txt` + JSON | 下载报 `need_cookies` 或 `--cookies-from-browser` 解不开时 | 手动 | `./scripts/dl.py:335` | `./references/engines.md:72` |
| S02–S04 | `scripts/dl.py` | 平台判定 + 引擎路由 + 契约归一 | 链接文本、`--dir`、`--quality` | 文件 + 统一 JSON | 主链路；每次下载前判平台，失败按 `error_code` 路由 | 手动 | `./scripts/dl.py:308` | `./README.md:44` |
| S04 | `scripts/sniff.mjs` | 浏览器嗅探兜底（快手 / 无 extractor 站点） | 链接、`--out` | 文件 + JSON | `dl.py` 路由到 `sniff` 时自动调用；抓不到流返回 `no_media` | 自动 | `./scripts/dl.py:271` | `./references/engines.md:53` |
| S06-1 | `scripts/script_prep.py` | 剧前处理：抽 16k 音频、按切镜抽关键帧、算 drama_score | 视频路径、`--out` | `prep.json` + `audio.mp3` + `frames/` | 转剧本前必跑；`no_audio` 只能拉片 | 手动 | `./scripts/script_prep.py:163` | `./references/script-format.md:101` |
| S06-4 | `scripts/script_check.py` | 剧本硬结构校验 + 台词回对 | 剧本路径、`--asr` | 报告 / JSON，退出码 0/1 | 剧本写完后必跑；ERROR 必修 | 手动 | `./scripts/script_check.py:209` | `./references/script-format.md:147` |
