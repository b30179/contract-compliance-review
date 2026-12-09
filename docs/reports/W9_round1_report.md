# W9 第一轮报告（历史测量保留，W10当前补测见文末）

2026-11-01，起点043606b。本轮只实施E/F及独立加项D/B/C；原A—D实现保留，原C1报告不覆盖。合成退化图与真实扫描原件分开，所有数字附原始证据，留待独立复验。

## 1. 本轮范围与八项回报

1. 七个核心提交依次为：C1 `c1f9a18`、A `df0cfac`、B `4c6ac95`、C `ccc29a6`、D `4ce6cb5`、E `427df35`、F `8f2c5bb`。各标题、文件行号及原因见第3节。额外D `adca807`、B `a16933d`/`fb5d616` 独立提交；C只提交数字速查表。
2. E修数组几何判空与坏HTML降级，增加bench/统一检查入口；F分离基础和表格预算、受控503重试、保留逐页降级原因，真实产品上传验证。具体位置见第3、4节。
3. 每一行门槛见第2节，原始JSON见每表前的路径；不是以order_free代替raw，也不是表格逐字准确率。
4. 最终 **547 passed /239 subtests /0 failed，174.32秒**（外层179.506秒）。起点独立526/239/0、186.14秒；E533/239/0、173.78秒。没有少测或删除用例。
5. 新增采集器3例、自审4例、F14例；原A—D文件各例数及完整结果见第3节。F专项14 passed/13.77秒；W8低成本28 passed/1.03秒。
6. 两张真实渲染截图：[倾斜+2度表格区](evidence/W9/E_bench_20261101/rot2_before_table.png)、[修正后表格区](evidence/W9/E_bench_20261101/rot2_after_table.png)。只对展示裁图；OCR输入整页旋转expand=True、不裁表框。
7. 自查并修复E01/E02/E03、F01/F02/F03/F04，根因/位置/修法/证据在第4节。独立交叉审核9条发现保留原始时点，不能把报告全写成“无问题”。
8. 仍有限制：图像版第17条被合并、透视协议不完全相同、真实现代已签扫描样本0、多设备与跨机离线包未验；分类配置/交付文案只审核未改。详见第6节，不自行宣布项目全部验收通过。

## 2. 基线与门槛逐行对拍

输入为仓库工业品买卖模板 `data/raw/chinese_contracts/beijing-official-contracts/originals/67c0297b41ecec12898c8e99.pdf`，1页；输入SHA `1759c42d6fdb393c6394461c90cc304c6d05a386d998ec184769fe1de816818c`，200dpi渲染SHA `38f0d3c1f831ba9a1956d8b2ffa3360d58c679e559a59fc955507695f5b3c492`，pypdf参考668个非空白字符。指标直接调用scripts/w7_ocr_benchmark.py::cer_metrics：raw CER含标点，只去空白；order_free沿任务附表存比例，另存百分数；order_loss用百分点。

下表每行原始位置均为[evidence/W9/E_bench_20261101/degraded_scan.json](evidence/W9/E_bench_20261101/degraded_scan.json)的variants对应项，`gates`保留全部判据；variants.jsonl与bench.txt保留原始执行输出。

|变体|raw CER上限% / 判据|本轮raw CER%|order_free比例|识别秒|真实规则结论条数|判定|
|---|---|---:|---:|---:|---:|---|
|clean200|4.5|3.8922|0.0329|23.614|18|PASS|
|gray|4.5|3.8922|0.0329|19.060|18|PASS|
|jpeg30|8|6.5868|0.0599|19.775|15|PASS|
|noise05|6|4.9401|0.0509|25.867|18|PASS|
|noise10|8|5.3892|0.0539|24.948|18|PASS|
|rot1|8|1.1976|0.0240|20.060|18|PASS|
|rot2|12|4.0419|0.0404|20.783|18|PASS|
|rot2_dskx|8|4.0419|0.0404|20.205|18|PASS|
|rot2_dsk|无上限；纠偏对照|4.0419|0.0404|18.325|18|PASS|
|phone|12|3.1437|0.0359|18.932|18|PASS|
|phone_dsk|8|3.1437|0.0359|16.489|18|PASS|
|persp|不崩+有结论|4.1916|0.0419|17.789|19|PASS|
|persp_phone|不崩+有结论|3.4431|0.0449|17.110|18|PASS|
|shadow|8|4.1916|0.0284|18.734|18|PASS|

|共同门槛|本轮实测|PASS/FAIL|原始字段 / 文件|
|---|---|---|---|
|每项表格≥2|14/14均2张|PASS|variants[].table_count|
|正常结构主路未丢结构|14/14 structure_lost=false，均pp_structure_v3_mobile|PASS|variants[].structure_lost/engine|
|签署字段各==2|营业执照号码/开户银行/账号/税号/邮政编码14/14各2|PASS|variants[].sig_field_duplicates|
|每项正文含买受人违约责任|14/14原字符串与去空白后都存在|PASS，本轮未复现旧称FAIL|本行保留W9历史测量；当前字段为heading_present/normalized_heading_present，原text另存|
|单页≤90秒|最慢25.866996秒|PASS|variants[].seconds|
|透视两项不崩+有结论|persp/persp_phone均成功、2表、真实规则结论>0|PASS|对应variants[].gates|
|全量测试基线不下降|526/239/0→547/239/0|PASS|F_pytest_20261101/checks.json与pytest.txt|

E启动单列：基础ready 105.344秒，表格追加 18.984秒，完整ready 124.328秒，外层等待 124.453秒。E显式用基础预算300秒/CPU8；最初预热与E回归重叠，不是独占硬件性能承诺。PaddleOCR3.6.0/PaddleX3.6.1/PaddleCPU3.2.0，没有换模型或增加依赖。

**协议差异**：任务只给dsk/dskx名字、透视8–10%和阴影约45%，没有随机种子/精确四角/插值的完整私有协议。本仓库固定seed20261101、RGB高斯；rot2_dskx用已知逆角、rot2_dsk独立估角，均expand=True，逆角恰同可同SHA；透视顶边两角各内收8.5%；阴影线性梯度+斜Gaussian带，最暗增益0.55。操作逐条写在note。**不能把旧31.8862%/28.2934%到本轮4.1916%/3.4431%归功于代码提升**；首先按协议未完全一致处理，没有调门槛迁就结果。

### F.1—F.5与五条硬要求

原始产品证据：[product_e2e.json](evidence/W9/F_native_20261101/product_e2e.json)、[image_review.json](evidence/W9/F_native_20261101/image_review.json)、[vector_review.json](evidence/W9/F_native_20261101/vector_review.json)。实际路径为POST /api/review→ReviewService.review_bytes→load_contract→真实规则图，使用全量法规的新隔离索引与新SQLite夹具；不是真库、不开LLM。

|门槛|实际证据|PASS/FAIL与边界|
|---|---|---|
|F.1 冷进程首次上传可读、不500|503，0.179968秒；Retry-After=5，queue_state=warming_not_submitted，review_completed=false|PASS；没有宣称请求已排队，也没将5秒说成模型就绪倒计时；UI用gr.Error显示，同测试覆盖|
|F.2 表格超时不杀ready基础|独立表格预算默认120，从基础ready起算；协议子进程超时后primary=ready、table=failed，晚到ready不覆盖|PASS（模型无关的真实协议子进程与注入测试）；见F专项14例，不冒充真实模型故意挂死实测|
|F.3 表格就绪保留真结构|真实页engine=pp_structure_v3_mobile、structure_lost=false、2张表|PASS；未用Rapid冒充结构成功|
|F.4 每页原因与warnings|第1页fallback_reason=null；warnings披露无文字层/已OCR/引擎；注入降级保留原因，失败提示第N页未审查|PASS；成功路径没有编造降级原因|
|F.5 数量与关键条款对比、解释差异|图像18结论/文字19；两份正文与findings均含第一至十八条；关键类型6种相同|PASS（允许文字更多的数量口径，差异已解释）；第17条合并，不能称逐条分段或意见完全等价|
|硬要求1—2 不崩/不空/不冒充已审查|冷503明确第1页未审查；OCR空/失败均拒绝；热200正文非空|PASS；对应专项测试与原生JSON|
|硬要求3 进入真实规则|18条真实规则结论，risk_score=null，18条均未判定|PASS；“未判定”不是安全/低风险，也没有编造风险分|
|硬要求4 就绪后单份≤90秒|图像24.846913秒；文字4.791215秒|PASS；冷预热另列，不把热时间冒充从启动起的耗时|
|硬要求5 数量/关键条款|同F.5；第17条原文存在于图像结论index16的争议解决段，文字版单独index17期限终止|数量允许差异PASS；逐条独立分段等价未达到，作为限制保留|
|文字PDF不触发OCR|text_layer_triggered_ocr=false|PASS|
|造件逐页自检|pypdf与MuPDF文字数均0，每页≥1图，共1页|PASS；imaged/metadata.json。系合成图像PDF，不是真扫描件|

F冷/热数字：新OCR子进程（不清OS缓存）；基础ready 33.828秒，表格追加13.985秒，完整ready 47.813秒；首次上传到完整ready外层48.062秒。显式基础预算300秒、表格120秒；产品默认基础仍180，上限300没改。剩余预算是允许初始化时间，不是预计就绪时间。原生子进程已在finally关闭。

**18/19的具体原因**：图像OCR含“……人民法院起诉。第十七条本合同自起生效。”，第17条未换行；`src/agents/clause_extractor.py:50`按行首条号切分，因此第16、17条合并。这不是OCR整条丢失，却少了独立的生效条款分类。两份风险分均null，分布为18/19条未判定；没有规则风险命中，不能据此说合同无风险。完整逐条条号→结论索引映射与原文见[reference_comparison.json](evidence/W9/final-audit-v2/reference_comparison.json)。标题/类型覆盖只证明存在性，不证明法律语义等价。

W10口径更新：本报告上表为W9历史的全页字段次数；当前bench按实际采用的几何签署主体区域计数，每主体每字段1次、两主体合计2次，记录区域bbox、来源、缺次与超次。无区域证据不使用全页兜底；W10新原生结果已归档，见文末补测与速查当前表。

## 3. A/B/C/D/E/F 修复摘要、文件行号与原因

行号按最终工作树标注，原提交完整文件清单另存final-audit-v2/core_commits.json；二进制无行号。原A—D没有回退或重做。

|提交hash + 标题（作者均b30179）|文件与行号|改了什么 / 为什么|
|---|---|---|
|c1f9a18 b30179 W9 C1 方案复核报告：八个问题的本机实测依据与实施约束|`docs/reports/W9_plan_review.md:1`|先复核八个方案问题，留下本机证据与实施约束；原报告保持。|
|df0cfac b30179 W9 A 桌面纠偏：结构 OCR 图像入口加倾斜估计与不裁剪旋转校正|`src/data_loader/ocr_deskew.py:29`<br>`src/data_loader/ocr_worker.py:16`<br>`tests/test_w9_deskew.py:30`|投影方差估角与expand白填充，只接结构OCR；不裁剪表格。|
|4c6ac95 b30179 W9 B 表格阅读顺序：按检测几何重建签署区的列块顺序|`src/data_loader/ocr_table_order.py:33`<br>`src/data_loader/ocr_worker.py:16`<br>`tests/test_w9_table_order.py:63`|几何重建签署区列块顺序，覆盖校验失败回落；四键结构保留。|
|ccc29a6 b30179 W9 C 回填去重改成文本级判定：同区域重复不再注入|`src/data_loader/ocr_layout.py:6`<br>`tests/test_w9_backfill_dedup.py:30`|同区域文本去重与局部锚点，保留异地合法重复；本轮不放松条件。|
|4ce6cb5 b30179 W9 D: 表格识别缺OCR组件时优雅降级并注入父级OCR|`src/data_loader/documents.py:21`<br>`src/data_loader/ocr_runtime.py:24`<br>`src/data_loader/ocr_tables.py:9`<br>`src/data_loader/ocr_worker.py:16`<br>`tests/test_w9_wireless_table.py:25`|父级OCR共享、子表组件异常显式降级；不伪造可用结构。|
|427df35 b30179 W9 E: 封存14变体原生基准并修复数组容错与坏HTML降级|`docs/reports/W9_round1_report.md:1`<br>`docs/reports/evidence/W9/E_bench_20261101/bench.txt:1`<br>`docs/reports/evidence/W9/E_bench_20261101/checks.json:1`<br>`docs/reports/evidence/W9/E_bench_20261101/degraded_scan.json:1`<br>`docs/reports/evidence/W9/E_bench_20261101/rot2_after_table.png`（二进制，无行号）<br>`docs/reports/evidence/W9/E_bench_20261101/rot2_before_table.png`（二进制，无行号）<br>`docs/reports/evidence/W9/E_bench_20261101/variants.jsonl:1`<br>`docs/reports/evidence/W9/E_pytest_20261101/checks.json:1`<br>`docs/reports/evidence/W9/E_pytest_20261101/pytest.txt:1`<br>`scripts/run_w9_checks.py:13`<br>`scripts/w9_common.py:9`<br>`scripts/w9_degraded_bench.py:16`<br>`src/data_loader/ocr_table_order.py:33`<br>`src/data_loader/ocr_worker.py:16`<br>`tests/test_w9_adversarial.py:5`|14变体与真实规则结论入库、统一复跑入口、数组容错/坏HTML降级修复。|
|W9 F：独立预热预算与真实图像PDF产品链路（本提交）|`.gitattributes:1`、`scripts/run_w9_checks.py:13`、`scripts/w9_make_imaged_pdf.py:7`、`src/data_loader/ocr_runtime.py:138`、`src/data_loader/ocr_tables.py:31`、`src/data_loader/ocr_worker.py:183`、`src/data_loader/documents.py:21`、`src/services/review.py:387`、`src/api/workspace.py:22`、`tests/test_w9_imageonly_pdf.py:10`、`tests/test_w8_adversarial.py:97`；docs/reports/W9_round1_report.md:1；F原始证据与final-audit*见第5节|分开基础/表格预热；表格失败不连坐；冷上传有受控重试；引擎/原因/未审查页传递；造件自检和真实规则比较。|

F还将W9证据设为-text并**向前提交现存工作树原始CRLF字节**，避免Git在E入库时规范化variants.jsonl换行；属性只把CR识别为合法行尾，仍检查真实行尾空格/空行与制表错误。原始内容未重写、历史未修改。W7/W8既有证据字节不动。全部W9文件Git blob和工作文件哈希见F_integrity_v2_20261101。

测试文件各自例数：

|文件|test_方法数|结果|
|---|---:|---|
|tests/test_acquire_scanned_contracts.py|3|全量最终回归均通过|
|tests/test_w9_adversarial.py|4|全量最终回归均通过|
|tests/test_w9_imageonly_pdf.py|14|全量最终回归均通过|
|tests/test_w9_deskew.py|9|全量最终回归均通过|
|tests/test_w9_table_order.py|17|全量最终回归均通过|
|tests/test_w9_backfill_dedup.py|8|全量最终回归均通过|
|tests/test_w9_wireless_table.py|8|全量最终回归均通过|

新增3+4+14=21例，对应526→547。原A—D文件为既有测试，不冒充本轮新增。E相关合跑50 passed/1.26秒；F先13 passed/14.00秒，加迟到消息竞态用例后14 passed/13.77秒；最终全量547/239/0及W8专项28/0。F测试不用真等200秒；真实模型结果另由产品入口取得。

**旧断言调整说明**：任务F.2明确要求“不杀ready基础”，与旧test_actual_hanging_table_process_is_terminated_within_total_startup_budget的相反断言冲突。只将该1例改为“基础永不ready仍被基础预算终止”，并新增F的表格超时真实协议子进程存活、晚到ready忽略等测试。该语义变更已在实施中向用户说明；不改CER/90秒，不降低数据门槛、不减少测试。旧W8的表格四键比较等断言保持。

### 真扫描件语料（独立加项B）

|真实扫描原件（历史中文契约格式书）|页数|字节|逐页结果|
|---|---:|---:|---|
|新式契約撮要|111|2606289|逐页无文字层、原始字节未转换|
|契約程式大全|404|6972467|逐页无文字层、原始字节未转换|
|契約程式匯編|482|18461819|逐页无文字层、原始字节未转换|
|現代契約程式|108|16259575|逐页无文字层、原始字节未转换|
|中國銀行契約分類舉例匯編|219|4680858|逐页无文字层、原始字节未转换|

实收5份不同原PDF、1324页，原始字节未转换；来源页面声明Public domain与PD-scan，保存URL、UTC、许可网页、SHA及每页文字/图像证据。这里是来源声明，非独立版权鉴定。第五份初次429，单源重试219页通过；链接选择器初次0份也留记录。元数据摘要见final-audit-v2/scanned_manifest_summary.json；原PDF与许可网页在ignored data/scanned/两个成功批次，未入Git。独立[B报告](W9_真扫描语料报告.md)保留全过程。

|合成材料（另表）|数量 / 用途|不能声称|
|---|---|---|
|工业品模板渲染退化图|14变体，用于本轮CER/门槛|不是14份真实扫描合同|
|工业品模板每页一图PDF|1份1页，真实产品上传链路|不是现代已签合同样本|

**现代已签合同扫描样本仍0**。五份历史书都超过产品100页上限，部分大于5MiB，未直接冒充可上传合同，也没有这些真扫描件的人工金标准/CER。合成数据不得称扫描件准确率。

## 4. E 自审发现清单（编号 / 现象 / 根因 / 修法 / 证据）

|编号/类别|现象与根因位置|修法或明确未修|证据|
|---|---|---|---|
|E01 静默/降级风险|`src/data_loader/ocr_table_order.py:91`原ndarray用于if not，合法几何容器触发ValueError|None/长度判断替代；不放松文本/几何阈值|test_w9_adversarial.py::test_ndarray_geometry_is_supported_without_ambiguous_truth_value，交叉审核D01|
|E02 假成功/污染|`src/data_loader/ocr_worker.py:67`失败表格解析直接把HTML标签作为正文|只在解析失败分支提取可见文字；空仍交运行时拒绝；原成功tables四键数据不动|test_bad_html_degradation_contains_only_visible_text_and_stage、test_bad_empty_html_cannot_be_interpreted_as_contract_text；D03|
|E03 降级审计遗漏|同structure_result的backfill/嵌套table_degraded旧条目没stage|新增layout_backfill/table_parse阶段，保留原审计信息|E02测试与14项真实layout_audit|
|E04 门槛/迎合测试自查|raw与order_free单位易混；签署字段计数不等于正确率|raw门槛/编辑操作保持；指标标点回归覆盖；不据较低透视CER宣称改进|第2节与bench每项gates；tests/test_w9_adversarial.py的指标标点/单位回归|
|F01 预算缺陷|`src/data_loader/ocr_runtime.py:138`旧表格共用基础deadline并stop已ready进程|默认表格独立120；超时标failed/send cancel，不杀primary|F专项超时与协议子进程测试；交叉审核D05|
|F02 冷上传异常|`src/data_loader/documents.py:21`、`src/services/review.py:387`、`src/api/workspace.py:22`旧预热统一解析失败，无重试状态|类型化OcrPreparing→文档待就绪→503/Retry-After/queue_state；UI既有gr.Error显示|原生first_cold_upload；HTTP与UI专项测试|
|F03 原因丢失|`src/data_loader/documents.py:98`未传fallback_reason，局部表格失败未统一原因|每页显式None/实际原因，warnings引擎+原因，无文字层提示；失败明确第N页未审查|原生image_pages/warnings与注入Rapid测试|
|F04 竞态假就绪|`src/data_loader/ocr_runtime.py:101`晚到table_ready或在途preparing可覆盖过期事实；`src/data_loader/ocr_tables.py:31`晚factory可能挂入|lifecycle锁+expired事件拒绝晚ready；取消事件阻止晚挂入；过期pending转明确降级|test_stalled_table_subprocess_survives_timeout_and_ignores_late_ready、test_late_table_factory_cannot_attach_after_cancellation、test_timeout_state_wins_over_inflight_stale_preparing_response|
|未修/边界|交叉审核D02覆盖校验不证明重复次数；D04多执行器仅部分注入仍可报共享；D06标签配置未限制分类输出；D07异常无诊断；D08/D09交付说明与实际不符|D阶段只审核，E/F不改分类、交付脚本/文案；当前CPU单设备不冒称多设备已验证|[交叉审核报告](W10_交叉审核报告.md)，每条复现/影响/建议保留|

交叉审核先于实施，在adca807封存043606b时点结果；其中D01/D03由E修，D05由F修，其余建议没有悄悄改源。SQLite夹具重复迁移不等于真MySQL迁移重验；没有为复现旧15项交付验收清理真库。

## 5. 证据索引

- `E_bench_20261101/`：14变体原始JSON、variants.jsonl、完整bench日志、两张纠偏截图。
- `E_pytest_20261101/`：E全量533/239的原始日志、命令与退出码。
- `F_native_20261101/`：真实POST、合成无文字层PDF、自检、两份完整规则结果；首次冷上传及热态分别记时。
- `F_pytest_20261101/`：F最终547/239的完整stdout/stderr、命令与退出码。
- `F_targeted_first_20261101/`：最初13个F测试通过的记录；加竞态测试前的阶段证据。
- `F_targeted_final_20261101/`：14个F测试通过；包括晚到table_ready与过期preparing消息。
- `F_w8_20261101/`：低成本复用W8顺序/回填/分阶段加载，28 passed。
- `final-audit/`：首轮归档探针的部分输出与参数名错误；保留，不覆盖。
- `final-audit-v2/`：修正取证脚本data参数后，源计数、五份扫描元数据摘要、采购TXT真实规则结果、条款17差异、提交/测试计数。
- `F_integrity_20261101/`：首轮静态核验：Git把保留的原始CRLF误判为行尾空白，记录false并保留。
- `F_integrity_v2_20261101/`：属性显式识别CRLF且保留行尾空格等检查后，重验Git范围、依赖、全部W9证据字节及秘密；不读取保护索引。

F原始产品脚本由终端直接执行，未单独重建一份伪造stdout日志；原生完整结构产物是product_e2e/image_review/vector_review JSON。其他runner阶段保存完整stdout+stderr。统一入口支持默认all，本轮采用分阶段命令完成；**没有声称默认all单进程整条重跑过**。

## 6. 已知未达标项与原因

1. 任务书§5.1称标题全缺，true/false描述还互相矛盾。独立14变体原字符串与去空白文本均有“买受人违约责任”，未复现所述FAIL；W10当前字段统一为heading_present，true明确表示“目标标题存在”；历史原始证据按原字节保留，新测量不得沿用相反字段名。不伪造FAIL、不改回填去重补数字。
2. 旧透视31.8862%/28.2934%，order_free比例0.1108/0.0644；本轮4.1916%/3.4431%，判据仍只是“不崩+有结论”。四角/随机协议未完全相同，不主张算法提升或真实扫描准确率；实际deskew角度/reason/sharpness/text_ratio原样记录。
3. 真扫描原件现在5份1324页历史书；现代已签样本仍0。无真实扫描件人工金标准/CER、无生产代表性；不混入14项合成表。
4. 冷态另立口径：E完整就绪124.328秒，超过90秒；F本次47.813秒，不承诺次次如此。就绪后单份24.846913秒满足90秒，5秒是重试间隔而非就绪保证。原历史160/215秒不删除或冒充复现结果。
5. 图像18/文字19结论差异可定位：17条合并到16条，无独立生效条款分类；内容保留不等于独立条款结论相同。后续应在保留原文偏移与人工核对的条件下改善OCR断行/分段，不能仅为了凑19条插入虚构文本。
6. 表格超时后不杀基础，但Python线程不能强制终止已进入原生SDK的factory；迟到结果不得挂入、应用退出清理子进程，不能承诺超时瞬间释放全部表格模型资源。多设备共享覆盖仍待专测。
7. 同SHA法规源按2026-10-22/31合格23039、按2026-11-01合格23160，是日期筛选变化，不是改源或升级。源378个元数据law_id、367个不同law_name，不要混称378部全部现行；保护Chroma未打开。本轮新根完整重建426.276秒，不等于手册旧条件9分40秒被独立重验。
8. 手册“13条/9秒/15项全过”保留为2026-10-31历史声称，缺原始输入SHA/API完整证据，不能冒充本轮真MySQL验收。相应采购TXT在本轮隔离规则图重跑为13条、risk_score=null、全未判定；这也不证明手册所上传文件相同。
9. 归档辅助探针首轮误用content关键字，TypeError，未进入审查；按真实签名改data后写final-audit-v2。旧部分结果与失败记录不覆盖；这是取证脚本问题，未为其修改产品/测试。
10. 没有跨机离线包重建、真实复杂/跨页表格质量验收，也没有法律合规或实际合同生效的认证结论。

## 7. 可直接粘贴的复现命令

仓库根执行；每次须换新label，不覆盖证据。没有私有脚本依赖；使用已有模型/库，新根仅在.runtime/w9，三个历史保护索引不读取/列目录。

```powershell
.venv/Scripts/python.exe -B -m pytest -q --tb=short
.venv/Scripts/python.exe -B scripts/w9_degraded_bench.py --variants clean200,gray,jpeg30,noise05,noise10,rot1,rot2,rot2_dskx,rot2_dsk,phone,phone_dsk,persp,persp_phone,shadow --out docs/reports/evidence/W9/<new-label>/degraded_scan.json
.venv/Scripts/python.exe -B scripts/w9_make_imaged_pdf.py --label <new-label> --verify-e2e
.venv/Scripts/python.exe -B scripts/run_w9_checks.py --label <new-label>
.venv/Scripts/python.exe -B scripts/run_w9_checks.py --label <new-label> --stage w8
.venv/Scripts/python.exe -B scripts/acquire_scanned_contracts.py --label <new-label>
```

默认run_w9_checks顺序执行全量、14变体、F专项/真实产品入口、W8低成本检查；每阶段收集输出/退出码，失败不中止剩余检查但最终非零。B原件采集独立，不混进该OCR输入。没有新增依赖、没有修改系统环境/真实数据库、没有读取三个保护索引、没有改W7/W8既有证据、没有历史重写或push。docs/plans/保持原有未跟踪状态。


## W10原生补测历史记录（2026-11-03）

冻结源码HEAD：5bfba48f3dc01e18773b313e824ddca0e87ac591；新原始证据：[degraded_scan.json](evidence/W9/W10_final_bench_20261103/degraded_scan.json)，原始stdout/stderr为同目录bench.txt，逐项为variants.jsonl。旧W9原件不改，不把旧口径数值替换成新运行。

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

14个不同PNG SHA；gray保留L模式；rot2_dsk注入+2.7°、实际估计−2.7°，rot2_dskx注入+2°并用已知逆角。两组输入不同，不作算法优劣的配对证明。所有14项的heading_present/normalized_heading_present均true；每项2表、structure_lost=false；实际两个签署主体区域每字段1次，合计五字段各2次。JSON的signature_count_basis为within_detected_signature_party_regions，附每区域bbox、计数和违规列表（本次为空）。这不是全文重复守恒或扫描件准确率。

本次新OCR子进程基础ready 56.438秒、表格追加17.625秒、完整ready 74.063秒，外层等待76.359秒；未清OS缓存。就绪后最慢识别23.614952秒，冷预热不混入该门槛。实际验证索引副本23160条，当前记录集合与2026-11-01快照完全一致；未全量重建，原快照树哈希前后相同，副本已清理。

全量原始尾行：574 passed, 257 subtests passed in 192.23s (0:03:12)。最终归档只改证据与文档，源码SHA与该HEAD逐文件相同。D02通用次数问题按任务允许保留理由；现代已签扫描样本仍0，历史5份1324页仅版式参考；多GPU未验证。详细验收见[W10报告](W10_round2_report.md)。

## W10最新补测（2026-11-05）

源码HEAD cd7a4d8，最新已完成的完整回归原始日志：584 passed, 257 subtests passed in 214.28s (0:03:34)；本执行独立核验该提交6例回放，并在同一提交重新实跑14变体，14个不同PNG SHA，全部既定逐项门槛满足。原始结果见[evidence/W9/W10_latest_bench_20261105/degraded_scan.json](evidence/W9/W10_latest_bench_20261105/degraded_scan.json)，过程及保留的失败尝试见[W10收尾报告](W10_completion_20261105.md)。本次仍是合成退化验证，现代已签扫描合同仍0。开发中的混跑失败记录另列；回放提交完成后再做冻结验证，未改写其实现。
