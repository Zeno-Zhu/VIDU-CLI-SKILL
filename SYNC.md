# 与 A 包的同步状态

本包（`vidu-skill`，公开精简版）当前 **2.9.0**。

## 本次同步（2026-12-07，跟 A 包 3.9.20 · 剧情电商补齐 ＋ 全平台下载）

| 项 | 变化 | 说明 |
|---|---|---|
| 电商补齐 | 新增 `63-开场与戏剧强化.md`（整份）、`64-引导与转化合规.md`（重写精简版）、`64B-成交与引流.md`（删「四种收尾模板」）、`65-平台合规审核.md`（删「五、细则」）、`prompts/10-电商-剧本审核.md`（删「位置锚点」节） | `60-剧情电商.md` 合入 A 的六处升级（S1 功能位、钩子写事件、审核段等）；**不含** A 的 §10 回忆段落（依赖 B 没有的符库） |
| 审核门 | 新增 `scripts/script_review_check.py`（剥授权闸门；**位置对不上剧本降为告警**，不阻断）＋ `templates/剧本审核报告.md` ＋ `tests/test_review_anchor.py`（4 例） | 强锚点硬门仍留 A 包 |
| 全平台下载 | 新增 `tools/video-download/`（26 文件 / 372 KB，三引擎 ytdlp·sniff·sph） | 4 个脚本剥掉 `gate:injected`；`sph`（视频号）标 experimental **不设默认**；转写不串一键流水线 |
| 接线 | `00-流程总表` 加「对标采集（可选）」、`SKILL` §4.4 加 ⓿取片/④审核、`README` 加功能与依赖、`95-工具落位.json` 登记嵌套工具 | `audit_wiring` 只扫 `scripts/*.py`，嵌套工具靠文档 ＋ 落位登记兜住 |
| 同步器 | `_tools/sync_wb.py` 新增 `TREE`（整树同步 ＋ 剥闸门）与 `TREE_ADAPTED`（改写白名单） | 以后这条工具不再手抄 |
| 阉割（有意） | 不带 `64A-互动引导.md`（655 行话术库）、`64B` 收尾模板、`64` 条款对照表、`65` 细则长表；电商仍**只出文案不出片** | 护城河 ＋ 合规风险两条线 |

**未同步（有意）**：`references/31-分镜组审核.md`、`scripts/preflight_rehearsal.py`、自己人的符规范、A 的 §10 回忆出片口径。

---

## 上次同步（2026-12-05，跟 A 包 3.9.20 · 闲时资格制 ＋ 加速档）

| 项 | 变化 | 说明 |
|---|---|---|
| 额度判据 | `quota()` 改**四态**（`ok / exhausted / noqual / unknown`） | `total=0` = **没有闲时资格**（不是"不在时段"）；读不到额度也算不可用 |
| 门禁 | `gate()` 委托 `scripts/vidu_gate.py`：**有资格有余量才放行**，其余一律 `exit 2` | 旧逻辑在 `total=0` 时**放行**，等于让平台按 normal 静默计费 |
| 加速档 | 新增 `--accelerate --confirm-credits`（半价积分，不占闲时额度） | ⛔ 默认关、⛔ 额度用尽不自动切；提交前先打印预估总积分 |
| 作业单 | ⛔ 写 `settings.nopeak_accelerated` 直接报错 | 花钱开关不许来自数据文件 |
| 提交路径 | `submit / batch / run` 三条都过同一道门并打印模式 | `quota / accounts` 也打状态词 |
| 新增文件 | `scripts/vidu_gate.py`、`tests/test_quota_gate.py`（7 例） | 与 A 包**同一份**（md5 一致）；`audit_wiring` 0 孤儿 |
| 文档 | SKILL §零/§八、README、`10-红线`、`排错表` 补「0 条=没资格 / 停车不花积分 / 加速档两道确认」 | 现有「专业版 20、旗舰版 200」的档位表保留并补「免费版/标准版 0 条」行 |

**同步方式（2026-12-05 已修）**：旧的整包生成器 `_tools/build_wb.py` 在任何提交里都找不到
（`git log --all -- _tools` 无记录），所以本次是手抄同源。为让下次可复现，已新增
`../_tools/sync_wb.py`：

- `--check`：体检。EXACT 文件两侧 md5 必须相同；A 的 `VERSION` 与清单版本锚必须一致；
  B 的改写类文件必须存在。漂移 ⇒ 退出码 2（发版前 / CI 都可以跑）。
- `--apply`：把 EXACT 文件（`scripts/vidu_gate.py`、`tests/test_quota_gate.py`）从 A 复制到 B，
  刷新 `_tools/sync_wb.json` 的 md5 与版本锚。**改写类文件永远不覆盖**。

清单：`../_tools/sync_wb.json`（`source_version` / `synced_at` / `exact` 三块）。
⇒ 以后同步：`python ../_tools/sync_wb.py --apply`，再按本页表格人工核对改写类。

**未同步（有意）**：`references/31-分镜组审核.md`、`scripts/preflight_rehearsal.py`、自己人的符规范 ——
这三项是 A 包的强化，B 包不做自己人制式，不继承。

---

## 更早（2026-11-20，跟 A 包 3.7.1）

| 项 | 变化 | 说明 |
|---|---|---|
| 镜头语言门 | **补回 `scripts/shot_language_check.py`** | 2.8.2 同步时漏拷 ⇒ 发布质检判「内置文件缺失」（`30-分镜组.md` 引用）；整份同步，两侧 md5 一致 |
| 表输入 | 该脚本新增 `.tsv/.csv/.md` 分镜组表 | P5.5 还没有提示词，门必须落在表上：**表看列**（空列 = 阻断）、**提示词看词表** |
| 文档接线 | `30` §七 第②道门命令 ·`00` P5.5 改 L0＋L3 ·`95` 登记 doors | 11 门全登记，`audit_wiring` 0 孤儿 |
| 判定修正 | F2 连续同运镜排除固定；固定判定改子串；MOVE 补「跟」 | 与 `storyboard_check.py` 同口径，⛔ 不再一个报一个不报 |
| 健壮性 | 缺行 / 空文件 / json 写不下去 / 未预期崩溃 ⇒ 一律 `2` | 复核修掉的三处「假通过 / 崩」；json `status` 改 PASS/WARN/BLOCK |

**未同步（有意）**：`references/31-分镜组审核.md`、`scripts/preflight_rehearsal.py`、自己人的符规范 ——
这三项是 A 包（完整版）的强化，B 包不做自己人制式，不继承。

---

## 更早一次（2026-11-14，跟 A 包 3.5.0）

| 项 | 变化 | 说明 |
|---|---|---|
| 中文时长口径 | **组级 need 公式 + 五档句级表** | `references/30-分镜组.md` §3.1、`20` §二.6、`90` C2b、`50`；⛔ 旧「字数 ÷ 3.6」废止 |
| 分镜检查 | 密度三区间 + 全片运镜分布 | `scripts/storyboard_check.py`（脚本按 SYNC 规则整份同步） |
| 绑定 | **自己人必挂符 + 超限先砍符** | `scripts/bind_assets.py`（整份同步）；本包只做标准制式，该门对本包不触发，但保持脚本一致 |
| 工具落位审计 | 新增 `scripts/audit_wiring.py` + `references/95-工具落位.json` | 孤儿脚本退出码 2 |
| 入口矩阵 | `95-工具落位.json` 的 `doors` 段（本包 10 个门：阶段/时机/命令/失败处置） | 新增门未登记 ⇒ 退出码 2 |

**未同步（有意）**：`references/31-分镜组审核.md`、`scripts/preflight_rehearsal.py`、自己人的符规范 ——
这三项是 A 包（完整版）的强化，B 包不做自己人制式，不继承。

---

## 已同步（2026-11-09）

### 3.0 资产绑定链路（2.6.0）

| 环节 | 文件 | 状态 |
|---|---|---|
| P0 初始化 | `scripts/project_init.py`、`scripts/channel_profile.py`、`references/20-渠道参数.md` | ✅ 与 A 包同一份 |
| 资产清单 | `scripts/assets_check.py`、`references/21-资产清单.md` | ✅ |
| 设定板 A/B | `scripts/board_build.py`、`scripts/board_check.py`、`templates/`、`references/角色设定板模板.md` | ✅ |
| P6 绑定 | `scripts/bind_assets.py`、`references/22-资产绑定.md` | ✅ |
| P7.5 注入 | `scripts/prompt_assemble.py` | ✅ |
| P8 作业单 | `scripts/jobs_build.py` | ✅ |
| 四方对账 | `scripts/bind_check.py` | ✅ |
| 分镜组 | `scripts/storyboard_check.py`、`references/30-分镜组.md` | ✅ |
| 质检 / 常量 / 流程 / 红线 | `references/40-质检.md`、`90-常量.md`、`00-流程总表.md`、`10-红线.md`、`15-确定性.md` | ✅ |
| 剪辑模块 | `jianying-editor/`、`references/50`、`references/51` | ✅ 与 A 包逐文件一致 |
| 剧情电商（2.7.0） | `references/60`、`61`、`62`、`references/prompts/07-09`、`assets/电商/`、`scripts/variants.py` | ✅ 与 A 包同一份 |

### 删除的旧文件（已被上面取代）

- `分镜组规划.md` → `30-分镜组.md`
- `分镜组审核.md` → `40-质检.md`
- `vidu-参数.md`、`vidu-q4-参数.md` → `20-渠道参数.md`

## 仍然不同的地方（有意保留）

| 项 | A 包 | B 包 |
|---|---|---|
| 提示词模板 | `prompts/01-自己人模板.md` + `02-标准模板.md` 双模板 | 只做**标准制式**，引导在 `SKILL.md` + `references/prompts/01-漫剧分镜提示词.md` |
| 叙事风格 | 参考手册式，按 P0—P10 阶段卡组织 | 教学式，按「先问什么、再做什么」组织 |
| 阶段卡 | `references/phase-00…10` | 无（并入 SKILL 的流程段） |
| 剧本模块 | `script/`（同一份） | `script/`（同一份） |
| 商业线 | 有 | 有 |

## 处理原则

A 包（`vidu-wanji-skill` 3.3.0）是数据契约与脚本的主源：**脚本、schema、templates 一律以 A 包为准，改了要同步到本包**。
B 包只在**表达层**（SKILL / README 的讲法、提示词引导）保持自己的风格。

⛔ 不要在 B 包单独改脚本逻辑——下次同步会被覆盖；要改先改 A 包，再拷过来。

## 同步清单（下次照这个走）

1. `scripts/`：`project_init` `channel_profile` `assets_check` `board_build` `board_check` `bind_assets` `bind_check` `jobs_build` `prompt_assemble` `storyboard_check` `shot_language_check` `vidu_check_prompts` `asset_init`
2. `templates/`：三个文件整套覆盖
3. `references/`：`00` `10` `15` `20` `21` `22` `30` `40` `90` `角色设定板模板` `资产设定板` `提示词自检表` `音色与配音` `剧本到分镜的交接`
4. 跑一遍端到端：`project_init → assets_check → board_build/check → storyboard_check → bind_assets → prompt_assemble → vidu_check_prompts → jobs_build → bind_check`
5. 更新 `VERSION` 与 `SKILL.md` frontmatter 版本号
