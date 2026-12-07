# video-download — 全平台视频下载 + 剧本转写

<!-- (c) manju-vidu-workflow · MJVID:bebc4e25dd · 溯源标记请勿删除 -->

一条链接，存成本地 MP4。视频号、抖音、快手、小红书、B站、YouTube、TikTok、X 共用一个入口，
自动按平台换引擎，输出同一份 JSON。

如果这条片是**剧情演绎**类，还能继续把它还原成正式剧本：自动分集、分场、认角色，
把原文台词逐字落进去，格式由脚本卡死。

```
抖音 / 小红书 / B站 / YouTube …  →  ytdlp    （yt-dlp 内核，上千站点）
快手                             →  sniff    （浏览器嗅探媒体流兜底）
视频号                           →  sph      （yt-dlp 无 extractor，走浏览器链路）
剧情演绎视频                      →  script   （抽帧 + 转写 + 硬结构校验）
```

> **运行平台**：Windows 优先（`sph` / `sniff` 依赖 Chrome/Edge 与 `%LOCALAPPDATA%` 数据目录）。
> macOS / Linux 只能用 `ytdlp` 引擎（不涉及浏览器链路）。
>
> **依赖**：Python 3.9+、`pip install -U yt-dlp`、`ffmpeg`/`ffprobe`；
> 视频号与嗅探另需 Node 20+ 与 Chrome/Edge。先用 `python scripts/doctor.py` 体检。
>
> **边界**：只下载你有权保存的内容；不绕验证码、不破解加密流、不模拟登录。

## 安装

解压后把 `video-download/` 整个目录放进技能目录，脚本无需构建、无需 `npm install`：

| 作用域 | 路径 |
|---|---|
| 用户级（所有项目可用） | `%USERPROFILE%\.workbuddy\skills\video-download\` |
| 项目级（只对该项目生效） | `<项目>\.workbuddy\skills\video-download\` |

放好后重载技能列表，`/video-download` 可见，或直接说「把这个视频下载下来」。

## 依赖

| 项 | 要求 | 谁需要 |
|---|---|---|
| Python | 3.9+ | 全部（入口与 ytdlp 内核） |
| yt-dlp | 任意较新版本 | ytdlp 引擎：`pip install -U yt-dlp` |
| ffprobe | 随 ffmpeg | 全部（校验） |
| ffmpeg | 任意较新版本 | 转码 / HLS 流 |
| Node.js | 20+ | `sph` / `sniff` 引擎 |
| Chrome 或 Edge | 任意 | `sph` / `sniff` 引擎 |

装完先自检：

```bash
python scripts/doctor.py
```

## 上手

```bash
python scripts/doctor.py                                  # 1. 环境自检
python scripts/dl.py "<链接或分享文案>" --dir "<目录>"      # 2. 下载（默认 720p MP4）
python scripts/dl.py "<链接>" --info                       # 只看元数据，不下载
python scripts/dl.py --login douyin.com                    # 需要登录的站点：打开窗口登录一次
```

抖音、小红书的部分内容要登录态。新版 Chrome 的 Cookie 是 App-Bound 加密的，
`--cookies-from-browser` 会报 `Failed to decrypt with DPAPI`——用 `--login` 绕开：
它在自己的浏览器里登录一次，通过 CDP 导出 Netscape Cookie 到 `%LOCALAPPDATA%\video-download\cookies\`，
之后内核按站点自动匹配，不用重复登录。

产物：`<目录>/<标题> [<ID>].<ext>`，stdout 一个 JSON（`ok` / `file_path` / `resolution` / `size_mb` / `engine`）。

## 剧本转写

下载完的剧情演绎视频，可以还原成正式剧本。规范全文在 `references/script-format.md`。

```bash
# 1. 预处理：抽 16k 音频、按切镜抽 12 张关键帧、算切镜密度
python scripts/script_prep.py "<视频>" --out "<任务目录>/script"

# 2. 转写：把 prep.json 里的 audio_path 交给宿主的语音转写（WorkBuddy 是内置 AudioTranscribe）
#    原始输出存 asr.txt，逐字落成 _剧本全文.txt

# 3. 写剧本：读 frames + 转写，按硬结构写 剧本.md 与 第N集.md

# 4. 质检：格式 + 台词回对
python scripts/script_check.py "<任务目录>/script/剧本.md" --asr "<任务目录>/script/_剧本全文.txt"
```

正式剧本结构固定为：

```
第1集·一把草，种花
1-1：[日] 塔克拉玛干南缘的沙梁 外
人物：哈利德、约翰、马守红
△哈利德弯腰抓沙，五指收拢，沙在掌心团成一块，掰开还是湿的。
哈利德（把湿沙举到约翰眼前）：一把草插沙子里，沙子就不动了，这不叫治沙，这叫种花。
△马守红从沙梁下上来，站在两人面前。
马守红：说完了吗？
```

`script_check.py` 逐行查十项（集头 / 场次 / 人物栏 / △ 动作 / 对白格式 / 镜头语言词 / 裸写散文行 /
场号连续 / 集时长 / 台词回对），ERROR 必修、WARN 逐条判读；`--asr` 会算出「原文覆盖率」，
低于 0.92 说明台词被漏掉或被改了。

`script_prep.py` 的 `verdict` 只是候选信号——切镜频率高的口播测评也会被判成 `likely_drama`。
**是不是剧情演绎，由人看关键帧定论**，拿不准就问一句。

## 验收记录

以下为交付前实际执行并留档的结果，不是设计意图：

1. **环境自检**：`python scripts/doctor.py` → 七项全过（Python 3.13、yt-dlp 2026.08.19、Node v22.22.2、ffmpeg 8.0.1、ffprobe、Chrome、数据目录可写），`blocking_failures` 为空。
2. **ytdlp 引擎端到端**：B站 `BV1GJ411x7h7` 下载 `--quality 480` → `ok=true`，25.1 MB / 852x480，ffprobe 可读，退出码 0。
3. **sniff 引擎链路**：本地 HTTP 服务供一个 5 秒 mp4，`sniff.mjs` 抓包 → 选流 → 下载 → ffprobe → `ok=true`，640x360 / 5s，字节数一致。
4. **路由表**：视频号 `weixin.qq.com/sph/*`、`channels.weixin.qq.com` → `sph`；`v.kuaishou.com`、`www.kuaishou.com` → `sniff`；抖音短链、小红书、B站、YouTube → `ytdlp`；分享文案能正确抽出 URL。
5. **登录入口**：`dl.py --login bilibili.com --wait 12` → 导出 14 条 Cookie 到 `cookies/bilibili.com.txt`，`logged_in=false`（新 profile 未登录，行为正确）。
6. **视频号真实下载**：`ABAhydFTH7` → `ok=true`，720x1280 / 17s / 0.3 MB，作者与文案完整，`meta.json` 同目录。
7. **小红书真实下载**：`xhslink.cn/o/2rrXcmyy4ZR` → `ok=true`，720x1280 / 21.7 MB（短链直通，不需要登录）。
8. **快手真实下载**：`v.kuaishou.com/KP2Up9nJ` → 嗅探拿到 HLS 原流，但页面只给 15s 试看（页面自报 593s），按 `partial_preview` 报失败并保留片段——付费内容不谎报成功。
9. **抖音真实下载**：`v.douyin.com/Yxi1LN01gE0` → 分享页（iesdouyin）在 web 端已降级，改为解出 aweme id 走桌面播放页 → `ok=true`，1280x720 / 161s / 13.05MB，JSON 里 `fallback_from=ytdlp`。
10. **登录判据回归**：匿名访客也有 `passport_csrf_token`，曾据此误报登录成功（导出全是匿名 Cookie）。改为只认 `sessionid` / `sid_guard` / `sid_tt` / `uid_tt`，扫码后四项齐全才判 `ok`。
11. **剧本转写端到端**：视频号 `AlKfOfwzLb`（267s 剧情电商短剧）→ `script_prep.py` 识别切镜 70 次 / 15.7 次每分钟 / `drama_score` 0.85 / `likely_drama`，抽出 12 帧与 16k 音频；转写 1177 字 → 按 4 集 14 场 62 条对白写成剧本，`script_check.py` 退出码 0、原文覆盖率 0.961、剧本精度 0.959。故意造错样例（场次缺 内/外、无 △、裸写散文、出现「特写」）5 个 ERROR 全部命中。

## 目录结构

```
video-download/
├── SKILL.md                入口：边界、步骤表、契约、验收、工具索引
├── README.md               本文档
├── ARCHITECTURE.md         文件地图 / 现象→查哪里 / 改动影响面 / 校验重建
├── references/
│   ├── platforms.md        平台矩阵：支持度 / 登录态 / 已知限制
│   ├── engines.md          三引擎链路、Gate、错误码
│   ├── script-format.md    剧本转写规范：判定 / 硬结构 / 分集口径 / 质检项
│   └── troubleshooting.md  按现象检索的排障表
├── scripts/                ← 我们自己维护的代码（受行数约束）
│   ├── dl.py               统一入口：路由 + 数据目录重绑 + 契约归一
│   ├── doctor.py           环境自检
│   ├── script_prep.py      剧前处理：抽音频 / 抽关键帧 / 切镜信号
│   ├── script_check.py     剧本质检：硬结构 + 台词回对
│   ├── sniff.mjs           浏览器嗅探引擎（快手 / 兜底）
│   └── sph/                视频号引擎（sph.mjs + lib/）
└── vendor/ytdlp/           ← 上游 yt-dlp 内核，原样引入，升级整体替换
    ├── vdl.py
    └── yt-dlp-server/download_server.py
```

运行期数据都在 `%LOCALAPPDATA%\video-download\`（配置、Cookie、日志、诊断），
下载默认落 `%USERPROFILE%\Downloads`。Skill 目录只读也能用。

## 边界

- 只处理用户有权保存的内容；不绕验证码、不破解加密流、不模拟登录。
- 快手与视频号依赖本机浏览器；无 Chrome/Edge 时这两个引擎不可用，其它平台不受影响。
- 小红书图文笔记没有视频流，会失败（`no_media` / `unsupported`）。
- 剧本转写的**语音部分依赖宿主的 ASR 能力**（WorkBuddy 用内置 AudioTranscribe）；没有该能力的宿主只能拿到音频与关键帧。
- 转写是「还原」不是「创作」：台词只做断句与归属，听音校正必须逐条登记在 `存疑清单.md` 里可被否掉。
- 清晰的版权与用途判断留给用户，工具只负责搬运。
