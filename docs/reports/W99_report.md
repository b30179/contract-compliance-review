# W99 · 云端当次确认与 Word 改写批注定位

2026-12-01，Codex 主负责，接续 T-09。检查基于 `8a80b99` 及开工时已有的 W98 工作区。开工前同口径实测为 `1733 passed / 305 subtests / 0 failed`，用时 1128.18 秒，原始输出位于本机临时目录 `C:/Users/MrMW/AppData/Local/Temp/codex-antigravity-full-po278n09/full.log`。

## 改动

- `src/api/workspace.py` 对七个云端生成接口逐次检查 JSON 布尔字段 `confirmed_cloud`。缺少确认、提交非真布尔值的请求返回 HTTP 422 和 `cloud_confirmation_required`，在调用业务服务前终止。确认后的请求继续执行原有权限和业务检查。`src/ui/batch_review.py` 的合同包冲突核对会在通过页面确认后提交该字段。API 参数与错误码已写入 `docs/runtime.md`。
- `src/services/docx_export.py` 让改写建议批注使用在线预览和修订二稿现有的定位计划。唯一可定位的建议挂到原条款。重复段落、表格或复杂结构、多建议竞争同一段、无法定位以及新增补充建议进入文末待核对区，附保留的建议和定位原因。
- `tests/test_w99_cloud_confirmation_and_word_anchors.py` 增加七条路由的逐次确认回归，以及 DOCX 原文和批注锚点对照。`tests/test_w81_docx_revised_and_diff_llm.py`、`tests/test_w82_qa_batch_conflict_obligation_llm.py`、`tests/test_w84_rag_drafting_portfolio.py`、`tests/test_w85_t11_chunking_negotiation_ledger.py` 按新请求格式继续验证原有服务和归属检查。对应的 `scripts/w81_live_acceptance.py`、`scripts/w82_live_acceptance.py`、`scripts/w84_live_acceptance.py`、`scripts/w85_live_acceptance.py` 同步确认参数及浏览器操作，并通过 Python 语法检查。

## 验证收据

| 检查 | 命令与结果 | 收据 |
|---|---|---|
| 全量组合回归 | `.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider tests docs/reports/evidence/W34/verification.py`。本轮 `1735 passed / 305 subtests / 0 failed`，用时 751.97 秒，退出 0。较开工前增加两项回归，失败数为 0。 | [pytest.txt](evidence/W99/pytest.txt) |
| 专项回归 | `.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider tests/test_w99_cloud_confirmation_and_word_anchors.py tests/test_w81_docx_revised_and_diff_llm.py tests/test_w82_qa_batch_conflict_obligation_llm.py tests/test_w84_rag_drafting_portfolio.py tests/test_w85_t11_chunking_negotiation_ledger.py tests/test_w86_redline_calendar_batch_observability.py tests/test_w94_w95_source_and_documents.py tests/test_w98_sse_cloud_confirm_and_packager.py`。`43 passed / 0 subtests / 0 failed`，129.95 秒，退出 0。 | [targeted.txt](evidence/W99/targeted.txt) |
| Edge 合同包 | 使用仓库 venv 运行本地 Playwright 探针，上传两份合成 DOCX 并完成真实离线审查。未勾选时发送次数为 0，更换立场清除确认，勾选后 HTTP 200 且本地替身调用 1 次。重复点击重新拦截，页面错误 0，服务退出并清理夹具。 | [browser.json](evidence/W99/browser.json) |
| 规则门禁 | `.venv/Scripts/python.exe -B scripts/w22_rule_gate.py --out docs/reports/evidence/W99/rule.json`。`strict_admission PASS`，范围内漏报为 0，对照组误报为 0，退出 0。 | [rule.json](evidence/W99/rule.json) |
| 数字门禁 | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --format json`。41 项匹配、0 项不一致、2 项撤回，退出 0。 | [numbers.json](evidence/W99/numbers.json) |

## 验收范围

验证用合成文档、隔离数据库和本地云服务替身。Edge 探针记录外部请求、真实模型调用和正式库连接均为 0。GitHub 打包清单的已知缺口留到交付阶段。
