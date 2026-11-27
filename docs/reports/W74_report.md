# W74 交付打包依赖补全、UI 细节优化与外部全功能测试数据包

2026-11-27，主负责人 Codex。开工 HEAD `c86b1ee`，以 W73 验收基线（1588 passed / 305 subtests / 0 failed）为起点，解决交付打包运行依赖缺失、工作台图表与归档提示文案细节问题，并在项目外建立全功能测试数据包完成隔离端到端实测。

## 一、改了什么

1. **交付打包脚本（`scripts/package_release.py`）——修复 W67 P1-01**
   - 在 `RUNTIME_FILES` 中补齐 `school` 与 `defense` 目标缺失的根目录启动/依赖文件（`README.md`、`requirements.txt`、`requirements-ocr.txt`、`start.bat`、`一键启动.cmd`、`env.example`）、`docs/runtime.md`、`docs/deployment.md`、UI 样式与字体资源（`docs/design/components/`）、证据基线（W29/W36/W19/W22）及 17 个运行时/启停脚本。
   - 在 `github` 目标补齐 `env.example`、`一键启动.cmd`、`requirements-ocr.txt`。
   - 保持 5 份协作脚手架文件（`AGENTS.md`、`PROJECT.md`、`TASKS.md`、`DECISIONS.md`、`口径快照.md`）在排除清单内。
2. **工作台界面文案与图表（`src/ui/workspace.py`）——修复 W67 P3-01 与 W68 F5**
   - `chart_html()`：副标题读取并展示 `measurement_unit`；当数据项携带整型的 `review_count` 时，在数值标签中同框并列显示 `{value} 份合同 / {review_count} 次审查`。
   - 合同归档复选框（`confirm_delete`）：文案改为「确认归档。原文件、历史审查与已有通知记录保留，未完成事项停止生成新提醒。」明确区分保留历史通知与停止生成新提醒。
3. **新增回归测试（`tests/test_w74_delivery_and_ui_polish.py`）**
   - 新增 4 项单元测试：验证 `school`/`defense` 打包包含运行依赖且排除协作脚手架、解包目录子进程可真实导入 `src.ui.layout` / `scripts.preflight_env` / `scripts.launch_project`、验证 `chart_html` 双指标输出、验证归档复选框文案。

## 二、外部全功能测试数据包与隔离实测

在工作区外构建 `D:\Yuki\毕设工作区\测试数据包\`（不入库、不含第三方 PDF 进仓库），包含 5 类样本、[`README-测试指南.md`](file:///D:/Yuki/毕设工作区/测试数据包/README-测试指南.md) 与 [`实测结果报告-20261127.md`](file:///D:/Yuki/毕设工作区/测试数据包/实测结果报告-20261127.md)：

- **规则与 13 类场景**（`01-规则与13类场景合同/`）：1 组同内容 `.txt/.docx/.pdf` 在 `/api/review`（`mode="rule_based"`）下均 HTTP 200 并命中全部 5 条规则（风险分 80）；13 类合同文本 + 3 份公开示范文本参考。
- **版本对比配对**（`02-版本对比配对/`）：`设备采购合同_v1_初稿.docx` 与 `v2_修订稿.docx` 通过 `POST /api/compare` 返回 HTTP 200，`counts = {'added': 0, 'removed': 0, 'modified': 4, 'unchanged': 1}`。
- **履约日期与提醒**（`03-履约日期与提醒/`）：4 份文本经 `extract_due_date` 均为 `extracted`，通过 `POST /api/obligations` 登记后执行 `POST /api/reminders/run` 返回 HTTP 200（`created_count=4`，无 SMTP 时显式降级站内提醒）。
- **扫描件样本**（`04-扫描件与OCR原页对照/`）：2 份 `< 4.5 MiB` 合成纯图 PDF 与 2 份 `<= 2 MiB` 公开纯图 PDF；在 `prepare=False`（未启动本机 OCR 进程）条件下测试前 3 份，接口均明确返回 `422 document_parse_failed` 拒收未识别的扫描件。
- **批量包与异常边界**（`05-批量包与异常边界/`）：混合 ZIP 经 `review_batch` 实测 `file_count=4, ok_count=2, failed_count=2, total_hit_count=5`；4 份异常边界文件（空文件/损坏 PDF/加密 PDF/不支持后缀 `.xyz`）调 `POST /api/review` 全部返回 4xx（422/415）。

## 三、验证与门禁结果

| 检查项 | 命令原文 | 实测结果 | 耗时/状态 |
|---|---|---|---|
| 定向测试 | `.venv\Scripts\python.exe -B -m pytest -q tests/test_w74_delivery_and_ui_polish.py tests/test_w12_package.py tests/test_w4_domain.py tests/test_w40_auth_ui.py` | 38 passed, 8 subtests, 0 failed | 65.11s / 退出码 0 |
| 全仓组合回归 | `.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py` | 1592 passed, 305 subtests, 0 failed（较 W73 `1588 / 305` 新增 +4） | 458.98s / 退出码 0 |
| 规则准入门禁 | `.venv\Scripts\python.exe -B -X utf8 scripts/w22_rule_gate.py` | `strict_admission PASS`（`in_scope 6/6`, `controls FP=0 TN=24`） | 退出码 0 |
| 数字门禁 | `.venv\Scripts\python.exe -B -X utf8 scripts/w13_verify_numbers.py --format json` | `matches=41, mismatches=0, withdrawn_count=2` | 退出码 0 |
| 打包干跑 | `.venv\Scripts\python.exe -B -X utf8 scripts/package_release.py --target all --dry-run` | `SCHOOL`: 278 文件 / 34.6 MB（达标 <= 200 MB）；`DEFENSE`: 278 文件 / 34.6 MB（达标 <= 500 MB）；`GITHUB`: 5628 文件 / 857.6 MB | 退出码 0 |

## 四、边界与未改动项说明

- `external_requests = 0`、`provider_response_calls = 0`、`formal_db_connections = 0`、`commits_created = 0`。
- `.runtime/tests/w74-*` 临时目录已在收尾清理验证中确认清空（`REMAINING_W74: []`）。
- 已知边界：`GITHUB` 打包方案因仓库内既有 `docs/`（739.5 MB）与 `data/`（114.3 MB）合计 857.6 MB 仍高于其 500 MB 目标上限，属历史存量体积问题，本轮未做存量资产删减。
- 实测报告中独立的 `classify_scenario()`、`GET /api/analytics` 字段读取与开启 OCR 服务进程下的真实扫描件识别未做额外扩展测试：前者因脚本内联取值键差异记为 `None`（`/api/review` 全链路已正常识别 `销售` 场景），后者因未启用 OCR 进程仅实测了显式 `422` 降级拦截。

详细数字与哈希收据见 [W74 验收收据](evidence/W74/verification.json)。
