# PROJECT.md · 项目事实页

> 仓库：`D:\ZM\基于多Agent协作的合同合规审查系统`
> git：分支 `main`，`dd8a0a2` 已归档 W98–W102 全部功能与修复；W103 完成共享法规同步安全加固、基线对齐与四套交付包生成校验（本地封板归档，不擅自 push）。W54 协作骨架四份文件自 `0346fcb` 入库根目录。
> 当前最终收尾基线为 **2026-12-02 W103 实测 `1744 passed / 305 subtests / 0 failed`**，耗时 `835.76s`（0:13:55）；三大硬门禁（`w22_rule_gate` `strict_admission PASS`、`w13_verify_numbers` `matches=41 / mismatches=0 / withdrawn=2`、`package_release --target all --dry-run` 全达标）与真网 `deepseek-flash` 8/8 多 Agent + 在线法规同步实测全部通过。[W103 报告](docs/reports/W103_report.md) · [W102 真网收据](docs/reports/evidence/W102/deepseek_flash_live_acceptance.json) · [W103 终验收尾清单](docs/reports/W103_final_release_summary.md)
> 约定见 [AGENTS.md](AGENTS.md)，待办见 [TASKS.md](TASKS.md)，决策见 [DECISIONS.md](DECISIONS.md)。

---

## 1. 一句话定位

> 本系统辅助合同初审：读取合同、定位可疑条款、给出可回查的候选依据链。**工程功能、人工法律判断与模型效果分别验收。**
> —— 仓库根 `README.md` L6

系统边界（同一句话的展开，来源 `README.md` L14–L16）：

- **规则信号不是违法概率**，候选法条不是已确认适用法条。
- 方向层独立读取既有候选和录制缓存，只回答 `obligor / direction / condition`，附原文证据；不改规则分数、不作效力认定。
- 场景标签只决定审查政策（检索范围 / 规则侧重 / 提示词侧重），不改变校验流程、不产出法律结论。

---

## 2. 技术栈

版本以 `requirements.txt` / `requirements-ocr.txt` 的锁定值为准。

| 类别 | 选型 | 版本 | 出处 |
|---|---|---|---|
| Python | CPython | 3.11.9（实测版本） | `requirements.txt` L1 |
| Agent 编排 | LangGraph | 1.2.16 | `requirements.txt` L4 |
| 图渲染 | grandalf | 0.8 | `requirements.txt` L5（`README.md` L15 提 `draw_ascii` 打印节点图） |
| Web 后端 | FastAPI / Starlette / Uvicorn | 0.136.0 / 1.0.1 / 0.45.0 | `requirements.txt` L17–L19 |
| 前端 | Gradio（原生页面，非 SPA） | 6.19.0 | `requirements.txt` L2 |
| 客户端 | gradio-client | 2.5.0 | `requirements.txt` L3 |
| 向量检索 | ChromaDB | 1.5.9 | `requirements.txt` L7 |
| 向量/数值 | scikit-learn / numpy | 1.8.0 / 2.3.5 | `requirements.txt` L8–L9 |
| 数据库 | MySQL + SQLAlchemy + PyMySQL | MySQL **8.0 以上**（验收环境实测 **9.5.0**）；SQLAlchemy 2.0.55；PyMySQL 1.2.3 | `requirements.txt` L22–L23；`docs/deployment.md` L3、L15；`docs/runtime.md` L43；`项目文件/README.md` §4「技术栈（已拍板，不许改）」 |
| 认证 | PyJWT | 2.15.1 | `requirements.txt` L24 |
| 定时调度 | APScheduler | 3.11.3 | `requirements.txt` L25 |
| 轻量 OCR | rapidocr-onnxruntime | 1.4.4 | `requirements.txt` L14 |
| 结构 OCR（可选，装在独立环境） | paddleocr / paddlex[ocr] / paddlepaddle | 3.6.0 / 3.6.1 / 3.2.0 | `requirements-ocr.txt` L3–L5 |
| PDF 解析 | pypdf / PyMuPDF / pypdfium2 | 6.13.3 / 1.27.2.2 / 5.8.0 | `requirements.txt` L11–L13 |
| 文档处理 | python-docx / beautifulsoup4 | 1.2.0 / 4.13.5 | `requirements.txt` L10、L16 |

**与题目/开题的差异（必须如实写）**：`docs/reports/系统使用验收与开题对照_20261119.md` L39 —— 更早的官方定版题目列有 **PaddleOCR-VL**、模型自动分类、**Gradio 4**；当前运行用的是 **PP-StructureV3 Mobile + RapidOCR**、六类文本规则、**Gradio 6.19.0**。同行的 `项目文件/README.md` §4 已注明「原计划 4；W1 按全自动开工指示使用现有 6.19.0，差异见 W1 报告」。

**模型调用**：默认不授予外呼权限；LLM 路径默认关闭，授权内才走（`src/agents/scenario_llm.py`，`README.md` L14）。

---

## 3. 目录职责

### 3.1 `src/` —— 源代码

| 子目录 | 职责 | 关键文件 |
|---|---|---|
| `src/agents/` | LangGraph 节点与规则链路 | **`compliance_checker.py`（规则引擎，`RULES` / `evaluate_rules`）**、`supervisor.py`（编排与交叉仲裁）、`llm_specialists.py`（大模型三专员协同与规则/RAG 护栏）、`clause_extractor.py`（条款抽取）、`completeness_auditor.py`（完备性审计）、`stance_auditor.py`（立场对抗审计）、`critic_auditor.py`（质检复核）、`report_generator.py`（报告生成）、`scenario.py`（场景策略与 13 类标签集）、`scenario_llm.py`（LLM 分类层）、`state.py`、`replay.py`（回放）、`risk_state.py`、`rule_basis.py`、`rule_statute_basis.py`、`obligation_candidates.py`、`template_blank.py` |
| `src/api/` | FastAPI 应用装配与路由 | `app.py`、`routes.py`、`workspace.py`、`account.py` |
| `src/ui/` | 原生 Gradio 页面 | 工作台页面（`workspace.py` 挂载入口见 `docs/reports/系统使用验收与开题对照_20261119.md` L26 的 `src/api/workspace.py#L338` 引用） |
| `src/auth/` | 认证与账户 | `models.py`、`security.py`、`service.py` |
| `src/services/` | 业务服务 | `review.py`、`llm_engine.py`（多 Agent 大模型运行时，兼容 DeepSeek `*flash*` 非思考结构化输出）、`law_sync.py`（`08-auth-library` 在线法规更新检查与一键增量同步工具）、`direction.py`（方向判断层）、`due_dates.py`（履约到期）、`obligation_calendar.py`（`.ics` 日历导出与到期时间轴）、`human_review.py`（人工复核台账）、`custom_rules.py`（自定义红线规则）、`playbooks.py`（审查策略包）、`clause_library.py`（标准条款库与红绿对照渲染）、`version_evolution.py`（单合同多版本风险演变追踪）、`archive_dossier.py`（单合同归档与全库三表风控 ZIP 打包）、`action_center.py`（工作台三栏待办行动中心聚合）、`counterparty_profile.py`（热点规则下钻与相对方风险画像）、`redaction.py`（离线合同敏感信息脱敏预览与 DOCX/TXT 导出）、`library_search.py`（全库条款全文检索与合同自定义标签）、`signoff.py`（合同审批签核决策单存储与 HTML/DOCX 导出）、`contract_templates.py`（5 套标准商事范本生成器与一键送审）、`audit_log.py`（合规操作审计日志台账与防注入 CSV 导出）、`contract_matrix.py`（2~5 份多合同横向比选矩阵与 CSV 导出）、`amendment_builder.py`（《补充协议/续签确认函》自动带入签核条件与 DOCX 生成）、`statute_lookup.py`（只读本地 `laws.jsonl` 法规条文快查）、`workspace_backup.py`（主体资产配置备份/恢复 ZIP）、`docx_export.py`（批注、修订二稿与行内微调 Word 导出）、`finding_review_report.py`、`analytics.py`、`llm.py`、`batch_review.py`（合同包审查与 ZIP 汇总交付）、`advisory_policy.py`、`parties.py`、`review_history.py`、`workspace.py`、`index_worker.py` |
| `src/rag/` | 候选检索与快照筛选 | 规则链路、依据挂载、本地候选检索（`README.md` L123） |
| `src/agents/rule_basis.py` | **不重跑规则**，只按已记录的 `rule_id` 反查规则的出处/类别/样本参照（规则依据溯源表） | docstring：「Describe provenance from recorded rule hits without evaluating text again.」 |
| `src/agents/rule_statute_basis.py` | **不评估规则、不做检索**，只从冻结映射表 `docs/reports/evidence/W36/rule_basis_map.json` 读出与规则 ID 关联的法条线索 | docstring：「Read rule-associated statute clues without evaluating rules or retrieval.」 |
| `src/persistence/` | 持久化 | `README.md` L124 |
| `src/notify/` | 站内通知与 opt-in 邮件 | `mail.py`（`README.md` L32） |
| `src/ocr/` | OCR 链路 | |
| `src/data_loader/` | 数据装载 | |
| `src/version_diff/` | 版本对比 | `service.py`（v1/v2 文本与条款级 diff）与 `revision_report.py`（二稿谈判成效对比摘要与 HTML/DOCX 导出） |
| `src/runtime.py` | 运行时入口 | |

### 3.2 `tests/` —— 单元与集成回归

- **177 个 `test_*.py`** + `docs/reports/evidence/W34/verification.py`（当前 `tests/` 下）。
- 统一回归命令（必须用仓库 venv）：
  ```powershell
  .venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py
  ```
  出处：仓库根 `README.md` L52；`docs/plans/毕设-W50-Codex-开工指令-2026-11-19.md` L15（并注明「系统 python 缺 grandalf 会假失败」）。
- 组合回归最新收口为 **1744 passed / 305 subtests / 0 failed**（`835.76s`，[W103 全量日志](docs/reports/evidence/W103/pytest_full.txt)、[W103 报告](docs/reports/W103_report.md)、[W103 终验收尾清单](docs/reports/W103_final_release_summary.md)）。历史上裸跑（仅 `tests/`）在 W53 轮次为 1517 项。裸跑数与组合数**不可混比**（`README.md` L49）。

### 3.3 `scripts/` —— 复现、采集、评测与隔离验收

200+ 个脚本，按用途分三类。三个被反复引用的：

| 脚本 | 作用 | 关键点 |
|---|---|---|
| `scripts/w22_rule_gate.py` | **规则改动准入门禁**（只读） | 现行 W27 语料；`--out` 写收据；`--legacy-strict` 复现 11-09 口径；`--ci-receipt` 校验已入库收据。退出码 0/1/2 |
| `scripts/package_release.py` | **交付打包器** | `--target github\|school\|defense\|all`（L185），`--list` / `--build` / `--dry-run`（L186–L188）；输出目录 `ROOT.parent`＝**`D:\ZM\`**（L196），产物名 `{TITLE}-{target}-{YYYYMMDD}.zip`（L230–231），zip 内根目录 `{TITLE}/`（L234） |
| `scripts/w12_contract_collector.py` | **每日语料采集** | 采集公开来源扫描件 → OCR → 规则评测 → 归档 `docs/reports/evidence/W12/collector/<日期>/`；工作目录 `D:\Yuki\logs\contract_collector`；`--dry-run` / `--max-new` / `--ocr-pages` |

`scripts/package_release.py` 的通用排除（`scripts/package_release.py` L23–L32）：
- 目录：`.venv`、`venv`、`.runtime`、`.git`、`.pytest_cache`、`__pycache__`、`.idea`、`.vscode`、`node_modules`、`话术`、`_archive_CLI版`、`.claude`、`.agents`、`备份`
- 后缀：`.pyc`、`.pyo`、`.log`、`.tmp`、`.bak`、`.ckpt`、`.pt`、`.safetensors`
- 文件：`package_release.py`（打包器自己不入包）
- 文件名含 **`BAK-`**：一律排除（L87–L88）
- `data/` 走白名单，只有 `README.md`、`raw/chinese_contracts/china-law-mcp`、`raw/chinese_contracts/CCL-DRR`、`raw/cuad/data.zip`、`processed/contracts.jsonl`、`raw/_missing.md`（github 方案）进包；school / defense 只进 `README.md` 与 `raw/_missing.md`（L39–L48、L55、L65）
- 注释原话：「Yuki 与 AI 的协作脚手架 —— 不是毕设产物，永不进任何包」

三个交付方案的体积上限（`scripts/package_release.py` L34–L69）：**github 500 MB / school 200 MB / defense 500 MB**。

### 3.4 `data/` —— 数据（不随 Git 完整交付）

| 子目录 | 内容 |
|---|---|
| `data/raw/` | 原始资料与公开来源（`_sources.md` 记录来源与许可） |
| `data/processed/` | 规范化语料（`contracts.jsonl`、`laws.jsonl` 等） |
| `data/indexes/` | 本机索引快照 —— **不是 Git 克隆自带的完整数据包**（`README.md` L127） |
| `data/eval/` | 评测集与人工标注台账（方向标注 CSV 在这里） |
| `data/reviews/` | 审查产物 |
| `data/scanned/` | 扫描件原件（不入 Git，只留清单与 SHA） |
| `data/README.md` | **数据集说明（来源/规模/License/获取方式）** —— 交付必留（`项目文件/交付规划.md` §「各方案具体包含什么」） |

### 3.5 `docs/` —— 文档

| 路径 | 内容 |
|---|---|
| `docs/plans/` | 各轮开工指令（任务卡）。当前最高 **W58**（`毕设-W58-Codex-开工指令-2026-11-24.md`），W51–W57、W59–W61 使用轮次报告 |
| `docs/reports/` | 各轮人读报告（`W*_report.md`）+ **证据收据目录 `evidence/W*/`** |
| `docs/reports/evidence/` | 每轮的 JSON 收据、截图、日志。W12–W61 基本齐备 |
| `docs/design/` | Open Design 原静态稿、产品样式与本地字体 |
| `docs/appendix/` | 系统与实验全记录附录 |
| `docs/labels/`、`docs/sql/`、`docs/ci/`、`docs/w4-fixes-20261028/` | 标签集、SQL、CI、修复归档 |
| `docs/runtime.md`、`docs/deployment.md`、`docs/data_schema.md`、`docs/ocr_runtime.md`、`docs/交付运行手册.md` | 运行与部署说明 |

**注意 `docs/plans/README.md` 已过时**：它写着「plans/ 已归档，不要按这里的指令执行」，并且只提到 W9、把「现在有效的下一轮计划书」指向仓库外的 `D:\Yuki\projects\毕设-W10-Codex-开工指令-2026-11-02.md`。但目录里实际已有 W13–W58 的卡（2026-11-06 ~ 2026-11-24），且 W58 卡就是最近一张施工单。**以目录里编号最高的卡为准**，README 的归档声明只对 W9 那份副本成立。

### 3.6 `项目文件/` —— 研究类文档（入库）

| 路径 | 内容 |
|---|---|
| `项目文件/README.md` | 项目总览 / 原始里程碑（含技术栈与架构 ASCII 图） |
| `项目文件/交付规划.md` | **交付规划**：三种交付形态、目录职责、永不入库清单、导出命令、交付前检查清单 |
| `项目文件/研究资料/` | `选题研究总结.md`、`技术方案-multi-agent.md`、`广度深度扩展方案.md`、`毕设录入系统字段.md` |

---

## 4. 关键路径

| 用途 | 路径 |
|---|---|
| **仓库根** | `D:\ZM\基于多Agent协作的合同合规审查系统` |
| **任务卡** | `docs/plans/毕设-W58-Codex-开工指令-2026-11-24.md`（编号最高） |
| **轮次报告** | `docs/reports/W*_report.md` |
| **证据目录** | `docs/reports/evidence/W<轮次>/` —— 例：`evidence/W27/rule_gate_class_20261110/`、`evidence/W53/labels_extension.json` |
| **门禁收据（W27，现行）** | `docs/reports/evidence/W27/rule_gate_class_20261110/checks.json` |
| **门禁收据（W22，历史）** | `docs/reports/evidence/W22/rule_gate_20261109/checks.json` |
| **打包器** | `scripts/package_release.py` → 输出到 `D:\ZM\` |
| **交付规划** | `项目文件/交付规划.md`（**在仓库内**，不在 `D:\ZM\毕设模板与规范\` 下） |
| **每日采集脚本** | `scripts/w12_contract_collector.py` → 产物 `docs/reports/evidence/W12/collector/<日期>/`（**脚本自身没有定时器**，是一次性 CLI：`main()` L261、argparse L263–L272；「每日」由外部调度器触发） |
| **每日采集任务卡（外部调度）** | DSH 任务卡 `7fbab2ce`（每日 **09:30** 采集）、`189a62da`（每日 **13:30** 采集补跑）<br>出处：`docs/reports/W13_下一步计划_20261109.md` L42；采集面记录 `docs/reports/W13_合同语料台账.md` §三（L28）；`docs/reports/W13_规则方向决策简报.md` L71 |
| 每日采集工作目录（仓库外） | `D:\Yuki\logs\contract_collector`（`scripts/w12_contract_collector.py` L36） |
| **应用内调度（另一回事）** | 履约到期检查走 APScheduler `CronTrigger(hour=…, minute=0, tz=Asia/Shanghai)`，`hour` 默认 **9** → 每日 **09:00**（`src/notify/service.py` L191、L91）。**与采集的 09:30 是两套调度**，别混 |
| 交付物目录（仓库外） | `D:\ZM\毕设模板与规范\`（见 §5） |

> 任务卡 UUID：仓库内只出现短前缀 `7fbab2ce` / `189a62da`（见上），**完整 UUID `7fbab2ce-dcdb-4570-8818-57ff908aca85` 在仓库内未找到（待核）**，它属于仓库外的 DSH 调度器。

---

## 5. 外部交付物位置（仓库外）

根目录：`D:\ZM\毕设模板与规范\`

| 路径 | 内容 | 现状 |
|---|---|---|
| `说明书\毕设-说明书-b30179-基于多Agent协作的合同合规审查系统-2026-11-20-v9.docx` | **说明书 v9**（2026-11-20） | 当前最新版。§6.2 已写「1535 passed / 302 subtests / 0 failed」；§6.15 **仍是 11-09 的 W22/W23 口径，未写 W27 现行 PASS**（→ T-01） |
| `说明书\…-2026-11-20-v9.pdf` | 说明书 v9 的 PDF | |
| `说明书\毕设-说明书-…-2026-11-05.docx/.pdf`、`…-2026-11-09.docx/.pdf` | 历史版本 | 归档 |
| `说明书\毕设-演示与答辩视频脚本-2026-11-06.md` | 视频脚本 | |
| `视频材料\毕设-20分钟演示视频-字幕版-2026-11-19-v5.mp4` | 20 分钟演示视频 v5 | 2026-11-19 |
| `视频材料\毕设-5分钟答辩视频-字幕版-2026-11-20-v5.mp4` | 5 分钟答辩视频 v5 | 2026-11-20 |
| `视频材料\毕设-5分钟答辩视频讲稿-2026-11-20.md` | 答辩讲稿 | 2026-11-20 |
| `开题\开题报告-b30179-基于多Agent协作的合同合规审查系统.docx/.pdf` | 开题报告 | 2026-11-07 |
| `开题\参考文献原文\`（15 篇 + 2 篇附录 + 清单 .md） | 参考文献原文 | `参考文献-原文对照清单.md` 是引用可核性的依据 |
| `开题\（参考）毕业论文（设计）开题报告.pdf`、`…教务.pdf`、`开题报告样板.docx` | 模板参考 | |
| `题目-基于多Agent协作的合同合规审查系统.docx` | **题目定稿** | 2026-10-22 |
| `通过\开题报告-b30179-…(1).docx`、`题目-…(1).docx` | 已通过版本 | |
| `《人工智能学院2027届本科毕业论文拟题规范培训》重点.pdf` | 学院规范 | |
| `题目示例.pdf` | 题目示例 | |

**交付形态**（`项目文件/交付规划.md` §「三种交付形态」；体积上限另见 `scripts/package_release.py` L34–L69）：

| 方案 | 给谁 | 内容 | 体积目标 |
|---|---|---|---|
| **A · GitHub 仓库** | 公开（评委/学弟学妹/HR） | 源码 + 精简数据 + 全部文档 + PPT + 视频 | < 500 MB |
| **B · 学校提交包** | 学院 / 导师 | 说明书 + 源码 + 题目定稿 | < 200 MB |
| **C · 答辩包** | 现场答辩 | PPT + 演示视频 + 说明书 + 备用录屏 | < 500 MB |

**永不入库清单**（`项目文件/交付规划.md` §「永不在项目里的东西」）：Codex / OD 开场白与话术、给 AI 的施工单（任务书）、任何 `*_BAK-*` / `.tmp` 残留 —— 统一放 `D:\Yuki\毕设工作区\`。
这四份事实源本身**不在**该清单里（清单指的是开场白、话术、给 AI 的施工单、`*_BAK-*` / `.tmp` 残留），所以 **2026-11-21 主人拍板：四份文件入库到仓库根目录**（`AGENTS.md` / `PROJECT.md` / `TASKS.md` / `DECISIONS.md`），同时加进 `scripts/package_release.py` 的排除清单 ⇒ **三种交付包都不含它们**（→ [TASKS.md](TASKS.md) T-06、[DECISIONS.md](DECISIONS.md) D-7）。索引与开工指令留在仓库外 `D:\Yuki\毕设工作区\协作骨架\`。

---

## 6. 当前基线数字

### 6.1 回归

| 项 | 数字 | 出处 |
|---|---|---|
| **当前最终收尾基线（W103）** | **1744 passed / 305 subtests / 0 failed**（835.76 s） | `docs/reports/evidence/W103/pytest_full.txt`、`docs/reports/W103_report.md`、`docs/reports/W103_final_release_summary.md` |
| W98–W102（提交 `dd8a0a2`，历史存档） | 1743 passed / 305 subtests / 0 failed（662.72 s） | 提交 `dd8a0a2` 全量实跑、`docs/reports/W102_report.md` |
| W94–W97（历史存档） | 1730 passed / 305 subtests / 0 failed（932.99 s） | `docs/reports/W94_W97_report.md`、`docs/reports/evidence/W97/verification.json` |
| W93（版本锁定/签核与待办衔接） | 1721 passed / 305 subtests / 0 failed（815.62 s） | `docs/reports/evidence/W93/verification.json` |
| W90（矩阵/补充协议/法规快查/配置备份） | 1713 passed / 305 subtests / 0 failed（754.44 s） | `docs/reports/W90_report.md`、`docs/reports/evidence/W90/verification.json` |
| W66（账户与认领，历史存档） | 1568 passed / 302 subtests / 0 failed（355.26 s） | `docs/reports/W66_report.md`、`docs/reports/evidence/W66/verification.json` |
| W65（账户与认领） | 1568 passed / 302 subtests / 0 failed（414.21 s） | `docs/reports/W65_report.md`、`docs/reports/evidence/W65/verification.json` |
| W62（提醒恢复） | 1565 passed / 302 subtests / 0 failed（570.51 s） | `docs/reports/W62_report.md`、`docs/reports/evidence/W62/pytest.log` |
| W60（通知追溯与跨日） | 1559 passed / 302 subtests / 0 failed（561.22 s） | `docs/reports/W60_report.md`、`docs/reports/evidence/W60/pytest-final.log` |
| W59（在线/离线 OCR 表格） | 1556 passed / 302 subtests / 0 failed（479.49 s） | `docs/reports/W59_report.md`、`docs/reports/evidence/W59/verification.json` |
| W58（盲标/W56-57 缺口/采集/换行/图表） | 1554 passed / 302 subtests / 0 failed（458.81 s） | `docs/reports/W58_report.md` |
| W53（13 类场景扩展） | 1535 passed / 302 subtests / 0 failed（406.58 s） | `docs/reports/W53_report.md` L66–68；说明书 v10 §6.2、§6.7.2 |
| 裸跑（仅 `tests/`，W53 历史） | 1517 项 | 说明书 v10 §6.7.2 |
| W52 | 1525 passed / 268 subtests / 0 failed（393.18 s） | 说明书 v9/v10 §6.2 |
| W51 | 1511 passed / 268 subtests / 0 failed（400.22 s） | 说明书 v9/v10 §6.2 |
| 2026-11-19 功能补齐复验 | 1476 passed / 268 subtests passed | `docs/reports/系统功能补齐与复验_20261119.md` L25 |
| 历史（归档，不作当前基线） | 662 / 663 / 681 / 950 / 1037 / 1243 / 1484 等 | 说明书 v9/v10 §6.7.2 |

子测试从 268 → 302 的原因：标签集 6 类 → 13 类后，两处按标签集循环的既有测试各多出 7 个子用例，加上新增文件的 20 个子用例（`docs/reports/W53_report.md` L67–68）。

### 6.2 规则准入门禁

| 口径 | 结果 | 出处 |
|---|---|---|
| **现行（W27 语料）** | `strict_admission PASS`，退出码 0 | 2026-11-21 本轮实测；脚本 `scripts/w22_rule_gate.py` |
| ↳ in_scope | hits=6 / misses=0 / samples=6 | 同上 |
| ↳ strict | hits=6 / samples=8，baseline `{'hits': 5, 'samples': 7}`（兜底，非安全机制） | `scripts/w22_rule_gate.py` L40、L398–399 |
| ↳ controls | FP=0 / TN=24 / new_controls=18 | 同上 |
| ↳ corpus_defect | **RS-06、RS-10**（记录，owner=null，status=pending，recall_measured=false） | `scripts/w22_rule_gate.py` L36、L400 |
| **legacy（11-09）** | `strict_admission FAIL`，退出码 1；`in_scope hits=5 misses=2 samples=7`（W23 分域口径）；`controls FP=0 TN=23` | 2026-11-21 本轮实测 `--legacy-strict` |
| W22 原口径（历史留档） | 全部 13 条认定样本：**命中 5 / 漏判 8**，对照 23 条全拒，退出码 1 | `docs/reports/W23_规则门禁分域说明_20261109.md` §「分域与实测」；`docs/reports/W22_规则改动准入门禁_20261109.md` L3 |
| 数字门禁 | 43 项中 **matches=41 / mismatches=0 / withdrawn=2** | `README.md` L57；`docs/reports/W53_report.md` L69 |

**现行规则集（5 条，`src/agents/compliance_checker.py` 的 `RULES`）**

| rule_id | 行号 | 权重 / 风险等级 | 对应开题五类检查项 |
|---|---|---|---|
| `R-OLD-CONTRACT-LAW` | L31 | 50 / 中 | 引用旧《合同法》名称待核 |
| `R-ABSOLUTE-EXEMPTION` | L35 | 80 / 高 | 绝对免责 |
| `R-UNILATERAL-DISCRETION` | L40 | 50 / 中 | 单方任意解除与最终解释权 |
| `R-DAILY-PENALTY` | L47 | 50 / 中 | 每日违约金比例偏高 |
| `R-TEMPLATE-BLANK` | L54 | 20 / 低 | 模板字段留白待填 |

`RULES` 列表定义在 `src/agents/compliance_checker.py` L30–59；`evaluate_rules` 在 L187；`RISK_SCALE`（规则优先级刻度，**非概率**）在 L60–65。
权重口径另见 `docs/reports/横向对比与缺口分析_20261109.md` L21。

规则集**固定 5 条**，对应开题报告承诺的五类检查项；扩张规则集＝改口径（`docs/reports/横向对比与缺口分析_20261109.md` L68）。

### 6.3 方向判断层

| 项 | 值 | 出处 |
|---|---|---|
| 准确率 | **accuracy = null** | 仓库根 `README.md` L69；`docs/reports/evidence/W38/accuracy/checks.json`（顶层 + `per_field`）；`docs/reports/W38_report.md` L124–128、L147 |
| 状态 | **accuracy_status = pending_human_labels** | 同上；字面量代码出处 `scripts/w38_direction_accuracy.py` L35（`PENDING = 'pending_human_labels'`），另见 `scripts/w37_direction_human_eval.py` L255、`scripts/w45_direction_human_eval.py` L116/122/166 |
| 判定规则 | **分母为 0 时：`accuracy=null` 且 `accuracy_status='pending_human_labels'`** —— 准确率尚不存在，不能写成 0 | `docs/reports/W38_report.md` L147；`README.md` L69 |
| 人工标注基准 | **未建立**：`same_task_human_rows = 0`；五个组的三个字段准确率分母均为 0，均待真人基准 | `docs/reports/W38_report.md` L122、L157–159；`docs/reports/evidence/W38/accuracy/checks.json` |
| 可判定率（分母 **561** 个条款—候选对） | **obligor 26 对（4.63%）、direction 26 对（4.63%）、condition 6 对（1.07%）** | `docs/reports/W38_report.md` L111（分母见 L109 表头「原分母」列）、L122；`docs/reports/evidence/W38/accuracy/checks.json`（`coverage_denominator:561`、`coverage_rate` 0.04634581105169341 / 0.0106951871657754）；说明书 v9 §6.19 |
| 拒答率（分母 50 个已取得真实响应的对） | obligor 88%、direction 48%、condition 88% | 说明书 v9 §6.19 |
| 缓存条目 / 命中对数 / 总对数 | 26 / 50 / 561（`pairs_fallback:511`） | 说明书 v9 §6.19；`docs/reports/evidence/W38/accuracy/checks.json` |

> **命中对数 > 条目数**的原因：同一条款文本与同一候选法条构成的 `cache_key` 会被多个候选位置复用，一对多并非重复计数（说明书 v9 §6.19）。
>
> **两个必须写清的边界**：
> 1. **26 / 6 这组数绑定了 W47 缓存快照**，不是常量。W45 同分母的一轮是 **20/561（3.57%）与 4/561（0.71%）**（`docs/reports/W45_report.md` L72–74；差异记录见 `docs/reports/W38_report.md` §6 D7）。引用时必须带上轮次与缓存快照。
> 2. **已有 4 行人工标注（`human_reviewed=4`）但不是同一道题** —— 那是 parties 代词指代题，一致率 4/4，报告明确说「两者不是同一道题」（`docs/reports/W38_report.md` L136、L149）。不能拿它当方向准确率的分子。
>
> 更早一轮曾有 85 个唯一真实响应、命中 156 对、可判定率 6.42% / 6.06% / 1.25%，因提示词两次改版、缓存键改变，该批响应**已整体失效**，故不引用（说明书 v9 §6.19）。

### 6.4 分类层

| 项 | 值 | 出处 |
|---|---|---|
| 标签集 | **13 类** = 学院《题目》要求的 5 类（销售/采购/服务/雇佣/合作）+ 8 类产品扩展（租赁/建设工程/承揽/技术开发/委托代理/运输物流/物业服务/借款融资） | `docs/reports/W53_report.md` §2 |
| 分类准确率 | **给不出**（只有 7 份离线样本 + 1 次真实调用，无人工标注基准） | `docs/reports/W53_report.md` §5 第 2 点 |
| 扩展后真实模型调用 | **未做**（W3.1 的 5 次授权额度已在 W52 用完） | `docs/reports/W53_report.md` §5 第 1 点 |

### 6.5 数据与检索（引用时须带分母）

- 法规快照：`default` 输入 30,523 / 可入库 23,160；`r5` 输入 23,784 / 可入库 23,784；交集 23,160。**同一项目语料的两个阶段快照，不是两套独立语料**（`README.md` L77）。
- 检索：`prior_law` 独立集 hit@3 62/66、MRR 0.8868686868686869；gold 集 hit@3 22/46、MRR 0.4157608695652173（`README.md` L21、L85–L86；证据 `docs/reports/evidence/W34c/checks.json`）。
- **gold 与 independent 的分母不同，MRR 不可直接互比**（`README.md` L90）。

---

## 7. 已知口径差异（尚未修，记在案）

| # | 差异 | 位置 | 处理 |
|---|---|---|---|
| 1 | **仓库根 `README.md` L56 仍写「当前（W46 收尾）：1443 passed / 268 subtests」**，而当前基线是 1535 / 302 | `README.md` L56 vs `docs/reports/W53_report.md` L66 | **已修（T-08 提交 `a42696c`）**：已同步至 `1535 / 302`；后续 W58–W60 升至 `1559 / 302` 待统一对齐 |
| 2 | **`docs/deployment.md` L166 / L202 登记的「当前基线」是 1499 passed / 268 subtests**（W50 收尾口径） | `docs/deployment.md` L166、L202 vs `docs/reports/W53_report.md` L66 | **已修（T-08 提交 `a42696c`）**：同上 |
| 3 | **`docs/deployment.md` L79 仍写默认场景标签为 6 类**（销售,采购,服务,雇佣,合作,租赁），未随 W53 更新为 13 类 | `docs/deployment.md` L79 vs `src/agents/scenario.py` L25–26 | **已修（T-08 提交 `a42696c`）**：已同步为 13 类 |
| 4 | `docs/plans/README.md` 声明「plans/ 已归档，不要按这里的指令执行」，但目录里已有 W13–W58 的卡 | `docs/plans/README.md` L1–L3、L19–L22 | README 过时（写于 W10 时期）。以目录里编号最高的卡为准 |
| 5 | 说明书 §6.15 只列 W22 / W23 两轮门禁，未写 W27 现行 PASS | 说明书 v9 §6.15 | **v10 已写入待复核（T-01）**：`D:/ZM/毕设模板与规范/说明书/毕设-说明书-b30179-基于多Agent协作的合同合规审查系统-2026-11-24-v10.docx`（另需在 v11 同步 W56–W60 新进展） |
| 6 | `docs/reports/系统使用验收与开题对照_20261119.md` L39 说「六类文本规则」，现已是 13 类 | 该文件 L39 vs `docs/reports/W53_report.md` §2 | 历史验收报告按当时的实现描述，保留原样；对外引用用最新轮次 |
| 7 | **`scripts/package_release.py` 的用法提示与实际参数曾不一致**：L179 打印 `--target <A\|B\|C>`，实际取值是 `github` / `school` / `defense` / `all` | `scripts/package_release.py` L179 vs L185 | **已修（2026-11-21）**：提示改为 `--target <github\|school\|defense\|all>` |
| 8 | **`scripts/package_release.py` L178 打印「永不带：话术 / 任务书 / …」，但排除代码里没有「任务书」这一项** | `scripts/package_release.py` L178 vs L23–L36 | **部分修（2026-11-21）**：协作脚手架四份（AGENTS/PROJECT/TASKS/DECISIONS）已进代码排除清单；「任务书」仍靠人工不放进仓库，代码不拦 |
| 9 | `docs/reports/` 下**没有 `W51_report.md`** —— W51 的报告是 `docs/reports/系统功能补齐与复验_20261119.md`（提交 `8eefc9e`） | `docs/reports/` 目录清单 | 找 W51 材料别按文件名猜 |

---

## 8. 事实核验记录

本页数字的核验方式：

- **本轮现场实测（2026-11-21，只读）**
  - `scripts/w22_rule_gate.py` 跑现行与 `--legacy-strict` 两种模式（收据写到仓库外的临时目录），核对 `strict_admission`、in_scope / strict / controls 三组数字与退出码；
  - `git status` / `git log` / `git ls-files`（开工前后各一次，确认零改动）；
  - 目录与文件清单（`src/` `scripts/` `tests/` `data/` `docs/` `项目文件/`、`docs/reports/evidence/`、`docs/reports/evidence/W12/collector/` 的日期覆盖与跟踪状态）；
  - `requirements.txt` / `requirements-ocr.txt` 的锁定版本；
  - 说明书 v9 docx 的文本抽取（核 §6.15、§6.2、§6.7.2、§6.19 的原文措辞与数字）。
- **引用仓库既有收据 / 报告**：逐条给到文件与行号，见上文各表；另有一次并行只读检索复核了规则行号、方向层字段、决策出处与调度方式。
- **未能现场复跑**：`pytest` 全量回归（会写 `.pytest_cache` 与 `__pycache__`，本轮要求零改动，故未跑）—— 1535 / 302 采信 `docs/reports/W53_report.md` L66–68 与说明书 v9 §6.2，两处一致。
- **本轮核验发现的文档滞后**，共 9 条，列在 §7；其中 5 条已立为 [TASKS.md](TASKS.md) T-08。

