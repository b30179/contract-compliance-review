# W86 完成报告 · 在线红绿修订预览与标准条款库、履约日历与批量维护、合同包 ZIP 交付与协作可观测性升级

<!-- w14-retained-ref: docs/reports/collector_2026-11-28_20261128_000706_171829.md -->

> 轮次：`W86` · 基线提交：`b3c2800` · 日期：2026-11-29 · 主负责人：Codex

---

## 1. 本轮改了什么

1. **模块一：报告页在线红绿修订预览与行内微调 + 企业标准条款库（`05-report`）**
   - 新建 [src/services/clause_library.py](src/services/clause_library.py)：
     - 实现主体隔离标准条款库 `ClauseLibraryStore`（线程锁 + 原子写盘，存储于 `.runtime/clause-library`，单主体上限 `100` 条），支持 8 类分类、关键词检索、4 条企业标准示范条款幂等导入及 JSON 导入导出；
     - 实现字符级红删绿增对照 HTML 渲染（`render_inline_redline_diff_html`、`render_rewrites_redline_preview_html`，严格 HTML 转义），支持勾选过滤与人工行内微调高亮标记。
   - 修改 [src/services/docx_export.py](src/services/docx_export.py)：为 `_extract_llm_multi_agent_payload`、`_collect_comments`、`_collect_revision_rows`、`build_annotated_docx`、`build_revised_docx`、`build_completed_docx` 增加向后兼容的 `rewrite_overrides` 参数，微调后的替换文本同步进入 Word 批注、修订二稿正文与定稿导出，并在对照表标注「含人工行内微调」。
   - 修改 [src/services/workspace.py](src/services/workspace.py)、[src/api/workspace.py](src/api/workspace.py)、[src/ui/workspace.py](src/ui/workspace.py)：新增 `/api/clause-library*`（CRUD/预设/导入导出）与 `POST /api/review/{id}/export-revised.docx`，在 `05-report` 挂载「在线红绿修订预览与行内微调」手风琴（`#report-redline-accordion`）与「补全与起草」Tab 下的标准条款库面板（`#clause-library-section`，支持一键收藏、检索、加载预设、插入定稿草案）；未改变 `load_report()`、`load_multi_agent()` 及 `export_report()` 既有返回/参数契约。

2. **模块二：履约日历 `.ics` 导出 + 30/60/90 天可视化到期时间轴 + 批量状态维护（`09-obligation`）**
   - 新建 [src/services/obligation_calendar.py](src/services/obligation_calendar.py)：实现 RFC 5545 标准 `.ics` 日历导出（`build_obligations_ics`，CRLF 行尾、75 UTF-8 字节折行、`TEXT` 转义、全天 `DATE` 事件与 `-P7D` 提前 7 天 `VALARM`，默认仅含 `open` 事项，可选包含已闭环）及 5 档分层时间轴看板（`render_obligation_timeline_html`：已逾期 / 30 天内 / 31–60 天 / 61–90 天 / 90 天后或已完结）。
   - 修改 [src/services/workspace.py](src/services/workspace.py)、[src/api/workspace.py](src/api/workspace.py)、[src/ui/workspace.py](src/ui/workspace.py)：新增 `GET /api/obligations/calendar.ics` 与 `POST /api/obligations/batch`（支持 `complete` / `cancel` / `shift_days`，批量顺延强制 `-365..365` 非零天数且必填真实 `source_note`，逐条复用乐观锁与审计流水）；在 `09-obligation` 挂载 `.ics` 下载入口、`#obligation-timeline` 看板及 `#obligation-batch-panel` 批量维护面板，保持 `load_obligations()` 8 元组契约不变。

3. **模块三：合同包批量审查一体化交付（`.zip`）与参数透传对齐（`02-upload`）**
   - 修改 [src/services/batch_review.py](src/services/batch_review.py)、[src/services/workspace.py](src/services/workspace.py)、[src/api/workspace.py](src/api/workspace.py)、[src/ui/batch_review.py](src/ui/batch_review.py)：
     - `review_batch` 与 `POST /api/review/batch` 透传 `stance`（`neutral`/`party_a`/`party_b`，非法值 422 拦截）与 `rag_calibrate: bool = False`，同时保留既有 `mode='rule_based'`、`allow_ocr=False` 离线安全边界，并在 `overview` 中记录 `stance` 与 `rag_policy`；
     - 新增 `build_batch_dossier_zip` 与 `POST /api/review/batch/export.zip`（主体归属越权返回 404），一键输出含 `00-合同包审查汇总报告.docx`（含逐件摘要与可选跨文档冲突明细表）、`01-合同包核心商业要素台账.csv`（复用公式注入防御）、`02-单件批注稿/*.docx`、`03-合同包汇总报告.md` 与 `manifest.json` 的综合 ZIP 交付包。

4. **模块四：多 Agent 协作页执行可观测性升级与界面样式补充（`04-collaboration`）**
   - 修改 [src/ui/collaboration_viz.py](src/ui/collaboration_viz.py)、[src/ui/workspace.py](src/ui/workspace.py)、[src/ui/workbench.css](src/ui/workbench.css)：新增 `render_observability_panel` 并通过独立回调挂载到 `#workspace-collaboration-observability`（保持 `load_collaboration()` / `load_arbitration()` 返回不变），透明展示分阶段耗时瀑布条、降级/状态说明、长合同并发分块覆盖度、RAG 重排策略与命中法条样本、以及护栏拦截/剥离无效法条明细表。

---

## 2. 验证结果与客观数字

### 2.1 全量组合回归与定向测试

- 统一全量组合回归命令：
  ```powershell
  .venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py
  ```
  - Before（W85 基线）：**1684 passed / 305 subtests / 0 failed**
  - After（W86 实测）：**1693 passed / 305 subtests / 0 failed**（耗时 `577.96s`）
- 新增单测文件：[tests/test_w86_redline_calendar_batch_observability.py](tests/test_w86_redline_calendar_batch_observability.py)（9 个测试函数覆盖全部 4 大模块单测、HTTP 隔离与冻结 UI 契约守护）。

### 2.2 三项硬门禁与打包预检

| 门禁 / 检查 | 命令原文 | 实测结果 | 收据 |
|---|---|---|---|
| 规则准入门禁 | `.venv\Scripts\python.exe -B scripts/w22_rule_gate.py --out docs/reports/evidence/W86/rule_gate.json` | 退出码 0；`strict_admission PASS`，`in_scope 6/6`，`controls FP=0 (TN=24)` | [rule_gate.json](docs/reports/evidence/W86/rule_gate.json) |
| 数字门禁 | `.venv\Scripts\python.exe -B scripts/w13_verify_numbers.py --format json` | 退出码 0；`matches=41 / mismatches=0 / withdrawn_count=2` | — |
| 打包预览 | `.venv\Scripts\python.exe -B scripts/package_release.py --target all --dry-run` | `school`: 316 文件 / 35.6 MB（达标）；`defense`: 316 文件 / 35.6 MB（达标）；脚手架零泄露 | — |

### 2.3 真实浏览器全链路验收（隔离 SQLite + 隔离 Chroma + Edge 无头浏览器）

- 执行命令：`.venv\Scripts\python.exe -B scripts/w86_live_acceptance.py`
- 结果：`all_passed: true`（`external_requests=0`，零碰 3306 正式库、零碰 `.env` 与正式索引，结束已自动清理 `.runtime/w86-live-*` 临时目录）。
- 收据与实机截图：
  - 验收 JSON：[live_acceptance.json](docs/reports/evidence/W86/live_acceptance.json)
  - 协作可观测性截图：[w86_collaboration.png](docs/reports/evidence/W86/w86_collaboration.png)
  - 报告页条款库预设加载与插入定稿截图：[w86_report_redline.png](docs/reports/evidence/W86/w86_report_redline.png)
  - 履约 `.ics` 导出、时间轴与批量顺延截图：[w86_obligation_timeline.png](docs/reports/evidence/W86/w86_obligation_timeline.png)

---

## 3. 边界与未做事项

- 本轮严格遵守 AGENTS.md B1–B8：未碰任何受保护路径（`src/agents/compliance_checker.py`、`src/agents/obligation_candidates.py`、`src/services/direction.py`、`src/services/llm.py`、`src/persistence/models.py`、`.env`、`data/processed/**`、`data/indexes/**`、`docs/labels/**`、`data/eval/**`），未改动既有未跟踪采集器产物（`docs/reports/collector_2026-11-28_20261128_000706_171829.md` 与 `docs/reports/evidence/W12/collector/2026-11-28/`），未执行 `git commit` 与 `git push`。
- `T-03`（人工方向评测 `accuracy=null`）与 `T-04`（分类准确率人工标注）仍待人工基准确认，本轮不编造相关指标。
- 实机浏览器验收在离线规则与隔离临时目录下完成（`external_requests=0`），未调用付费外部大模型接口。
