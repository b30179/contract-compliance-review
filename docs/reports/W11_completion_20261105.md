# W11 交付报告（2026-11-05）

按任务A→B→C→D→E执行；A/B/C/D各独立提交，C另有一次补齐实质格式条款的独立提交，最后E归档，因此共六个提交。未改写历史、未push。作者/提交者均b30179 <2394252752@qq.com>。本报告不宣布项目全部验收通过。

## 提交与实际完成范围

| 提交 | 标题 |
| --- | --- |
| 2b56f4d | W11 A: 采集公开合同扫描影像并区分许可与标注来源 |
| e3b77ae | W11 B: 给出D02通用次数守恒反例与条件证明 |
| d499922 | W11 C: 建立24组受控修订定位评测并保留人工复核缺口 |
| a9cc3dd | W11 D: 实测CPU并发资源并保留回放类型遗漏失败证据 |
| ec157c5 | W11 C 补充: 补齐四组实质格式条款并保留原始评测 |
| 本提交（git log -1定位） | W11 E: 归档说明书素材、数字核验与最终回归 |

- A：2份官方公示合同影像、29页，逐页pypdf/MuPDF无文字层；清单/来源/许可/SHA与AI页标注已交付。独立交易验真0、开放再分发许可确认0、人工页标注0；PDF原件和含签字预览不入Git/bundle。
- B：结论**已给反例**。16组数学族中12组次数不守恒，参数化/控制用例及条件双射证明均固化。守卫未修改，绿色反例测试不等于通用性质成立。
- C：最终28组/30编辑，含实质格式条款4组；人审0。行级TP55/FP1/FN1，precision/recall均98.2142857%；FPR=0.00004068017248393133，严格事件召回25/30=83.3333333%。仍有1组行位置、3组严格边界差异。原24组与旧结果不覆盖。
- D：18尝试中15成功/3个429；成功结果12字段180/180一致。单服务最多1审查，多隔离实例N=1/2/4各两轮不是产品全局并发承诺。Windows生命周期工作集峰值486875136字节、采样线程最大12、无RSS或进程线程硬上限。附加单步回放11/12字段一致，报告采购类型丢失，**探针exit1**，未标通过；多GPU未验证。
- E：`W11_说明书素材包.md`、长格式可重画CSV、Mermaid顺序流程与证据索引；113指标、9来源文件，源SHA/JSON pointer/准确行号/数值/格式/CSV/文档逐项核验无错。不改产品代码。

专题报告：`W11_A_公开扫描语料.md`、`W11_D02_次数守恒.md`、`W11_C_版本对比评测.md`与`W11_C_格式条款补齐.md`、`W11_D_CPU并发与资源边界.md`。这些报告保留完整方法、反例和局限。

## 命令、输出与完整回归

全部Python命令使用`.venv/Scripts/python.exe -B`；测试用`-m pytest`。各专题目录的commands/checks/pytest/run/evaluate JSON或TXT记录实际命令和输出；Markdown及C/D/E控制台文本为LF。A/B四份已归档的Windows控制台原字节含CRLF，原件不改；E的text_lf目录另给LF副本及newline_provenance.json，不改任何数值。

```text
630 passed, 261 subtests passed in 210.85s (0:03:30)
exit_code=0
source_hashes_unchanged=true
```

命令：`.venv/Scripts/python.exe -B -m pytest -q --tb=short --durations=5`。
完整输出：`evidence/W9/W11_final_full_20261105/pytest.txt`；SHA256 `c0bd156dfbbd7c6892f89dbd77cbdfd7eb0a2d369850eb1c5e1381e62716c2a8`。pytest_result.json保存完整源码哈希清单；本次是在ec157c5加E待提交脚本/测试的冻结工作树上运行，随后E提交相同源码，不冒称只测试了ec157c5已跟踪文件。相对W10的584/257基线增加46项测试和4项子测试，未减少原有计数。

中间完整回归628/261/0（248.85秒）在C补齐期间源码哈希变化，保留在W11_full_20261105，但不绑定最终交付；素材核验器明确拒绝这种哈希变化的回执。此前预检拼错requirements_w4.txt，在pytest启动前失败，已改用实际requirements.txt/requirements-ocr.txt，记录在该目录preflight_note.json。

C补测首次因合法重复原句不能作唯一锚点而拒绝生成，第二次生成成功后CLI相对路径归档失败；已分别使用唯一前缀锚点和resolve修正。没有删合法重复、没有改指标、产品或门槛；详见W11_C_standard_terms_20261105/generation_and_attempts.json。

## 历史14变体原生bench（本轮未重跑）

原始来源：`evidence/W9/W10_latest_bench_20261105/degraded_scan.json`，冻结源码cd7a4d8。57个相关源码/配置的字节或仅LF/CRLF转换均匹配历史SHA，无逻辑变化（historical_bench_compatibility.json）。raw CER为百分数；保留标点、忽略空白，不是真实扫描准确率。保留W10的rot2_dsk≤8%更严格口径，不按W11较松文案放宽。

| 变体 | raw CER%（原始精度） | image_sha256前12位 |
| --- | ---: | --- |
| clean200 | 3.8922155688622753 | 38f0d3c1f831 |
| gray | 3.8922155688622753 | afdeecaf7442 |
| jpeg30 | 6.586826347305389 | 652a7d266ed2 |
| noise05 | 4.940119760479042 | f8674738f392 |
| noise10 | 5.389221556886228 | 6a96aba52be6 |
| rot1 | 1.1976047904191616 | 593b368c32f2 |
| rot2 | 4.041916167664671 | d8d066b26264 |
| rot2_dskx | 4.041916167664671 | 4c50eee864fb |
| rot2_dsk | 2.245508982035928 | 70c52caf4c3f |
| phone | 3.143712574850299 | 67eb53f38863 |
| phone_dsk | 3.143712574850299 | 833cab0c5763 |
| persp | 4.191616766467066 | e9b44877ec7b |
| persp_phone | 3.44311377245509 | 06979222cbd9 |
| shadow | 4.191616766467066 | ce67f629e01d |

基础ready54.250秒、表格追加18.672秒、完整ready72.922秒、外层等待73.671秒来自同一历史JSON；未清OS缓存。单页OCR最慢31.717666秒，不能把冷启动和单页时间混合成同一个SLA。素材CSV使用未四舍五入值和来源定位，可重画。

## 未达标与未验证事项

1. 公开签章影像不等于独立验真交易；两来源开放再分发许可未确认。真实扫描CER、人类转写和页标注尚缺，未执行或伪造打印/手签/扫描。
2. 用户明确暂无人工版本标注。28组独立编辑台账仍由AI/程序构造，人审0；不把它改名为人工金标准。
3. D02当前覆盖守卫不能证明通用次数守恒或区域内至多一次；反例已交付，未改守卫策略。
4. C仍有1组行定位和3组严格边界差异；相邻原子编辑被合并、重复标签存在对齐歧义，不因总体数字提高就删除失败。
5. D附加回放report_result差异：“类型：采购”变成“类型：其他”。STATE_ONLY_KEYS未保留type，后续应修复并以该公开合同回归；本轮不修改W10产品实现，exit1原样归档。
6. 多GPU未验证，无RSS或整个进程线程硬上限证明；采样请求100ms，实际最大间隔8.187秒，线程/commit峰值可能漏采。这里只测CPU规则链及受控实例，不代表OCR/索引worker压力、HTTP吞吐、长期稳态、OOM或多卡显存/通信。

## 保护路径、原件与交付

本轮未访问/重建生产`data/indexes/laws-chroma`，没有改两个w4隔离根、主venv、既有模型、既有业务记录、门槛、既有测试、tables四键/结构路/Rapid/stage口径；未新增依赖、Docker产物、remote或系统配置。`src/`及两requirements相对053d9b8为空diff；本轮只新增W11测试和研究脚本。没有读取或提交docs/plans内容。A只向新data/scanned子目录落原件，未写data/raw。

D与两次完整回归分别记录Python审计1/18/18进程，拒绝均0；审计覆盖Python事件，不作完整原生I/O保证。D只在验证快照新副本查询；源树前后SHA均f6e59ff612a312ec8980c4457b0f7aef54268c927c20dacbbee8b335af2818cc（7文件409526302字节），副本和新增审查夹具已清理。最终回归仅使用新夹具和批准的只读模型/验证源。

官方定版DOCX SHA256：7bb8c3284639f5929b37c59e0fac27c9dda349151b2f82bf0b34919ab8d58930；原始TASKS_Codex.md：84c8765f41e859695b529b549c42f2e526642740030189d3cbaca93aa99e3df6；W11开工文本：047397c4d34a0ac9e8cf99d57fa52cb010905d429d0b55f63049dfbd8a47525b。已整份阅读后执行，六环节章节映射不改写官方五个编号。

交付方式为`git bundle create <新bundle路径> 053d9b8..HEAD`，随后`git bundle verify`；增量bundle要求接收仓库已有053d9b8祖先。实际路径、SHA与验证输出在最终回复及新`.runtime/delivery/`回执，bundle不入自身提交。原扫描PDF因许可边界仅本机保存，不放bundle。仓库remote为空，没有push。

## 新增文件与行数

清单包含全部本轮新增入Git文件及六份本机扫描输出；临时下载/截图缓存不作为交付文件。PDF为二进制，行数记“二进制”。自引用清单不记录自身SHA，逐项行数/字节可直接检查；机器清单为`evidence/W9/W11_E_materials_20261105/new_files.json`。

| 新增路径 | 行数 | 交付 |
| --- | ---: | --- |
| data/eval/w11_scan_sources.json | 469 | Git |
| data/eval/w11_version_human_review.csv | 27 | Git |
| data/eval/w11_version_human_review_complete.csv | 31 | Git |
| data/eval/w11_version_pairs.json | 795 | Git |
| data/eval/w11_version_pairs_complete.json | 922 | Git |
| data/scanned/W11_public_contracts_20261105/baqis-microscope.annotations.json | 342 | 仅本机ignored |
| data/scanned/W11_public_contracts_20261105/baqis-microscope.pdf | 二进制 | 仅本机ignored |
| data/scanned/W11_public_contracts_20261105/futian-social.annotations.json | 90 | 仅本机ignored |
| data/scanned/W11_public_contracts_20261105/futian-social.pdf | 二进制 | 仅本机ignored |
| data/scanned/W11_public_contracts_20261105/manifest.json | 371 | 仅本机ignored |
| data/scanned/W11_public_contracts_20261105/rights_review.json | 17 | 仅本机ignored |
| docs/reports/W11_A_公开扫描语料.md | 28 | Git |
| docs/reports/W11_C_格式条款补齐.md | 27 | Git |
| docs/reports/W11_C_版本对比评测.md | 51 | Git |
| docs/reports/W11_D02_次数守恒.md | 42 | Git |
| docs/reports/W11_D_CPU并发与资源边界.md | 63 | Git |
| docs/reports/W11_completion_20261105.md | 212 | Git |
| docs/reports/W11_plan.md | 32 | Git |
| docs/reports/W11_说明书素材包.md | 132 | Git |
| docs/reports/evidence/W9/W11_A_scans_20261105/build.txt | 1 | Git |
| docs/reports/evidence/W9/W11_A_scans_20261105/checks.json | 14 | Git |
| docs/reports/evidence/W9/W11_A_scans_20261105/pytest.txt | 2 | Git |
| docs/reports/evidence/W9/W11_A_scans_20261105/pytest_result.json | 7 | Git |
| docs/reports/evidence/W9/W11_A_scans_20261105/research_curl_sources.json | 53 | Git |
| docs/reports/evidence/W9/W11_A_scans_20261105/research_sources.json | 218 | Git |
| docs/reports/evidence/W9/W11_A_scans_20261105/rights_review.json | 17 | Git |
| docs/reports/evidence/W9/W11_A_scans_20261105/scan_manifest.json | 371 | Git |
| docs/reports/evidence/W9/W11_B_D02_20261105/checks.json | 23 | Git |
| docs/reports/evidence/W9/W11_B_D02_20261105/counterexamples.json | 268 | Git |
| docs/reports/evidence/W9/W11_B_D02_20261105/proof.txt | 1 | Git |
| docs/reports/evidence/W9/W11_B_D02_20261105/pytest.txt | 2 | Git |
| docs/reports/evidence/W9/W11_C_standard_terms_20261105/commands.json | 27 | Git |
| docs/reports/evidence/W9/W11_C_standard_terms_20261105/evaluate.txt | 1 | Git |
| docs/reports/evidence/W9/W11_C_standard_terms_20261105/evaluation.json | 1838 | Git |
| docs/reports/evidence/W9/W11_C_standard_terms_20261105/failures_and_cases.csv | 29 | Git |
| docs/reports/evidence/W9/W11_C_standard_terms_20261105/generation_and_attempts.json | 32 | Git |
| docs/reports/evidence/W9/W11_C_standard_terms_20261105/pytest.txt | 2 | Git |
| docs/reports/evidence/W9/W11_C_version_diff_20261105/checks.json | 16 | Git |
| docs/reports/evidence/W9/W11_C_version_diff_20261105/evaluate.txt | 1 | Git |
| docs/reports/evidence/W9/W11_C_version_diff_20261105/evaluation.json | 1586 | Git |
| docs/reports/evidence/W9/W11_C_version_diff_20261105/failures_and_cases.csv | 25 | Git |
| docs/reports/evidence/W9/W11_C_version_diff_20261105/generate.txt | 1 | Git |
| docs/reports/evidence/W9/W11_C_version_diff_20261105/pytest.txt | 2 | Git |
| docs/reports/evidence/W9/W11_C_version_diff_20261105/pytest_result.json | 14 | Git |
| docs/reports/evidence/W9/W11_D_CPU_20261105/analysis.json | 17 | Git |
| docs/reports/evidence/W9/W11_D_CPU_20261105/audit/14088.json | 10 | Git |
| docs/reports/evidence/W9/W11_D_CPU_20261105/baseline_rule.json | 6938 | Git |
| docs/reports/evidence/W9/W11_D_CPU_20261105/checks.json | 11 | Git |
| docs/reports/evidence/W9/W11_D_CPU_20261105/command.json | 12 | Git |
| docs/reports/evidence/W9/W11_D_CPU_20261105/cpu_validation.json | 4635 | Git |
| docs/reports/evidence/W9/W11_D_CPU_20261105/pytest.txt | 2 | Git |
| docs/reports/evidence/W9/W11_D_CPU_20261105/pytest_result.json | 13 | Git |
| docs/reports/evidence/W9/W11_D_CPU_20261105/resource_samples.json | 974 | Git |
| docs/reports/evidence/W9/W11_D_CPU_20261105/run.txt | 276 | Git |
| docs/reports/evidence/W9/W11_D_CPU_20261105/stepwise_replay.json | 735 | Git |
| docs/reports/evidence/W9/W11_E_materials_20261105/baseline_pytest.json | 10 | Git |
| docs/reports/evidence/W9/W11_E_materials_20261105/build.txt | 8 | Git |
| docs/reports/evidence/W9/W11_E_materials_20261105/command.json | 11 | Git |
| docs/reports/evidence/W9/W11_E_materials_20261105/delivery_checks.json | 59 | Git |
| docs/reports/evidence/W9/W11_E_materials_20261105/historical_bench_compatibility.json | 487 | Git |
| docs/reports/evidence/W9/W11_E_materials_20261105/metric_registry.json | 1363 | Git |
| docs/reports/evidence/W9/W11_E_materials_20261105/new_files.json | 752 | Git |
| docs/reports/evidence/W9/W11_E_materials_20261105/newline_provenance.json | 37 | Git |
| docs/reports/evidence/W9/W11_E_materials_20261105/numeric_facts.csv | 114 | Git |
| docs/reports/evidence/W9/W11_E_materials_20261105/text_lf/A_build.txt | 1 | Git |
| docs/reports/evidence/W9/W11_E_materials_20261105/text_lf/A_pytest.txt | 2 | Git |
| docs/reports/evidence/W9/W11_E_materials_20261105/text_lf/B_proof.txt | 1 | Git |
| docs/reports/evidence/W9/W11_E_materials_20261105/text_lf/B_pytest.txt | 2 | Git |
| docs/reports/evidence/W9/W11_E_materials_20261105/verification.json | 8 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/audit/12504.json | 10 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/audit/17968.json | 10 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/audit/18052.json | 10 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/audit/19244.json | 10 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/audit/24528.json | 10 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/audit/24628.json | 10 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/audit/25808.json | 10 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/audit/25896.json | 10 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/audit/26360.json | 10 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/audit/27432.json | 10 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/audit/28996.json | 10 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/audit/30628.json | 10 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/audit/30936.json | 10 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/audit/31544.json | 10 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/audit/32172.json | 10 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/audit/35544.json | 10 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/audit/36300.json | 10 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/audit/3712.json | 10 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/execution.json | 13 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/pytest.txt | 15 | Git |
| docs/reports/evidence/W9/W11_final_full_20261105/pytest_result.json | 200 | Git |
| docs/reports/evidence/W9/W11_full_20261105/audit/14264.json | 10 | Git |
| docs/reports/evidence/W9/W11_full_20261105/audit/15468.json | 10 | Git |
| docs/reports/evidence/W9/W11_full_20261105/audit/21780.json | 10 | Git |
| docs/reports/evidence/W9/W11_full_20261105/audit/21792.json | 10 | Git |
| docs/reports/evidence/W9/W11_full_20261105/audit/23420.json | 10 | Git |
| docs/reports/evidence/W9/W11_full_20261105/audit/23760.json | 10 | Git |
| docs/reports/evidence/W9/W11_full_20261105/audit/25080.json | 10 | Git |
| docs/reports/evidence/W9/W11_full_20261105/audit/25564.json | 10 | Git |
| docs/reports/evidence/W9/W11_full_20261105/audit/29928.json | 10 | Git |
| docs/reports/evidence/W9/W11_full_20261105/audit/30476.json | 10 | Git |
| docs/reports/evidence/W9/W11_full_20261105/audit/32084.json | 10 | Git |
| docs/reports/evidence/W9/W11_full_20261105/audit/32332.json | 10 | Git |
| docs/reports/evidence/W9/W11_full_20261105/audit/32788.json | 10 | Git |
| docs/reports/evidence/W9/W11_full_20261105/audit/34736.json | 10 | Git |
| docs/reports/evidence/W9/W11_full_20261105/audit/34840.json | 10 | Git |
| docs/reports/evidence/W9/W11_full_20261105/audit/35956.json | 10 | Git |
| docs/reports/evidence/W9/W11_full_20261105/audit/8436.json | 10 | Git |
| docs/reports/evidence/W9/W11_full_20261105/audit/916.json | 10 | Git |
| docs/reports/evidence/W9/W11_full_20261105/preflight_note.json | 12 | Git |
| docs/reports/evidence/W9/W11_full_20261105/pytest.txt | 15 | Git |
| docs/reports/evidence/W9/W11_full_20261105/pytest_result.json | 198 | Git |
| scripts/w11_cpu_validation.py | 261 | Git |
| scripts/w11_d02_proof.py | 37 | Git |
| scripts/w11_eval_version_diff.py | 60 | Git |
| scripts/w11_extend_standard_terms.py | 68 | Git |
| scripts/w11_make_version_pairs.py | 91 | Git |
| scripts/w11_materials.py | 299 | Git |
| scripts/w11_scan_corpus.py | 100 | Git |
| tests/test_w11_cpu_evidence.py | 40 | Git |
| tests/test_w11_d02_counts.py | 43 | Git |
| tests/test_w11_material_numbers.py | 52 | Git |
| tests/test_w11_scan_provenance.py | 26 | Git |
| tests/test_w11_standard_terms.py | 23 | Git |
| tests/test_w11_version_evaluation.py | 25 | Git |
