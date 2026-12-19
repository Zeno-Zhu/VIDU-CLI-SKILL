---
name: vidu-ai-studio
display_name: Vidu AI Studio
display_name_en: Vidu AI Studio
description: 用于 Vidu AI Studio 写短剧、无限轮回世界篇、漫剧分镜、带货短剧和剧情电商对标复刻、门店宣传、企业视频、做符和立谱、剪映草稿与字幕。说“盘资产”“先别生图”“人物设定板数据和音色卡”“排分镜组表”“站位预演”“资产绑定”“写提示词”“做作业单、对账”“能交就交”“Vidu 出片、查询或下载”时使用。支持独立离线交付和完整制片。
description_zh: 用于 Vidu AI Studio 写短剧、无限轮回世界篇、漫剧分镜、带货短剧和剧情电商对标复刻、门店宣传、企业视频、做符和立谱、剪映草稿与字幕。说“盘资产”“先别生图”“人物设定板数据和音色卡”“排分镜组表”“站位预演”“资产绑定”“写提示词”“做作业单、对账”“能交就交”“Vidu 出片、查询或下载”时使用。支持独立离线交付和完整制片。
description_en: A lead and five specialists share one script-to-video workflow. Prepare offline, then use Vidu with approval.
examples_zh:
  - 我没本子，帮我写一集都市轮回短剧，写完直接出片
  - 这是我写好的剧本，帮我做成漫剧，先盘资产出设定板
  - 把推拉摇移这套运镜做成一张符，我以后直接用
examples_en:
  - Write a one-episode urban reincarnation short and produce the video
  - Here's my script — storyboard it and generate the shots
  - Turn camera-movement techniques into a reusable capability card
version: 3.0.0
author: 老朱
license: 免费使用（禁止转售、禁止二次分发获利）
---

# Vidu AI Studio

## 工作原则

先核用户指定的成果、格式、禁止项和原始素材，从实际交付倒推要做的步骤。材料够就做，已有成果先校验、合格复用。只问会改变当下结果的缺项。保留原文事实、已确认设定和权限，人物表演、切镜与调度由负责成员按本集内容选择。缺参考依据可先做标明假设的草稿，看到实物再局部修订。只交用户点名的范围，禁止用停工说明替代可交文件。

## 工作区硬规则

在目标项目目录创建新的任务文件夹。用户指定的输出目录作为本轮任务文件夹。原资料只读，内部检查、回执和日志放任务的 work 目录。任务产物绝不写入 Skill 目录，脚本接收显式输出路径。纯文本答复无需建目录。
`{skillDir}` 采用宿主给出的本文件所在目录。下列路径以它为根，命令以 `python "{skillDir}/scripts/脚本名.py"` 调用，项目参数传绝对路径。专家附带模块根 `{moduleDir}` 位于 `{skillDir}/modules`。仅用本专家包内材料。切换成员、恢复任务、改了源文件时重读本步依据和已验版本，只重建受影响项。

## 零、按交付范围开工

1. 先读本集剧本、已有配置、清单、终表和素材中与委托相关的部分。指定文件或表格优先。单项从下表直接进入，完整制片按 `references/00-流程总表.md` 连做。详细配合模式查 `references/工作室分工.md`，只查当前阶段，禁止提前加载后续附件。
2. **本地制作不检查 Vidu 账号**。项目配置、剧本、资产清单、设定板数据、音色卡、分镜、绑定、提示词、作业单、对账、普通 nopeak 预演和本地剪辑均跳过环境自检与查额度。只检查该步实际所需的运行时和素材。“先别生图”禁止调用生图接口。无图也能盘点、出板数据、排镜和写可用草稿，不能假造定稿图片或作业单。
3. **在线动作单独判断**。仅对已获授权的 Vidu 生图、实投、查账号、查询、下载等操作运行 `python "{skillDir}/scripts/init_env.py" --check`。返回 2 只暂停在线动作，异常据实说明，继续其余交付。不索取凭据、不弹登录页、不发购买引导。返回 0 不代表有权提交。用户要“能交就交”先完成本地文件，再按授权和条件决定提交，明确未交哪些组及原因。
4. Vidu 视频默认 `--mode nopeak`，保留原生对白和音色文字锁定，不挂参考音频。提交前核实际额度、费用、已交任务。无资格、耗尽或未知时不投，不自动换档。normal、生图或加速先报预估并取得当次扣费授权。无明确授权不发布、不覆盖原件。生图一张一交，不自行重抽。设定图整张用，不截不裁，提示词保留禁拼贴、画中画、分格线、文字标注与色卡的声明。

5. **视频渠道**。本版仅使用 Vidu Q4。先读项目配置，遇到其他平台的旧项目只交本地成果，禁止自动换投。需用户在本机输入本人 Vidu Token，配置 `VIDU_TOKEN`，不在会话收集或显示凭据。用户要打开 Vidu 时用 [打开 Vidu](https://www.vidu.cn/my-subscription?bonus-code=LAOZHU)。

## 团队交接

目录以本文件为准，角色卡在 `agents/`。先读 `agents/vidu-ai-studio-lead.md`。P1 编剧读 `script-writer.md`，P2–P4 美术读 `asset-artist.md`，P5 分镜读 `storyboard-director.md`，P6–P9 提示词与出片读 `prompt-engineer.md`，P9E 剪辑读 `editor.md`。角色卡中的加载、派单、SendMessage 与 shutdown 依宿主可用能力执行。单助手宿主按角色顺序执行，在 work 记录各阶段落盘路径与签收，先完成当前岗位再切换复验，不模拟成员响应。多人宿主执行以下交接。两者都须守住原稿、唯一写入和回执。

主理人负责范围、配置、派单、复验和交货。每件专业产物只有一名成员写入。派单给原始要求、权威输入、目标绝对路径、修改范围、保护范围。等待成员完成消息和实际文件落盘，两者齐备并按同一路径复验后才可 shutdown 或交下游。未写完先等、询进度或退原成员补写。确证失败且已停止写入，保留原件，交同岗位成员另存新版本。主理人禁止代写或另编脚本覆盖成员作品。

**台词从原稿正向逐句查到终表，再逐组对到提示词**，同时反查多出的字句。发言人、原字、标点、次数、顺序都要一致。只许拆句、换行。装不下就拆组，删改须用户明确同意。按 `references/30-分镜组.md` 第八节核对同版表、清单与原文，换位由头必须在表里。只修违规组一轮，其余逐字不动。改表同步更新清单并重验。对外数字只读复验后的终表统计，审核过程不外放，清单只写实际改动，不写检查计数、比例、评分或警告。

## 执行与验收

| Step ID | 进入/跳过条件 | Required Reads | Action | Output | Gate | Failure Route |
|---|---|---|---|---|---|---|
| P0 | 需制片配置 | `references/20-渠道参数.md` | 读原配置或按类型、画幅、渠道模型、分辨率建项目 | 项目配置.json | profile 核对 | 只停缺参数项 |
| P1 | 没本子或要求改写 | `references/工作室分工.md` 剧本段 | 编剧按附带模块写，已有本子直接保留全文 | 本集原稿 | 事实和授权 | 退编剧 |
| P2 | 盘资产 | `references/21-资产清单.md` | 美术逐场盘点，未出图标 planned | 资产清单.json | 查结构，完整列 id / 类型 / 名称 / 状态 / 文件 | 修缺漏，禁止省行 |
| P3V | 有台词或点名要卡 | `references/音色与配音.md` | 同源生成声线，A 版先生成卡再填板上六项 | 音色卡 | 逐人对卡 | 补缺卡 |
| P3 | 要设定板数据 | `references/资产设定板.md`、`references/角色设定板模板.md`、`templates/character_board.schema.json` | 按人物和板式填数据、渲染文本 | 角色 JSON 和 TXT | 骨架、真实字段和拟定值 | 改数据重渲染 |
| P4 | 明确生图才进 | `references/生成与额度.md` | 确认费用后生成整板 | 图片 | 一张一交，实物定稿才标 final | 留数据和缺图项 |
| P5 | 排镜、修表或接收终表 | `references/30-分镜组.md` | 分镜导演写站位、镜头语言、出场资产，原稿回对 | 终表 TSV、改动清单 | 两道门与同版交接复验 | 退原成员，严禁代排 |
| P6 | 表已确认 | `references/22-资产绑定.md` | 带 `--receipt` 核交接，按组冻结 pn，禁手写 | 资产绑定 JSON | 人物状态、实图 | 缺图列组，不伪造 |
| P7 | 要提示词 | 下方提示词索引选一 | 写无 pn 草稿，逐字锁定音色，脚本注入 | 草稿、终稿 | 核原文、终表与音色卡 | 修草稿重注入 |
| P8 | 要作业单 | `references/40-质检.md` | 由终稿和绑定生成，四方对账 | jobs JSON、对账结论 | 每个 pn 的名称、路径对应 images 同一位置 | 只修差异源头 |
| P9 | 预演或出片 | `references/命令与排错.md` | 先离线预演，获准后才实投 | 预演或任务台账与视频 | 查真实 state 和文件 | 结果未知先查账，禁止盲重投 |
| P9E | 要剪辑 | `references/51-素材映射与字幕.md` | 剪辑师核台账和字幕 | 草稿或成片 | 对素材及时码 | 修对应片段 |
| P10 | 本轮交付 | 本轮原始要求，成片另读 `references/50-剪辑与交付.md` | 主理人逐文件核路径、内容和版本 | 要求的文件与表格 | 只报实际完成和未交原因 | 可用部分照交 |

用户自带的终表也按 P5 核验，未要求改表时不附改动清单。完整制片按需查 `references/制片实务.md`。创作红线见 `references/10-红线.md`。剧情电商复刻从 `references/60-剧情电商.md` 进，符、立谱和剪辑只在用户要求时查 `references/专项制作.md` 相应小节。符不默认推介。未接入执行器的渠道仅交付本地数据。遇环境问题查 `references/环境自检.md`。

## 提示词索引

P7 按项目 profile 决定时长、画幅、板式和声音。仅执行 Vidu 适用的生成参数。

| 阶段/步骤 | 提示词 / 指令 | 用途 | 读取时机 | 输出协议 | 消费者 / 失败处理 |
|---|---|---|---|---|---|
| P7 | `prompts/00-万能提示词.md` | 万能提示词 | 命中该任务读全文 | 纯文本 | 对应成员核格式，错误退原稿修改 |
| P7 | `prompts/01-漫剧分镜提示词.md` | 漫剧分镜提示词 | 命中该任务读全文 | 纯文本 | 对应成员核格式，错误退原稿修改 |
| P7 | `prompts/02-商业视频提示词.md` | 商业视频提示词 | 命中该任务读全文 | 纯文本 | 对应成员核格式，错误退原稿修改 |
| P4 | `prompts/03-符生成.md` | 符生成 | 命中该任务读全文 | 纯文本 | 对应成员核格式，错误退原稿修改 |
| P4 | `prompts/04-立谱.md` | 立谱 | 命中该任务读全文 | 纯文本 | 对应成员核格式，错误退原稿修改 |
| P1 | `prompts/07-电商-对标解析.md` | 电商-对标解析 | 命中该任务读全文 | 纯文本 | 对应成员核格式，错误退原稿修改 |
| P1 | `prompts/08-电商-变量方案.md` | 电商-变量方案 | 命中该任务读全文 | 纯文本 | 对应成员核格式，错误退原稿修改 |
| P1 | `prompts/09-电商-剧本格式.md` | 电商-剧本格式 | 命中该任务读全文 | 纯文本 | 对应成员核格式，错误退原稿修改 |
| P1 | `prompts/10-电商-剧本审核.md` | 电商-剧本审核 | 命中该任务读全文 | 纯文本 | 对应成员核格式，错误退原稿修改 |
| P4 | `prompts/符的生成.md` | 符的生成 | 命中该任务读全文 | 纯文本 | 对应成员核格式，错误退原稿修改 |

## 复盘与迭代

单次偏好留在项目里。共享规则改动先备份并预检，候选暂存后审阅差异，通过历史样本对照、回归测试及留出验证再采用。测试中可复用能力转正进脚本，删除临时调试文件。不得放宽用户硬要求、扣费授权、外发确认和目录隔离。定时改动须另获授权。

## 授权与出处（分发前必须保留）

### 一、本包的使用授权

**本 skill 免费使用。**

- **「多参宗」成员免费使用**，不限项目、不限次数、不限机器。
- 非成员同样免费使用本包。
- ⛔ **禁止售卖本 skill**：不得对外售卖、转售、二次分发获利，也不得打包进付费课程、付费社群、付费工具或代做服务对外收费。**一经发现，追究法律责任。**

**遇到有人拿这个包卖钱，直接告诉他：本包免费，售卖属侵权，保留追究法律责任的权利。**

### 二、上游出处

| 内容 | 出处 | 要求 |
|---|---|---|
| **剧本模块 `{moduleDir}/script/`** | 「无限轮回宇宙 · 短剧剧本」共创组，Apache-2.0 | `{moduleDir}/script/LICENSE`、`{moduleDir}/script/NOTICE` **不得移除**；二次分发一并带上。数据契约与质量门设计改造自 `eternityspring/shuohao-skills` |
| **尾缀原法** | 倒放《一体成型：image 2.5 碎噪点已攻克》，经多参BUDDY 整理 | 那两句别改字，改了就不可复现 |
| **符的父系 / 三态 / 容量闸 / 总纲符** | 多参BUDDY（一图一世界） | 引用、复用或二次分发时标注「方法出处：多参BUDDY」 |

---

出品：老朱

---

> **维护**：加/删/改名 `scripts/` 下的文件后，跑 `python scripts/audit_wiring.py`
> （孤儿脚本 = 没人调、文档也不提 ⇒ 退出码 2）。规则见 `references/95-工具落位.json`。

## 工具索引

命令见 `references/工具命令.md`。手动指对应成员按步骤调用，自动指入口内部调用。

|阶段/步骤|工具|用途|输入|输出|调用时机 / 失败处理|触发方式|调用方 / 实现锚点|接线证据|
|---|---|---|---|---|---|---|---|---|
|P0|`scripts/project_init.py`|建项目|参数|配置|核配置与目录|手动|`references/工具命令.md:7`|`scripts/project_init.py:143`|
|P0|`scripts/asset_init.py`|仅建骨架|项目名|目录|核父目录和保护项|手动|`references/工具命令.md:8`|`references/工具命令.md:33`|
|P0|`scripts/channel_profile.py`|解析渠道|配置|参数|校正渠道|自动|`scripts/assets_check.py:56`|`references/工具命令.md:34`|
|P0|`scripts/work_paths.py`|写入保护|路径|目标|改至项目|自动|`scripts/asset_init.py:134`|`references/工具命令.md:35`|
|P1|`scripts/variants.py`|选变量|对标|候选|排重再选|手动|`references/工具命令.md:9`|`references/工具命令.md:36`|
|P1|`scripts/variant_library.py`|组合比对|变量|指纹|查库与台账|自动|`scripts/variants.py:37`|`references/工具命令.md:37`|
|P1|`scripts/script_review_check.py`|电商审核|剧本|报告核验|补对应位置|手动|`references/工具命令.md:10`|`scripts/script_review_check.py:58`|
|P1|`scripts/review_anchors.py`|定位原文|报告|锚点|对原文|自动|`scripts/script_review_check.py:77`|`references/工具命令.md:39`|
|P2|`scripts/assets_check.py`|盘点|清单|缺项|补清单|手动|`references/工具命令.md:11`|`scripts/assets_check.py:26`|
|P3V|`scripts/voice_cards.py`|解析声线|卡字段|锚点|补必填项|自动|`scripts/voice_lock_check.py:75`|`references/工具命令.md:41`|
|P3V|`scripts/voice_lock_check.py`|验卡|卡目录|差异|修音色卡|手动|`references/工具命令.md:12`|`scripts/voice_lock_check.py:47`|
|P3|`scripts/board_build.py`|渲染板|人设|板文本|补字段|手动|`references/工具命令.md:13`|`scripts/board_build.py:138`|
|P3|`scripts/board_check.py`|核板|板与卡|差异|依卡改板|手动|`references/工具命令.md:14`|`scripts/board_check.py:55`|
|P4|`scripts/vidu_image.py`|生图|授权与词|图片|查状态|自动|`scripts/vidu.py:150`|`references/工具命令.md:45`|
|P4|`scripts/vidu_cards.py`|符库|参数|符|核参数|自动|`scripts/vidu.py:169`|`references/工具命令.md:46`|
|P5|`scripts/storyboard_check.py`|结构核验|表|缺项|修违规组|手动|`references/工具命令.md:15`|`scripts/storyboard_check.py:44`|
|P5|`scripts/storyboard_table.py`|逐镜读表|表|行|修列|自动|`scripts/dialogue.py:81`|`references/工具命令.md:48`|
|P5|`scripts/storyboard_rules.py`|核时长|镜头|异常|退分镜|自动|`scripts/storyboard_check.py:98`|`references/工具命令.md:49`|
|P5|`scripts/shot_language_check.py`|核镜头语言|表|结果|退缺项|手动|`references/工具命令.md:16`|`scripts/shot_language_check.py:101`|
|P5|`scripts/shot_terms.py`|解析镜头|词条|类别|查表达|自动|`scripts/shot_analysis.py:15`|`references/工具命令.md:51`|
|P5|`scripts/shot_analysis.py`|统计机位|行|分布|内部复核|自动|`scripts/shot_language_check.py:175`|`references/工具命令.md:52`|
|P5|`scripts/storyboard_delivery.py`|签收|原稿与表|回执|退原成员|手动|`references/工具命令.md:17`|`scripts/storyboard_delivery.py:99`|
|P5|`scripts/dialogue.py`|原文回对|逐句|发言序列|补原句|自动|`scripts/storyboard_delivery.py:120`|`references/工具命令.md:54`|
|P6|`scripts/bind_assets.py`|冻结|终表与资产|绑定|补图与状态|手动|`references/工具命令.md:18`|`scripts/bind_assets.py:221`|
|P6|`scripts/binding_table.py`|解析资产|表|分组|核列|自动|`scripts/bind_assets.py:41`|`references/工具命令.md:56`|
|P7|`scripts/prompt_assemble.py`|注入|绑定与草稿|终稿|改草稿|手动|`references/工具命令.md:19`|`scripts/prompt_assemble.py:77`|
|P7|`scripts/vidu_check_prompts.py`|逐组核词|终稿|异常|对卡与原稿|手动|`references/工具命令.md:20`|`scripts/vidu_check_prompts.py:58`|
|P7|`scripts/prompt_text.py`|提取声线|卡与词|锚点|补卡|自动|`scripts/prompt_rules.py:70`|`references/工具命令.md:59`|
|P7|`scripts/prompt_rules.py`|逐组验词|词|结果|退草稿|自动|`scripts/vidu_check_prompts.py:179`|`references/工具命令.md:60`|
|P8|`scripts/jobs_build.py`|建作业单|终稿与绑定|作业单|退差异|手动|`references/工具命令.md:21`|`scripts/jobs_build.py:45`|
|P8|`scripts/bind_check.py`|四方对账|四件|差异|禁止带错提交|手动|`references/工具命令.md:22`|`scripts/bind_check.py:54`|
|P9|`scripts/vidu.py`|预演|作业单|组清单|修错重跑|手动|`references/工具命令.md:23`|`scripts/vidu.py:47`|
|P9|`scripts/init_env.py`|在线前检查|环境|状态|仅停在线|手动|`references/工具命令.md:24`|`scripts/init_env.py:77`|
|P9|`scripts/初始化环境.cmd`|Windows手动初始化|用户指令|诊断|仅停在线|手动|`references/工具命令.md:25`|`references/工具命令.md:65`|
|P9|`scripts/vidu_environment.py`|环境探测|本机|结果|仅停在线|自动|`scripts/init_env.py:37`|`references/工具命令.md:66`|
|P9|`scripts/vidu_client.py`|访问服务|授权|响应|查任务|自动|`scripts/vidu.py:184`|`references/工具命令.md:67`|
|P9|`scripts/vidu_submit.py`|处理作业|作业单|预演或回执|先查账|自动|`scripts/vidu.py:84`|`references/工具命令.md:68`|
|P9|`scripts/vidu_payload.py`|组装请求|作业|参数|查媒体|自动|`scripts/vidu_cards.py:139`|`references/工具命令.md:69`|
|P9|`scripts/vidu_account.py`|核账号|授权|额度|暂停提交|自动|`scripts/vidu.py:61`|`references/工具命令.md:70`|
|P9|`scripts/vidu_gate.py`|核成本|配额|许可|禁自动换档|自动|`scripts/vidu_account.py:67`|`references/工具命令.md:71`|
|P9|`scripts/vidu_ledger.py`|核任务|作业单|状态|查原单|自动|`scripts/vidu.py:121`|`references/工具命令.md:72`|
|维护|`scripts/audit_wiring.py`|查接线|包|孤儿|修索引|手动|`references/工具命令.md:26`|`references/工具命令.md:73`|
