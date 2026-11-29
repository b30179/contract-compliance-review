# W87 完成报告 · P0 并发队列修复、审查策略包、多版本风险演变与归档交付汇总包

> 轮次：`W87` · 基线提交：`c96d386`（W86 本地存档） · 日期：2026-11-29 · 主负责人：Codex

---

## 1. 本轮改了什么

1. **模块一（P0）：消除 `05-report` 加载队列溢出报错 + 全 9 页零报错优化**
   - 修改 [src/api/workspace.py](src/api/workspace.py)：将 Gradio Blocks 队列配置从 `default_concurrency_limit=1, max_size=4` 调整为 `default_concurrency_limit=4, max_size=32`，防止页面初次加载并发回调触顶拒绝。
   - 修改 [src/ui/workspace.py](src/ui/workspace.py)：为全部轻量化只读辅助 `page.load` 回调（`01-dashboard` `load_dashboard_key_terms`、`02-upload` `load_custom_rules`/`load_playbooks_ui`、`03-review` `load_dual_layer`、`04-collaboration` `load_arbitration`/`load_observability`、`05-report` `load_multi_agent`/`load_qa_clauses`/`load_drafting_context`/`load_redline_preview`/`_load_clause_lib_on_page`/`load_negotiation_letter_ui`、`07-analytics` `load_cached_brief_ui`、`08-auth-library` `load_ledger_ui`/`_load_evolution_contracts`、`09-obligation` `load_obligation_extras`）显式配置 `queue=False`，保持既有 `start.click(..., concurrency_limit=1)` 与 `load_report(..., concurrency_id='finding-review')` 不变。

2. **模块二：审查策略包（Review Playbook）一键应用与自定义存储（`02-upload`）**
   - 新建 [src/services/playbooks.py](src/services/playbooks.py)：内置 4 套企业审查策略包（采购买方风控、SaaS／软件委托方安全、供方／乙方收款保护、劳动用工合规，场景标签均与 `allowed_scenario_labels()` 精确对齐），提供按主体隔离 JSON 存储 `PlaybookStore`（单身份最多 30 套自定义策略、内置策略受保护不可删除）。
   - 修改 [src/services/workspace.py](src/services/workspace.py)、[src/api/workspace.py](src/api/workspace.py)、[src/ui/workspace.py](src/ui/workspace.py)：新增 `/api/playbooks`、`/api/playbooks/{id}`、`/api/playbooks/{id}/apply`，并在 `02-upload` 挂载一键套用与自定义保存/删除栏，一键同步设定场景、立场、编排、`rag_calibrate` 并自动加载配套行业红线包或商事预设。

3. **模块三：单合同多版本风险演变追踪与版本对比联动（`08-auth-library` & `06-version-diff`）**
   - 新建 [src/services/version_evolution.py](src/services/version_evolution.py)：实现按时间升序的历次版本聚合 `build_contract_evolution`（精确计算 `score_delta`、已化解红线 `resolved_rules`、新增红线 `introduced_rules` 与相邻版本 Diff 链接）及安全内联 SVG 折线与卡片时间线渲染 `render_contract_evolution_html`。
   - 修改 [src/services/workspace.py](src/services/workspace.py)、[src/api/workspace.py](src/api/workspace.py)、[src/ui/workspace.py](src/ui/workspace.py)、[src/ui/workbench.css](src/ui/workbench.css)：新增 `GET /api/contracts/{contract_id}/evolution`，在 `08-auth-library` 现有标签页组外部独立面板挂载 `#library-evolution-section`（保持 W40/W44 既定 `tabitem` 集合零改动），并在 `06-version-diff` 新增变更条款收藏入标准条款库与跳转新版报告追问联动栏 `#diff-clause-action-panel`。

4. **模块四：单合同完整归档包（`.zip`）与全库三表风控联合汇总包（`.zip`）**
   - 新建 [src/services/archive_dossier.py](src/services/archive_dossier.py)（零新增第三方依赖）：
     - `build_single_review_archive_zip`：打包批注稿 `.docx`、修订二稿 `.docx`、离线报告 `.html`、报告正文 `.md`、人工复核清单 `.html`、已生成谈判沟通函（`.md`/`.docx`）及同合同履约日历 `.ics` 与 `manifest.json`。
     - `build_library_risk_bundle_zip`：联合打包全库商业要素台账 CSV、全库命中红线明细 CSV、合同履约台账 CSV（全部经 `sanitize_csv_cell` 防公式注入）、`.ics` 日历与 `manifest.json`。
   - 修改 [src/services/workspace.py](src/services/workspace.py)、[src/api/workspace.py](src/api/workspace.py)、[src/ui/workspace.py](src/ui/workspace.py)：新增 `GET /api/review/{review_id}/archive.zip` 与 `GET /api/library/risk-bundle.zip`（严格主体归属校验，跨主体 404），并挂载至 `05-report` 导出链接区与 `08-auth-library` 台账导出区（不改 `export_report()` 既有 4 参签名与 `load_ledger_ui` 原有结构）。

---

## 2. 验证结果与客观数字

### 2.1 全量组合回归与定向测试

- 统一全量组合回归命令：
  ```powershell
  .venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py
  ```
  - Before（W86 基线）：**1693 passed / 305 subtests / 0 failed**
  - After（W87 实测）：**1698 passed / 305 subtests / 0 failed**（耗时 `613.68s`）
- 新增单测文件：[tests/test_w87_queue_playbook_evolution_dossier.py](tests/test_w87_queue_playbook_evolution_dossier.py)（5 个测试函数与 UI 契约验证，与既有契约测试联合运行 `39 passed / 21 subtests passed`）。

### 2.2 三项硬门禁与打包预检

| 门禁 / 检查 | 命令原文 | 实测结果 | 收据 |
|---|---|---|---|
| 规则准入门禁 | `.venv\Scripts\python.exe -B scripts/w22_rule_gate.py --out docs/reports/evidence/W87/rule_gate.json` | 退出码 0；`strict_admission PASS`，`in_scope 6/6`，`controls FP=0 (TN=24)` | [rule_gate.json](docs/reports/evidence/W87/rule_gate.json) |
| 数字门禁 | `.venv\Scripts\python.exe -B scripts/w13_verify_numbers.py --format json` | 退出码 0；`matches=41 / mismatches=0 / withdrawn_count=2` | — |
| 打包预览 | `.venv\Scripts\python.exe -B scripts/package_release.py --target all --dry-run` | `school`: 320 文件 / 35.6 MB（达标）；`defense`: 320 文件 / 35.6 MB（达标）；脚手架零泄露 | — |

### 2.3 真实浏览器 9 页零报错巡检与全链路验收（隔离 SQLite + 隔离 Chroma + Edge）

- 执行命令：`.venv\Scripts\python.exe -B scripts/w87_live_acceptance.py`
- 结果：`all_passed: true`（`external_requests=0`，零写 3306 正式库与正式索引，结束自动清理 `.runtime/w87-live-*` 临时目录）：
  - **全 9 页零报错巡检**（`01-dashboard` ~ `09-obligation`）：全部 `busy_hit=false`、`error_toasts=0`、`console_errors=0`、`page_errors=0`（彻底消除此前 `05-report` 的 `This application is currently busy` 报错）。
  - 收据与截图：
    - 验收 JSON：[live_acceptance.json](docs/reports/evidence/W87/live_acceptance.json)
    - 上传页策略包一键套用截图：[w87_upload_playbook.png](docs/reports/evidence/W87/w87_upload_playbook.png)
    - 报告页干净零报错截图：[w87_report_clean.png](docs/reports/evidence/W87/w87_report_clean.png)
    - 资料库多版本风险演变 SVG 与三表风控 ZIP 按钮截图：[w87_library_evolution.png](docs/reports/evidence/W87/w87_library_evolution.png)

---

## 3. 边界与未做事项

- 严格遵守 AGENTS.md B1–B8：零碰受保护路径与既定未跟踪采集器产物；未新增第三方依赖；未执行 `git commit`（W87 保留在本地工作区待确认）与 `git push`。
- `T-03`（人工方向评测 `accuracy=null`）与 `T-04`（分类准确率人工标注）继续保持诚实空态。
- 实机 9 页验收未开启付费线上大模型，谈判沟通函随同导出部分由 W87 单元测试与契约用例覆盖验证。
