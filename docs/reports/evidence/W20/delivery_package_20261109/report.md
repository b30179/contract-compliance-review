# W20 交付包清单与隐私筛查（2026-11-09）

本轮包内有效载荷 192 份、1,089,176 字节，清单汇总 SHA256 为 `ee7de273ab93e95e92b68def93c7b53c95414e7ba9847b866b2d269de7e37643`。ZIP 文件 SHA256 为 `e7981b6c89c7e74191782befb9f8f805f45542b4dd7e870e2aaeb4827dc6daa2`。清单按相对路径排序后对规范化条目整体计算哈希，清单自身单独存放。ZIP 时间戳固定，使用同一输入再次成包得到相同 ZIP 字节。

候选 218 份，其中跳过 26 份。目录及 ZIP 的 `--verify` 都复算到同一清单，篡改夹具被拒绝。产物在 `.runtime/delivery/` 的新标签目录。

## 交付覆盖

隐私筛查后缺少的任务书必选角色为 manual-docx、manual-pdf、manuscript-summary、proposal-docx、proposal-pdf、readme。开题和说明书 DOCX／PDF、README 以及合稿说明的候选原件未进入包。运行手册、env.example、通过筛查的问答预案与视频脚本和数值证据随包交付。角色覆盖与完整性验证分开记录。

扫描文件名、文字、DOCX 组件和作者元数据，以及 PDF 每页文字层与元数据。对含无法逐字检查的嵌入对象、图像和批注的文档保守跳过。证据限已跟踪的指标 JSON 候选，含文本载荷的跳过。跳过记录只保存候选角色、稳定代号、类别及哈希。相同角色有多个候选时，代号按各扩展名源文件名排序。

## 跳过清单

| 候选代号 | 原因类别 |
| --- | --- |
| README.md | known_person_name, labeled_person |
| docs/reports/evidence/W13/e_document_20261107/checks.json | known_person_name |
| docs/reports/evidence/W13/number_check_20261106/checks.json | known_person_name |
| docs/reports/evidence/W13/number_check_initial_20261106/checks.json | known_person_name |
| docs/reports/evidence/W13/number_recheck_20261107/checks.json | known_person_name |
| docs/reports/evidence/W15/c_schema_example_20261108/checks.json | mobile_phone |
| docs/reports/evidence/W16/delivery_walkthrough_20261108/checks.json | non_metric_payload, personal_home_path |
| docs/reports/evidence/W19/delivery_walkthrough_20261109/checks.json | personal_home_path |
| docs/reports/evidence/W19/delivery_walkthrough_retry_20261109/checks.json | non_metric_payload, personal_home_path |
| docs/reports/evidence/W19/exemption_spec_20261109/checks.json | mobile_phone |
| docs/reports/evidence/W19/recall_corpus_20261109/checks.json | non_metric_payload |
| docs/reports/evidence/W20/absolute_exemption_spec_20261109/metrics.json | non_metric_payload |
| docs/reports/evidence/W9/W10_D1_clean_20261103/checks.json | personal_home_path |
| docs/reports/evidence/W9/W10_completion_20261105/checks.json | personal_home_path |
| docs/reports/evidence/W9/W10_frozen_bench_20261105/checks.json | personal_home_path |
| docs/reports/evidence/W9/W10_frozen_pytest_20261105/checks.json | personal_home_path |
| docs/reports/evidence/W9/W10_latest_bench_20261105/checks.json | personal_home_path |
| docs/reports/evidence/W9/W11_A_scans_20261105/checks.json | personal_home_path |
| 材料/开题/开题报告-01.docx | document_person_metadata, known_person_name, mobile_phone |
| 材料/开题/开题报告-01.pdf | known_person_name, mobile_phone |
| 材料/开题/开题报告-02.docx | document_person_metadata, embedded_object_unscanned |
| 材料/开题/开题报告-02.pdf | image_or_annotation_unscanned |
| 材料/开题/开题报告-03.pdf | document_person_metadata, image_or_annotation_unscanned, mobile_phone |
| 材料/答辩/章节汇总与合稿说明.md | known_person_name |
| 材料/说明书/说明书.docx | document_person_metadata, embedded_object_unscanned, known_person_name, student_or_account_number |
| 材料/说明书/说明书.pdf | image_or_annotation_unscanned, known_person_name, student_or_account_number |

[摘要](checks.json) · [逐项跳过](skips.json) · [验证收据](verify.json)
