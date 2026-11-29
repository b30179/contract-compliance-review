# W85 完成报告 · T-11 主链路接入与评测、长合同分块深审与原文双层高亮、谈判沟通函及核心要素台账

> 轮次：`W85` · 基线提交：`1ad7b7c` · 日期：2026-11-29 · 主负责人：Codex

---

## 1. 本轮改了什么

1. **方向 1（`T-11` 端到端闭环）：RAG 主题门控重排接入主审查链路与闭环评测**
   - 修改 [review.py](src/services/review.py)、[workspace.py](src/services/workspace.py)、[workspace.py](src/api/workspace.py)、[workspace.py](src/ui/workspace.py)：在 `review_path`/`review_bytes`、门面、`POST /api/review` 及 `02-upload` UI 新增可选开关 `rag_calibrate: bool = False`（`#workspace-rag-calibrate`，默认关闭以保持既有默认检索和规则门禁 100% 向后兼容）；开启时通过 `ranking_policy("topic_calibrated")` 运行主链路审查，并在结果中明确记录 `"rag_policy": "topic_calibrated" | "default"`。
   - 新增 [w85_t11_e2e_eval.py](scripts/w85_t11_e2e_eval.py)：在隔离真实 Chroma 索引（从 `data/processed/laws.jsonl` 按主题与合同常规条款筛选入库 `420` 条）及 `162` 条司法解释（`data/raw/regulations/flk_20261110/articles.jsonl`）上执行 15 组去重样本端到端检索+主链路开关实测。

2. **方向 2：长合同分块并发深审与 `03-review` 双层风险高亮及跨页直达跳转**
   - 修改 [llm_specialists.py](src/agents/llm_specialists.py)：新增 `MAX_CHUNKS = 4` 与 `_partition_clauses_for_chunks`、`_merge_chunk_semantic_findings`、`_aggregate_sem_responses`。当条款总字数超出单块 `18,000` 字符预算时，按原文顺序切分为至多 4 个不重叠分块并发调用语义深审（短合同保持单块及既有 3 次调用零变化），合并后最多保留 12 条去重高价值语义发现，并全部通过原文连续子串护栏、合法候选法条白名单与越权词句柔化；`coverage` 新增 `chunked`、`chunk_count` 与 `covered_clauses`。
   - 修改 [advisory.py](src/ui/advisory.py) 与 [workspace.py](src/ui/workspace.py)：新增 `render_source_risk_overlay_html`，在 `03-review` 新增独立面板 `#review-dual-layer-signals` 并列展示规则命中与大模型语义风险卡片，附带「定位原文」「追问此条款」「前往人工复核」三个直达跳转；`05-report` 的 `load_qa_clauses` 自动识别 `?clause=<idx>` 查询参数预聚焦追问条款（保持 `load_review`、`load_report` 返回结构零改动）。

3. **方向 3：对外谈判沟通函与分级修改说明一键生成与导出**
   - 新增 [negotiation_letter_llm.py](src/agents/negotiation_letter_llm.py)：确定性汇集签约双方、规则命中、选定改写、退让底线（`fallback_compromise`）与缺失条款，按需调用大模型按 `P0 红线必改 / P1 可协商平衡 / P2 建议补充` 生成带越权词句柔化的中文沟通函、完整可复制邮件正文及 Markdown / `.docx` 导出物。
   - 修改 [workspace.py](src/services/workspace.py)、[workspace.py](src/api/workspace.py)、[workspace.py](src/ui/workspace.py)：新增按 `(principal.kind, principal.id, review_id)` 隔离缓存与 `/api/review/{review_id}/negotiation-letter`、`.md`、`.docx` 接口，在 `05-report` 挂载 `"谈判沟通函"` Tab（`id="negotiation"`）。

4. **方向 4：合同核心商业要素结构化台账与防注入 CSV 导出**
   - 新增 [key_terms.py](src/agents/key_terms.py)：确定性规则提取签约双方、合同金额、履行期限、付款节点、质保/保证金及争议管辖机构等商业要素，通过 `risk_score_state == "hit"` 区分已命中风险等级与未判定状态（缺失项固定标 `"未见明确约定"`），并提供 `sanitize_csv_cell` 前导公式字符转义与 `UTF-8 BOM` CSV 导出。
   - 修改 [workspace.py](src/services/workspace.py)、[workspace.py](src/api/workspace.py)、[workspace.py](src/ui/workspace.py)、[workbench.css](src/ui/workbench.css)：新增 `/api/library/ledger` 与 `/api/library/ledger.csv`，在 `08-auth-library` 现有标签页组下方挂载独立面板 `#library-ledger-section`（保持 W40/W44 既定 `tabitem` 集合零变化）并在 `01-dashboard` 挂载 `#dashboard-key-terms` 摘要表。

---

## 2. 验证结果与客观数字

### 2.1 全量组合回归与定向测试

- 全量组合回归命令：
  ```powershell
  .venv\Scripts\python.exe -B -X faulthandler -m pytest -q -p no:cacheprovider tests docs/reports/evidence/W34/verification.py
  ```
  - Before（W84 基线）：**1677 passed / 305 subtests / 0 failed**
  - After（W85 实测）：**1684 passed / 305 subtests / 0 failed**（耗时 `503.80s`）
- 新增单测文件：[test_w85_t11_chunking_negotiation_ledger.py](tests/test_w85_t11_chunking_negotiation_ledger.py)（7 组单测，全项通过；`test_w40_auth_ui.py`、`test_w44_auth_ui.py`、`test_w85` 联合验证 `17 passed in 34.68s`）。

### 2.2 T-11 真实隔离 Chroma 索引闭环评测（[t11_e2e_eval.json](docs/reports/evidence/W85/t11_e2e_eval.json)）

```powershell
.venv\Scripts\python.exe -B -X utf8 scripts/w85_t11_e2e_eval.py --out docs/reports/evidence/W85/t11_e2e_eval.json
```

| 指标 | 默认检索 (`calibrate=False`) | 主题门控重排 (`topic_calibrated`) |
|---|---:|---:|
| 隔离 Chroma 索引入库法规数 | 420 | 420（+162 条 `regulations`） |
| 15 组去重样本返回组数 | 15 | 12（过滤 3 组纯错配空果） |
| Top-1 主题对齐率 | **0.3333** (`5/15`, 10 错配) | **1.0000** (`12/12`, 0 错配) |
| 司法解释 `regulations` 新命中组数 | 0 | **9 组** |
| `ReviewService` 主链路开关实测 | `rag_policy="default"` | `rag_policy="topic_calibrated"` (`passed=true`) |

### 2.3 三项硬门禁与打包预检

| 门禁 / 检查 | 命令原文 | 实测结果 | 收据 |
|---|---|---|---|
| 规则准入门禁 | `.venv\Scripts\python.exe -B scripts/w22_rule_gate.py --out docs/reports/evidence/W85/w22_rule_gate.json` | 退出码 0；`strict_admission PASS`，`in_scope 6/6`，`controls FP=0 (TN=24)` | [w22_rule_gate.json](docs/reports/evidence/W85/w22_rule_gate.json) |
| 数字门禁 | `.venv\Scripts\python.exe -B scripts/w13_verify_numbers.py --format json` | 退出码 0；`matches=41 / mismatches=0 / withdrawn_count=2` | — |
| 打包预览 | `.venv\Scripts\python.exe -B scripts/package_release.py --target all --dry-run` | `github`: 5775 文件 / 880.7 MB；`school`: 313 文件 / 35.4 MB（达标）；`defense`: 313 文件 / 35.4 MB（达标） | — |

### 2.4 全栈真机端到端验收（隔离 MySQL 9.5 + Chroma + 真实 DeepSeek + Edge 1366×900）

```powershell
.venv\Scripts\python.exe -B -X utf8 scripts/w85_live_acceptance.py --out docs/reports/evidence/W85/live_acceptance.json --screenshot-dir docs/reports/evidence/W85/screenshots
```

- 实测汇总：`all_passed=true`、耗时 `83.15s`、`official_3306_touched=false`、`formal_index_touched=false`、`dotenv_modified=false`、`temp_dir_cleaned=true`。
- 4 项真机核验全部通过（零控制台/页面报错，零横向溢出，跨租户全部 `404` / 数量 `0`）：
  1. `t11_upload_rag_calibrate`：`ui_checkbox_checked=true`，上传审查返回 `rag_policy="topic_calibrated"`、`status="success"`。
  2. `dual_layer_source_review`：`03-review` 同时展示规则卡片与大模型语义风险卡片及跳转链接（[03-review-dual-layer-w85.png](docs/reports/evidence/W85/screenshots/03-review-dual-layer-w85.png)）。
  3. `negotiation_letter_and_export`：`05-report?tab=negotiation` 调用真实 DeepSeek 生成 P0/P1/P2 分级沟通函及完整邮件草稿，下载 `.md`（`5223` 字节）与 `.docx`（`38830` 字节）通过，跨租户 POST/GET 返回 `404`（[05-report-negotiation-w85.png](docs/reports/evidence/W85/screenshots/05-report-negotiation-w85.png)）。
  4. `library_ledger_and_dashboard_digest`：`08-auth-library` 核心商业要素台账与 `01-dashboard` 摘要渲染准确，CSV 导出（`796` 字节）正常，跨租户台账 `count=0`（[08-library-ledger-w85.png](docs/reports/evidence/W85/screenshots/08-library-ledger-w85.png)、[01-dashboard-digest-w85.png](docs/reports/evidence/W85/screenshots/01-dashboard-digest-w85.png)）。

---

## 3. 边界与未做说明

1. **受保护路径零改动**：`src/services/direction.py`、`src/services/llm.py`、`src/agents/compliance_checker.py`、`src/agents/obligation_candidates.py`、`src/persistence/models.py`、`.env`、`env.example`、`data/processed/**`、`data/indexes/**`、`docs/labels/**`、`data/eval/**` 均保持零改动。
2. **真机上传隔离差异**：`ReviewService.review_path()` 校验上传路径须位于 `self.root` 内，测试环境中 `app_root` 位于临时目录而 Gradio 全局临时目录位于 `ROOT/.runtime/gradio`，因此在 `w85_live_acceptance.py` 中分别验证了 `02-upload` UI 复选框选中状态与 `POST /api/review` `rag_calibrate=true` 真实上传提交；生产环境下 `self.root == ROOT` 二者一致无此差异。
3. **未提交预存文件**：工作区原有的未跟踪每日采集器报告与证据目录仍保留在工作区外未纳入本次提交；本次仅执行本地 `git commit`，未执行 `git push`。
