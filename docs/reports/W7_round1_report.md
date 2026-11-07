# W7 第一轮执行报告

W14 引用说明：文中 W4 问题清单是当时未跟踪的本机材料，当前仓库无该文件。保留这一历史事实，不据此声称文件已入库；当前使用入口见 [交付运行手册](../交付运行手册.md)。
<!-- w14-retained-ref: docs/W4-问题清单-2026-10-28.md -->

2026-10-30；依据用户指定254行版W7指令（物理计数含尾空行255）。顺序C1→A→B→C2；起点50e838d；只在本仓库、仓库`.venv/Scripts/python.exe -B`执行，不push。本报告是执行和自检记录，留待Yuki独立验收，不自报验收通过。

|顺序|commit|范围|该阶段实际pytest|
|---|---|---|---|
|1 C1|43fadca5d328988d2122b95eab4b8512a21e7d32|只提交独立复核报告|未重跑全量，沿用Yuki基线387 passed /219 subtests|
|2 A|9ba29a727541e423977b477fc24b3b59cc85e758|仪表板布局、两条表格CSS及真实UI证据|针对性20 passed /21 subtests；未重跑全量|
|3 B|1359f8cdedf614294a7bafcfcf928d46f415b757|可选离线OCR产品路径、基准、测试|407 passed /219 subtests，235.36秒|
|4 C2|本报告所在提交，交付回复给出实际hash|对抗复审、修复、最终回归与本报告|418 passed, 222 subtests passed in 209.41s (0:03:29)|

第4个提交不能把自己的最终hash写进自身内容而保持同一hash；复验可用`git log -1 --format=%H -- docs/reports/W7_round1_report.md`取得它。本轮共四个commit，无amend/重写历史，完整hash以交付回复和Git为准。逐文件增删如下；PNG的`-/-`表示二进制，无文本行数。

## 1. C1：独立复核

复核模型：**用的是默认模型**，未切换、未另调用ChatGPT。报告：[W7_plan_review.md](W7_plan_review.md)，八题逐项回答。C1只新增该报告；临时探针不在C1代码提交中。原结果在`.runtime/w7-c1/`，C2另作[字节存档](evidence/W7/c1/README.md)，含脚本副本、结果、日志、SHA清单。

与Yuki不同/修正的五条结论：

1. 保留pypdf：同一22页去空白后22/22相同，未归一化原串0/22相同。PyMuPDF确实更快，但不能据字母数字一致就改原文/偏移刻度。C1整份pypdf1.222/1.064秒，PyMuPDF0.109/0.051秒；见[pdf_compare.json](evidence/W7/c1/pdf_compare.json)。
2. 旧CER实为匹配遗漏误差，对插入无惩罚；补保留标点的标准Levenshtein。反例旧0%而标准112.5%，小数点/百分号反例旧0%而标准11.7647%，不据旧指标宣称合同数值准确。
3. 结构主路确有版面重建，写“模型重建，需人工核对”；仅Rapid降级写“未做版面还原、表格结构已丢失”。
4. 加载实测49—73秒，不能承诺原10—47秒。首次未ready明确重试，后台持久进程加载，首屏与模型初始化分列。
5. 必须额外显式关闭table方向分类与region检测。C1 lean2文字页6.018/5.974秒、表格18.269秒/2表；未关table方向的lean为11.215/7.625/22.777秒。只覆盖这些输入，不宣称旋转表或所有合同都更快。

docTR/Surya/Marker/olmOCR/dots.ocr和混合路线均有一手链接、本机内存/CPU/依赖/离线判断；未安装或推理的替代路线明确未实测，未冒称全面优于现方案。普通Paddle OCR、结构不同配置及Rapid有本机记录。VL未重跑，沿用Yuki两次CPU超过600秒无结果的明确边界。

新增测试：0。pytest全量：C1未运行，387/219来自Yuki起点证据。没有用官方榜单替代本机效果。

|文件|+|−|
|---|---:|---:|
|`docs/reports/W7_plan_review.md`|104|0|

## 2. A：整行合同表与断词

只拆仪表板那一处od-grid-2，合同表和履约panel各占整行。dashboard-contracts/od-html/原Markdown、load_dashboard返回元组及绑定保持；版本对比与分析的两处od-grid-2保留。共享CSS只加min-width:640px、break-word/normal，没有nth-child字号修改、没有改:root。

新增pytest测试：0。针对性旧测试`tests/test_w3_ui.py tests/test_w4_readiness_ui.py`：20 passed /21 subtests，17.39秒；证据[a_static_and_tests.json](evidence/W7/table-wrap/a_static_and_tests.json)。A阶段没有重跑全量，不填一个虚构的A全量结果；最终全量见C2。

|视口|最终行高px|合同名行数|UUID行数|anonymous行数|UUID硬断点|时间戳硬断点|表内横滚|
|---:|---:|---:|---:|---:|---:|---:|---|
|1024|90|3|3|1|0|1|无|
|1280|90|2|3|1|0|1|无|
|1440|90|2|2|1|0|1|无|
|1920|69|2|2|1|0|0|无|

计算样式overflowWrap=break-word；TreeWalker逐字符Range按top归并，不以td高度推单列行数；非中文除最后一行只允许`-`/`:`结尾。1440修前实际行高153px，修后90px。以上为C2启用OCR后的复验，A原证据同为90/90/90/69。

截图：修前[1440](evidence/W7/table-wrap/before-queue-fixed/dashboard-1440.png)；A修后[1440](evidence/W7/table-wrap/after/dashboard-1440.png)；C2最终[1024](evidence/W7/table-wrap/final/dashboard-1024.png)、[1280](evidence/W7/table-wrap/final/dashboard-1280.png)、[1440](evidence/W7/table-wrap/final/dashboard-1440.png)、[1920](evidence/W7/table-wrap/final/dashboard-1920.png)。测量[最终JSON](evidence/W7/table-wrap/final/measure.json)。已直接看1024/1440截图核对布局。

共用表格回归：08-auth-library的1行90→90px；09-obligation的**两条真实记录**48/48→48/48px，不将两条记录说成空态。修前、修后、最终三组08/09截图均在table-wrap对应目录；[对比JSON](evidence/W7/table-wrap/regression_comparison.json)。本轮不改这两条记录。

初次before/measure.json无有效测量，旧空all()误报true，实际命令失败；原因是探针替换lifespan导致Gradio queue未启动，**不作为通过证据**。已保留该失败、修复探针并以before-queue-fixed替代；非产品页面失败。

|文件|+|−|
|---|---:|---:|
|`docs/design/components/styles.css`|2|2|
|`docs/reports/evidence/W7/table-wrap/a_static_and_tests.json`|13|0|
|`docs/reports/evidence/W7/table-wrap/after/08-auth-library.png`|-|-|
|`docs/reports/evidence/W7/table-wrap/after/09-obligation.png`|-|-|
|`docs/reports/evidence/W7/table-wrap/after/dashboard-1024.png`|-|-|
|`docs/reports/evidence/W7/table-wrap/after/dashboard-1280.png`|-|-|
|`docs/reports/evidence/W7/table-wrap/after/dashboard-1440.png`|-|-|
|`docs/reports/evidence/W7/table-wrap/after/dashboard-1920.png`|-|-|
|`docs/reports/evidence/W7/table-wrap/after/measure.json`|460|0|
|`docs/reports/evidence/W7/table-wrap/before-queue-fixed/08-auth-library.png`|-|-|
|`docs/reports/evidence/W7/table-wrap/before-queue-fixed/09-obligation.png`|-|-|
|`docs/reports/evidence/W7/table-wrap/before-queue-fixed/dashboard-1440.png`|-|-|
|`docs/reports/evidence/W7/table-wrap/before-queue-fixed/measure.json`|129|0|
|`docs/reports/evidence/W7/table-wrap/before/measure.json`|16|0|
|`docs/reports/evidence/W7/table-wrap/regression_comparison.json`|36|0|
|`scripts/verify_w7_ui.py`|218|0|
|`src/ui/workspace.py`|7|8|

## 3. B：逐页文字层 → 结构OCR → Rapid真降级

新增真实字段：`input_text_source`取text_layer/mixed_ocr/ocr_only；`structure_lost`；`input_ocr_pages`；`input_ocr_tables`；`input_unreviewed_pages`。AgentState仍为total=False。_read_pdf改为三元素返回并同步唯一调用点；非PDF固定text_layer，没有TXT/DOCX/JSON OCR分支。结构页保留原表HTML、行文本、rowspan/colspan、页码及未人工核验标记；Rapid一定structure_lost，上传回调与报告实际可见警告。不是数据库新列/DDL，不往金标准候选池写OCR。

默认OCR关闭；启用才由服务lifespan在后台启动两个持久工作进程。Web不导入Paddle、不在HTTP里构造模型；只配置不代表ready。页预算120秒、结构约80%并预留降级时间；卡住真终止进程，不无限重启；每份20个OCR页/180秒、单页800万像素。任一扫描页未成功则拒绝整份读取，不能将部分正文冒充全量。首次预热中须稍后重试；没有承诺10秒内完成。

依赖：requirements只新加RapidOCR1.4.4、PDFium5.8.0、Pillow12.2.0；Paddle3.6.0/PaddleX3.6.1/CPU3.2.0和所需extra放requirements-ocr.txt。没有安装/升级venv或系统包。现存模型/补充包复制进自有.runtime，24推理文件792,554,135字节，[预置清单](evidence/W7/model_preload.json)；不含VL/公式/额外方向等模型，不下载权重、不改系统映射。

首次主路因Paddle原生不接受中文绝对模型路径失败，见[attempt1](evidence/W7/ocr_benchmark_attempt1.json)，全部实际是Rapid，脚本exit1，未算结构成功。B已仅在私有工作进程切cwd并使用ASCII相对模型目录修好；最终actual_engine计数7次结构/7次Rapid，失败0。历史CPU4轮保留；threads8探索轮与pytest重叠，明确排除其时延结论。[运行上下文](evidence/W7/benchmark_contexts.json)。

### B基准数字

[ocr_benchmark.json](evidence/W7/ocr_benchmark.json)；命令`.venv/Scripts/python.exe -B scripts/w7_ocr_benchmark.py`。现有文字PDF以normal200dpi、moderate150dpi/blur0.4/JPEG80、strong120dpi/blur0.7/JPEG65降质渲染，页1/20加一张表格页；14次识别。结构CPU8、RapidCPU2，BLAS/OMP1；最终轮和pytest分开，没有同时跑本轮其它模型任务。包版本、输入/渲染/脚本SHA及每个样本正文均在JSON。未证实主机所有系统后台任务为零。

|normal输入|实际引擎|预测秒|Yuki参考匹配遗漏指标（非标准CER）%|标准CER（保留标点Levenshtein）%|表数|
|---|---|---:|---:|---:|---:|
|第1页|PP-Structure mobile|8.141|1.6949|6.1538|0|
|第20页|PP-Structure mobile|9.828|0.9662|2.0921|0|
|第1页|Rapid|2.875|1.6949|1.5385|0|
|第20页|Rapid|5.750|2.8986|5.4393|0|
|表格页|PP-Structure mobile|25.297|8.6176|15.7186|2|
|表格页|Rapid|8.188|7.1813|16.0180|0|

结构初始化58.109秒，Rapid1.000秒，独立于预测耗时；文字层整份22页1.016秒/46.182ms每页，OCR调用0、来源text_layer。W7当时只有单页模型输出证据；**W8补充逐格对拍**：独立GT由PyMuPDF find_tables从原始PDF矢量文字层自动抽取，与OCR路径独立；金额表11行×8列逻辑网格合并后为74个单元格锚点，跨度位置74/74一致、token探针19/19。唯一非空文本差异是“合计人民币金额（大写）：￥：”最后全角冒号识别为半角。本轮复验是自动向量层对照，不宣称新增人工标注。签署区顺序差异另行评价：完整签署逻辑栏（包含首行colspan表头）的编辑距离为105→34，标准CER15.7186%→5.0898%；8.6176%旧兼容指标主要受顺序影响，不能称表结构误差。Rapid不保留布局和表结构。

部分normal预测未在Yuki参考的±30%内，例如结构第20页9.828秒、Rapid第20页5.750秒。JSON和报告保留原值；渲染器、线程、IPC条件不同，但未做单因素归因，不宣称速度目标全部满足。标准CER保留小数点/百分号/否定词等，仅忽略空白，参考空则未知；PDF文本层只是比较参考，并非人工金标准。**没有真扫描件，只有现有PDF降质合成**，不写“扫描件性能已覆盖”。历史W5报告只追加[§8](W5_ocr_dependency.md#8-w7-ocr-分层实测与选型2026-10-30补充而非改写w5历史)，不改旧评估结论。

### B新增20项测试与实际结果

以下位于tests/test_w7_ocr_fallback.py，全部进入B最终全量；真实OCR只有一张现场生成的400×200中文PIL图、实际Rapid断言合同/100/30，无图片文件入库，未造全图PDF端到端验收。测试使用显式夹具的地方不冒称真实扫描：

```text
test_text_layer_never_requests_ocr
test_short_valid_signature_without_image_is_preserved
test_mixed_pages_keep_page_numbers_and_structure
test_all_ocr_pages_are_marked_ocr_only
test_switch_off_preserves_existing_partial_text_and_explicit_page_warning
test_switch_off_keeps_punctuation_text_as_the_legacy_reader_did
test_one_failed_scan_does_not_turn_mixed_document_into_success
test_blank_recognition_is_not_success
test_non_pdf_json_cannot_forge_ocr_metadata
test_table_spans_retained_without_markup_in_plain_rows
test_invalid_table_structure_is_rejected
test_primary_success_retains_structure
test_primary_timeout_or_exception_really_invokes_fallback
test_missing_primary_with_ready_rapid_is_explicitly_degraded
test_both_failed_do_not_return_success
test_not_ready_fails_immediately_without_model_construction_on_request
test_disabled_runtime_never_starts_workers
test_invalid_config_is_explicit
test_real_gradio_upload_and_report_callbacks_expose_structure_loss
test_real_rapidocr_small_chinese_image
```

B最终针对性：38 passed /6 subtests，16.19秒（含18项旧documents测试）；[b-unit-final](evidence/W7/tests/b-unit-final.json)。B最终全量：407 passed /219 subtests，235.36秒，exit0；[b-final](evidence/W7/tests/b-final.json)及[原始输出](evidence/W7/tests/b-final.txt)。早一轮406/219是新增UI警告测试前的结果，不替代最终407/219，也不用于并发下性能判断。没有新增slow标记或改pytest.ini； focused实际开销在60秒内，不以不同主机负载的全量差值冒充精确增量。

**旧测试只改授权的那一行：**tests/test_documents.py空白PDF错误正则由“W2 不做 OCR”改“OCR 兜底”；没有删测试或放宽断言，含第2页警告的原测试仍过，tests/test_w3_app.py的120秒预算未改。

|文件|+|−|
|---|---:|---:|
|`.gitattributes`|3|0|
|`README.md`|2|2|
|`docs/data_schema.md`|14|0|
|`docs/ocr_runtime.md`|47|0|
|`docs/reports/W5_ocr_dependency.md`|35|0|
|`docs/reports/evidence/W7/b_preservation.json`|6|0|
|`docs/reports/evidence/W7/benchmark_contexts.json`|6|0|
|`docs/reports/evidence/W7/model_preload.json`|159|0|
|`docs/reports/evidence/W7/ocr_benchmark.json`|1108|0|
|`docs/reports/evidence/W7/ocr_benchmark_attempt1.json`|341|0|
|`docs/reports/evidence/W7/ocr_benchmark_threads4.json`|1108|0|
|`docs/reports/evidence/W7/ocr_benchmark_threads8.json`|888|0|
|`docs/reports/evidence/W7/tests/b-final.json`|20|0|
|`docs/reports/evidence/W7/tests/b-final.txt`|6|0|
|`docs/reports/evidence/W7/tests/b-full.json`|20|0|
|`docs/reports/evidence/W7/tests/b-full.txt`|6|0|
|`docs/reports/evidence/W7/tests/b-unit-final.json`|18|0|
|`docs/reports/evidence/W7/tests/b-unit-final.txt`|2|0|
|`docs/reports/evidence/W7/tests/b-unit.json`|18|0|
|`docs/reports/evidence/W7/tests/b-unit.txt`|2|0|
|`requirements-ocr.txt`|7|0|
|`requirements.txt`|3|0|
|`scripts/run_w7_checks.py`|18|0|
|`scripts/w7_ocr_benchmark.py`|103|0|
|`scripts/w7_prepare_ocr_models.py`|38|0|
|`src/agents/state.py`|5|0|
|`src/api/workspace.py`|12|0|
|`src/data_loader/documents.py`|75|12|
|`src/data_loader/ocr_runtime.py`|203|0|
|`src/data_loader/ocr_worker.py`|106|0|
|`src/ui/workspace.py`|6|2|
|`tests/test_documents.py`|1|1|
|`tests/test_w7_ocr_fallback.py`|136|0|

## 4. C2：对抗复审、实际问题与最终验证

### 4.1 自己实现里找到并修复的问题

|问题|修复|证明|
|---|---|---|
|IPC发相对图像路径，结构子进程切cwd后找不到文件，导致无谓降级|父端先resolve绝对路径再发请求|真实轻量协议子进程使用不同cwd，修前失败、修后成功；不是假OCR样本|
|已配置启用但尚未start也显示正在后台预热|额外not_started状态，文案“尚未启动”|无模型构造的状态测试，修前preparing、修后not_started|
|短文字覆盖嵌套Form图像，顶层只查Image而跳过OCR|递归Form资源，有循环与深度保护|明确PDF路由夹具：识别确实被调用，页source=ocr/总来源mixed_ocr|
|短文字页内联图像不在XObject，漏过OCR|同时检查pypdf ContentStream的INLINE IMAGE|真实pypdf流解析的单位夹具，不造全图PDF端到端|
|0/负数/NaN预算仍派发任务，0还会重置为120秒|派发前校验有限正值，收结果再校验总deadline|3子测试均拒绝且两个引擎call均未调用|

原始红测：[c2-clean-red](evidence/W7/tests/c2-clean-red.txt)：5类断言失败，另3个预算子测试失败，pytest合计8 failed/5 passed。初次[c2-before-fixes](evidence/W7/tests/c2-before-fixes.txt)还含夹具先清目录后停进程的错误，不把它归成产品故障。第一次综合[c2-unit](evidence/W7/tests/c2-unit.txt)产品断言已过，仍有Windows临时cwd锁导致1项清理失败；已把协议夹具cwd换成稳定的自有.runtime，并确保先停进程再清临时文件，未删断言。

修后[c2-after-fixes](evidence/W7/tests/c2-after-fixes.json)：**11 passed /3 subtests，3.23秒**。测试没有新增第二张真实OCR图片。下列11项进入最终全量：

```text
test_relative_image_path_survives_different_worker_cwd
test_enabled_but_unstarted_does_not_claim_background_prewarm
test_short_text_over_nested_form_image_requests_ocr
test_short_text_over_inline_image_requests_ocr
test_cyclic_form_without_image_preserves_short_text
test_expired_page_budget_never_dispatches_a_model
test_actual_stalled_process_is_terminated_on_timeout
test_missing_model_is_a_real_worker_startup_failure
test_injected_missing_dependency_is_a_real_worker_startup_failure
test_worker_rejects_network_even_with_injected_engine
test_empty_primary_protocol_response_uses_real_fallback_call
```

真实故障走测：缺模型使真正的私有子进程初始化失败；缺依赖是**仅对子进程注入ImportError**，不是删除已装包；注入的Rapid构造器尝试连接即被离线开关拒绝，没有发网络请求；真实sleep进程在0.1秒任务预算后终止，poll确认退出、不再接任务；空文字协议结果不能算成功，实际调用降级方法。模型质量没有被这些注入测试验证，实际主路识别只由B基准证明。

实际文字层抽样：[c2_routing_spotcheck.json](evidence/W7/c2_routing_spotcheck.json)，seed739抽原PDF第7/12/16/6页，真实文字层均为text_layer，没有OCR调用；整份原字符串与pypdf原页拼接完全一致。混合/仅OCR/失败拒绝使用明确单位夹具；未虚构真实扫描PDF。

### 4.2 四宽与九页复验

命令：进程内启用CONTRACT_REVIEW_OCR_ENABLED=1，`.venv/Scripts/python.exe -B scripts/verify_w7_ui.py --phase final --tag w7-c2-20261030-1`。端口17875仅本机；专用匿名身份只读现有真库，SQL事件拒绝写操作，提醒调度器不启动；索引只在本轮自有.runtime新目录准备，不读三个禁止根。

首屏startup_ui_latency **0.0550983秒/HTTP200**；最初OCR=preparing，Web进程paddle/paddleocr/paddlex模块均未加载。九页结束时Rapid已就绪、结构仍预热，随自有服务关闭而停止；**此轮没有等待结构ready**，结构就绪/58.109秒来自单独B基准，不能混为同一轮事实。

|页key|最终body_chars|原基线|
|---|---:|---:|
|01-dashboard|655|612|
|02-upload|645|555|
|03-review|6347|6304|
|04-collaboration|1326|1283|
|05-report|15050|15007|
|06-version-diff|504|461|
|07-analytics|663|620|
|08-auth-library|831|788|
|09-obligation|765|722|

9/9 HTTP200，内容均不少于(基线−14)×0.98，iframe0。新增OCR可见说明使文字数增加。四档断词结果见A表；08/09表格行高仍为90与48/48。真库前后行快照一致，被拦写SQL0；不是把现有数据复制成假业务结果。探针已停止自己的Web/OCR/新索引准备进程，不停止用户原服务。

### 4.3 最终回归、静态与保护

最终命令：`.venv/Scripts/python.exe -B scripts/run_w7_checks.py --label c2-full`；实际`418 passed, 222 subtests passed in 209.41s (0:03:29)`。原始命令、exit、日志见[c2-full.json](evidence/W7/tests/c2-full.json)/[txt](evidence/W7/tests/c2-full.txt)。在387/219基线上新增31项测试、3项子测试；保留全部原测试名/旧120秒预算。没有用少跑测试冒充更快。

本轮自有聚焦静态：`scripts/verify_w7_static.py --label verified`，**17/17**，见[static-verified.json](evidence/W7/static-verified.json)：1156个明确保护文件哈希不变、原测试名保留、唯一旧测试断言改动合授权、dashboard回调不变、其余两处grid不变、:root不变、CSS恰为两条授权替换、W5历史只追加、金标准/W3等冻结文件不变。没有把这套聚焦检查说成Yuki的独立37项static。

新文件全部显式暂存后，同一组检查再次17/17，见[static-staged.json](evidence/W7/static-staged.json)，密钥模式检查包含新增存档与报告。提交前另对W7全部暂存证据与工作区逐字节比对，并核对本报告的逐文件numstat及本地链接，不靠Git的行尾显示推测原始字节一致。

字节核对发现A阶段5份JSON在旧Git提交里被CRLF→LF归一化；工作区原始输出仍是CRLF。C2按B已添加的W7 `-text`规则，对这5个明确文件重新暂存原始字节，不改测量、不重跑或覆盖原文件。解析对象逐份相等，见[artifact_eol_preservation.json](evidence/W7/artifact_eol_preservation.json)；C2 numstat中这些JSON整文件增删是**仅行尾变化**。全部证据暂存字节与工作区一致后才提交。

初次[static-final.json](evidence/W7/static-final.json)为16/17：CSV使用read_text后与原始Git内容只在一侧归一化换行，产生误报；同轮1156份文件的原始SHA检查已全部相等。未改CSV，改为按.gitattributes计算Git blob hash再与基线比较；修后17/17。原失败保留，不把它说成候选池数据被修过。

Yuki的`D:/Yuki/scripts/w7_reverify.py --stage static`**未执行**：源码836—842行会is_dir/scandir/stat受保护的laws-chroma，与本轮禁触纪律冲突。没有伪造它的通过结果，也没改Yuki脚本。自有检查加禁止目录审计钩子，按明确文件名单核验，不遍历索引。三个禁止根均未打开/列目录；不为“证明未动”反而扫描它们。

仅四个明确提交，不git add -A，不push，不改真库/既有raw/processed/splits/reviews，不改W3封存报告、字体源或金标准候选。docs/W4-问题清单-2026-10-28.md继续未跟踪。15条共享依赖冲突仍是历史环境事实；本轮声明依赖并没有验证全新机器安装、完整跨机离线交付或真实扫描质量。没有安装GPU/VL、下载权重或扩展方向/公式/图表/印章能力。

### 4.4 C2逐文件增删

第4个提交的实际hash由交付回复给出；下表来自提交前暂存区numstat，包含本报告。二进制截图只记文件，不编行数。

|文件|+|−|
|---|---:|---:|
|`docs/ocr_runtime.md`|2|0|
|`docs/reports/W7_round1_report.md`|293|0|
|`docs/reports/evidence/W7/artifact_eol_preservation.json`|41|0|
|`docs/reports/evidence/W7/c1/README.md`|7|0|
|`docs/reports/evidence/W7/c1/inventory.json`|171|0|
|`docs/reports/evidence/W7/c1/lean.json`|51|0|
|`docs/reports/evidence/W7/c1/lean2.json`|51|0|
|`docs/reports/evidence/W7/c1/manifest.json`|80|0|
|`docs/reports/evidence/W7/c1/ocr.json`|32|0|
|`docs/reports/evidence/W7/c1/pdf_compare.json`|208|0|
|`docs/reports/evidence/W7/c1/probe.py.txt`|116|0|
|`docs/reports/evidence/W7/c1/rapid.json`|32|0|
|`docs/reports/evidence/W7/c1/rapid.log`|3|0|
|`docs/reports/evidence/W7/c1/run_modes.py.txt`|12|0|
|`docs/reports/evidence/W7/c1/structure.json`|32|0|
|`docs/reports/evidence/W7/c1/structure.log`|16|0|
|`docs/reports/evidence/W7/c1/table.json`|27|0|
|`docs/reports/evidence/W7/c1/table.log`|31|0|
|`docs/reports/evidence/W7/c2_routing_spotcheck.json`|51|0|
|`docs/reports/evidence/W7/static-final.json`|82|0|
|`docs/reports/evidence/W7/static-staged.json`|82|0|
|`docs/reports/evidence/W7/static-verified.json`|82|0|
|`docs/reports/evidence/W7/table-wrap/a_static_and_tests.json`|12|12|
|`docs/reports/evidence/W7/table-wrap/after/measure.json`|459|459|
|`docs/reports/evidence/W7/table-wrap/before-queue-fixed/measure.json`|128|128|
|`docs/reports/evidence/W7/table-wrap/before/measure.json`|15|15|
|`docs/reports/evidence/W7/table-wrap/final/08-auth-library.png`|-|-|
|`docs/reports/evidence/W7/table-wrap/final/09-obligation.png`|-|-|
|`docs/reports/evidence/W7/table-wrap/final/dashboard-1024.png`|-|-|
|`docs/reports/evidence/W7/table-wrap/final/dashboard-1280.png`|-|-|
|`docs/reports/evidence/W7/table-wrap/final/dashboard-1440.png`|-|-|
|`docs/reports/evidence/W7/table-wrap/final/dashboard-1920.png`|-|-|
|`docs/reports/evidence/W7/table-wrap/final/measure.json`|486|0|
|`docs/reports/evidence/W7/table-wrap/regression_comparison.json`|35|35|
|`docs/reports/evidence/W7/tests/c2-after-fixes.json`|17|0|
|`docs/reports/evidence/W7/tests/c2-after-fixes.txt`|2|0|
|`docs/reports/evidence/W7/tests/c2-before-fixes.json`|25|0|
|`docs/reports/evidence/W7/tests/c2-before-fixes.txt`|133|0|
|`docs/reports/evidence/W7/tests/c2-clean-red.json`|25|0|
|`docs/reports/evidence/W7/tests/c2-clean-red.txt`|62|0|
|`docs/reports/evidence/W7/tests/c2-full.json`|20|0|
|`docs/reports/evidence/W7/tests/c2-full.txt`|6|0|
|`docs/reports/evidence/W7/tests/c2-unit.json`|27|0|
|`docs/reports/evidence/W7/tests/c2-unit.txt`|37|0|
|`scripts/verify_w7_static.py`|89|0|
|`scripts/verify_w7_ui.py`|7|1|
|`src/data_loader/documents.py`|27|4|
|`src/data_loader/ocr_runtime.py`|14|3|
|`tests/test_w7_adversarial.py`|166|0|
