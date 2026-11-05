# W12 F：公开披露官方合同扫描件上的 OCR 实测

生成时间：2026-11-05　｜　对应提交：本目录 `docs/reports/evidence/W12/W12_F_realscan_20261105/`

## 一、本项解决什么

答辩与开题材料里长期存在一个缺口：**正文真实扫描件上的 OCR 准确率没有实测数据**，此前只有「文字层 PDF 渲染成图」的合成退化图指标。本项补的是这条缺口的**真实那一半**，但在口径上严格区分「公开披露的官方合同扫描件」与「真实业务合同」。

## 二、样本

| 文件 | 合同 | 页数 | 来源 |
|---|---|---|---|
| `futian-social.pdf` | 深圳市福田区福田街道社会事务工作购买服务项目服务合同（2021）深福田合第435号 | 5 | https://www.szft.gov.cn/bmxx/qftjdbsc/tzgg/post_9039847.html |
| `baqis-microscope.pdf` | 北京量子信息科学研究院 科研仪器设备扫描电子显微镜 政府采购合同 HCZB2023-028 | 24 | https://www.baqis.ac.cn/upload/file/20230321/8377a5c8f4734a4bb00eff91050a54dd.pdf |

共 29 页，**每页 PDF 文字层均为 0 字**（用 PyMuPDF 逐页 `get_text()` 核过），是真正的图像页。两份均为政府或科研机构官网公示的已签合同，来源 URL 与 SHA256 记录在 `data/scanned/W11_public_contracts_20261105/manifest.json`。

**原件只保存在本机**（`data/scanned/` 被 `.gitignore` 排除）：第三方附件的开放再分发权未确认，仓库里只有摘要、SHA256 与本报告的数字，不含任何合同正文。

## 三、方法

- 渲染：PyMuPDF 按 200 DPI 把图像页重渲染为位图。
- OCR：**产品同链路** —— `src/data_loader/ocr_worker.py` 的结构路（`make_engine("structure", ...)` → `start_table_warmup` → `engine.predict` → `structure_result`），与线上跑的是同一套代码，不是另写的评测脚本。
- 指标：直接引用仓库既有实现 `scripts/w7_ocr_benchmark.py::cer_metrics`。
  - `cer` = 去空白后的原始字符错误率；
  - `alnum_cer` = 只保留中英文数字后的字符错误率。
- 参考文本：对渲染图做逐字视觉转写得到。
- 评测区：只覆盖印刷体正文。**手写签名、手写日期、印章文字、空白下划线填写栏不计入评测区**。

## 四、结果

### 4.1 全量跑（29 页）

| 指标 | 值 |
|---|---|
| 页数 | 29 |
| 崩溃页数 | **0** |
| 单页耗时 | 8.322 ~ 21.621 秒 |
| 耗时合计 | 413.8 秒 |
| `structure_lost` 页数 | 0 |
| 检出表格数 | 2 |

### 4.2 有参考文本的 10 页

| 页 | 参考字数 | 识别字数 | CER | alnum CER | 耗时 |
|---|---|---|---|---|---|
| futian-social_p01 | 472 | 472 | 0.000% | 0.000% | 12.58s |
| futian-social_p02 | 601 | 600 | 0.333% | 0.187% | 12.18s |
| futian-social_p03 | 534 | 533 | 0.749% | 0.832% | 12.00s |
| futian-social_p04 | 616 | 616 | 0.162% | 0.177% | 14.97s |
| futian-social_p05 | 82 | 84 | 2.439% | 1.471% | 10.43s |
| baqis-microscope_p01 | 86 | 80 | 6.977% | 6.329% | 10.15s |
| baqis-microscope_p04 | 620 | 621 | 3.064% | 0.581% | 11.72s |
| baqis-microscope_p12 | 852 | 852 | 0.117% | 0.128% | 17.79s |
| baqis-microscope_p20 | 447 | 447 | 0.447% | 0.249% | 12.08s |
| baqis-microscope_p24 | 778 | 777 | 0.514% | 0.284% | 14.74s |
| **宏平均** | 5088 | 5082 | **1.480%** | **1.024%** | — |

`baqis-microscope_p01` 是合同封面页，手写签署日期被识别为「7V.」，故该页数字偏高；`baqis-microscope_p04` 的多币种金额栏为印刷体下划线填写栏，其中印刷标签（「美元（大写）」等）计入评测区、下划线留白不计入。

### 4.3 典型识别错误

- 「科研**位**器设备」→「科研仪器设备」
- 「优先**文**支配地位」→「优先支配地位」
- 「4**.**180**.**000**.**00」→「4,180,000.00」
- 「透**漏**」误作「透露」

## 五、口径与限制（这一段必须一起引用）

1. **不得表述为「真实扫描件准确率」**。可表述为「公开披露官方合同扫描件上的 OCR 实测（10 页，参考为视觉转写，非人工金标准）」。
2. 参考文本由视觉模型逐字转写得到，**不是人工金标准**；人工复核页数仍为 0（`data/scanned/W11_public_contracts_20261105/manifest.json` 中 `human_annotated_pages: 0`）。
3. 样本是公开披露的官方合同，不能代表企业真实业务合同；「真实业务合同」这一档**仍然没有数据**。
4. 样本量小（2 份 29 页，10 页有参考），该数字只能作为单点观测，不构成统计意义上的准确率结论。
5. 两份原件的开放再分发权未确认，**原件与逐页正文不进 Git**，仓库内只有本报告与 `cer_metrics.json` / `run_summary.json` 两个数字文件。
6. 评测只覆盖印刷体正文；手写签名、手写日期、印章文字与空白填写栏不计入。

## 六、证据

- `docs/reports/evidence/W12/W12_F_realscan_20261105/cer_metrics.json` —— 逐页 CER 数字与口径字段（无正文）
- `docs/reports/evidence/W12/W12_F_realscan_20261105/run_summary.json` —— 29 页全量跑统计
- 本机：`D:\Yuki\logs\w12_scan\hypotheses_29.json`（29 页逐页识别正文）、`D:\Yuki\logs\w12_scan\cer.json`（含正文版指标）、`D:\Yuki\scripts\_w12_realscan_eval.py`、`D:\Yuki\scripts\_w12_realscan_cer.py`
- 来源与许可：`data/scanned/W11_public_contracts_20261105/manifest.json`、`docs/reports/W11_A_公开扫描语料.md`
