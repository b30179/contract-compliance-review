# W82 收工报告：条款交互追问助手、DOCX 混包跨文档冲突深审与履约里程碑拆解

<!-- w14-retained-ref: docs/reports/collector_2026-11-28_20261128_000706_171829.md -->

> 日期：2026-11-28 ｜ 负责人：Codex ｜ 基准提交：`ec5f6d3`（分支 `main`）
> 收据索引：[verification.json](evidence/W82/verification.json) · [live_acceptance.json](evidence/W82/live_acceptance.json)

---

## 1. 改了什么

### 1.1 报告页「条款与合同交互追问助手」
- [src/agents/contract_qa_llm.py](../../src/agents/contract_qa_llm.py)：实现 `ask_contract_question()`、`verify_contract_qa_output()`、`render_contract_qa_html()` 与 `QUICK_QA_PRESETS`（3 项快捷提问）。回答需严格通过合同原文连续子串锚定校验（`cited_clauses` 未锚定原文一律拦截计入 `rejected_citations`）与绝对化法律断言柔化。真机调试阶段发现原始 `100%` 正则会误替换「合同总价款的 100%」等正常商业封顶比例，已同步将三处 `_OVERREACH_RE` 精确收窄为 `100[%％](?:违法|有效|无效|胜诉|败诉)`。
- [src/services/workspace.py](../../src/services/workspace.py) & [src/api/workspace.py](../../src/api/workspace.py)：新增 `WorkspaceFacade.ask_review_question()` 与 `POST /api/review/{review_id}/qa`，严格执行租户隔离（跨租户返回 `404`、空问题或超限返回 `422`）。
- [src/ui/workspace.py](../../src/ui/workspace.py)：在 `05-report` 页新增 `法务追问` Tab（`#qa-preset-1..3`、`#qa-clause-select`、`#qa-stance`、`#qa-question`、`#qa-submit`、`#qa-clear`、`#qa-result`），通过独立的 `load_qa_clauses` 挂载刷新条款选项，确保 `load_report()` 与 `load_multi_agent()` 原有输出索引完全不变。

### 1.2 合同包升级：DOCX/PDF/ZIP 混包 + 跨文档冲突深审 Agent
- [src/services/batch_review.py](../../src/services/batch_review.py)：扩展批量预检与离线审查同时支持 `.pdf` 与 `.docx`（含混包 ZIP）；`.txt` 等非支持格式仍保留「单件入口」显式拦截；合并报告表格展示列改为友好中文标签（`主合同`/`补充协议`/`附件`、`系统推断（待核对）`），既有 JSON 字段与 `test_w18_batch_review.py` / `test_w76_ui_visual_and_batch_guide.py` 契约完全不变。
- [src/agents/batch_conflict_llm.py](../../src/agents/batch_conflict_llm.py)：新建跨文档冲突深审 Agent，覆盖价款、交付期限、违约责任、争议解决管辖与签约主体 6 大维度；强制双文件原文摘录护栏（校验 `doc_a_name != doc_b_name` 且双侧摘录各自真实锚定于对应文档）。
- [src/ui/batch_review.py](../../src/ui/batch_review.py) & [src/ui/workbench.css](../../src/ui/workbench.css)：支持 `.pdf,.docx,.zip` 混包选择与 `POST /api/review/batch/cross-analysis` 按需深审渲染（所有后端文本通过 DOM 节点 `textContent` 安全注入），并修复 `.od-batch-conflict-bar[hidden]` 被 `display: flex` 覆盖的样式缺陷。

### 1.3 履约页「大模型里程碑与条件义务拆解」
- [src/agents/obligation_llm.py](../../src/agents/obligation_llm.py)：在不触碰确定性 [src/agents/obligation_candidates.py](../../src/agents/obligation_candidates.py) 的前提下，新增按需大模型里程碑/条件型义务拆解模块；强制原句锚定校验、`date.fromisoformat()` 合法性校验，且对 `input_uses_ocr()` 扫描件合同强制锁定 `suggested_due_date = None`。
- [src/services/workspace.py](../../src/services/workspace.py)、[src/api/workspace.py](../../src/api/workspace.py) & [src/ui/workspace.py](../../src/ui/workspace.py)：新增 `POST /api/contracts/{contract_id}/obligations-llm`，并在 `/ui/09-obligation/` 页面的「录入履约事项」Tab 新增 `#obligation-llm-extract`、`#obligation-llm-result`、`#obligation-llm-pick`、`#obligation-llm-fill`；点击回填仅填充下方表单等待用户核对日期，绝不自动写入数据库。

### 1.4 回归测试与真机验收脚本
- [tests/test_w82_qa_batch_conflict_obligation_llm.py](../../tests/test_w82_qa_batch_conflict_obligation_llm.py)：6 项自动化测试覆盖上述三项能力、护栏、OCR 日期锁、跨租户 `404`、参数 `422` 与 UI 兼容性。
- [scripts/w82_live_acceptance.py](../../scripts/w82_live_acceptance.py)：隔离 MySQL 9.5 + 120 条法规 Chroma + 真实 DeepSeek + 本地 Edge 全链路验收。

---

## 2. 真机核验与全量回归实测

### 2.1 隔离 MySQL 9.5 + 真实 DeepSeek + Edge 全链路验收
命令：
```powershell
.venv\Scripts\python.exe -B -X utf8 scripts/w82_live_acceptance.py --out docs/reports/evidence/W82/live_acceptance.json --screenshot-dir docs/reports/evidence/W82/screenshots
```
- 实测结果：`all_passed: true`，总耗时 `74.879s`，`official_3306_touched: false`、`formal_index_touched: false`、`dotenv_modified: false`、`temp_dir_cleaned: true`。
- **交互追问 API 与 Edge UI**：真实调用 `deepseek-flash`（`2103` tokens），原文锚定核验率 `100%`（`3/3`），空问题返回 `422`，跨租户返回 `404`；截图 [05-report-qa-w82.png](evidence/W82/screenshots/05-report-qa-w82.png) 零报错、零溢出，未再出现正常商业封顶比例被误柔化的问题。
- **DOCX 混包 + 跨文档冲突深审**：上传 `主合同_设备采购协议.docx` 与 `补充协议_商务条款变更.docx` 完成批量审查后触发大模型跨文档冲突深审，跨租户返回 `404`、单件调用返回 `422`；截图 [02-upload-batch-conflict-w82.png](evidence/W82/screenshots/02-upload-batch-conflict-w82.png) 准确检出价款、违约金基数与诉讼/仲裁冲突 3 项，双文件护栏 100%，零报错、零溢出。
- **履约里程碑拆解与仅预填核验**：在 `/ui/09-obligation/` 选取已入库主合同拆解出尾款、质保金等条件义务并点击回填表单（`db_obligations_after_prefill: 0` 验证未自动入库），跨租户返回 `404`；截图 [09-obligation-llm-w82.png](evidence/W82/screenshots/09-obligation-llm-w82.png) 零报错、零溢出。

### 2.2 全量组合回归
命令：
```powershell
.venv\Scripts\python.exe -B -X faulthandler -m pytest -q -p no:cacheprovider tests docs/reports/evidence/W34/verification.py
```
- **before（W81 基线）**：`1660 passed / 305 subtests / 0 failed`
- **after（W82 实测）**：`1666 passed / 305 subtests / 0 failed`（耗时 `539.76s / 0:08:59`，退出码 `0`）

---

## 3. 三条硬门禁与打包预检结果

| 检查项 | 执行命令 | 实测结果 | 退出码 |
|---|---|---|---|
| 规则准入门禁 | `.venv\Scripts\python.exe -B -X utf8 scripts/w22_rule_gate.py` | `strict_admission PASS`（`in_scope 6/6`, `controls FP=0 TN=24 new_controls=18`） | `0` |
| 文档数字门禁 | `.venv\Scripts\python.exe -B -X utf8 scripts/w13_verify_numbers.py --format json` | `matches=41 / mismatches=0 / withdrawn_count=2` | `0` |
| 交付打包预检 | `.venv\Scripts\python.exe -B -X utf8 scripts/package_release.py --target all --dry-run` | `school` `305` 文件 / `35.2 MB`（达标）；`defense` `305` 文件 / `35.2 MB`（达标）；`github` `5741` 文件 / `877.3 MB`（超 `500 MB` 上限，系存量 `docs/` 与 `data/`） | `0` |

---

## 4. 边界、`T-03` 口径坚守与受保护路径
1. **`T-03` 方向评测不作 AI 代签**：按 [AGENTS.md](../../AGENTS.md) §5.2 与 [TASKS.md](../../TASKS.md) `T-03` 约定，不得用模型输出替代真人人工标注；因用户本人暂无法做专业判断，本轮未触碰 `data/eval/**`、`docs/labels/**` 与 `src/services/direction.py`，继续维持 `accuracy: null`（`pending_human_labels`）诚实口径。后续如需提交法律专业人员或导师拍板，可另行导出无门槛大白话分歧对照卡。
2. **受保护路径零改动**：`src/rag/**`、`src/services/direction.py`、`src/services/llm.py`、`src/agents/compliance_checker.py`、`src/agents/obligation_candidates.py`、`src/persistence/models.py`、`.env`、`env.example`、`data/processed/**`、`data/indexes/**` 均保持原样。
3. **未纳入提交的历史残留**：工作区开工前已有的未跟踪定时采集产出（`docs/reports/collector_2026-11-28_20261128_000706_171829.md` 与 `docs/reports/evidence/W12/collector/2026-11-28/`）不纳入 W82 提交。
