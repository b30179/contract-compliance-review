# W10 收尾报告（2026-11-05）

冻结源码：cd7a4d8de006d6653539a63b5bbff52c91ab2913。本报告补齐A3旧工具漏项，并将最新完整回归的原始日志与本次原生14变体分别绑定到最新已提交源码；全量日志来源由并发工作提供，不冒称本执行新跑；不宣布整个系统全部验收通过。

## 1. 提交与作者

本轮各任务及后续补核的作者/提交者均为b30179 <2394252752@qq.com>；没有push。

|任务|提交|标题|
|---|---|---|
|A|a87d574|W10 A: 规范灰度与纠偏对照并统一标题存在字段|
|B|e5ec3ea|W10 B: 按检测几何的签署主体区域验证字段次数|
|C|63e7679|W10 C: 核验全部OCR执行目标并记录D02保留理由|
|D|802a936|W10 D: 钉住PyMuPDF并验证干净造件与只读快照复用|
|E|5bfba48|W10 E: 对齐交付口径并校准文档源码行号|
|原证据归档|973dc75|W10 收尾：归档最终 bench/pytest 证据并对齐交付文档|
|E引用补核|73b8702|W10 E 补核: 修正速查引用并区分源码与证据提交|
|A3工具补漏|c3bd5ca|W10 A 补漏: 统一W8可执行复测工具的标题存在字段|
|并发回放交付|4fe7b3f|W10: 单步调试与状态回放（逐步执行六个节点并与存档逐项比对）|
|并发回放修复|cd7a4d8|W10: 回放比对更稳也更可诊断（耗时类行不参与比较，不一致给出差异行）|

## 2. 问题、证据、改法、验收

A—E完整提交正文见[evidence/W9/W10_archive_20261103/commits.json](evidence/W9/W10_archive_20261103/commits.json)。73b8702修复速查空行引用和浮动HEAD措辞；c3bd5ca只修正两份W8可执行复测工具的三处输出字段常量，AST证明其余表达式不变，旧原始JSON/日志未改。最终证据归档提交只含文档与新证据，hash在git log和交付回复给出。

## 3. 全量尾行与失败尝试

```text
584 passed, 257 subtests passed in 214.28s (0:03:34)
```

最新已完成完整回归为0 failed；原始日志由并发工作产生，其进程退出码本执行未直接观测。完整输出见[evidence/W9/W10_latest_full_20261105/pytest.txt](evidence/W9/W10_latest_full_20261105/pytest.txt)。584为原552门槛加W10 A—E的22例、节点重试4例、回放6例；257 subtests不低于239。本执行此前在c3bd5ca独立完整实跑578/257/0（206.98秒），并在cd7a4d8独立复核6例回放（7.84秒、exit0），然后重新跑原生14变体。

|尝试|原始尾行|原因与处理|
|---|---|---|
|W10_post_A3_pytest_20261105|1 failed, 578 passed, 256 subtests passed in 241.98s (0:04:01)|临时守卫误拦Windows临时文件opener；只修守卫，上传项定向1/3通过|
|W10_post_A3_pytest_v2_20261105|1 failed, 582 passed, 257 subtests passed in 202.72s (0:03:22)|主目录并发新增未提交回放用例；1个一致性失败，后由并发工作4fe7b3f/cd7a4d8修复并交付584项完整回归；本执行另独立核验6例|
|W10_frozen_pytest_20261105|3 failed, 577 passed, 255 subtests passed in 242.36s (0:04:02)|隔离夹具缺少.venv调用路径，且原始语料根junction改变路径报错；复制真实语料、复用现有venv后2/2定向通过|

没有修改产品代码或测试断言来处理以上环境问题；并发回放实现由其作者提交修复，本执行未改写其实现。两次定向探针和每次失败的完整日志均在本报告第5节清单。

## 4. 原生14变体

源码HEAD=cd7a4d8de006d6653539a63b5bbff52c91ab2913；source_worktree_changed=false；原始JSON：[evidence/W9/W10_latest_bench_20261105/degraded_scan.json](evidence/W9/W10_latest_bench_20261105/degraded_scan.json)。以下raw CER保留标点，不当作现代真实扫描件准确率。

|变体|raw CER%|SHA前12位|识别秒|门槛|
|---|---:|---|---:|---|
|clean200|3.8922|38f0d3c1f831|26.971923|PASS|
|gray|3.8922|afdeecaf7442|25.999610|PASS|
|jpeg30|6.5868|652a7d266ed2|26.097252|PASS|
|noise05|4.9401|f8674738f392|29.299112|PASS|
|noise10|5.3892|6a96aba52be6|31.717666|PASS|
|rot1|1.1976|593b368c32f2|21.094450|PASS|
|rot2|4.0419|d8d066b26264|21.302815|PASS|
|rot2_dskx|4.0419|4c50eee864fb|24.603090|PASS|
|rot2_dsk|2.2455|70c52caf4c3f|22.879529|PASS|
|phone|3.1437|67eb53f38863|19.882338|PASS|
|phone_dsk|3.1437|833cab0c5763|19.137161|PASS|
|persp|4.1916|e9b44877ec7b|21.457516|PASS|
|persp_phone|3.4431|06979222cbd9|18.136221|PASS|
|shadow|4.1916|ce67f629e01d|22.175264|PASS|

每项2表、正常结构structure_lost=false、两个标题存在字段true；实际检测到两个签署主体区域，五字段每主体各1、合计各2，区域违规为空。14个PNG SHA均不同。所有既定门槛保持；透视两项仍只要求不崩与有真实规则结论。L灰度与黑白RGB的像素可相同，不同PNG编码SHA不证明多一种视觉退化；两旋转控制输入角不同，不能据此直接比较纠偏算法优劣。

新子进程基础ready 54.250秒、表格追加18.672秒、完整ready 72.922秒、外层等待73.671秒；未清OS缓存，CPU8。单页最慢31.717666秒，冷预热单列。

## 5. 所有本轮新文件与行数

以f46a348至cd7a4d8的W10提交和本次自有证据为范围：91项入Git、7项ignored来源元数据，共98项；排除他人单独归档的docs/plans；已经提交的并发回放文件按当前W10提交范围列入。二进制不伪造文本行数。完整机器清单见[evidence/W9/W10_completion_20261105/checks.json](evidence/W9/W10_completion_20261105/checks.json)。

|新文件|行数|交付|
|---|---:|---|
|data/scanned/W10_modern_search_20261103/aossig.source.txt|229|ignored，仅本机|
|data/scanned/W10_modern_search_20261103/contract_archive_cli.source.txt|368|ignored，仅本机|
|data/scanned/W10_modern_search_20261103/forestry.source.html|788|ignored，仅本机|
|data/scanned/W10_modern_search_20261103/hansig.source.txt|49|ignored，仅本机|
|data/scanned/W10_modern_search_20261103/manifest.json|90|ignored，仅本机|
|data/scanned/W10_modern_search_20261103/nanjing.source.html|266|ignored，仅本机|
|data/scanned/W10_modern_search_20261103/scid.source.txt|204|ignored，仅本机|
|docs/reports/W10_completion_20261105.md|205|Git|
|docs/reports/W10_round2_report.md|184|Git|
|docs/reports/W10_回放与单步调试说明.md|77|Git|
|docs/reports/evidence/W9/W10_A3_followup_20261105/static.json|34|Git|
|docs/reports/evidence/W9/W10_A3_guardfix_20261105/checks.json|29|Git|
|docs/reports/evidence/W9/W10_A3_guardfix_20261105/pytest.txt|2|Git|
|docs/reports/evidence/W9/W10_A_targeted_20261103/check.json|10|Git|
|docs/reports/evidence/W9/W10_A_targeted_20261103/pytest.txt|2|Git|
|docs/reports/evidence/W9/W10_A_transform_20261103/transforms.json|359|Git|
|docs/reports/evidence/W9/W10_B_targeted_20261103/check.json|22|Git|
|docs/reports/evidence/W9/W10_B_targeted_20261103/pytest.txt|2|Git|
|docs/reports/evidence/W9/W10_C_targeted_20261103/D02_decision_probe.json|7|Git|
|docs/reports/evidence/W9/W10_C_targeted_20261103/check.json|22|Git|
|docs/reports/evidence/W9/W10_C_targeted_20261103/pytest.txt|2|Git|
|docs/reports/evidence/W9/W10_D1_clean_20261103/checks.json|73|Git|
|docs/reports/evidence/W9/W10_D1_clean_20261103/create.txt|0|Git|
|docs/reports/evidence/W9/W10_D1_clean_20261103/environment.txt|1|Git|
|docs/reports/evidence/W9/W10_D1_clean_20261103/generator.txt|1|Git|
|docs/reports/evidence/W9/W10_D1_clean_20261103/install.txt|430|Git|
|docs/reports/evidence/W9/W10_D1_clean_20261103/pip_check.txt|1|Git|
|docs/reports/evidence/W9/W10_D1_clean_generator_20261103/imaged/contract-image-only.pdf|二进制|Git|
|docs/reports/evidence/W9/W10_D1_clean_generator_20261103/imaged/metadata.json|19|Git|
|docs/reports/evidence/W9/W10_D2_corpus_20261103/historical_integrity.json|69|Git|
|docs/reports/evidence/W9/W10_D2_corpus_20261103/modern_search_decisions.json|90|Git|
|docs/reports/evidence/W9/W10_D_validation_20261103/check.json|23|Git|
|docs/reports/evidence/W9/W10_D_validation_20261103/pytest.txt|2|Git|
|docs/reports/evidence/W9/W10_D_validation_20261103/validation_probe.json|37|Git|
|docs/reports/evidence/W9/W10_E_refs_20261103/reference_check.json|819|Git|
|docs/reports/evidence/W9/W10_E_refs_20261103/semantic_review.json|68|Git|
|docs/reports/evidence/W9/W10_archive_20261103/commits.json|42|Git|
|docs/reports/evidence/W9/W10_archive_20261103/execution_audit.json|226|Git|
|docs/reports/evidence/W9/W10_archive_20261103/final_references.json|793|Git|
|docs/reports/evidence/W9/W10_archive_20261103/integrity.json|50|Git|
|docs/reports/evidence/W9/W10_archive_20261103/new_files.json|358|Git|
|docs/reports/evidence/W9/W10_completion_20261105/checks.json|1657|Git|
|docs/reports/evidence/W9/W10_completion_20261105/cleanup.json|17|Git|
|docs/reports/evidence/W9/W10_completion_20261105/execution_audit.json|1005|Git|
|docs/reports/evidence/W9/W10_completion_20261105/frozen_environment_fix.json|25|Git|
|docs/reports/evidence/W9/W10_completion_20261105/frozen_setup.json|54|Git|
|docs/reports/evidence/W9/W10_completion_20261105/guard_bench.py.txt|63|Git|
|docs/reports/evidence/W9/W10_completion_20261105/guard_directory_fix.py.txt|60|Git|
|docs/reports/evidence/W9/W10_completion_20261105/guard_frozen.py.txt|63|Git|
|docs/reports/evidence/W9/W10_completion_20261105/guard_initial.py.txt|58|Git|
|docs/reports/evidence/W9/W10_completion_20261105/latest_setup.json|7|Git|
|docs/reports/evidence/W9/W10_final_bench_20261103/bench.txt|14|Git|
|docs/reports/evidence/W9/W10_final_bench_20261103/checks.json|36|Git|
|docs/reports/evidence/W9/W10_final_bench_20261103/degraded_scan.json|10514|Git|
|docs/reports/evidence/W9/W10_final_bench_20261103/rot2_after_table.png|二进制|Git|
|docs/reports/evidence/W9/W10_final_bench_20261103/rot2_before_table.png|二进制|Git|
|docs/reports/evidence/W9/W10_final_bench_20261103/variants.jsonl|14|Git|
|docs/reports/evidence/W9/W10_final_pytest_20261103/checks.json|27|Git|
|docs/reports/evidence/W9/W10_final_pytest_20261103/pytest.txt|11|Git|
|docs/reports/evidence/W9/W10_frozen_bench_20261105/bench.txt|14|Git|
|docs/reports/evidence/W9/W10_frozen_bench_20261105/checks.json|36|Git|
|docs/reports/evidence/W9/W10_frozen_bench_20261105/degraded_scan.json|10515|Git|
|docs/reports/evidence/W9/W10_frozen_bench_20261105/rot2_after_table.png|二进制|Git|
|docs/reports/evidence/W9/W10_frozen_bench_20261105/rot2_before_table.png|二进制|Git|
|docs/reports/evidence/W9/W10_frozen_bench_20261105/variants.jsonl|14|Git|
|docs/reports/evidence/W9/W10_frozen_environment_probe_20261105/checks.json|38|Git|
|docs/reports/evidence/W9/W10_frozen_environment_probe_20261105/pytest.txt|2|Git|
|docs/reports/evidence/W9/W10_frozen_pytest_20261105/checks.json|27|Git|
|docs/reports/evidence/W9/W10_frozen_pytest_20261105/pytest.txt|39|Git|
|docs/reports/evidence/W9/W10_frozen_pytest_v2_20261105/checks.json|26|Git|
|docs/reports/evidence/W9/W10_frozen_pytest_v2_20261105/pytest.txt|9|Git|
|docs/reports/evidence/W9/W10_handoff_20261105/checks.json|1053|Git|
|docs/reports/evidence/W9/W10_latest_bench_20261105/bench.txt|14|Git|
|docs/reports/evidence/W9/W10_latest_bench_20261105/checks.json|36|Git|
|docs/reports/evidence/W9/W10_latest_bench_20261105/degraded_scan.json|10518|Git|
|docs/reports/evidence/W9/W10_latest_bench_20261105/rot2_after_table.png|二进制|Git|
|docs/reports/evidence/W9/W10_latest_bench_20261105/rot2_before_table.png|二进制|Git|
|docs/reports/evidence/W9/W10_latest_bench_20261105/variants.jsonl|14|Git|
|docs/reports/evidence/W9/W10_latest_full_20261105/checks.json|12|Git|
|docs/reports/evidence/W9/W10_latest_full_20261105/pytest.txt|16|Git|
|docs/reports/evidence/W9/W10_latest_replay_probe_20261105/checks.json|27|Git|
|docs/reports/evidence/W9/W10_latest_replay_probe_20261105/pytest.txt|2|Git|
|docs/reports/evidence/W9/W10_post_A3_pytest_20261105/checks.json|27|Git|
|docs/reports/evidence/W9/W10_post_A3_pytest_20261105/pytest.txt|16|Git|
|docs/reports/evidence/W9/W10_post_A3_pytest_v2_20261105/checks.json|27|Git|
|docs/reports/evidence/W9/W10_post_A3_pytest_v2_20261105/pytest.txt|17|Git|
|docs/reports/evidence/W9/W10_replay_20261105/trace.json|722|Git|
|docs/reports/evidence/W9/W10_retry_pytest_20261104/pytest.txt|20|Git|
|scripts/replay_review.py|81|Git|
|scripts/w10_validation.py|85|Git|
|src/agents/replay.py|251|Git|
|src/data_loader/ocr_signature.py|34|Git|
|tests/test_w10_agent_retry.py|99|Git|
|tests/test_w10_bench_variants.py|59|Git|
|tests/test_w10_ocr_targets.py|71|Git|
|tests/test_w10_replay.py|114|Git|
|tests/test_w10_sig_region.py|53|Git|
|tests/test_w10_validation.py|34|Git|

## 6. 未达标项与限制

- 现代已签合同扫描样本仍0；历史5份1324页仅版式参考，合成退化CER不能替代真实扫描准确率或人工金标准。
- D02通用正文重复次数守恒仍未修，保留单向覆盖的理由及反例在W10_round2_report.md第2节；本轮按任务允许的不改理由分支交代。B只证明五个签署字段的区域次数。
- 多GPU/跨设备兼容未实测；组件可用不等于设备匹配。
- 开发中并发回放用例的失败过程保留在第3节；后续由其作者提交修复，当前完整日志584项及独立6例验证另行归档，不把旧失败记录删去。
- 干净venv复现D1为Nov3已归档证据；本次复用现有venv，没有重新安装依赖。

## 7. 按A—E逐条对拍

|验收项|实际结果|结论|
|---|---|---|
|A1|L单通道，14个不同SHA；gray CER=3.8922%≤4.5%|满足|
|A2|rot2_dsk与rot2_dskx SHA不同；两者CER≤8%，注入角与实估角均记录|满足|
|A3|W9链路及两份W8可执行工具统一heading_present；除获准的一句历史说明和原始证据外无旧名|补漏后满足|
|B|两个检测主体区域；每字段各1、合计2；14项区域违规为空，既有表格断言随全量通过|满足|
|C-D02|保留理由与反例完整，未宣称已修正文重复守恒|按允许分支交代|
|C-D04|逐实际执行目标核验，失败目标明确留痕，6例针对测试随全量通过|满足；设备兼容仍未验|
|D1|仅钉PyMuPDF1.27.2.2；独立干净venv安装/pip check/实际造件原始证据保留|满足|
|D2|SHA/许可/material_kind台账一致；现代已签样本新增0、仍0|现代语料目标未达到|
|D3|584项完整日志由cd7a4d8并发交付提供；本执行在此提交独立验证6例回放并重新实跑14变体，新label归档|满足冻结提交验证|
|E1|三文档131处引用核对，10条定义逐条一致；速查新14项引用绑定本次JSON实际行|满足|
|E2|手册与速查使用同一次索引集合、OCR预热与识别耗时，旧426.276秒明确历史|满足|

## 8. 禁止路径、依赖与副作用

- data/indexes：未读取、列目录或写入；没有全量索引重建，没有使用laws-chroma或两处既有w4隔离根。
- .runtime：仅使用主人批准的验证例外。旧OCR模型/额外库只读，旧W9验证源只读；本次新夹具、日志和副本读写。原真实验证源前后树哈希=f6e59ff612a312ec8980c4457b0f7aef54268c927c20dacbbee8b335af2818cc，7文件409526302字节，一致；真实原件没有被Chroma打开。隔离环境先复制验证源，bench再查询新副本，链路在frozen_setup.json和本次JSON明确记录。
- docs/plans：本执行未读内容、未修改、删除或暂存；之前由他人f82c0d6单独归档的历史不属于本执行，不声称现在仍未跟踪。
- 主venv只读复用；隔离环境的.venv只是指向原venv的调用别名，没有安装或升级；依赖清单除原授权PyMuPDF外未变。
- 门槛、既有测试、tables四键与结构/降级语义不改；新增layout_audit条目stage约束随全量通过。
- 旧W7/W8/W9原始证据未覆盖；不push、无remote、无历史重写、无Docker、无真库迁移/业务记录写入、无真实LLM或SMTP外发。
- 所有本次守卫源码和返回的子进程审计摘要均归档；它们是Python审计事件，不宣称原生I/O逐调用全覆盖。
- 并发回放实现由其作者提交，本执行不覆盖其工作；固定提交的独立检出用于防止混入开发中的用例。并发提供的584项日志不纳入本执行审计覆盖声明。不是通过改测试或降低门槛取得结果。
