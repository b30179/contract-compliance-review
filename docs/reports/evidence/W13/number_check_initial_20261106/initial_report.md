# W13 数字复核报告

共 46 项，MATCH 33，MISMATCH 13。核对 W13 指定指标与历史 CER 对照，读取现有证据。
表与端点、Agent 节点及状态字段数字使用 W12 冻结快照。公开扫描件的参考为视觉转写，人工金标准仍待补。

| 指标 | 速查表或说明书数值 | 证据数值 | 结论 | 取证命令 |
| --- | --- | --- | --- | --- |
| W12 E 独立全量复跑 | {"passed": 662, "subtests": 261, "failed": 0, "seconds": 203.22} | {"passed": 662, "subtests": 261, "failed": 0, "seconds": 203.22} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric pytest` |
| 当前 clean200 raw CER | {"cer_pct": "3.8922", "gate": "PASS"} | {"cer_pct": "3.8922", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric cer-clean200` |
| 当前 gray raw CER | {"cer_pct": "3.8922", "gate": "PASS"} | {"cer_pct": "3.8922", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric cer-gray` |
| 当前 jpeg30 raw CER | {"cer_pct": "6.5868", "gate": "PASS"} | {"cer_pct": "6.5868", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric cer-jpeg30` |
| 当前 noise05 raw CER | {"cer_pct": "4.9401", "gate": "PASS"} | {"cer_pct": "4.9401", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric cer-noise05` |
| 当前 noise10 raw CER | {"cer_pct": "5.3892", "gate": "PASS"} | {"cer_pct": "5.3892", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric cer-noise10` |
| 当前 rot1 raw CER | {"cer_pct": "1.1976", "gate": "PASS"} | {"cer_pct": "1.1976", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric cer-rot1` |
| 当前 rot2 raw CER | {"cer_pct": "4.0419", "gate": "PASS"} | {"cer_pct": "4.0419", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric cer-rot2` |
| 当前 rot2_dskx raw CER | {"cer_pct": "4.0419", "gate": "PASS"} | {"cer_pct": "4.0419", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric cer-rot2_dskx` |
| 当前 rot2_dsk raw CER | {"cer_pct": "2.2455", "gate": "PASS"} | {"cer_pct": "2.2455", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric cer-rot2_dsk` |
| 当前 phone raw CER | {"cer_pct": "3.1437", "gate": "PASS"} | {"cer_pct": "3.1437", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric cer-phone` |
| 当前 phone_dsk raw CER | {"cer_pct": "3.1437", "gate": "PASS"} | {"cer_pct": "3.1437", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric cer-phone_dsk` |
| 当前 persp raw CER | {"cer_pct": "4.1916", "gate": "PASS"} | {"cer_pct": "4.1916", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric cer-persp` |
| 当前 persp_phone raw CER | {"cer_pct": "3.4431", "gate": "PASS"} | {"cer_pct": "3.4431", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric cer-persp_phone` |
| 当前 shadow raw CER | {"cer_pct": "4.1916", "gate": "PASS"} | {"cer_pct": "4.1916", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric cer-shadow` |
| 当前不同图像 SHA 数 | 14 | 14 | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric variant-count` |
| 历史 clean200 raw CER | {"cer_pct": "3.8922", "gate": "PASS"} | {"cer_pct": "3.8922", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric history-clean200` |
| 历史 gray raw CER | {"cer_pct": "3.8922", "gate": "PASS"} | {"cer_pct": "3.8922", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric history-gray` |
| 历史 jpeg30 raw CER | {"cer_pct": "6.5868", "gate": "PASS"} | {"cer_pct": "6.5868", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric history-jpeg30` |
| 历史 noise05 raw CER | {"cer_pct": "4.9401", "gate": "PASS"} | {"cer_pct": "4.9401", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric history-noise05` |
| 历史 noise10 raw CER | {"cer_pct": "5.3892", "gate": "PASS"} | {"cer_pct": "5.3892", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric history-noise10` |
| 历史 rot1 raw CER | {"cer_pct": "1.1976", "gate": "PASS"} | {"cer_pct": "1.1976", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric history-rot1` |
| 历史 rot2 raw CER | {"cer_pct": "4.0419", "gate": "PASS"} | {"cer_pct": "4.0419", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric history-rot2` |
| 历史 rot2_dskx raw CER | {"cer_pct": "4.0419", "gate": "PASS"} | {"cer_pct": "4.0419", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric history-rot2_dskx` |
| 历史 rot2_dsk raw CER | {"cer_pct": "4.0419", "gate": "PASS"} | {"cer_pct": "4.0419", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric history-rot2_dsk` |
| 历史 phone raw CER | {"cer_pct": "3.1437", "gate": "PASS"} | {"cer_pct": "3.1437", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric history-phone` |
| 历史 phone_dsk raw CER | {"cer_pct": "3.1437", "gate": "PASS"} | {"cer_pct": "3.1437", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric history-phone_dsk` |
| 历史 persp raw CER | {"cer_pct": "4.1916", "gate": "PASS"} | {"cer_pct": "4.1916", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric history-persp` |
| 历史 persp_phone raw CER | {"cer_pct": "3.4431", "gate": "PASS"} | {"cer_pct": "3.4431", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric history-persp_phone` |
| 历史 shadow raw CER | {"cer_pct": "4.1916", "gate": "PASS"} | {"cer_pct": "4.1916", "gate": "PASS"} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric history-shadow` |
| 公开合同扫描件与参考集 | {"reference": 10, "cer_pct": "1.480", "alnum_pct": "1.024", "pages": 29, "crashed": 0} | {"reference": 10, "cer_pct": "1.480", "alnum_pct": "1.024", "pages": 29, "crashed": 0} | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric real-scan` |
| 跨日复用秒数 | 未列或未取证 | 17.17 | MISMATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric reuse-17` |
| 日期筛选样本法条数 | 23039 | 23039 | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric index-count` |
| 另一轮跨日复用秒数 | 未列或未取证 | 未列或未取证 | MISMATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric reuse-5` |
| 约 9 分 40 秒的全量重建 | 未列或未取证 | [426.276283, 721.067674] | MISMATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric rebuild` |
| 冻结 HTTP 端点统计 | 未列或未取证 | {"workspace": 31, "legacy": 4, "total": 35} | MISMATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric endpoints` |
| 业务表 | 未列或未取证 | 8 | MISMATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric business_tables` |
| 认证表 | 未列或未取证 | 3 | MISMATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric authentication_tables` |
| 总表数 | 未列或未取证 | 11 | MISMATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric total_tables` |
| 表字段 | 未列或未取证 | 88 | MISMATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric table_fields` |
| 归档 Agent 节点 | 未列或未取证 | 6 | MISMATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric agent_nodes` |
| 归档状态字段 | 未列或未取证 | 47 | MISMATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric state_fields` |
| 说明书第 4 章源码端点总数 | 34 | 35 | MISMATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric chapter4-endpoints --chapter4 "D:/ZM/毕设模板与规范/说明书/毕设-说明书-b30179-基于多Agent协作的合同合规审查系统-2026-11-05.docx"` |
| 说明书第 4 章跨日复用秒数 | 17.17 | 17.17 | MATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric chapter4-reuse-17 --chapter4 "D:/ZM/毕设模板与规范/说明书/毕设-说明书-b30179-基于多Agent协作的合同合规审查系统-2026-11-05.docx"` |
| 说明书第 4 章另一轮复用秒数 | 5.75 | 未列或未取证 | MISMATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric chapter4-reuse-5 --chapter4 "D:/ZM/毕设模板与规范/说明书/毕设-说明书-b30179-基于多Agent协作的合同合规审查系统-2026-11-05.docx"` |
| 说明书第 4 章约 9 分 40 秒 | 580 | [426.276283, 721.067674] | MISMATCH | `.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --metric chapter4-rebuild --chapter4 "D:/ZM/毕设模板与规范/说明书/毕设-说明书-b30179-基于多Agent协作的合同合规审查系统-2026-11-05.docx"` |

## 差异

- 跨日复用秒数（docs/reports/W9_答辩数字速查.md）。速查表未列该数值。证据 `docs/reports/evidence/W12/index_build_20261106/crossday_result.json`。
- 另一轮跨日复用秒数（docs/reports/W9_答辩数字速查.md）。指定归档只有 17.17 秒的原始计时，5.75 秒见外部答辩预案，缺同轮原始计时。证据 `docs/reports/evidence/W12/index_build_20261106/crossday_result.json、docs/reports/evidence/W12/index_build_20261106/checks.json`。
- 约 9 分 40 秒的全量重建（docs/reports/W9_答辩数字速查.md）。两次原始耗时分属不同条件，均无法确认所述约 580 秒。证据 `docs/reports/evidence/W12/index_build_20261106/checks.json、docs/reports/evidence/W9/final-audit-v2/index_preparation.json、docs/reports/evidence/W4/round3-20261029/api-latency.json`。
- 冻结 HTTP 端点统计（docs/reports/W9_答辩数字速查.md）。速查表未列该数值。证据 `docs/reports/evidence/W12/doc_assets_20261105/http_endpoints.csv、docs/reports/evidence/W12/doc_assets_20261105/counts.json`。
- 业务表（docs/reports/W9_答辩数字速查.md）。速查表未列该数值。证据 `docs/reports/evidence/W12/doc_assets_20261105/counts.json`。
- 认证表（docs/reports/W9_答辩数字速查.md）。速查表未列该数值。证据 `docs/reports/evidence/W12/doc_assets_20261105/counts.json`。
- 总表数（docs/reports/W9_答辩数字速查.md）。速查表未列该数值。证据 `docs/reports/evidence/W12/doc_assets_20261105/counts.json`。
- 表字段（docs/reports/W9_答辩数字速查.md）。速查表未列该数值。证据 `docs/reports/evidence/W12/doc_assets_20261105/counts.json`。
- 归档 Agent 节点（docs/reports/W9_答辩数字速查.md）。速查表未列该数值。证据 `docs/reports/evidence/W12/doc_assets_20261105/counts.json`。
- 归档状态字段（docs/reports/W9_答辩数字速查.md）。速查表未列该数值。证据 `docs/reports/evidence/W12/doc_assets_20261105/counts.json`。
- 说明书第 4 章源码端点总数（D:/ZM/毕设模板与规范/说明书/毕设-说明书-b30179-基于多Agent协作的合同合规审查系统-2026-11-05.docx:325）。数值不同。证据 `docs/reports/evidence/W12/doc_assets_20261105/http_endpoints.csv、docs/reports/evidence/W12/doc_assets_20261105/counts.json`。
- 说明书第 4 章另一轮复用秒数（D:/ZM/毕设模板与规范/说明书/毕设-说明书-b30179-基于多Agent协作的合同合规审查系统-2026-11-05.docx:305）。指定归档缺 5.75 秒的同轮原始计时。证据 `docs/reports/evidence/W12/index_build_20261106/crossday_result.json、docs/reports/evidence/W12/index_build_20261106/checks.json`。
- 说明书第 4 章约 9 分 40 秒（D:/ZM/毕设模板与规范/说明书/毕设-说明书-b30179-基于多Agent协作的合同合规审查系统-2026-11-05.docx:679）。仅有两个不同条件的归档计时。证据 `docs/reports/evidence/W9/final-audit-v2/index_preparation.json、docs/reports/evidence/W4/round3-20261029/api-latency.json`。
