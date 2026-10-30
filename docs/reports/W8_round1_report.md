# W8 第一轮交付报告

2026-10-30；本地main按C1→A→B→C→D→E六个提交交付，未push、未改写历史。以下按任务书第9节逐提交汇报。当前指令已修订为A≤6.5%、A+B≤5%、基础75秒/完整180秒/表格页33秒；C早期证据中的15/29秒旧判据保留作历史记录，**不再用旧门槛评价现版任务**。本报告不宣称全部验收通过，09真实履约数据与75秒稳定上界仍有缺口。

原cb104bd实测基线418 passed /222 subtests /0 failed（308.12秒），不是旧报告316/160；本轮最终457 passed, 222 subtests passed in 280.95s (0:04:40)，exit=0，**0 failed /222 subtests，新增39项**。W4问题清单开工前已移出，未删除、恢复或提交。所有命令均使用仓库`.venv/Scripts/python.exe -B`，复跑须新标签/输出路径。

输入：`data/raw/chinese_contracts/beijing-official-contracts/originals/67c0297b41ecec12898c8e99.pdf`第1页。PDF SHA256 `1759c42d6fdb393c6394461c90cc304c6d05a386d998ec184769fe1de816818c`；200dpi PNG SHA256 `38f0d3c1f831ba9a1956d8b2ffa3360d58c679e559a59fc955507695f5b3c492`。PaddleOCR3.6.0 / PaddleX3.6.1 / CPU Paddle3.2.0；未换权重，24个推理文件792554135字节，五表格模型640414347字节。样本为文字PDF渲染，非真实扫描。

## commit 1｜C1独立复核（e6b3611）

- 改了什么：docs/reports/W8_plan_review.md:1 → 八题独立回答，仅报告111行；如实声明使用默认模型，未另调ChatGPT。
- 同口径前后数字：当时任务316/160旧计数→真实418/222；同一签署区编辑距离105→34。独立冷进程导入38.628秒、基础构造20.027秒，入口到基础ready58.655秒，不能把同进程二次构造10.3秒当完整启动。
- 命令：`.venv/Scripts/python.exe -B -m pytest -q --tb=short`；原文与可复算来源见[独立复核](W8_plan_review.md)。
- 新增测试：无。pytest：418 passed /0 failed /222 subtests。
- 没做/没验证：未改代码、条款切分、主体抽取；两方仍可能落同一ARTICLE段。C1当时阈值、GT归属与现版指令不同之处，以下以修订指令及实测为准。

## commit 2｜A签署区按主体整块输出（d723506）

- 改了什么：src/data_loader/ocr_worker.py:35 → 依据colspan/rowspan求逻辑坐标，仅识别明确签署主体对照；左方全部字段→右方全部字段。金额表仍行主序，HTML、rows、cells及合并跨度保持。E追加每格一行及“住所/法定代表人”换行，均只改空白。
- 同口径前后数字：**标准CER15.7186%→5.0898%（≤6.5%）**，编辑距离105→34，分母668；非空白字符多重集完全相同。7组签署token次数与参考一致。金额表11×8逻辑网格、合并后74锚点，跨度位置74/74、token探针19/19。
- 命令：`.venv/Scripts/python.exe -B scripts/w8_ocr_benchmark.py --phase a --output docs/reports/evidence/W8/<new-a>.json`；[真实原始输出](evidence/W8/a_native.json)。A本次独立直接命令初始化130.826秒、预测35.566秒，与C低优先级子进程并非单因素实验。
- 新增测试：

```text
tests/test_w8_ocr_order.py:test_signature_all_seller_fields_precede_buyer_without_character_edits
tests/test_w8_ocr_order.py:test_amount_table_remains_exact_row_major_with_seventy_four_anchors
tests/test_w8_ocr_order.py:test_serialized_table_objects_remain_unchanged
tests/test_w8_ocr_order.py:test_two_column_signature_is_supported
tests/test_w8_ocr_order.py:test_party_comparison_without_signature_fields_stays_row_major
tests/test_w8_ocr_order.py:test_cell_crossing_party_boundary_is_not_reordered
```

- pytest：424 passed, 222 subtests passed in 263.21s (0:04:23)，exit=0，0 failed /222 subtests。A定向26 passed，29.87秒。E仅对本轮新测试增加更严格换行断言，没有放宽旧断言。
- 没做/没验证：不解决ARTICLE段内主体归属，不改真实字符凑分。金额表唯一非空文本差异为最后全角冒号→半角；74/74指跨度位置，**不是全文逐字100%正确**。
- 本阶段失误：像素数组误入A提交，a_native.json历史blob347115998字节；B已前向精简到91435字节，语义SHA保持，见[包装修正](evidence/W8/a_packaging.json)。遵照现版指令，本轮不重写历史；历史大blob仍在，不能称已清除。封存脚本有2MB守卫，交付检查有5MiB单文件上限。

## commit 3｜B几何查漏与可见诊断（9162574）

- 改了什么：src/data_loader/ocr_layout.py:35 → 表格/已覆盖几何先排除，同区域字符覆盖再去重，对原块稳定插入，保留真实text/score/bbox；无overall或异常坐标/分数留下未执行/补核警告。src/data_loader/documents.py:89 → 持久化layout_audit并带入input_warnings。E移除跨区域全串相同即拒绝分支，避免误删合法重复。
- 用户明确口径：**不得新增重复，以几何对应及字符覆盖去重，保留原文合法重复**；不采用全文零4字重复。
- 同口径前后数字：A真实输出回放，**5.0898%→3.8922%（≤5%）**、距离34→26；买受人违约责任0→1，新增超额4字片段0；银行/执照各2次。只接受OCR索引60，score0.9918946，bbox[368,1558,576,1586]，原块22前插入，金额表74/74、19/19不变。
- 命令：`.venv/Scripts/python.exe -B scripts/w8_ocr_benchmark.py --phase b --replay docs/reports/evidence/W8/a_native.json --output docs/reports/evidence/W8/<new-b>.json`；[B回放](evidence/W8/b_replay.json)，明确是回放。C与E另有真实原生识别复现。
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

- pytest：437 passed, 222 subtests passed in 298.16s (0:04:58)，exit=0，0 failed /222 subtests。首次全量1 failed /436 passed，失败是既有LLM账本测试，原日志[b-full](evidence/W8/tests/b-full.txt)保留；独立重跑1 passed/0.75秒，原全量重跑通过。具体原因未捕获，未修改LLM代码/配置/旧断言，不宣称修复。
- 没做/没验证：查漏状态仍partial，低分“0”框(score0.526)未自动填，警告可见；不能宣称完整人工金标准，不自动纠正为句号。

## commit 4｜C共享基础管线、后台加载表格（ce29ab9）

- 改了什么：src/data_loader/ocr_tables.py:16 → 基础3模型先ready，后台校验并构造原5表格模型、原子接回同一管线；src/data_loader/ocr_runtime.py:28 → 独立表格状态及基础/表格/完整时间，180秒总预算不重置；ocr_worker主协议用独立stdout和锁，避免后台日志破坏JSON。预热表格请求明确重试，不调用Rapid冒充。
- 同口径前后数字：A直接初始化130.826秒；C8进程基础70.140秒、表格追加31.625秒、完整101.765秒，成功识别40.734/36.813秒。C4基础64.297、表格28.610、完整92.907秒，预测44.078/35.938秒。两组均2表、74/74、19/19、CER3.8922%，早期请求明确预热、Rapid调用0。保留CPU默认8，不挑配置改默认。
- 现版75/180/33门槛：上述独立C基础/完整时间通过，预测两次均超33；不把原历史15/29判据冒充现版结论。E按指定脚本三次最小值复测，见下节；并发UI/索引冷启动基础曾108.859秒，**75秒不是稳定上界**。
- 命令：`.venv/Scripts/python.exe -B scripts/w8_ocr_runtime_probe.py --output docs/reports/evidence/W8/<new-c>.json --threads 8`；[C8](evidence/W8/c_runtime_threads8.json)、[C4](evidence/W8/c_runtime_threads4.json)。首次成功前有一次预热期版面检测，不称绝对冷推理。新脚本已采用现版75/180/33；旧证据按原始判据保留。
- 导入剖析：`.venv/Scripts/python.exe -B scripts/w8_profile_import.py --output docs/reports/evidence/W8/<new-import>.json`；关闭急切初始化后单独import仍40.473秒，[剖析证据](evidence/W8/c_import_profile.json)。未改SDK/升级依赖或做导入绕过。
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

- pytest：446 passed, 222 subtests passed in 273.65s (0:04:33)，exit=0，0 failed /222 subtests；定向59 passed /3 subtests，30.93秒。
- 没做/没验证：不换小模型，不宣称长期时延/资源占用或跨机性能保证；没有拿减掉导入的构造时间替代完整ready。

## commit 5｜D口径与运行文档（7c736f5）

- 改了什么：docs/reports/W5_ocr_dependency.md §8.1、docs/reports/W7_round1_report.md §B → 明确“Yuki参考匹配遗漏指标（非标准CER）”与“保留标点Levenshtein标准CER”，8.6176%主要受签署顺序影响，非表结构错误率；补105→34及11×8/74锚点/19探针。docs/ocr_runtime.md、docs/data_schema.md补分阶段状态、layout_audit。本报告首次由D加入，E封存最终结果。
- 同口径前后数字：文档释义改变，W7历史基准未重算；W5 §1—7字节SHA256仍`12db912815e21dd7e6cd088bd8714335bbd4d5a0f9d6c8d9053bb1bcbf269cb6`。GT是**PyMuPDF find_tables从原始PDF矢量文字层自动抽取的独立GT**，非人工标注，本轮无新增人工金标准。正文阅读顺序与表结构跨度独立评价。
- 命令：完整性检查见E；相关报告：[W5](W5_ocr_dependency.md)、[W7](W7_round1_report.md)。
- 新增测试：无。pytest：引用C同一产品代码446 passed /0 failed /222 subtests，D仅改文档，未伪造新一轮回归。
- 没做/没验证：单页模板跨度一致不能推广为任意扫描、真实金额、跨页或无框线表格100%正确。

## commit 6｜E对抗自审与最终封存（第六提交，hash见git log/交付回复）

- 改了什么：src/data_loader/ocr_runtime.py:94 → EOF期间表格预热状态改failed并置完成事件；scripts/w7_ocr_benchmark.py:31 → 主路永久失败时停止等待未启动表格。ocr_worker.py/table_body追加每格一行；ocr_tables.py:9 → 三个SDK精确版本校验，位于模型与网络隔离操作前；ocr_layout.py去重严格限同区域。scripts/verify_w8_ui.py:1 → 无凭据文件、只读真库、独立临时身份范围的真实UI探针；scripts/w8_delivery_check.py:1 → 指定清单冻结校验、旧测试不减少、体积上限、禁止项/字节与秘密扫描。
- 同口径前后数字：最终[几何回放](evidence/W8/e_geometry_replay.json)仍15.7186%→5.0898%→3.8922%，新增超额4字片段0、74/74、19/19；每格换行和异地合法重复修复未改变本页非空白字符序列。所有实际原生复测都走仓库OcrRuntime，没有另建OCR管线。
- 最终指定命令：`.venv/Scripts/python.exe -B D:/Yuki/scripts/w8_reverify.py --label codex-e-release-20261030 --stage cer`（复跑须新label）；[原始检查](evidence/W8/yuki-release/cer_check.json)、[完整命令输出](evidence/W8/yuki-release/command.stdout.txt)、[原生输出](evidence/W8/yuki-release/cer_result.json)。**5 PASS /1 FAIL，单页33秒未达标，命令exit=1**；基础进程ready **71.828秒**、表格追加 **31.047秒**、完整进程ready **102.875秒**。三次预测 **42.813 / 46.812 / 36.000秒**，最小 **36.000秒**、中位 **42.813秒**；按指定“三次最小值”规则也未达标，不隐去初次与中位数。前一次指定脚本原始记录保留为[yuki-reverify](evidence/W8/yuki-reverify/cer_check.json)，94.328秒完整、三次48.797/42.625/30.797（6 PASS /0 FAIL）；不能只挑前次通过结论。这些原生输出与最终几何修复回放在本页非空白字符序列一致。
- 真实UI：`.venv/Scripts/python.exe -B scripts/verify_w8_ui.py --phase final --tag <new-tag>`（OCR启用、SMTP/LLM关闭）；[测量JSON](evidence/W8/table-wrap/final/measure.json)与[08截图](evidence/W8/table-wrap/final/08-auth-library.png)、[09截图](evidence/W8/table-wrap/final/09-obligation.png)。9/9 HTTP200、无iframe；四宽1024/1280/1440/1920仪表板行高90/90/90/69。08真实合同90像素保持，09两条**空态**48/48像素保持，**不是两条真实履约记录**。只读清点[obligation_inventory](evidence/W8/obligation_inventory.json)确认obligations **0条**；对应真实记录验收缺少数据，不补造日期。库业务快照前后相同、拦截写入0；页面首个HTTP响应0.070秒是监听已启动后的请求耗时，非应用冷启动。并发冷索引/UI负载下基础ready108.859秒，表格尚预热时停止，完整ready为null，不能伪填0。
- UI身份范围说明：全新内存探针nonce仅在本次隔离app映射既有合同owner，使用全新无持久化浏览器context；未读取已存cookie/密码文件。它验证真实页面和数据布局，**不是认证验收**。数据库凭据只取专用进程变量或隐藏输入；自有17878端口已关闭，未停其他服务。
- 自审清单（PARTIAL保留，不合并成全部通过）：

|项目|结果|证据范围|
|---|---|---|
|静默失败|PASS|missing overall emits unavailable + warning; real upload/report callbacks show it|
|假成功|PASS|table failure gives explicitly tagged Rapid or OcrUnavailable for empty fallback; prewarm does not invoke Rapid|
|A+B重复注入|PASS|real snapshot replay: missing heading once, bank/license twice, spans74/74 and tokens19/19; excess4grams empty|
|Rapid误触发|PASS|Rapid path never enters structure_result; explicitly injected fixture|
|08/09行高与真实数据|PARTIAL|08 actual contract90px; 09 empty states48/48px; DB obligations=0, not two real records|
|真实耗时|PARTIAL|phase times and all prediction runs disclosed; prescribed three-run-min gate assessed separately from first/median; UI base108.859s exceeds75s|
|离线模型完整性|PASS|five table assets checked; missing assets fail; Python socket access denied in workers; no downloads or replacement|
|下游结构与警告|PASS|serialized tables unchanged, _read_pdf carries layout audit/warnings; real upload/report callbacks; no chain edits|
|版本和SDK合法性|PASS|exact PaddleOCR3.6.0/PaddleX3.6.1/Paddle3.2.0 check; actual native predict passes SDK settings validation; no validation bypass|

- 新增测试（本阶段11个；隔离故障注入不冒充真实扫描验收）：

```text
tests/test_w8_adversarial.py:test_incompatible_sdk_is_rejected_before_native_model_construction
tests/test_w8_adversarial.py:test_identical_legal_text_at_disjoint_locations_is_not_globally_deduplicated
tests/test_w8_adversarial.py:test_eof_during_table_prewarm_resolves_state_instead_of_staying_preparing
tests/test_w8_adversarial.py:test_actual_hanging_table_process_is_terminated_within_total_startup_budget
tests/test_w8_adversarial.py:test_background_native_stdout_does_not_corrupt_real_worker_protocol
tests/test_w8_adversarial.py:test_injected_table_failure_performs_only_explicitly_tagged_fallback
tests/test_w8_adversarial.py:test_injected_table_failure_plus_empty_fallback_cannot_return_success
tests/test_w8_adversarial.py:test_rapid_path_never_uses_signature_or_layout_backfill
tests/test_w8_adversarial.py:test_missing_overall_warning_reaches_actual_upload_and_report_callbacks
tests/test_w8_adversarial.py:test_diagnostic_snapshot_never_visits_image_pixels
tests/test_w8_adversarial.py:test_legacy_benchmark_stops_waiting_when_primary_permanently_failed
```

- pytest：最终命令`.venv/Scripts/python.exe -B scripts/run_w8_checks.py --label e-final-release`；**457 passed, 222 subtests passed in 280.95s (0:04:40)，exit=0，0 failed /222 subtests**，[完整输出](evidence/W8/tests/e-final-release.txt)。较418新增39项，所有旧测试文件保持。定向30 passed/35.64秒；另有45 passed/34.96秒。封存前一轮455/222也通过；随后两个新边界测试加入及更严格式断言，故以本次457为准。
- 故障与修正保留：E最初4 failed/5 passed，含EOF状态缺陷、旧基准等待函数测试及两个Windows临时工作目录释放失败；分别修产品状态、等待判据和测试进程EOF退出清理，未弱化断言。新增版本检查首次定向2 failed/43 passed，是失败检查位于worker网络隔离之后导致同进程Gradio事件循环受影响；移到隔离操作之前，45项原定向重跑通过。原日志均在[tests](evidence/W8/tests)。
- 静态复现：`.venv/Scripts/python.exe -B scripts/w8_delivery_check.py --staged --output docs/reports/evidence/W8/<new-static>.json`；[冻结校验](evidence/W8/e_static.json)中1155份文件一致、35个旧测试文件未变（AST415个定义、实际收集418项），与基线对比UI/主链/依赖配置无变化。按指定清单逐文件校验，不遍历三个禁止索引。所有W8证据单文件≤5MiB、JSON≤2MB，目前最大653192字节。暂存字节与秘密扫描另记[e_staged](evidence/W8/e_staged.json)。
- 外部静态命令：`.venv/Scripts/python.exe -B D:/Yuki/scripts/w8_reverify.py --label codex-e-static-final-20261030 --stage static`；[最终结果](evidence/W8/yuki-static/final-static.json)、[完整输出](evidence/W8/yuki-static/command.stdout.txt)：**17 PASS /1 FAIL，exit=1**，唯一F4为A历史331MiB blob；本轮按指令不重写历史。首次[16/2结果](evidence/W8/yuki-static/initial-static.json)还将报告“不是人工标注/无新人工标注”的否定句误判为人工声明；改成明确“非人工/未做”后D4通过，未改外部脚本或事实边界。
- 没做/没验证：无真实扫描代表集、跨页/复杂无线框/手写/侧转专项，未做人工标注，离线包跨机完整性未验；没有真库新增/删改、模型下载、环境安装/升级、主模型/凭据/settings变更，也未碰W7 A布局及契约式主链。

## 总览与答辩口径

A/B改善这一公开模板渲染页的签署阅读顺序并恢复遗漏标题，标准CER15.72%→5.09%→3.89%；金额表跨度与token分别74/74及19/19，唯一冒号识别差异仍保留。C提供基础/表格/完整就绪与真实失败状态，表格未ready时不冒充成功；最后一轮现版33秒门槛未达到，前次达到也不足以承诺稳定时延，首次/中位数及并发超75秒样本全部公开。功能测试通过不等于所有性能与业务验收通过；09真实两条履约记录因真库0条未验证。

答辩可说：“系统采用文字层优先、结构OCR与明确标记的降级；本轮在一个文字PDF渲染样本上改善签署顺序与漏检回填。表结构参照来自原PDF矢量层自动GT，重建结果仍须人工核对；CPU就绪分阶段、单页耗时有原始测量。”不能说“已覆盖真实扫描”“任意表格100%准确”“所有请求33秒内”“09两条真实记录已验收”。A历史347MB快照仅在工作树前向精简，本轮不改历史；六提交均本地，未push。
