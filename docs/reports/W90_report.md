# W90 完成报告 · 横向多合同比选矩阵、补充/续签协议联动、本地法规快查与配置一键备份恢复

> 轮次：`W90` · 基线提交：`c78d40c`（W89 本地存档） · 日期：2026-11-29 · 主负责人：Codex

---

## 1. 本轮改了什么

1. **模块一：多合同横向比选矩阵（`06-version-diff` & `POST /api/contracts/compare-matrix`）**
   - 新建 [src/services/contract_matrix.py](src/services/contract_matrix.py)：实现 `build_contract_matrix()`（校验 2~5 份已审查合同，不足或超限返回 HTTP 422）、汇总 11 项商业要素与风险签核维度（场景、甲乙方、金额、期限、付款、质保、管辖、风险概览、高频规则、审批签核状态）并自动识别跨合同差异标记 `has_diff`；支持 `render_contract_matrix_html()` 差异高亮渲染及防公式注入 UTF-8 BOM CSV 导出 `build_contract_matrix_csv()`。
   - 修改 [src/services/workspace.py](src/services/workspace.py)、[src/api/workspace.py](src/api/workspace.py) 与 [src/ui/workspace.py](src/ui/workspace.py)：新增 `POST /api/contracts/compare-matrix`（每份 `review_id` 均经 `get_review` 校验主体归属，跨租户 404），在 `06-version-diff` 挂载 `#diff-matrix-section`（`queue=False` 异步加载选项）。

2. **模块二：《补充协议 / 续签确认函》一键联动生成（`05-report` & `POST /api/review/{id}/amendment`）**
   - 新建 [src/services/amendment_builder.py](src/services/amendment_builder.py)：支持 `supplement`（合同补充协议）与 `renewal`（合同续签确认函）两类文书（非法类型返回 HTTP 422）；自动通过 `extract_key_terms()` 回填原合同甲乙方、金额、期限、管辖，并**自动读取并代入当前审查的审批签核前置条件**（`SignoffStore`），避免空白横线红线误触，支持 HTML 预览、标准 `.docx` 生成（`build_amendment_docx`）以及一键送审合规引擎。
   - 修改 [src/services/workspace.py](src/services/workspace.py)、[src/api/workspace.py](src/api/workspace.py) 与 [src/ui/workspace.py](src/ui/workspace.py)：新增 `POST /api/review/{review_id}/amendment`（跨主体 404），在 `05-report` 挂载 `#report-amendment-accordion` 折叠区。

3. **模块三：本地权威法规条文即时快查器（`05-report` & `GET /api/statutes/search`）**
   - 新建 [src/services/statute_lookup.py](src/services/statute_lookup.py)：**严格只读**本地 `data/processed/laws.jsonl` 快照（零修改 `data/processed/**` 与 `src/rag/**`），基于 `(path, mtime_ns)` 做模块级只读索引缓存，支持空格多关键词 AND 匹配与法规名称过滤、`html.escape` 后 `<mark class="od-search-mark">` 高亮以及规范引用一键复制按钮。
   - 修改 [src/services/workspace.py](src/services/workspace.py)、[src/api/workspace.py](src/api/workspace.py) 与 [src/ui/workspace.py](src/ui/workspace.py)：新增 `GET /api/statutes/search`，在 `05-report` 挂载 `#report-statute-accordion`。

4. **模块四：长页面快捷锚点导航条 + 个人资产配置一体化备份/恢复（`05-report` & `08-auth-library`）**
   - 新建 [src/services/workspace_backup.py](src/services/workspace_backup.py)：实现主体隔离四类资产（`custom_rules.json`、`clause_library.json`、`playbooks.json` 非内置策略、`contract_tags.json`）的单一 ZIP 备份导出 `export_workspace_config_zip()` 与安全解析校验 `parse_workspace_config_zip()`（含 `schema_version` 校验、成员数上限 20 与单成员 2 MiB 解压 Zip Bomb 防护）。
   - 修改 [src/services/audit_log.py](src/services/audit_log.py)、[src/services/workspace.py](src/services/workspace.py)、[src/api/workspace.py](src/api/workspace.py) 与 [src/ui/workspace.py](src/ui/workspace.py)：新增 `GET /api/workspace/config-backup.zip` 与 `POST /api/workspace/config-restore`（各 Store 自动按主体去重导入并返回精确计数，跨主体合同标签自动跳过），追加 4 类审计日志事件；并在 `05-report`（`#report-quick-nav`）与 `08-auth-library`（`#library-quick-nav`、`#library-backup-section`，位于 `workspace-library-tabs` 外部，保持既定 6 个 `tabitem` 集合零改动）上线直达锚点条与备份恢复面板。

---

## 2. 验证结果与客观数字

### 2.1 全量组合回归与定向测试

- 统一全量组合回归命令：
  ```powershell
  .venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py
  ```
  - Before（W89 基线）：**1708 passed / 305 subtests / 0 failed**
  - After（W90 实测）：**1713 passed / 305 subtests / 0 failed**（耗时 `754.44s`）
- 新增单测文件：[tests/test_w90_matrix_amendment_statutes_backup.py](tests/test_w90_matrix_amendment_statutes_backup.py)（5 个单元测试/集成测试函数，覆盖矩阵差异对比/422 校验/`'=SUM` 防注入 CSV/404 跨租户隔离、补充协议带入签核条件/续签函 DOCX/送审复核/404 隔离、只读法规多词与法名筛选/高亮、备份恢复跨账号导入与二次导入全跳过/422 非法 ZIP，以及全部 W90 `elem_id` 与冻结 `tabitem` 契约；与 W89 及 UI 契约测试联合运行 `35 passed / 21 subtests passed`）。

### 2.2 三项硬门禁与打包预检

| 门禁 / 检查 | 命令原文 | 实测结果 | 收据 |
|---|---|---|---|
| 规则准入门禁 | `.venv\Scripts\python.exe -B scripts/w22_rule_gate.py --out docs/reports/evidence/W90/rule_gate.json` | 退出码 0；`strict_admission PASS`，`in_scope 6/6`，`controls FP=0 (TN=24)` | [rule_gate.json](docs/reports/evidence/W90/rule_gate.json) |
| 数字门禁 | `.venv\Scripts\python.exe -B scripts/w13_verify_numbers.py --format json` | 退出码 0；`matches=41 / mismatches=0 / withdrawn_count=2` | — |
| 打包预览 | `.venv\Scripts\python.exe -B scripts/package_release.py --target all --dry-run` | `school`: 334 文件 / 35.9 MB（达标）；`defense`: 334 文件 / 35.9 MB（达标）；脚手架零泄露 | — |

### 2.3 真实浏览器 10 页零报错巡检与全链路验收（隔离 SQLite + 隔离 Chroma + Edge）

- 验收脚本：[scripts/w90_live_acceptance.py](scripts/w90_live_acceptance.py)
- 实测收据：[live_acceptance.json](docs/reports/evidence/W90/live_acceptance.json)（`all_passed: true`，`external_requests: 0`）：
  - **10 个 UI 页面零报错巡检**（`01-dashboard` ~ `10-human-review`，独立 Tab 访问，逐页零 `console.error` / `pageerror` / HTTP `>=400` / toast 错误 / `currently busy`）；
  - **全链路端到端验证**：注册登录 -> 粘贴甲乙两套差异化供应商方案并签核“有条件签署” -> API 验证矩阵（8 项差异）、补充协议 `.docx`（自动带入签核条件）、只读法规搜索（7 条命中）及备份 ZIP（1,060 字节）-> UI `06-version-diff` 横向矩阵生成并标亮差异 -> UI `05-report` 锚点条 + 补充协议预览 + 法规快查高亮 -> UI `08-auth-library` 锚点条 + 上传备份 ZIP 一键恢复校验。
- 真机页面截图（均已人工视觉核验）：
  - [w90_diff_matrix.png](docs/reports/evidence/W90/w90_diff_matrix.png)
  - [w90_report_amendment_statutes.png](docs/reports/evidence/W90/w90_report_amendment_statutes.png)
  - [w90_library_backup_nav.png](docs/reports/evidence/W90/w90_library_backup_nav.png)

---

## 3. 边界、受保护路径与未改清单

- **未改动任何受保护路径**：未修改 `src/agents/compliance_checker.py`、`src/agents/obligation_candidates.py`、`src/services/direction.py`、`src/services/llm.py`、`src/persistence/models.py`、`src/rag/**`、`.env`、`env.example`、`data/**`、`docs/labels/**`。
- **法规快查与恢复边界**：`statute_lookup.py` 只读检索本地 `laws.jsonl`（全库共 30,523 条）；备份恢复对已入库合同标签会验证当前身份合同列表归属权后再写入；本轮 `external_requests = 0`；未连接本机 3306 正式数据库；W90 变更保留在本地工作区（未自动 `commit` / `push`）。
