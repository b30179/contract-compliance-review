# W77 轮次报告：控制台报错清零、二稿谈判对比导出、拓扑联动、预处理 CLI 与本机 OCR 全链路实测

> 日期：2026-11-27
> 主负责人：Codex
> 基线提交：`3374ca8`（W74–W76 里程碑，分支 `main`）
> 核心收据：[verification.json](evidence/W77/verification.json) · [ocr_real_scan_e2e.json](evidence/W77/ocr_real_scan_e2e.json) · [browser_audit_zero_errors.json](evidence/W77/browser_audit_zero_errors.json)

---

## 1. 改了什么

1. **控制台 404 清零（`src/api/workspace.py`）**：
   - 新增 `GET /favicon.ico`（返回内联护盾 SVG，避免浏览器首次加载工作台触发 404 控制台报错）。
2. **二稿修订谈判成效对比与独立导出（`src/version_diff/revision_report.py`、`src/api/workspace.py`、`src/ui/workspace.py`）**：
   - 新增 `build_revision_impact`、`render_revision_impact_html`、`render_diff_html`（带 `DIFF_HTML_CSP` 离线自包含白名单）与 `build_diff_docx`。
   - 新增 `GET /api/compare/export.html` 与 `GET /api/compare/export.docx`，复用 `_saved_comparison_with_impact` 并保持 `owner` 租户隔离。
   - 在版本对比视图 `render_diff()` 中嵌入二稿谈判成效对比卡片与 HTML/DOCX 导出链接。
3. **多 Agent 拓扑交互与交叉仲裁定位（`src/ui/collaboration_viz.py`、`src/ui/workbench.css`）**：
   - 在拓扑 SVG 节点添加 `data-stage-target`，为 Specialist 卡片添加 `data-stage` / `id="collab-card-<stage>"`，并在交叉仲裁条目下挂载 `.od-arb-locate-btn` / `.od-arb-locate-link`。
   - 新增 `COLLAB_INTERACTION_JS` 并在 `src/ui/workspace.py` 挂载为 `js_on_load`，支持点击拓扑节点高亮对应 Specialist 卡片，或从仲裁条目前往对应发现条/拓扑卡片。
4. **本地脏文件预处理助手（`scripts/prepare_contract_file.py`）**：
   - 新增 `compress_pdf_under_limit`、`convert_doc_to_docx` 及 CLI `main()`，在不修改线上 `MAX_FILE_BYTES = 5 MiB` 上限的前提下，于本地将超大扫描件压缩至目标阈值内，或将旧版 `.doc` 转为 `.docx`（无 LibreOffice/Word 时给出清晰提示）。
5. **本机离线 OCR 真实扫描件全链路验证脚本（`scripts/w77_ocr_real_scan_e2e.py`）**：
   - 新增 `discover_scan_pdfs`、`validate_png_bytes`、`validate_annotated_docx_bytes`、`run_ocr_real_scan_e2e` 与 CLI，自动完成本地 PP-StructureV3 Mobile + RapidOCR + Table 就绪等待、4 份扫描件上传审查、原页 PNG 核验与带批注 Word 导出校验，并在结束时显式回收 OCR 子进程与临时目录。
6. **回归用例与基线文档（`tests/test_w77_*.py`、`PROJECT.md`、`TASKS.md`、`口径快照.md`）**：
   - 新增 `tests/test_w77_revision_and_prep.py`（8 项）、`tests/test_w77_topology_interactive.py`（4 项）、`tests/test_w77_ocr_audit_smoke.py`（4 项），合计 +16 项自动化测试。

---

## 2. 验证结果

### 2.1 全量组合回归（最终代码与测试定版后实测）

- 命令：`.venv\Scripts\python.exe -B -X faulthandler -m pytest -q -p no:cacheprovider tests docs/reports/evidence/W34/verification.py`
- 测试规模：`158` 个 `tests/test_*.py` 文件 + `docs/reports/evidence/W34/verification.py`
- Before（W76 基线 `3374ca8`）：`1617 passed / 305 subtests / 0 failed`
- After（W77 实测）：**`1633 passed, 305 subtests passed in 508.33s (0:08:28)`，`0 failed`**

### 2.2 九页 Edge 无头浏览器巡检

- 命令：`.venv\Scripts\python.exe -B -X utf8 scripts/w76_ablation_and_browser_audit.py --mode browser-audit --out docs/reports/evidence/W77/browser_audit_zero_errors.json --screenshot-dir docs/reports/evidence/W77/screenshots`
- 实测：`page_count: 9`、`all_http_200: true`、**`total_console_errors: 0`**、**`total_page_errors: 0`**、**`any_horizontal_overflow: false`**（`1366x900`）。
- 导出核验：`docx_export` 包含合法 `word/comments.xml`（`comment_count: 6`，`byte_size: 40355`）。

### 2.3 本机离线 OCR 全链路实测（`D:\Yuki\毕设工作区\测试数据包\04-扫描件与OCR原页对照\`）

- 命令：`.venv\Scripts\python.exe -B -X utf8 scripts/w77_ocr_real_scan_e2e.py --out docs/reports/evidence/W77/ocr_real_scan_e2e.json --sample-docx-dir "D:\Yuki\毕设工作区\测试数据包\04-扫描件与OCR原页对照"`
- 工作进程就绪：`ocr_ready: true`，总耗时 `150.046s`（`structure: 125.125s`, `rapid: 1.359s`, `table: 23.610s`），引擎 `pp_structure_v3_mobile`。
- 4 份扫描 PDF 全部 HTTP 200（`completed`），第 1 页原页 PNG 校验通过，批注 `.docx` 全部可解析：
  - `合成扫描件_2页跨页续表.pdf`（`153,879 B`）：`ocr_page_count=2`，`ocr_table_count=2`，`clause_count=2`，`annotated_docx` `comment_count=1` / `has_table=True`（`38,649 B`），`elapsed=40.47s`。
  - `合成扫描件_单页表格与风险条款.pdf`（`95,356 B`）：`ocr_page_count=1`，`ocr_table_count=1`，`clause_count=2`，`rule_hit_count=1`，`annotated_docx` `comment_count=2` / `has_table=True`（`39,239 B`），`elapsed=19.69s`。
  - `真实公开扫描件_4页_46e64ad896d9d6b6.pdf`（`1,442,761 B`）：`ocr_page_count=4`，`clause_count=5`，`annotated_docx`（`41,117 B`），`elapsed=68.38s`。
  - `真实公开扫描件_7页_fb8a011b0142dc26.pdf`（`1,735,995 B`）：`ocr_page_count=7`，`clause_count=4`，`annotated_docx`（`42,227 B`），`elapsed=109.29s`。
- 外部示例落盘：`D:\Yuki\毕设工作区\测试数据包\04-扫描件与OCR原页对照\示例OCR产出_合成扫描件_2页跨页续表_带批注.docx` 与 `示例OCR产出_真实公开扫描件_4页_46e64ad896d9d6b6_带批注.docx`。
- 资源清理与隔离：`ocr_workers_stopped: true`，`temp_dir_removed: true`。

### 2.4 硬性门禁与边界

- `external_requests = 0`，`provider_response_calls = 0`，`formal_db_connections = 0`。
- 未修改 `src/rag/**`、`src/services/direction.py`、`src/services/llm.py`、`src/agents/compliance_checker.py`、`src/persistence/models.py` 与 `MAX_FILE_BYTES = 5 MiB`。
- 未执行 `git push`。

### 2.5 规则准入、数字门禁与打包试跑

- **规则准入门禁**：`.venv\Scripts\python.exe -B -X utf8 scripts/w22_rule_gate.py` -> 退出码 `0`，`strict_admission PASS`（`in_scope hits=6/6`、`controls FP=0 TN=24`、`new_controls=18`）。
- **数字一致性门禁**：`.venv\Scripts\python.exe -B -X utf8 scripts/w13_verify_numbers.py --format json` -> 退出码 `0`，`matches=41 / mismatches=0 / withdrawn_count=2`。
- **交付打包试跑**：`.venv\Scripts\python.exe -B -X utf8 scripts/package_release.py --target all --dry-run` -> 退出码 `0`：
  - `SCHOOL`：`293` 文件 / `34.9 MB`（上限 `200 MB`，达标）；
  - `DEFENSE`：`293` 文件 / `34.9 MB`（上限 `500 MB`，达标）；
  - `GITHUB`：`5676` 文件 / `862.5 MB`（按用户决定维持 `500 MB` 上限不改）。

---

## 3. 边界与不许说错

1. 真实 LLM 外部调用在本轮仍保持 `0` 次（`provider_response_calls=0`），多 Agent 协同、立场对抗、交叉仲裁与二稿对比均基于离线确定性管线与规则/结构信号实测，不宣称外部大模型联网效果。
2. 4 份扫描件全链路端到端实测验证了本机 OCR 版面解析、跨页表格识别、原页定位 PNG 与带批注 Word 导出可用；真实公开 PDF 中的纯扫描版印章/表格密度仍受原始扫描清晰度限制，以批注导出的“需人工核对”提示为准。
3. 未修改 GitHub 500 MB 打包上限，也未执行远程 `git push`；本轮仅做本地分支提交闭环。
