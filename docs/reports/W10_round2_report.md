# W10 第二轮最终回报

2026-11-03；开工f46a348。源码、测试、requirements冻结于5bfba48f3dc01e18773b313e824ddca0e87ac591，全量与原生bench均在该HEAD执行；经主人确认，最后只追加证据和文档归档，不改源码。以下是逐项证据，不自行宣布项目全部验收通过。

## 1. 每任务提交、作者与正文

作者/提交者均b30179 <2394252752@qq.com>。没有remote，没有push，没有历史改写。五个任务提交如下，另追加本次纯证据/文档归档；精确作者、完整提交正文见evidence/W9/W10_archive_20261103/commits.json。

|任务|hash|标题|
|---|---|---|
|A|a87d574|W10 A: 规范灰度与纠偏对照并统一标题存在字段|
|B|e5ec3ea|W10 B: 按检测几何的签署主体区域验证字段次数|
|C|63e7679|W10 C: 核验全部OCR执行目标并记录D02保留理由|
|D|802a936|W10 D: 钉住PyMuPDF并验证干净造件与只读快照复用|
|E|5bfba48|W10 E: 对齐交付口径并校准文档源码行号|

每条正文都包含问题现象、证据file:line、改法、阶段验收；当时未测的原生CER/全量明确待最终HEAD验证，本报告补齐最终结果。早期定向并未冒充完整验收。

## 2. 逐条任务验收（A→E）

|验收项|本轮实测与处理|判定|
|---|---|---|
|A1 真L灰度、至少13不同SHA、gray CER≤4.5|PNG L保留，14个不同SHA；gray3.8922%|PASS；相同黑白像素不同编码不是独立视觉退化质量证据|
|A2 两控制SHA不同、两者CER≤8|已知+2°/估计−2°；估角控制+2.7°/估计−2.7°；4.0419%/2.2455%|PASS；两个不同输入，不能据此比较纠偏算法优劣|
|A3 正向标题存在字段|当前代码/活动文档/新证据统一heading_present与normalized_heading_present；14/14均true|PASS，按主人批准排除历史原始证据|
|B 区域内计数|实际检测bbox/主体来源；两主体每字段各1、合计五字段各2；14项区域违规均空|PASS，tables四键数据与原有断言保持|
|C D02建议|保留单向覆盖守卫；按任务允许分支给出不改理由和反例，B另证五字段区域次数|已按允许分支交代；通用正文重复守恒仍未修|
|C D04建议|逐实际执行目标核验；wrapper成功不充数；部分失败不挂入，记录失败目标与类型|PASS；6例新测试，多GPU/设备兼容没有冒称验证|
|D1 干净环境|唯一新增主清单PyMuPDF1.27.2.2；独立TEMP venv全量安装、pip check、fitz导入与实际造件exit0|PASS；没有改项目.venv，未声称新环境已配可选Paddle模型|
|D2 现代扫描语料|检索/许可与类型逐项留痕，历史五份SHA重算一致、银行429历史与最终219页接受状态分开|台账验收满足；现代已签样本新增0、仍0，目标缺口未弥补|
|D3 最终HEAD重跑|本轮14变体顶层元信息齐；源码HEAD=5bfba48f3dc01e18773b313e824ddca0e87ac591、source_worktree_changed=false、逐文件SHA一致|PASS，已按主人确认在E后实跑，再纯归档|
|E1 行号|三份文档117处原引用检查，修6处漂移；逐条阅读10个实际定义行；归档新增引用再次核对|PASS，证据W10_E_refs_20261103与本次final_references.json|
|E2 手册/速查|当前23160/Nov3验证集合、本轮未重建；OCR当前基础56.438/完整74.063秒，两处同源；426.276秒明确W9历史|PASS，没有固定9~10分钟或每日秒级保证|

旧字段has_missing_heading本轮改为heading_present；按主人确认，历史原始JSON/日志字节保留并排除搜索验收，仅此一句交代旧名。

D02的具体理由：原守卫对“付款100元”重复两段与几何一段仍返回true，这是已知未修限制；但既有合成DEGRADED_HTML夹具的3份字段是HTML幻觉，实际检测证明两个主体各1份，盲目全局次数相等会拒绝既有几何恢复。HTML没有逐片段区域来源，本轮不能凭它判定哪次合法。证据W10_C_targeted_20261103/D02_decision_probe.json。B的实际签署区域计数不扩大成全文证明。

D04实现和证据：src/data_loader/ocr_tables.py的_share_general_ocr逐目标记录stage；同一对象别名只验一次，wrapper只兼容，保留既有设备OCR；所需目标部分失败即table_error，worker透传审计。tests/test_w10_ocr_targets.py覆盖6类缺口。缺parent保留旧Fake兼容但记录不可用；设备匹配not_verified，不能声称多GPU通过。

## 3. pytest完整尾行与新增测试

```text
574 passed, 257 subtests passed in 192.23s (0:03:12)
```

failed=0，runner exit_code=0；内部192.23秒、外层200.280秒。原始输出docs/reports/evidence/W9/W10_final_pytest_20261103/pytest.txt及同目录checks.json。574=开工应保留的552+本轮22个新例，subtests为257≥239，未改或删除既有测试。

|新增测试文件|新增例数|结果|
|---|---:|---|
|tests/test_w10_bench_variants.py|6|全量通过；定向6 passed /14 subtests|
|tests/test_w10_sig_region.py|6|全量通过；B相关42 passed /14 subtests|
|tests/test_w10_ocr_targets.py|6|全量通过；C相关37 passed|
|tests/test_w10_validation.py|4|全量通过；D相关25 passed /18 subtests|

## 4. 14变体实测CER / SHA / 耗时

唯一原始JSON：docs/reports/evidence/W9/W10_final_bench_20261103/degraded_scan.json；同目录bench.txt为完整stdout/stderr，variants.jsonl逐项原样。raw CER保留标点，不以order_free代替。

|变体|raw CER%|image_sha256前12位|识别秒|真实规则结论|逐项门槛|
|---|---:|---|---:|---:|---|
|clean200|3.8922|38f0d3c1f831|20.483625|18|PASS|
|gray|3.8922|afdeecaf7442|19.423679|18|PASS|
|jpeg30|6.5868|652a7d266ed2|19.018151|15|PASS|
|noise05|4.9401|f8674738f392|23.614952|18|PASS|
|noise10|5.3892|6a96aba52be6|22.431712|18|PASS|
|rot1|1.1976|593b368c32f2|19.938380|18|PASS|
|rot2|4.0419|d8d066b26264|18.812682|18|PASS|
|rot2_dskx|4.0419|4c50eee864fb|18.909923|18|PASS|
|rot2_dsk|2.2455|70c52caf4c3f|19.149192|19|PASS|
|phone|3.1437|67eb53f38863|16.653631|18|PASS|
|phone_dsk|3.1437|833cab0c5763|16.416981|18|PASS|
|persp|4.1916|e9b44877ec7b|18.013965|19|PASS|
|persp_phone|3.4431|06979222cbd9|15.871336|18|PASS|
|shadow|4.1916|ce67f629e01d|18.977467|18|PASS|

|变体|raw CER上限% / 条件|实测raw CER%|判定|
|---|---|---:|---|
|clean200|4.5|3.8922|PASS|
|gray|4.5|3.8922|PASS|
|jpeg30|8|6.5868|PASS|
|noise05|6|4.9401|PASS|
|noise10|8|5.3892|PASS|
|rot1|8|1.1976|PASS|
|rot2|12|4.0419|PASS|
|rot2_dskx|8|4.0419|PASS|
|rot2_dsk|8|2.2455|PASS|
|phone|12|3.1437|PASS|
|phone_dsk|8|3.1437|PASS|
|persp|仅不崩+有结论|4.1916|PASS|
|persp_phone|仅不崩+有结论|3.4431|PASS|
|shadow|8|4.1916|PASS|

共同项逐行：14/14的表格数均2≥2、正常结构主路structure_lost=false、heading_present/normalized_heading_present=true、五字段每主体区域1次且合计各2、signature_regions_valid=true、seconds≤90；最慢23.614952秒。所有9项适用逐变体gates见JSON。透视两项没有CER上限，只验不崩和真实规则结论，不增加或放宽条件。

预热单列：基础ready56.438秒、表格追加17.625秒、完整ready74.063秒、外层等待76.359秒；新OCR子进程、未清OS缓存，CPU8、预算基础300/表格120；这些不是就绪后识别耗时，也不是任意机器上界。旧W9 F产品入口的历史48秒/24秒没有在本轮冒称重新实测。

## 5. 本轮所有新文件与行数

从开工f46a348比较；包含各阶段、最终证据和本轮ignored检索元数据（仅列清单，不提交其内容）；不包含原未跟踪docs/plans、原已存在的历史原PDF、包/缓存和临时环境。PNG/PDF为二进制，不伪造文本行数。完整机器清单为evidence/W9/W10_archive_20261103/new_files.json。

|新文件|行数|交付状态|
|---|---:|---|
|data/scanned/W10_modern_search_20261103/aossig.source.txt|229|ignored，仅本机|
|data/scanned/W10_modern_search_20261103/contract_archive_cli.source.txt|368|ignored，仅本机|
|data/scanned/W10_modern_search_20261103/forestry.source.html|788|ignored，仅本机|
|data/scanned/W10_modern_search_20261103/hansig.source.txt|49|ignored，仅本机|
|data/scanned/W10_modern_search_20261103/manifest.json|90|ignored，仅本机|
|data/scanned/W10_modern_search_20261103/nanjing.source.html|266|ignored，仅本机|
|data/scanned/W10_modern_search_20261103/scid.source.txt|204|ignored，仅本机|
|docs/reports/W10_round2_report.md|184|入Git|
|docs/reports/evidence/W9/W10_A_targeted_20261103/check.json|10|入Git|
|docs/reports/evidence/W9/W10_A_targeted_20261103/pytest.txt|2|入Git|
|docs/reports/evidence/W9/W10_A_transform_20261103/transforms.json|359|入Git|
|docs/reports/evidence/W9/W10_B_targeted_20261103/check.json|22|入Git|
|docs/reports/evidence/W9/W10_B_targeted_20261103/pytest.txt|2|入Git|
|docs/reports/evidence/W9/W10_C_targeted_20261103/D02_decision_probe.json|7|入Git|
|docs/reports/evidence/W9/W10_C_targeted_20261103/check.json|22|入Git|
|docs/reports/evidence/W9/W10_C_targeted_20261103/pytest.txt|2|入Git|
|docs/reports/evidence/W9/W10_D1_clean_20261103/checks.json|73|入Git|
|docs/reports/evidence/W9/W10_D1_clean_20261103/create.txt|0|入Git|
|docs/reports/evidence/W9/W10_D1_clean_20261103/environment.txt|1|入Git|
|docs/reports/evidence/W9/W10_D1_clean_20261103/generator.txt|1|入Git|
|docs/reports/evidence/W9/W10_D1_clean_20261103/install.txt|430|入Git|
|docs/reports/evidence/W9/W10_D1_clean_20261103/pip_check.txt|1|入Git|
|docs/reports/evidence/W9/W10_D1_clean_generator_20261103/imaged/contract-image-only.pdf|二进制（无文本行数）|入Git|
|docs/reports/evidence/W9/W10_D1_clean_generator_20261103/imaged/metadata.json|19|入Git|
|docs/reports/evidence/W9/W10_D2_corpus_20261103/historical_integrity.json|69|入Git|
|docs/reports/evidence/W9/W10_D2_corpus_20261103/modern_search_decisions.json|90|入Git|
|docs/reports/evidence/W9/W10_D_validation_20261103/check.json|23|入Git|
|docs/reports/evidence/W9/W10_D_validation_20261103/pytest.txt|2|入Git|
|docs/reports/evidence/W9/W10_D_validation_20261103/validation_probe.json|37|入Git|
|docs/reports/evidence/W9/W10_E_refs_20261103/reference_check.json|819|入Git|
|docs/reports/evidence/W9/W10_E_refs_20261103/semantic_review.json|68|入Git|
|docs/reports/evidence/W9/W10_archive_20261103/commits.json|42|入Git|
|docs/reports/evidence/W9/W10_archive_20261103/execution_audit.json|226|入Git|
|docs/reports/evidence/W9/W10_archive_20261103/final_references.json|793|入Git|
|docs/reports/evidence/W9/W10_archive_20261103/integrity.json|50|入Git|
|docs/reports/evidence/W9/W10_archive_20261103/new_files.json|358|入Git|
|docs/reports/evidence/W9/W10_final_bench_20261103/bench.txt|14|入Git|
|docs/reports/evidence/W9/W10_final_bench_20261103/checks.json|36|入Git|
|docs/reports/evidence/W9/W10_final_bench_20261103/degraded_scan.json|10514|入Git|
|docs/reports/evidence/W9/W10_final_bench_20261103/rot2_after_table.png|二进制（无文本行数）|入Git|
|docs/reports/evidence/W9/W10_final_bench_20261103/rot2_before_table.png|二进制（无文本行数）|入Git|
|docs/reports/evidence/W9/W10_final_bench_20261103/variants.jsonl|14|入Git|
|docs/reports/evidence/W9/W10_final_pytest_20261103/checks.json|27|入Git|
|docs/reports/evidence/W9/W10_final_pytest_20261103/pytest.txt|11|入Git|
|scripts/w10_validation.py|85|入Git|
|src/data_loader/ocr_signature.py|34|入Git|
|tests/test_w10_bench_variants.py|59|入Git|
|tests/test_w10_ocr_targets.py|71|入Git|
|tests/test_w10_sig_region.py|53|入Git|
|tests/test_w10_validation.py|34|入Git|

## 6. 未达标项、原因与范围

- 现代已签合同扫描样本仍0。本轮只把历史5份1324页作为版式参考；AOSSig需申请且为测试签署模板，HanSig是裁切签名，SCID是发票；政府附件发布不据此推定已取得再利用许可。没有下载不明许可合同、没有代发申请；候选和来源页面SHA保存在W10_D2_corpus_20261103，来源SHA不充当未下载合同SHA。
- D02通用正文重复次数守恒未修，保留理由见第2节；区域次数证明只覆盖五个签署字段，不冒称全部正文或真实合同质量。
- 多GPU/跨设备对象匹配未实测；已有不同设备OCR不会被覆盖，组件可用不等于设备兼容。
- 合成退化不是现代真实扫描准确率；不同协议输入、更低CER不能直接当成算法提升；此轮没有人工金标准评测。
- 干净环境验证覆盖主requirements和F造件，不包括在该新环境安装可选Paddle模型；原生bench使用原项目环境，版本钉法未改变。
- W9第17条合并、代表性与跨机性能限制仍保留；本轮没有捏造新的法律风险分或真实签署/到期事实。

## 7. 复现、源HEAD与归档说明

A→E提交后源码冻结，先全量后bench，避免争CPU。最后归档仅证据/文档，与E的全部源码/测试/requirements逐文件SHA一致；验证索引只读原件复制查询，不调用构建。若源数据或合格集合变化，工具拒绝复用，不能悄悄全量重建。

```powershell
.venv/Scripts/python.exe -B scripts/run_w9_checks.py --label <new-pytest-label> --stage pytest
.venv/Scripts/python.exe -B scripts/run_w9_checks.py --label <new-bench-label> --stage bench
.venv/Scripts/python.exe -B scripts/w9_make_imaged_pdf.py --label <new-generator-label>
```

每次换新label，不覆盖原始证据；需要已预置的可选OCR模型与既有已验证快照。最后归档提交hash在交付回复/git log给出，不能把归档后HEAD误说成另一次模型运行。当前数值以速查W10表为准，W9表明确历史协议。

## 8. 禁止路径、依赖与副作用说明

- data/indexes/：没有实际读取/列目录/写入；验证在新.runtime/tests副本进行，不打开生产Chroma。没有全量索引构建。
- .runtime/：使用主人明确批准的限定例外：模型/额外库只读，旧W9验证源只读，新夹具/复制索引/日志读写。原验证源7文件409526302字节，前后树SHA=f6e59ff612a312ec8980c4457b0f7aef54268c927c20dacbbee8b335af2818cc，完全一致；副本已清理。不是声称从未访问.runtime。
- docs/plans/：保留原未跟踪状态，未读文件内容、未修改、未删除、未暂存。项目.venv只执行/读取，没有安装或升级；干净环境与pip缓存都在系统TEMP。
- 依赖清单：仅任务D1明确许可的PyMuPDF==1.27.2.2新增，其余原钉版本不改。没有全局安装、Docker操作、系统配置修改、真库迁移/清理、外发LLM或SMTP。
- 原有测试与门槛不降低；rot2_dsk新增≤8%是本轮要求。tables四键及原始数据不改，正常结构false/Rapidtrue语义保持；新增layout_audit项均带stage，旧断言随全量通过。
- W7/W8与旧W9原始证据按字节保留；没有force push、filter-branch、rebase、amend或其他历史重写；没有remote、没有push。
- 本轮进程清除了真实CONTRACT_REVIEW配置后用夹具/禁用LLM验证，Python守卫保护所有生产索引、plans和旧模型/验证源/主venv写入。返回的21份进程审计摘要未记录禁止尝试；原生OCR子进程终止可能不写atexit摘要，因此不把这些统计宣称为原生I/O逐调用全覆盖。原快照另有前后哈希证明，审计详见execution_audit.json。
