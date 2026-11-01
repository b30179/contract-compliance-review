# W9 第一轮报告

2026-11-01，起点043606b。没有降低526/239基线，不复做A—D；以下数据都是本轮原始产物，合成退化图不称真实扫描准确率。独立加项D仅审核，见[交叉审核报告](W10_交叉审核报告.md)；加项B见[扫描语料](W9_真扫描语料报告.md)；速查表独立归档。

## 1. 本轮范围与八项回报

1. 七个核心commit：C1 `c1f9a18`、A `df0cfac`、B `4c6ac95`、C `ccc29a6`、D `4ce6cb5`、E `本提交，hash见git log`、F `下一提交`。交叉审核与扫描语料是单独加项提交，不混入上述七件。
2. 改动位置与原因：scripts/w9_degraded_bench.py:1（14变体与指标/真实规则结论）、scripts/run_w9_checks.py:1（一命令pytest/bench/F/W8、完整日志）、scripts/w9_common.py:1（仓库内独立索引）、src/data_loader/ocr_table_order.py:91（数组判空）、src/data_loader/ocr_worker.py:67（坏HTML提取可见文本、审计stage），tests/test_w9_adversarial.py:1（四个回归用例）。F位置与结果见下节。原成功表格四键及其数据不变，未放松回填去重。
3. 每行门槛与原始路径见第2节。字段签署计数每项2、表格数每项2、结构丢失每项false；不是表格逐字100%正确率。
4. 初始独立pytest：526 passed /239 subtests /0 failed，186.14秒。E全量：**533 passed /239 subtests /0 failed，173.78秒**（外层178.49秒），原始日志`evidence/W9/E_pytest_20261101/pytest.txt`。F最终回归另列，不将E数字冒充最终F数字。
5. 新增tests/test_acquire_scanned_contracts.py三例（3 passed/0.75秒）、tests/test_w9_adversarial.py四例；E与既有相关用例合跑50 passed/1.26秒。F新测试见F提交及原始日志。
6. 两张真实渲染截图：![倾斜+2度表格区](evidence/W9/E_bench_20261101/rot2_before_table.png) ![纠正后表格区](evidence/W9/E_bench_20261101/rot2_after_table.png)。这是显示区域裁图；送入OCR的整页旋转expand=True，不裁表框。
7. 自审bug编号、根因、修复、证据见第4节；没有把原始失败日志改写成成功。
8. 仍有缺口：透视旧表协议未完全定义、现代已签扫描合同为0、跨机完整离线包未验、场景配置/交付说明问题只交叉审核不越权改实现。F结果见后文。未自报整个项目全部验收通过。

## 2. 基线与门槛逐行对拍

唯一输入为仓库原始PDF `data/raw/chinese_contracts/beijing-official-contracts/originals/67c0297b41ecec12898c8e99.pdf`，1页。输入SHA `1759c42d6fdb393c6394461c90cc304c6d05a386d998ec184769fe1de816818c`；200dpi渲染SHA `38f0d3c1f831ba9a1956d8b2ffa3360d58c679e559a59fc955507695f5b3c492`；pypdf参考668非空白字符。指标直接复用scripts/w7_ocr_benchmark.py::cer_metrics，raw CER保留标点、只忽略空白；order_free字段沿附表的**比例**单位，另存百分数，order_loss用百分点，不能把0.03读成0.03%。

原始JSON统一为[evidence/W9/E_bench_20261101/degraded_scan.json](evidence/W9/E_bench_20261101/degraded_scan.json)，逐行日志variants.jsonl不改写；各行gates存全部判据。

|变体|raw CER上限%|本轮raw CER%|识别秒|规则结论条数|逐行判定|
|---|---|---:|---:|---:|---|
|clean200|4.5|3.8922|23.614|18|PASS|
|gray|4.5|3.8922|19.060|18|PASS|
|jpeg30|8|6.5868|19.775|15|PASS|
|noise05|6|4.9401|25.867|18|PASS|
|noise10|8|5.3892|24.948|18|PASS|
|rot1|8|1.1976|20.060|18|PASS|
|rot2|12|4.0419|20.783|18|PASS|
|rot2_dskx|8|4.0419|20.205|18|PASS|
|rot2_dsk|无CER上限，对照/不崩有结论|4.0419|18.325|18|PASS|
|phone|12|3.1437|18.932|18|PASS|
|phone_dsk|8|3.1437|16.489|18|PASS|
|persp|无CER上限，对照/不崩有结论|4.1916|17.789|19|PASS|
|persp_phone|无CER上限，对照/不崩有结论|3.4431|17.110|18|PASS|
|shadow|8|4.1916|18.734|18|PASS|

|共同门槛|本轮实测|判定|原始位置|
|---|---|---|---|
|每项表格≥2|14/14均2张|PASS|variants[].table_count|
|结构未丢失|14/14 false，均pp_structure_v3_mobile|PASS|variants[].structure_lost/engine|
|签署区字段各2|营业执照/银行/账号/税号/邮编14/14各2|PASS|variants[].sig_field_duplicates|
|正文含买受人违约责任|14/14原字符串与去空白后都true|PASS，本轮未复现任务书声称FAIL|variants[].has_missing_heading / normalized_has_missing_heading|
|单页≤90秒|最慢25.867秒|PASS|variants[].seconds|
|透视两项不崩且有结论|均结构主路、2表、有真实规则结论|PASS|persp/persp_phone的gates|
|pytest不减少|E533/239/0，对比526/239/0|PASS（F另列）|E_pytest_20261101/pytest.txt|

启动单列：新进程基础ready 105.344秒；表格追加 18.984秒；完整ready 124.328秒；外层等待 124.453秒。E基准显式用基础startup_timeout=300，CPU8，加载时间不藏进识别秒数。早期初始化与E回归重叠，非独占硬件性能承诺。版本PaddleOCR3.6.0/PaddleX3.6.1/PaddleCPU3.2.0，未换模型或新增依赖。

协议透明性：任务书只给dsk/dskx名称、透视8–10%与阴影约45%，没有给随机种子、控制组插值或四角精确坐标。本仓库固定seed20261101、RGB噪声；rot2_dskx为已知逆角、rot2_dsk为独立估角，均expand=True；估角恰为-2度时两者可同SHA。透视为顶边两角各内收8.5%，shadow线性梯度+斜Gaussian带，最小增益0.55。完整操作在note内。故**不宣称旧表31.8862%/28.2934%→本轮4.1916%/3.4431%是代码提升**；差异首先按变换协议未完全相同处理，未调门槛迎合结果。E修复仅容器兼容与错误文本处理，没有新增透视算法。

## 3. A/B/C/D/E/F 六件修复摘要

- A（已交付）：投影方差估角、±5度/0.1步长、锐度0.25、expand白填充；只结构入口。现存9用例/5子测试保持。
- B（已交付）：几何重建主体列块顺序，四键结构原样，单向覆盖校验回落。E只修数组容器判空，不改变重排/去重阈值。
- C（已交付）：同区域文本去重与局部语义锚点，保留异地合法重复。E不修改其去重条件。
- D（已交付）：共享父级OCR、组件异常时明确局部表结构丢失，真实主路结构正常仍false；不为了满足字面“主路永远false”掩盖实际丢失。
- E（本提交）：仓库内14变体及真实规则结论、全检查入口、四类自审与D01/D03修复、stage补齐、原始产物与截图。Bench无任何私有脚本导入/路径输入。
- F：F将在下一提交实施；此E阶段报告不编冷/热数字或自报F验收。

## 4. E 自审发现（四类与未修项）

|编号/类别|现象、根因（位置）|修法/当前状态|证据|
|---|---|---|---|
|E01 静默/降级风险|ocr_table_order.py::table_det_items把ndarray用于if not，合法几何容器抛异常|改为None/长度判断，未放松几何/文本去重|tests/test_w9_adversarial.py::test_ndarray_geometry_is_supported_without_ambiguous_truth_value；交叉审核D01|
|E02 假成功/文本污染|ocr_worker.py::structure_result表格解析失败直接把HTML当纯文本送下游|仅失败分支提取可见文本，空文本保留为空交运行时拒绝；structure_lost/warnings保留|test_bad_html_degradation_contains_only_visible_text_and_stage、test_bad_empty_html_cannot_be_interpreted_as_contract_text；D03|
|E03 降级未上报边界|旧backfill/嵌套table_degraded没有stage|保留所有已有信息，新增stage=layout_backfill/table_parse|E02测试；原始W8四键比较测试未动|
|E04 阈值/测试强度|签署字段/表格数不等于全文正确率；raw与order_free单位易混|逐行保留raw门槛及编辑操作，未改原CER/90秒门槛；最短字符串不当全语义覆盖证明|measure的标点回归与全部原始gates|
|F01 已知预算缺陷|ocr_runtime.py::_table_deadline共用基础总预算、杀已ready进程|E不越阶段修；F必须独立表格预算且基础不连坐|交叉审核D05、F测试/产品入口见F提交|
|F02 已知原因透传缺陷|documents.py::_read_pdf未保存fallback_reason|F补每页原因与明确未审查提示，冷启动公共入口受控重试|交叉审核D05、F.1/F.4|
|未修/不越权|分类标签配置与吞异常、多执行器部分注入、说明口径问题|只在交叉审核报告列问题，当前CPU单设备不冒称多设备已验证；本轮不改分类实现/交付脚本|W10_交叉审核报告.md D04/D06/D07/D08/D09|

## 5. 证据索引

- E_pytest_20261101/：E全量回归的完整stdout/stderr与命令/退出码。
- E_bench_20261101/：14项原始JSON/逐变体日志、两张纠偏截图、执行日志。单项异常会写crash并继续，不提前终止整轮。
- F_native_20261101/：F实施后生成图像PDF、逐页自检、真实产品API与两份规则结果（E阶段尚未生成时不伪造）。
- F_pytest_20261101/及F专项：F实施后回归，保留首次失败与修正原因，不覆盖旧label。
- 独立加项扫描原件在data/scanned/，默认不入Git；B报告记录两个成功采集批次及429失败历史。

## 6. 已知未达标项与原因

1. 任务书§5.1说标题全变体缺失，但§5用true、附表末尾又用false表达，含义矛盾。独立实测14个变体的原字符串与去空白文本均有该标题，**没有复现“标题全FAIL”**；不伪造FAIL，也没通过改回填条件补数字。保留原始text供复核。
2. 旧透视基线raw31.8862%/28.2934%、order_free比例0.1108/0.0644与本轮不同。只验不崩+结论，不给raw上限；变换坐标/随机种子缺失不能强称同口径提升。即使本轮raw更低，也无代表性扫描准确率结论。
3. 真扫描原始文件已收5份1324页历史书，逐页无文字层；**现代已签合同扫描样本仍0**，无人工金标准、无这些真实扫描件的CER。不能把合成bench与历史书混一张准确率表。
4. 冷启动与热识别分开，E模型完整就绪124.328秒本来就超过90秒；90秒是就绪后单份条件，冷期需公共入口明确重试/未审查。F数字另列，不拿热态秒数冒充冷启动可用性。
5. 当前同SHA法规源按2026-10-22/31筛选23039，按2026-11-01筛选23160，是日期有效性过滤改变，并非源文件被本轮改写。原手册9分40秒是旧条件，不推成每次上界；本轮新隔离根426.276秒。
6. 单页模板、合成变体、CPU本机的证据范围有限；无跨机离线包重建、无任意真实复杂/跨页表格准确率，也没有主张任何材料已签署生效。

## 7. 可直接复现的命令

仓库根目录执行，输出label须换新值，不覆盖旧证据。所有输入均在仓库内，使用既有模型及库，不新增依赖。

```powershell
.venv/Scripts/python.exe -B -m pytest -q --tb=short
.venv/Scripts/python.exe -B scripts/w9_degraded_bench.py --variants clean200,gray,jpeg30,noise05,noise10,rot1,rot2,rot2_dskx,rot2_dsk,phone,phone_dsk,persp,persp_phone,shadow --out docs/reports/evidence/W9/<new-label>/degraded_scan.json
.venv/Scripts/python.exe -B scripts/run_w9_checks.py --label <new-label>
.venv/Scripts/python.exe -B scripts/w9_make_imaged_pdf.py --label <new-label> --verify-e2e
```

默认run_w9_checks依次跑全量、14变体、F专项测试/原生产品入口、低成本W8顺序/回填/分阶段测试；--stage可拆跑。全部检查继续收集原始日志，非零退出不冒称全通过。W7/W8旧证据只读；三个旧索引根不读不列；没有历史改写、没有push、没有部署路线变更、没有真库清理或外发LLM。
