# W84 完成报告 · RAG 主题门控重排(T-11)、空白填空与缺失起草导出、行业红线包及管理层简报

<!-- w14-retained-ref: docs/reports/collector_2026-11-28_20261128_000706_171829.md -->

> 轮次：`W84` · 基线提交：`d0e9413` · 日期：2026-11-29 · 主负责人：Codex

---

## 1. 本轮改了什么

1. **方向 1（`T-11`）RAG 主题门控重排与司法解释补强**
   - 新增 [reranker.py](src/rag/reranker.py)：引入 `GENERIC_LEGAL_BIGRAMS` 去泛化二字词表、`CONCEPT_GROUPS`（19 组核心法律主题概念，含混合 Jaccard+Overlap 一致性打分）及 `MISMATCH_PATTERNS` 高频主题错配拦截规则；增加 `load_regulation_articles()` / `search_regulations()` 检索 `data/raw/regulations/flk_20261110/articles.jsonl`（162 条司法解释原文）。
   - 修改 [index.py](../../src/rag/index.py)：新增 `ranking_policy("topic_calibrated")` 与 `LawRetriever.search(..., calibrate: bool = False)` 向后兼容开关（默认关闭以保持既有词法检索与历史单测行为零回归，登记于 [DECISIONS.md](../../DECISIONS.md) D-11）。
   - 新增 [w84_rag_ablation.py](scripts/w84_rag_ablation.py)：在 W83 15 组去重样本上对照基线候选与 `topic_calibrated` + `regulations` 补强效果。

2. **方向 2（签约实用化闭环）行业红线包、空白填补与缺失条款起草导出定稿 `.docx`**
   - 修改 [custom_rules.py](src/services/custom_rules.py)：扩展 `CustomRuleStore`，新增 3 套行业红线包（`procurement` 4 条、`saas_tech` 4 条、`employment` 3 条）与 `export_rules_payload` / `import_rules_payload` 身份隔离 JSON 导入导出。
   - 新增 [clause_draft_llm.py](src/agents/clause_draft_llm.py)：扫描正文空白占位符（`extract_blank_slots`）、按需调用大模型起草缺失必备条款并注入 `【待双方确认：...】` 商业参数约束及越权词句柔化护栏（`draft_missing_clauses` / `render_clause_draft_html`）。
   - 修改 [docx_export.py](src/services/docx_export.py)：新增 `build_completed_docx`，融合勾选改写、空白项填补与大模型补全条款并附加《空白填补与缺失条款补全清单》导出完整 `.docx`。

3. **方向 3 管理层多合同组合风控简报（Portfolio Executive Brief）**
   - 新增 [portfolio_brief_llm.py](src/agents/portfolio_brief_llm.py)：先验聚合当前身份已入库合同统计与高频规则/缺失事实（`summarize_portfolio_facts`），按需生成管理层治理简报并支持带严格 CSP 响应头的独立 HTML 及 `.docx` 下载（`generate_portfolio_brief`、`render_portfolio_brief_html`、`build_portfolio_brief_docx`）。

4. **接口、界面挂载与测试**
   - 修改 [workspace.py](src/services/workspace.py)、[workspace.py](src/api/workspace.py)、[workspace.py](src/ui/workspace.py)、[workbench.css](src/ui/workbench.css)：补齐行业红线包/导入导出、`/api/review/{review_id}/draft-missing`、`/api/review/{review_id}/export-completed.docx`、`/api/analytics/executive-brief(.html/.docx)` 与三页 Gradio UI（`02-upload` 行业红线包与 JSON 导入导出、`05-report` `"补全与起草"` Tab 且完全不改动 `load_report()` / `load_multi_agent()` 输出元组顺序、`07-analytics` `"管理层多合同合规简报"` 面板）。
   - 新增单测 [test_w84_rag_drafting_portfolio.py](tests/test_w84_rag_drafting_portfolio.py)（7 组自动化测试）与全栈真机验收脚本 [w84_live_acceptance.py](scripts/w84_live_acceptance.py)。

---

## 2. 验证结果与客观数字

### 2.1 全量组合回归与定向测试

- 定向测试命令（修改后复测）：
  ```powershell
  .venv\Scripts\python.exe -B -X faulthandler -m pytest -q -p no:cacheprovider tests/test_w84_rag_drafting_portfolio.py tests/test_rag.py tests/test_w18_candidate_storage.py tests/test_w4_readiness_ui.py tests/test_w76_ui_visual_and_batch_guide.py tests/test_w81_docx_revised_and_diff_llm.py tests/test_w82_qa_batch_conflict_obligation_llm.py
  ```
  结果：**48 passed / 30 subtests passed / 0 failed**（耗时 `96.41s`，含 `w84_rag_ablation.py` 串联）。

- 全量组合回归命令：
  ```powershell
  .venv\Scripts\python.exe -B -X faulthandler -m pytest -q -p no:cacheprovider tests docs/reports/evidence/W34/verification.py
  ```
  - Before（W83 基线）：**1670 passed / 305 subtests / 0 failed**
  - After（W84 实测）：**1677 passed / 305 subtests / 0 failed**（耗时 `633.65s`）

### 2.2 T-11 RAG 主题门控 A/B 消融实测（[rag_ablation.json](docs/reports/evidence/W84/rag_ablation.json)）

```powershell
.venv\Scripts\python.exe -B -X utf8 scripts/w84_rag_ablation.py --out docs/reports/evidence/W84/rag_ablation.json
```

| 指标 | 基线（无重排） | W84 主题门控重排 + `regulations` | 说明 |
|---|---:|---:|---|
| 评测独立样本组数 | 15 | 15 | 来自 W83 去重方向基准 |
| `regulations` 司法解释装载条数 | 0 | 162 | `data/raw/regulations/flk_20261110/articles.jsonl` |
| 前提成立 / 对齐组数 | 4 (`26.67%`) | 返回 11 组均对齐 (`100%`) | 其余 4 组无可信依据直接拦截置空 |
| 主题错配组拦截数 | 0（基线 11 组错配） | **11 / 11 (`100%`)** | 避免错配法条误导下游方向判断与大模型解读 |
| 司法解释 `regulations` 新命中 | — | **11 组** | 弥补 `laws.jsonl` 未覆盖的最高法保险法解释二等条文 |

### 2.3 三项硬门禁与交付包检查

| 门禁 / 检查 | 命令原文 | 实测结果 | 收据 |
|---|---|---|---|
| 规则准入门禁 | `.venv\Scripts\python.exe -B scripts/w22_rule_gate.py --out docs/reports/evidence/W84/w22_rule_gate.json` | 退出码 0；`strict_admission PASS`，`in_scope 6/6`，`controls FP=0 (TN=24)`，`corpus_defect RS-06 RS-10` | [w22_rule_gate.json](docs/reports/evidence/W84/w22_rule_gate.json) |
| 数字门禁 | `.venv\Scripts\python.exe -B scripts/w13_verify_numbers.py --format json` | 退出码 0；`matches=41 / mismatches=0 / withdrawn_count=2` | — |
| 打包预览 | `.venv\Scripts\python.exe -B scripts/package_release.py --target all --dry-run` | `github`: 5761 文件 / 879.0 MB；`school`: 310 文件 / 35.3 MB（达标）；`defense`: 310 文件 / 35.3 MB（达标） | — |

### 2.4 全栈真机端到端验收（隔离 MySQL 9.5 + Chroma + 真实 DeepSeek + Edge 1366×900）

```powershell
.venv\Scripts\python.exe -B -X utf8 scripts/w84_live_acceptance.py --out docs/reports/evidence/W84/live_acceptance.json --screenshot-dir docs/reports/evidence/W84/screenshots
```

- 实测汇总：`all_passed=true`、总耗时 `84.058s`、`official_3306_touched=false`、`formal_index_touched=false`、`dotenv_modified=false`、`temp_dir_cleaned=true`。
- 分项验证：
  - `industry_packs_and_json_io`：`passed=true`，`02-upload` 导入采购行业包（4 条）并导出 JSON，跨租户初始 0 条且合并导入 4 条，0 console/page error，无横向溢出（[02-upload-industry-packs-w84.png](docs/reports/evidence/W84/screenshots/02-upload-industry-packs-w84.png)）。
  - `drafting_and_completed_docx`：`passed=true`，`05-report` 识别 2 处空白占位，调用真实 DeepSeek 起草 4 条缺失必备条款（耗时 `9.874s`、`2344 tokens`），导出定稿 Word `39104` 字节含填入地址与补全清单，跨租户请求均返回 `404`，0 console/page error，无横向溢出（[05-report-drafting-w84.png](docs/reports/evidence/W84/screenshots/05-report-drafting-w84.png)）。
  - `analytics_executive_brief`：`passed=true`，`07-analytics` 调用真实 DeepSeek 生成管理层组合风控简报（耗时 `5.262s`、`1202 tokens`），导出独立 HTML（`5465` 字节，含严格 CSP 头）与 Word（`38278` 字节），跨租户下载均返回 `404`，0 console/page error，无横向溢出（[07-analytics-brief-w84.png](docs/reports/evidence/W84/screenshots/07-analytics-brief-w84.png)）。

---

## 3. 边界与未做说明

1. **受保护路径严守红线**：`src/services/direction.py`、`src/services/llm.py`、`src/agents/compliance_checker.py`、`src/agents/obligation_candidates.py`、`src/persistence/models.py`、`.env`、`env.example`、`data/processed/**`、`data/indexes/**`、`docs/labels/**` 与 `data/eval/**` 均保持零改动；`src/rag/**` 仅在获授权的 `T-11` 下增加默认关闭的向后兼容开关。
2. **`T-11` 后续**：本轮已完成重排模块实现与 15 组去重基线消融验证；在全量 `data/processed/laws.jsonl` + 独立金标准集与在线 `direction.py` 重跑的端到端对比留待下轮专门评测（因此 `T-11` 状态先推至 `Review`）。
3. **未提交预存文件**：工作区原有的每日采集器产物 `docs/reports/collector_2026-11-28_20261128_000706_171829.md` 与 `docs/reports/evidence/W12/collector/2026-11-28/` 不属 W84 改动，未纳入本次暂存与提交；本次仅做本地提交，未执行 `git push`。
