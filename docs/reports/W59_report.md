# W59 扫描件在线与离线报告一致性

2026-11-24 ｜ T-09 ｜ 主负责人 Codex ｜ 基线 `382bad6` 加已核对的 W58 工作区改动。

## 实现与范围

将已有在线表格渲染提取到纯 HTML 模块，由工作台与离线 HTML 共用。读取存档中的 `input_ocr_tables` 和 `input_warnings`，保留页码、合并单元格和原有待复核提示。旧存档的纯行列数据仍可渲染，只有识别警告时仅展示提示。OCR 文本按纯文字转义。 [共享表格](../../src/ui/ocr_tables.py) · [离线导出](../../scripts/w28_html_report.py)

产品修改范围为 `src/ui/ocr_tables.py`、`src/ui/workspace.py`、`scripts/w28_html_report.py` 和 `tests/test_w29_html_trace.py`。HTTP 与 CLI 继续走既有导出入口。引用映射缺失时仍保留候选与「未重新解析」提示，CLI 保留退出码 2。专项覆盖脱离网络导出、XSS 字符转义、合并单元格、旧存档以及识别降级提示。 [专项用例](../../tests/test_w29_html_trace.py)

## 同一公开扫描件复验

使用前次核对中的同一输入指纹，源 PDF 第 22、23 页均无文字层。测试通过真实 Chrome 请求上传到本机 FastAPI，运行本机结构 OCR，在隔离 SQLite 保存审查。上传返回 200，回读的 5 个 OCR 字段与提交结果一致。在线与离线的表格逐格比对文本、行跨度及列跨度，警告与存档比对时仅忽略排版空白。 [浏览器收据](evidence/W59/ocr-browser.json) · [同输入前后对照](evidence/W59/ocr-comparison.json)

| 观察 | 修复前 | 修复后 |
| --- | --- | --- |
| 在线报告表格与警告 | 1 张表格，7 条警告 | 1 张 2 行 5 列的表格，7 条警告 |
| 单文件离线 HTML 表格与警告 | 0 张表格，0 条警告 | 同一张表格和 7 条警告，逐格一致 |

Chrome 在断网上下文打开下载文件，`navigator.onLine=false`。再次下载得到相同字节。浏览器验收使用 3 条法规的隔离索引作为审查夹具，未评估检索效果。正式库连接和外部模型调用均为 0，临时应用、PDF、HTML 和隔离数据库均已清理。合并单元格和降级提示通过合成回归覆盖，真实跨页合并表格仍待样本复验。 [实测收据](evidence/W59/ocr-browser.json)

## 回归

| 核对 | 改动前 | 改动后 |
| --- | --- | --- |
| 组合 pytest | 1554 passed / 302 subtests / 0 failed，473.78 秒 | 1556 passed / 302 subtests / 0 failed，479.49 秒 |
| 导出专项 | 已复现离线缺表格与警告 | 29 passed / 0 subtests / 0 failed，40.17 秒 |
| W27 规则准入 | `strict_admission PASS` | `strict_admission PASS`，范围内 6/6、对照误报 0/24 |
| 数字门禁 | 43 项，匹配 41、差异 0、撤回 2 | 同值 |

改动前以已核对源码哈希的 W58 独立复跑为准。改动后使用仓库 venv，在隔离副本执行 `.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py`。 [总收据](evidence/W59/verification.json) · [组合日志](evidence/W59/pytest.log) · [专项日志](evidence/W59/pytest-ocr.log) · [规则门禁](evidence/W59/rule.json) · [数字门禁](evidence/W59/numbers.json)

## 差距清单

- **必须修，已验收**。在线与离线均保留存档中的 OCR 表格和识别提示。 [对照收据](evidence/W59/ocr-comparison.json)
- **建议补验**。真实跨页合并表格与主动降级样本仍待现场复验。 [验收范围](evidence/W59/ocr-browser.json)
- **无需重做**。引用映射降级、离线资源限制和导出权限已纳入专项回归。 [专项日志](evidence/W59/pytest-ocr.log)
