# W8 第一轮报告

2026-10-30，按用户指定W8任务书C1→A→B→C→D→E六提交执行。本报告不自报验收通过，C性能门槛未达到。任务书316/160为旧计数，本机cb104bd完整基线418 passed /222 subtests /0 failed（308.12秒）；原测试不得减少。开工时W4问题清单已不存在，本轮未删除/重建。未push。

所有命令使用仓库`.venv/Scripts/python.exe -B`；复跑必须换新的输出路径，已有证据拒绝覆盖。基准均为现有文字PDF渲染，非真实扫描。输入SHA256 `1759c42d6fdb393c6394461c90cc304c6d05a386d998ec184769fe1de816818c`；PDFium200dpi渲染SHA `38f0d3c1f831ba9a1956d8b2ffa3360d58c679e559a59fc955507695f5b3c492`。PaddleOCR3.6.0/PaddleX3.6.1/PaddleCPU3.2.0，模型24推理文件792554135字节，未下载/更换权重、未装包/升级环境。

## commit 1｜C1独立复核（e6b3611）

- 改了什么：docs/reports/W8_plan_review.md:1 → 默认模型如实声明，八题逐项回答，仅该报告111行。
- 同口径前后数字：任务书基线316/160 → 本机收集与全量418/222；同一输入签署区原始编辑距离105 → 完整逻辑栏34。新进程基础加载探针58.655秒（导入38.628+构造20.027），不是Yuki热进程中10.3秒构造值。
- 命令：`.venv/Scripts/python.exe -B -m pytest -q --tb=short`；CER复现命令见A。完整回答见[W8_plan_review.md](W8_plan_review.md)。
- 新增测试：无。pytest：418 passed /0 failed，222 subtests。
- 没做/没验证：未切模型、未测替代模型整套优于当前方案，未冒充另调ChatGPT；未改主链条款切分。按栏后两方仍可能在同一ARTICLE段内，不宣称已解决主体归属。

## commit 2｜A签署区按逻辑栏输出（d723506）

- 改了什么：src/data_loader/ocr_worker.py:35 → 仅明确签署主体双栏按左主体/右主体输出；按rowspan/colspan识别逻辑列，普通金额表保持行序。structure_result保留HTML、rows、cells、span。scripts/w8_ocr_benchmark.py:1 → 固化实际模型快照、标准CER及原始矢量格逐项对拍；.gitattributes保护W8证据字节。
- 同口径前后数字：标准CER **15.7186%→5.0898%**，编辑距离105→34，参考668字符，假设658字符不变，非空白字符多重集不变。签署7组token次数与参考逐项相同。金额表11×8逻辑网格、74锚点，跨度位置74/74、token19/19；只有末尾冒号形态差异。
- 命令：`.venv/Scripts/python.exe -B scripts/w8_ocr_benchmark.py --phase a --output docs/reports/evidence/W8/<new-a>.json`。本轮真实推理初始化130.826秒、预测35.566秒；此为A正常优先级命令进程，C另用真实低优先级工作进程，不能把优先级/环境差异当单因素因果结论。原证据[a_native.json](evidence/W8/a_native.json)。
- 新增测试：

```text
tests/test_w8_ocr_order.py:test_signature_all_seller_fields_precede_buyer_without_character_edits
tests/test_w8_ocr_order.py:test_amount_table_remains_exact_row_major_with_seventy_four_anchors
tests/test_w8_ocr_order.py:test_serialized_table_objects_remain_unchanged
tests/test_w8_ocr_order.py:test_two_column_signature_is_supported
tests/test_w8_ocr_order.py:test_party_comparison_without_signature_fields_stays_row_major
tests/test_w8_ocr_order.py:test_cell_crossing_party_boundary_is_not_reordered
```

- pytest：424 passed, 222 subtests passed in 263.21s (0:04:23)；exit=0，0 failed。针对性26 passed /0 failed，29.87秒。
- 没做/没验证：没有通过改标点凑CER，没有动二维表或W7 A界面；A未回填漏标题。
- 本阶段错误及修正：诊断序列化误收像素数组，A历史提交的快照347115998字节。已告知用户并请求仅修订最新A；未取得授权，因此**没有改写历史**，B前向修复为91435字节，仅保留文字/框/表格。语义SHA前后一致，见[a_packaging.json](evidence/W8/a_packaging.json)。此历史大blob仍在本地Git历史，不称已从历史移除；新增脚本2MB封存上限避免重犯。

## commit 3｜B几何查漏与可观测诊断（9162574）

- 改了什么：src/data_loader/ocr_layout.py:35 → 表格/已有几何覆盖优先排除，同区域连续4字覆盖与完整碎片去重，候选互相去重，稳定插入不全页重排；非法分数/低分/缺失数组有诊断。src/data_loader/documents.py:89 → 保存layout_audit，并将未执行/补核警告带入真实input_warnings、上传及报告。快照体积错误在本提交前向修正。
- 主人追加确认的验收口径：**不得新增重复，保留原文合法重复，以几何对应和字符覆盖去重**。全文零4字重复与两个银行字段/两个主体违约标题冲突，不采用该字面规则。
- 同口径前后数字：对A真实原始模型输出后处理回放，**5.0898%→3.8922%**（34→26编辑距离）；缺失买受人违约责任0→1，新增超额重复4-gram=0，金额表74/74、token19/19、签署重复字段仍各2次。只接受原OCR索引60、score0.9918946、bbox[368,1558,576,1586]，插在原块22前。没有生成或更正字符。
- 命令：`.venv/Scripts/python.exe -B scripts/w8_ocr_benchmark.py --phase b --replay docs/reports/evidence/W8/a_native.json --output docs/reports/evidence/W8/<new-b>.json`；[b_replay.json](evidence/W8/b_replay.json)。这是回放，不伪装为另一次推理；C的两个真实工作进程运行已独立复现3.8922%。
- 新增测试：

```text
tests/test_w8_ocr_backfill.py:test_distinct_buyer_heading_is_not_rejected_by_generic_four_character_overlap
tests/test_w8_ocr_backfill.py:test_split_already_covered_label_is_not_reinjected
tests/test_w8_ocr_backfill.py:test_four_character_overlap_is_rejected_for_the_same_geometry
tests/test_w8_ocr_backfill.py:test_table_text_never_enters_backfill
tests/test_w8_ocr_backfill.py:test_existing_legitimate_repetitions_are_untouched
tests/test_w8_ocr_backfill.py:test_duplicate_uncovered_candidates_are_inserted_once
tests/test_w8_ocr_backfill.py:test_original_multi_column_block_order_is_never_globally_sorted
tests/test_w8_ocr_backfill.py:test_missing_global_ocr_is_observable_without_fabricated_content
tests/test_w8_ocr_backfill.py:test_mismatched_arrays_are_not_silently_zipped
tests/test_w8_ocr_backfill.py:test_punctuation_noise_and_low_confidence_are_not_blindly_added
tests/test_w8_ocr_backfill.py:test_non_probability_scores_are_rejected_with_visible_diagnostics
tests/test_w8_ocr_backfill.py:test_real_native_snapshot_combines_columns_and_backfill_without_duplicate_fields
tests/test_w8_ocr_backfill.py:test_loader_carries_incomplete_backfill_warning_into_input_metadata
```

- pytest：437 passed, 222 subtests passed in 298.16s (0:04:58)；exit=0，0 failed。初轮1 failed /436 passed /222 subtests，保留[b-full](evidence/W8/tests/b-full.txt)；失败是既有test_w3_llm的provider_error账本字段缺失。单测独立重跑1 passed（0.75秒），原全量重跑437 passed /0 failed。具体文件异常原因未捕获，**不称已修复**，未改LLM源码、模型配置或旧断言。
- 没做/没验证：不保证所有合法重复的完整语义归属。当前审计partial，另有低分“0”框(score0.526)未自动回填、警告可见；不是查漏完整金标准，也未改为句号。

## commit 4｜C表格模型分阶段后台加载（ce29ab9）

- 改了什么：src/data_loader/ocr_tables.py:8 → 基础3模型与后台5表格模型共享原流水线，成功后接回；src/data_loader/ocr_runtime.py:28 → 预热专用错误不得触发Rapid、记录基础/表格/完整进程时间，总加载预算不重置；ocr_worker.py主协议使用独立输出流和锁，避免后台日志污染；旧W7基准等待完整表格就绪再预测。默认CPU8、模型名称与权重保持。
- 同口径前后数字：A整路初始化130.826秒 → C8基础进程ready70.140秒、表格额外31.625秒、完整进程ready101.765秒；C4基础64.297秒、完整92.907秒，仅为配置探索。预测A35.566秒；C8就绪后首次40.734秒、第二次36.813秒；C4首次44.078秒、第二次35.938秒。C4首次不更快，不据挑最快一项改默认。首次成功请求之前有一次预热期版面检测请求，不称绝对冷推理。
- **原性能门槛：基础/完整ready≤15秒均未达到；首次预测≤29.12秒也未达到。** 两次配置均真实主路2表、74/74跨度、19/19 token、CER3.8922%；表格预热请求分别8.094/6.672秒明确重试，Rapid调用0；父进程未导入Paddle。不得用基础ready偷换完整ready或减掉导入来宣称15秒。
- 命令：`.venv/Scripts/python.exe -B scripts/w8_ocr_runtime_probe.py --output docs/reports/evidence/W8/<new-c>.json --threads 8`；[C8](evidence/W8/c_runtime_threads8.json)、[C4](evidence/W8/c_runtime_threads4.json)、[未达标判据](evidence/W8/c_acceptance.json)。探针诊断exit0只表示结构功能完成，不代表性能门槛通过。
- 导入定位：关闭PADDLE_PDX_EAGER_INIT后，新进程单独import仍40.473秒；[剖析](evidence/W8/c_import_profile.json)显示PaddleX通用模型、ModelScope、LangChain/SentenceTransformers等导入链。没有改SDK、做import绕过或升级环境。因固定依赖/CPU约束，不能承诺15秒；建议运维按基础75秒、完整180秒、单页实际约40—45秒预期，仍非正式性能验收保证。
- 新增测试：

```text
tests/test_w8_ocr_loading.py:test_constructing_base_wrapper_does_not_load_table_models
tests/test_w8_ocr_loading.py:test_text_page_uses_base_without_constructing_models_on_request
tests/test_w8_ocr_loading.py:test_table_page_during_prewarm_returns_pending_without_flat_or_empty_success
tests/test_w8_ocr_loading.py:test_background_load_attaches_original_table_pipeline_once
tests/test_w8_ocr_loading.py:test_missing_table_assets_are_failed_and_never_claimed_ready
tests/test_w8_ocr_loading.py:test_failed_factory_is_not_automatically_retried
tests/test_w8_ocr_loading.py:test_pending_primary_never_calls_rapid_fallback
tests/test_w8_ocr_loading.py:test_status_reports_partial_readiness_and_each_real_time_without_clamping
tests/test_w8_ocr_loading.py:test_api_shape_mismatch_is_rejected_before_fake_readiness
```

- pytest：446 passed, 222 subtests passed in 273.65s (0:04:33)；exit=0，0 failed。定向59 passed /0 failed、3 subtests（30.93秒）。
- 没做/没验证：未满足原15/29门槛，未缩模型换分、未改CPU默认来挑结果，未验证跨机启动或长期资源占用。

## commit 5｜D口径与运行文档修正（本报告首次提交，hash见交付回复/Git）

- 改了什么：docs/reports/W5_ocr_dependency.md §8.1、docs/reports/W7_round1_report.md §B → 表头明确旧Yuki参考匹配遗漏非标准CER，与保留标点Levenshtein分列；解释8.6176%主要是签署顺序，不是表格结构错误率。补Yuki105→58及本轮105→34两种展开的来源差异。金额表74锚点/19探针对拍与正文顺序分开。docs/ocr_runtime.md、docs/data_schema.md → 分阶段就绪与真实诊断字段，不新增数据库列。
- 同口径前后数字：只改说明，保留W7历史原始数，不重新生成旧基准。W5 §1—7原始字节保持，W7“当时未有逐格证据”与W8补充区分；源参照是原始PDF矢量层，任务书的人工真值声明归属Yuki，不冒称本轮做了新人工标注。
- 命令：本报告链接可逐个核对；E的本地完整性脚本检查冻结文件/旧历史前缀和口径字段。
- 新增测试：无。pytest：引用C同一产品代码的446 passed /0 failed、222 subtests；D仅改文档，未另跑全量或编一个新结果。
- 没做/没验证：不把一页模板的结构对拍推广为任意扫描件、真实金额、复杂/跨页表格的正确率。

## commit 6｜E对抗性自审（最后提交，实际hash见交付回复/Git）

D版本：E阶段尚未执行，下一提交用真实日志补齐六项清单、回归结果与界面证据；此处不凑通过。

## 总览与答辩口径

本轮A/B在同一公开模板页改善正文阅读顺序并找回漏标题，标准CER15.7186%→5.0898%→3.8922%；结构另有74锚点跨度与19探针的独立对拍证据。C保留表格能力、区分就绪阶段、阻止预热伪降级，但**没有完成15秒启动/29秒预测目标**。基础模型可用不等于完整结构可用，完整就绪时间原样报告。

答辩可表述：“已有离线文字层优先、结构OCR与真实降级；此次针对一个文字PDF渲染样本改善阅读顺序及漏检后处理，重建结果须人工核对；实际CPU初始化及每页时延见测量。”不能说“扫描性能已覆盖”“表格100%准确”“任意合同15秒处理”。

仍未覆盖：**无真实扫描代表集、无跨页表格、无复杂无线框/手写/侧转专项、离线包完整性与跨机复建未验**。未改用户原始数据、三个禁止索引、W7 A布局、LLM主模型配置、settings.json或凭据文件；OCR仅改加载次序和后处理，模型名/权重保持。未push。A历史快照错误由B前向精简，Git历史未被改写。
