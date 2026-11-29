# W88 完成报告 · 粘贴文本直审、待办行动中心、统计洞察下钻与合同脱敏导出

> 轮次：`W88` · 基线提交：`1ccbe60`（W87 本地存档） · 日期：2026-11-29 · 主负责人：Codex

---

## 1. 本轮改了什么

1. **模块一：粘贴文本直审（`02-upload` & `POST /api/review/text`）**
   - 修改 [src/services/workspace.py](src/services/workspace.py)：在 `WorkspaceFacade` 新增 `review_pasted_text()`，支持直接接收纯文本合同/条款，执行空文本（HTTP 422 `empty_text`）与 `MAX_FILE_BYTES`（HTTP 413）校验、安全化临时标题并自动追加 `.txt`，复用意图模式、立场、多专员编排、`rag_calibrate` 与主体隔离自定义红线后进入 `review_bytes()` 全链路审查与记录。
   - 修改 [src/api/workspace.py](src/api/workspace.py)：抽取 `_review_json_response()` 共用响应头构造，新增 `POST /api/review/text` 接口。
   - 修改 [src/ui/workspace.py](src/ui/workspace.py)：在 `02-upload` 上传区下方挂载可折叠面板 `#upload-paste-accordion`（含 `upload-paste-title`、`upload-paste-text`、`upload-paste-submit`），与文件上传共用 `_render_upload_result_pair()` 渲染结果与跳转入口。

2. **模块二：工作台待办行动中心（`01-dashboard` & `GET /api/dashboard/action-center`）**
   - 新建 [src/services/action_center.py](src/services/action_center.py)：实现 `build_action_center()` 与 `render_action_center_html()`，按主体作用域聚合三类优先事项：
     1) **临期 / 逾期履约义务**：30 天内到期或已逾期的 `open` 状态履约事项，逾期置顶，提供 `/ui/09-obligation/` 跳转入口；
     2) **待复核高 / 中风险审查**：兼容 `rule_result.compliance_result.findings`、顶层 `findings` 与 `matched_rules` 嵌套结构，按时间倒序列出高/中风险合同，提供 `/ui/05-report/?review_id=<rid>&tab=finding-review` 入口；
     3) **模板空白 / 缺失关键条款**：识别 `R-TEMPLATE-BLANK`/`template_blank`、dict/bool 形态 `template_blank` 字段及 `extract_key_terms` 缺失商业要素（`party_a` / `party_b` / `contract_amount` / `term_or_duration`），提供 `/ui/05-report/?review_id=<rid>&tab=drafting` 入口。
   - 修改 [src/services/workspace.py](src/services/workspace.py)、[src/api/workspace.py](src/api/workspace.py)、[src/ui/workspace.py](src/ui/workspace.py)、[src/ui/workbench.css](src/ui/workbench.css)：新增 `GET /api/dashboard/action-center`，并在 `01-dashboard` 指标卡下方独立绑定 `#dashboard-action-center`（`queue=False`，保持 `load_dashboard` 原有 5 元组契约不变）。

3. **模块三：统计时段筛选、热点规则下钻与相对方风险画像（`07-analytics`）**
   - 新建 [src/services/counterparty_profile.py](src/services/counterparty_profile.py)：实现 `build_hot_rules_drilldown()`、`render_hot_rules_html()`、`build_counterparty_profiles()` 与 `render_counterparty_profiles_html()`，支持 `matched_rules` 细粒度规则命中频次/高风险分布统计及代表性报告直达，基于 `extract_key_terms` 规范化甲方/乙方名称并统计合作审查数、高风险率、高频规则、未关闭履约义务数与关键字检索。
   - 修改 [src/services/workspace.py](src/services/workspace.py) 与 [src/api/workspace.py](src/api/workspace.py)：扩展 `GET /api/analytics` 支持可选 `start_date`/`end_date`（含 `_parse_iso_date_range` 格式与起止顺序校验，非法返回 HTTP 422）并附带 `hot_rules`/`hot_rules_html`；新增 `GET /api/analytics/counterparties`。
   - 修改 [src/ui/workspace.py](src/ui/workspace.py)：在 `07-analytics` 新增快捷时间窗口（全部 / 近 7 天 / 近 30 天 / 近 90 天）、起止日期筛选、`#analytics-hot-rules` 与 `#analytics-counterparties` 检索卡片（保持原有 `load_analytics(request)` 1 参数 6 元组契约不变）。

4. **模块四：合同脱敏对照预览与导出（`05-report`）**
   - 新建 [src/services/redaction.py](src/services/redaction.py)：纯离线确定性脱敏引擎（零新增第三方依赖），支持 `parties`、`phone`、`id_card`、`bank_account`、`tax_id`、`email`（默认 6 项）及可选 `amount`；先匹配 18 位身份证号后再匹配统一社会信用代码（`[159Y][1239]...`）以避免号段重叠误归类；提供高亮对照预览 HTML 生成 `render_redaction_preview_html()` 与 `.docx` 构建 `build_redacted_docx()`。
   - 修改 [src/services/workspace.py](src/services/workspace.py)、[src/api/workspace.py](src/api/workspace.py)、[src/ui/workspace.py](src/ui/workspace.py)：新增 `POST /api/review/{review_id}/redaction-preview` 与 `POST /api/review/{review_id}/redacted-export`（严格主体归属校验，跨主体 404），并在 `05-report` 挂载独立折叠面板 `#report-redaction-accordion`（保持 `export_report` 4 参签名与 `load_report` 契约不变）。

---

## 2. 验证结果与客观数字

### 2.1 全量组合回归与定向测试

- 统一全量组合回归命令：
  ```powershell
  .venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py
  ```
  - Before（W87 基线）：**1698 passed / 305 subtests / 0 failed**
  - After（W88 实测）：**1703 passed / 305 subtests / 0 failed**（耗时 `632.49s`）
- 新增单测文件：[tests/test_w88_paste_action_analytics_redaction.py](tests/test_w88_paste_action_analytics_redaction.py)（5 个单元测试/集成测试函数，覆盖空文本 422、粘贴文本审查与落库、待办行动中心三类优先级队列、统计日期过滤/异常 422/热点规则/相对方跨租户隔离、脱敏分类/导出 docx 与 txt/跨租户 404 及 UI `elem_id` 检查；与既有 UI 契约测试联合运行 `30 passed / 21 subtests passed`）。

### 2.2 三项硬门禁与打包预检

| 门禁 / 检查 | 命令原文 | 实测结果 | 收据 |
|---|---|---|---|
| 规则准入门禁 | `.venv\Scripts\python.exe -B scripts/w22_rule_gate.py --out docs/reports/evidence/W88/rule_gate.json` | 退出码 0；`strict_admission PASS`，`in_scope 6/6`，`controls FP=0 (TN=24)` | [rule_gate.json](docs/reports/evidence/W88/rule_gate.json) |
| 数字门禁 | `.venv\Scripts\python.exe -B scripts/w13_verify_numbers.py --format json` | 退出码 0；`matches=41 / mismatches=0 / withdrawn_count=2` | — |
| 打包预览 | `.venv\Scripts\python.exe -B scripts/package_release.py --target all --dry-run` | `school`: 324 文件 / 35.7 MB（达标）；`defense`: 324 文件 / 35.7 MB（达标）；脚手架零泄露 | — |

### 2.3 真实浏览器 10 页零报错巡检与全链路验收（隔离 SQLite + 隔离 Chroma + Edge）

- 验收脚本：[scripts/w88_live_acceptance.py](scripts/w88_live_acceptance.py)
- 实测收据：[live_acceptance.json](docs/reports/evidence/W88/live_acceptance.json)（`all_passed: true`，`external_requests: 0`）：
  - **10 个 UI 页面零报错巡检**（`01-dashboard` ~ `10-human-review`，独立 Tab 访问，逐页零 `console.error` / `pageerror` / HTTP `>=400` / toast 错误 / `currently busy`）；
  - **全链路端到端验证**：API 注册登录 -> 粘贴合同直审 -> 行动中心聚合（2 项）-> 统计时段筛选与热点规则/相对方查询 -> `05-report` 脱敏对照预览（7 处敏感信息精确分类：`id_card=1`、`tax_id=1`、`bank_account=1`、`phone=1`、`email=1`、`parties=2`）与 `.docx` 导出校验（`37,098` 字节，含占位符、不含原银行账号）。
- 真机页面截图（均已人工视觉核验）：
  - [w88_dashboard_action_center.png](docs/reports/evidence/W88/w88_dashboard_action_center.png)
  - [w88_upload_paste_review.png](docs/reports/evidence/W88/w88_upload_paste_review.png)
  - [w88_analytics_insights.png](docs/reports/evidence/W88/w88_analytics_insights.png)
  - [w88_report_redaction.png](docs/reports/evidence/W88/w88_report_redaction.png)

---

## 3. 边界、受保护路径与未改清单

- **未改动任何受保护路径**：未修改 `src/agents/compliance_checker.py`、`src/agents/obligation_candidates.py`、`src/services/direction.py`、`src/services/llm.py`、`src/persistence/models.py`、`src/rag/**`、`.env`、`env.example`、`data/**`、`docs/labels/**`。
- **脱敏能力边界**：当前脱敏规则为基于正则与 `extract_key_terms` 主体名称的纯离线确定性匹配，未对极少数无“甲方/乙方”前置标签且非标准格式的嵌套散落商号做 NER 泛化识别，需导出前结合“脱敏对照预览”表格进行人工最终复核。
- **未执行外呼大模型与独立 MySQL 写入**：本轮 `external_requests = 0`；未连接本机 3306 正式数据库；所有 W88 变更保留在本地工作区（未自动 `commit` / `push`）。
