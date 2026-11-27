# W80 第一批真实体验与界面打磨验收报告

> 日期：2026-11-28
> 主负责人：Codex
> 基线提交：`007240d`（W79 里程碑，分支 `main`）
> 核心收据：[acceptance.json](evidence/W80/acceptance.json) · [verification.json](evidence/W80/verification.json) · [截图目录](evidence/W80/screenshots/)

---

## 1. 本轮优化内容与改动清单（零碰受保护路径）

针对 W79 真机实操与逐页截图排查发现的高优先级体验短板，完成了第一批 4 项界面与交互打磨：

1. **全站 UI 去工程味与人话格式化**
   - [app.py](../../src/ui/app.py)：新增 `_format_coverage()`、`_format_cache_usage()`、`_format_timing_breakdown()` 与 `_phase_status_label()`，不再在主页面输出 Python `dict` 原文、后端源码路径（`advisory_policy.py`）和英文状态（`success` → `已完成`、`local-user-input` → `本次上传合同`）；
   - [review.py](../../src/services/review.py)：修复大模型多 Agent 路径下 `timing_breakdown["llm_budget_seconds"]` 仍显示旧值 `8.0` 的问题，改为回写实际配置预算（`45.0s`）；
   - [workspace.py](../../src/ui/workspace.py) & [obligation_candidates.py](../../src/ui/obligation_candidates.py)：新增 `local_time()` / `_threshold_label()`，合同列表、站内通知、调度时间全部转为本地时区单行展示，去除 `持久值-1`、`in_app`、`manual`、`创建时间（UTC）`、英文 `delivery`/`payment` 与多余 UUID 副标题；
   - [collaboration_viz.py](../../src/ui/collaboration_viz.py)：隐藏拓扑卡片上的英文 `节点：<code>...</code>`，将 `R-*` 规则编码、`multi_specialist`、`text_evidence_v1`、`direct_risk`、`Critic质检(rule_llm_divergence/...)` 全面映射为中文业务表述；
   - [service.py](../../src/version_diff/service.py) & [revision_report.py](../../src/version_diff/revision_report.py)：修复末行无换行符导致的 `unified_diff` 换行粘连缺陷；二稿成效卡片隐藏内部规则编码改用中文名称，并将 `50 → 未判定` 优化为 `50 → 无红线命中（原红线已消除）`。

2. **默认展示最强多 Agent 协同能力 + 实时分阶段进度条**
   - [workspace.py](../../src/ui/workspace.py) & [workbench.css](../../src/ui/workbench.css)：当检测到云模型多 Agent 运行时已配置可用时，上传页默认选中「**智能模式（规则/RAG + 大模型多 Agent）**」与「**多专家并发协同（推荐）**」（无密钥测试环境下自动保持离线规则，确保零意外外呼）；右侧同步渲染「云端大模型多 Agent 已就绪」与「本机 OCR 状态」徽章，并接入 4 阶段实时等待进度条（`UPLOAD_PROGRESS_JS`）。

3. **协作审查与合规报告去重瘦身 & 统计页去重**
   - [collaboration_viz.py](../../src/ui/collaboration_viz.py) & [advisory.py](../../src/ui/advisory.py)：`render_llm_multi_agent_panel` 拆分 `view="collaboration"`（聚焦拓扑、四方交叉仲裁与 ③ 分歧调解策略 + 前往报告按钮）与 `view="report"`（聚焦 ① 语义风险深审、② 可替换改写建议与 ③ 综合结论 + 前往协作拓扑按钮）；当大模型多 Agent 已有效返回时，旧版逐条采纳卡片与台账默认折叠收起（且不再误报「未启用（作者未开启）」）；
   - [workspace.py](../../src/ui/workspace.py)：审查统计页同一页内的「合同规则指数状态」说明只渲染一次，消除两张图表卡片重复粘贴问题。

4. **合同归档类型自动展示识别场景**
   - [workspace.py](../../src/ui/workspace.py)：在不改变后端 `contract_type` 存储语义及筛选接口的前提下，列表对未手动分类（`其他`）且已识别出明确场景的合同展示蓝色「`{场景} · 自动识别`」标签。

---

## 2. 真机全链路验收与 9 页视觉截图复核

- **运行环境**：隔离 MySQL 9.5.0（端口 `9437`） + `120` 条现行法规 Chroma 索引 + 真实 `uvicorn`（端口 `9718`）+ 真实线上 DeepSeek（`deepseek-flash`）+ Playwright Microsoft Edge（`1366×900`）。
- **端到端验收**：`.venv\Scripts\python.exe -B -X utf8 scripts/w79_full_system_acceptance.py --out docs/reports/evidence/W80/acceptance.json --screenshot-dir docs/reports/evidence/W80/screenshots` -> **`all_passed: true`**（`10/10` 场景通过，耗时 `140.443s`，`temp_dir_cleaned: true`）。
- **视觉截图核验（9/9 页面 HTTP `200`，`console_errors=0`，`page_errors=0`，`horizontal_overflow=false`）**：
  - `01-dashboard` / `08-auth-library`：本地时间 `2026-11-28 00:28`、蓝色「`销售/服务/采购 · 自动识别`」标签清晰，无 UUID 噪音；
  - `02-upload`：默认「智能模式 + 多专家并发协同」，右上绿色徽章明确显示云模型状态；
  - `03-review`：执行状态全中文（`已完成`），候选义务列宽与中文类型（`交付义务` / `付款义务`）整齐无换行折断；
  - `04-collaboration` & `05-report`：`正文规则匹配`、`质检仲裁（规则与模型分歧·中）` 显示自然；协作页与报告页不再重复堆砌长卡片，旧版逐条采纳区默认折叠；
  - `06-version-diff`、`07-analytics`、`09-reminders`：逐行 diff 换行正常、统计说明仅显示一次、通知时间/窗口/渠道均无内部枚举泄漏。

---

## 3. 全量回归与硬门禁（最终定版后实测）

- **全量组合回归**：`.venv\Scripts\python.exe -B -X faulthandler -m pytest -q -p no:cacheprovider tests docs/reports/evidence/W34/verification.py` -> **`1655 passed, 305 subtests passed in 404.21s (0:06:44)`，`0 failed`**（`162` 个 `tests/test_*.py` + `W34/verification.py`；仅将历史契约测试 `tests/test_w31.py:130` 的英文 `'success'` 断言对齐为中文 `'已完成'`）。
- **规则准入门禁**：`.venv\Scripts\python.exe -B -X utf8 scripts/w22_rule_gate.py` -> **`strict_admission PASS`**（`in_scope hits=6 misses=0 samples=6`，`controls FP=0 TN=24 new_controls=18`）。
- **数字守门检查**：`.venv\Scripts\python.exe -B -X utf8 scripts/w13_verify_numbers.py --format json` -> **`matches=41, mismatches=0, withdrawn_count=2`**。
- **交付打包干跑**：`.venv\Scripts\python.exe -B -X utf8 scripts/package_release.py --target all --dry-run` -> **退出码 `0`**，其中 `SCHOOL`（`299 文件 / 35.1 MB`）与 `DEFENSE`（`299 文件 / 35.1 MB`）达标；`GITHUB`（`5724 文件 / 874.1 MB`）超出 `500 MB` 上限（与基线一致）。
- **清理确认**：`temp_dir_cleaned: true`，正式 `3306` 库、正式索引与 `.env` 均零改动，未执行 `git push`。
