# W41回报：真实规模闸门、授权例外与证据瘦身

本轮按§2→§3→§4实施。基线取自实际冻结HEAD `9b9a6467a3ba3ee0ddcef39a5ceada0c6a507f70`，不是抄指令数字。整体状态`not_all_gates_passed`：**G3仍未通过**，原因已收窄为原有SQLite字节漂移；index.py已正式登记授权例外。其他门禁如下，不用重置旧字节基线换取通过。

| G1–G7 | 实测 | 结果 |
|---|---|---|
| G1 | 1409 passed, 268 subtests passed in 300.11s (0:05:00) | 通过 |
| G2 | 43/41/0/2 | 通过 |
| G3 | 238/239匹配；2授权例外已登记；旧SQLite差异仍未批准；原字面未通过 | 未通过 |
| G4 | unauthorized_paths=[]；forbidden_additions=[]；原8项用户资料保留 | 通过 |
| G5 | 真实23160/23784放行；25001拒绝；所有native/seed调用0；四处显式25000 | 通过 |
| G6 | README/附录原始SHA未变；accuracy=null/pending及扩库负结果保留；未读.env | 通过 |
| G7 | external_requests=0；provider_response_calls=0；actual_model=null；blocked_external_attempts=0 | 通过 |


## 1. 默认上限与四处显式传参

`build_index`最终默认`max_documents=25_000`；`batch_size=64`及1..64上限不变，None仍是显式关闭，完整合格目标计数包含恢复/增量，未改按批数规避上限的规则。

| 文件 | 调用行 | 显式max_documents行 | 值 |
|---|---|---|---|
| src/rag/index.py | 471 | 472 | 25000 |
| src/rag/index.py | 583 | 584 | 25000 |
| src/services/index_worker.py | 86 | 87 | 25000 |
| src/services/review.py | 205 | 206 | 25000 |


三个产品文件的AST除“默认20k→25k、四处新增显式关键字”外与开工版本完全相同（`boundaries.json::only_requested_source_AST_changes`）；eligible_law、FILTER_POLICY、向量参数、规则/排序/方向层未改。

必须有总量闸门：历史16万条级索引两次触发`chromadb_rust_bindings.pyd`的`0xC0000005`（exit 3221225477），依据W41任务§2.4及W40历史记录，本轮未重现。阈值也必须容纳正常语料，否则23,160/23,784在新环境会直接失败。旧完整快照可复用不能替代全新目标的preflight验证。

## 2. 真实语料双向preflight实测

| 输入 | 原始行/合格行 | 修复前20k | 修复后25k | 建目录拦截次数 | native/seed/实际目录 |
|---|---|---|---|---|---|
| default | 30523/23160 | 拒绝 | 放行 | 1 | 0/0/False |
| r5 | 23784/23784 | 拒绝 | 放行 | 1 | 0/0/False |
| synthetic_25001 | 25001/25001 | 拒绝 | 拒绝 | 0 | 0/0/False |


日期2026-11-17，原`FILTER_POLICY=sqlite-current-three-dates-v1`。两个真实JSONL由原_snapshot/eligible_law构造真实spec，计数为`len(spec['record_hashes'])`。全新空目标进入build_index，在第一次mkdir执行前抛截停信号，证明通过上限而没有写目录、seed或调用原生客户端。25,001输入是明确合成的独立record_id夹具，被ValueError提前拒绝，错误为：`索引构建拒绝：合格记录 25001 条超过总量上限 25000 条；请显式准备不超过上限的分片后分别构建。尚未创建快照或打开原生索引。`。

真实放行仅证明preflight；**没有声称已完成23k条原生构建或验证其内存安全**。None仍只在3条合成夹具上验证。前后原始输出分别见`W41/before/preflight/stdout.log`、`after/preflight/stdout.log`及`preflight_before.json`/`preflight_after.json`。

两个真实输入文件SHA：default=`2c4dd286ceddace1c79bc3c7660f3b4e4b674cedc719ad333b92cf7e37c465bc`；r5=`648b74321051b37a48a621bee6afbcc6dacde64c3c377d7ad1d9eb6a4cc7a151`。21项闸门/调用点测试通过；回归中对真实测得长度的缓存重放明确标为unit replay，不能替代上述真实文件执行。

指令§1有一处历史描述差异：W40的20,000片资源实验是真实法条，而非合成输入（W40/index_guard.json::selection/shard_sha256），但它确实没有验证完整23k新目标的默认放行；本轮补齐。

## 3. G3新口径逐项、授权例外与原字面结果

原文：**原字面未通过**。位置：`W41/boundaries.json::original_archived_literal.statement`；旧原件`W40/checks.json::gates.G3`及`docs/reports/W40_report.md`保留原字面未通过事实，未删改。

| 授权路径 | before：W34c原始SHA | W41开工SHA | after SHA | 授权 |
|---|---|---|---|---|
| src/agents/report_generator.py | 61c7acce43c195bed0198aca62f1d529b8879da5c5cecdf8122f8a8b0073638d | d3f9047ab418e9dc1b0938873aae853e62a45a92e2a7d4dd40f25da4fa2804a6 | d3f9047ab418e9dc1b0938873aae853e62a45a92e2a7d4dd40f25da4fa2804a6 | W36 approval inherited by W41 §3.1 |
| src/rag/index.py | 5dc6fb2593320633169def6d20bc2377b615dbe807653f606150699dd890bd85 | ba0661618c3c8b95628128cc52d4be080147c9227ca8646d95f360282958c4b7 | 6c023c41a4c678fb6cdee003d3e81dbdb1140782daeb56d55fb7d7d3ffca22ac | W41 §2 and §3.1; default 25,000 and explicit caller policy |


`inherited_authorized_modified`只指向report_generator。index的5dc6fb…是W34c原始参考；W41开工活动文件是W40的ba066161…，两者分别列出，不把原始before冒充本轮开工SHA。

新口径239项按继承W36批准值核验：排除新授权index；report_generator按W36已批SHA且本轮没变，因此仍在239项内，并另列继承例外。实测238/239匹配。保护成员仍240，未删成员、未归一换行、未放宽逐字节判定。两条例外已列；六SHA和两个W32树MATCH；新G3仍有下列旧差异，**未通过**：

| 未授权基线差异 | 继承批准SHA | 开工/本轮实测SHA | 本轮改变 |
|---|---|---|---|
| data/indexes/laws-chroma/snapshot-77b9dca1e83dbc29765edffc/chroma/chroma.sqlite3 | ef31cceab21952b04645feb28b59a8d611f93141c87f02820bffce6bc4ebe4d7 | beef7ad33f6c72cd76c6254c9b84429e26aaad44780983cd9e4015e0cdfb0b29 | False |


这份Chroma SQLite差异开工前已存在，本轮未改变；没有批准其新基线，也没有修原库。不能用index授权一并掩盖它。W34c原始零线仍含历史report_generator与index差异，完整列表保留在`original_archived_literal.differences`。

## 4. 证据瘦身、size-pack与逐文件字节/SHA

| 文件 | before字节 | after字节 | before SHA256 | after SHA256 |
|---|---|---|---|---|
| docs/reports/evidence/W40/corpus_alignment.json | 7718321 | 34837 | 31ea32bd6f2ecc87838273345961accb2567a93784f322815a65af2d12e477d2 | 7ad6ee06c5f8ef35d20b3a15d8054dfda29b21f0198d90feb64f636ff82bed71 |
| docs/reports/evidence/W40/corpus/final/inventory.json | 7689094 | 2017 | f0ee912595cf26b86f0f7d4fb15aaca346b1c772780e1ec0650e4a6648190a30 | 37c820a682016a2c88de55b5e50ff4a6489efc5b01f290b2c7eb4f0d6f6eeb0c |
| docs/reports/evidence/W40/corpus/inventory.json | 7689075 | 7689075 | 871e59d5c48266429b9ef124f0edef9e5aa2dd4ad4411f093c2ebd11b4766267 | 871e59d5c48266429b9ef124f0edef9e5aa2dd4ad4411f093c2ebd11b4766267 |


三文件合计23096490→7725929字节。唯一完整库存保留在`W40/corpus/inventory.json`，原字节与SHA完全不变；另两份是字段名、计数、原SHA、基准SHA及差异清单。差异保留独有指标、同分母对照、逐对位次、原路径与说明，原完整JSON可逐字节重建，不是仅“指标看着相同”。

`compatibility.json`验证三个旧读取器展开后均得原完整SHA；重放全部六份原始逐对结果重新汇总也得同一SHA。W40脚本已支持引用，后续aggregate输出引用而非复制整份inventory；未运行会重写README/附录/旧报告的main。资源脚本明确区分生产25k默认和显式20k资源实验上限，本轮没有运行建库实验。

Git count-objects处理前：

```text
count: 20
size: 64.20 KiB
in-pack: 7452
packs: 2
size-pack: 81.56 MiB
prune-packable: 8
garbage: 0
size-garbage: 0 bytes
```

处理后：

```text
count: 0
size: 0 bytes
in-pack: 7250
packs: 1
size-pack: 80.45 MiB
prune-packable: 0
garbage: 0
size-garbage: 0 bytes
```

开工实测size-pack为81.56MiB，指令所述84.70MiB不是本轮基线。替换当前文件不会删除历史可达blob；本轮执行一次64m窗口内存、16m delta cache、单线程的标准repack重算delta。refs/HEAD未变，fsck退出0，三份历史完整blob仍与开工SHA一致；没有改写提交历史、删引用或请求prune。实际命令/耗时/原始输出在`pack_measurement.json`、`repack.stdout.txt`与`after/repack/command.json`。

**≈60MiB目标未达到：81.56→80.45MiB。** 对象诊断`pack_diagnosis.json`与`verify_pack.stdout.txt`显示，三份历史库存实际物理压缩占4537230字节（约4.3270MiB，其中一份已是delta）；不能把当前树减去15MB直接当成历史pack减去15MB。两份既有OTF字体物理占用27960044字节，它们属于本轮范围外；这里说明占用构成，不把字体归因为W40增长。历史56.74MiB也不是本轮可直接恢复的已测基线。本轮保留全部引用和判断依据，不擅自扩到资产外置或历史重写来追数字。

旧W40 manifest继续记录W40时点的SHA，本轮两条授权瘦身的before/after另记在`evidence_slimming.json`；不能因本轮授权变更就重写旧manifest。其余W40证据231份逐字节MATCH，包括完整库存和六份原始逐对结果。

## 5. 回归命令、退出码与同分母数字

两次均为`.venv/Scripts/python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py`，外部物理副本、nohup后台运行，包含W34专项，未与裸tests数字混用。

- before：exit=0，1398 passed, 268 subtests passed in 291.65s (0:04:51)。
- after：exit=0，1409 passed, 268 subtests passed in 300.11s (0:05:00)。
- 新增7项闸门/生产入口回归、4项引用完整性测试；旧测试未改来迁就实现。通过的窄测为21项闸门、4项引用；失败的首次引用测试保留原日志，其原因是准备脚本把CSS误当Python哈希键、随后未检查退出码就启动了缺文件测试，修复副本准备后复跑通过，未改产品逻辑。
- before的全部Python源字节等于开工快照；after全部Python源字节等于当前原仓库，子进程测试前后源字节不变（source_binding.json）。
- 所有被监督进程Windows GetProcessMemoryInfo观测峰值工作集最大597975040B，门槛1,300,000,000B；原始逐进程OS峰值在各command.json，未错时相加。原data/runtime与冻结目录拒写，原生索引仅在外部物理副本；本轮真实库native重建为0。

## 6. number_gate四元组

before：`43/41/0/2`；after：`43/41/0/2`，顺序total/matches/mismatches/withdrawn。total由41个活动check与2项withdrawn相加；不把43写成43项通过。两个命令均为`.venv/Scripts/python.exe -B scripts/w13_verify_numbers.py --format json`；完整stdout/exit与源摘要保存在before/numbers及after/numbers。

## 7. 未授权面、冻结面与本轮文件

unauthorized_paths=`[]`；forbidden_additions=`[]`；未授权源码变化=`[]`。原有8项用户未跟踪资料原样保留。README、附录和W41任务书SHA不变；旧规则/排序/方向代码、标签和评测集未改。

开工后HEAD由9b9a646推进到独立提交7ad7d9e，内容仅W38任务书同步。本轮没有编辑、暂存或回退该路径。`independent_committed_changes`保存提交/路径及“工作区与新HEAD相同”的核验；`raw_global_outside_scope_paths`保留全局差异，G4评估本轮改动时才排除这项已独立提交的外部变化。它不是把本轮越界改动静默忽略；测试源码字节绑定仍逐文件验证。

| 冻结文件 | 实测SHA256 | 判定 |
|---|---|---|
| scripts/w32_direction_bench.py | f611c84d650013cc8b81fcd99481a362a47172d3004f206aee42b1baab646248 | MATCH |
| src/services/direction.py | 4d546f950b556fc7e994a779a1a065f2256ace21b8f3f5c81a1841b48eac13a3 | MATCH |
| scripts/w32_direction_cache.py | 4c3bb813a583ebf5b9906f113da56707d126a6206cb36b853aef88786a606463 | MATCH |
| scripts/w37_direction_human_eval.py | 98217b157886b5a55640c84ca2285ce0a73cfbe355c9f88a5bbb0a78ed96f207 | MATCH |
| tests/test_w37_direction_human_eval.py | 34244bfe7ef1e1c6a6e757aa601a67799031983d4b3c056a32539ad1ff4f5d03 | MATCH |
| src/rag/domain_tier.py | c34726007ea6090708ec3004872370bb31afebd5bb3382bfef64aac3e5ddfb9e | MATCH |


| 证据树 | 文件数 | 实测树SHA256 | 判定 |
|---|---|---|---|
| docs/reports/evidence/W32 | 136 | a35fef5fb6920d48653136bee5d1a4e4d5f5c69520e83872c1c5b0790805b87f | MATCH |
| docs/reports/evidence/W33 | 200 | 192e5ef3939ace99b4110670b10aa485143513e464eb1c8616ed7af6e89f8a15 | MATCH |
| docs/reports/evidence/W34c | 646 | 0edd39202b988c0ed5877354e759d8e4b795435ac69de4c99c4ad4673cbf7178 | MATCH |
| docs/reports/evidence/W35 | 223 | 1317c77ce0a5d9255365ea01a4c1e03c5705bc9b12f8d7b0bcf889241ad02af6 | MATCH |
| docs/reports/evidence/W36 | 165 | 22616b03ff002f2d3eff86e4bf001b8eb08c8eb4c8202785eb1c351487f60b99 | MATCH |
| docs/reports/evidence/W37 | 99 | c8fdc951cbfb93ce75ae6909e851a087522509722467fae4ec2c48763a46b228 | MATCH |
| docs/reports/evidence/W32/cache_replay | 8 | 77001d6e0e54c9a9f7e96eff19e5cfc5d082b1a37a78da9f92603c01245b7433 | MATCH |


树算法：相对POSIX路径排序，每文件path LF、原始字节SHA十六进制 LF后再SHA。未用换行归一替代冻结摘要。W40非corpus原件变化列表`[]`；两份授权摘要之外的旧证据已逐文件核验。

本轮改动路径（详细行号与摘要见最终manifest及production_calls）：

```text
  docs/reports/W41_report.md
  docs/reports/evidence/W40/corpus/final/inventory.json
  docs/reports/evidence/W40/corpus_alignment.json
  docs/reports/evidence/W41/
  scripts/w40_audit.py
  scripts/w40_corpus_alignment.py
  scripts/w40_evidence_reference.py
  scripts/w40_guard_preflight.py
  scripts/w40_index_guard_probe.py
  scripts/w40_prepare_validation.py
  scripts/w40_write_docs.py
  scripts/w40_write_report.py
  src/rag/index.py
  src/services/index_worker.py
  src/services/review.py
  tests/test_w40_evidence_reference.py
  tests/test_w40_index_guard.py
```

新增W41目录只含本轮计划、快照、原始命令/stdout/OS峰值/网络审计、G3登记、瘦身/pack校验、报告生成与归档证明。文档和脚本写UTF-8；未新增依赖、未读.env值、未下载、未调用模型。G1–G7完整结果在checks.json。

## 8. 未完成事项、owner输入与收尾

- G3需要owner提供经核验且明确批准的该SQLite字节基线，或另行授权专门修复；本轮没有擅自采纳当前SHA。
- 25k是准入上限，真实23k原生建库仍未做资源验证；本轮按指令只做preflight，历史16万级崩溃未重现。
- README/附录仍保留W40时点20k说明，因为本轮明令禁止改；当前25k与四调用点以本报告和源码为准，后续文档同步需owner决定。
- 方向准确率仍需真实人审与录制来源核验，不能由机器补标签；其他轮次的录制进度不由本轮离线零调用来推断。family原始统计、权威时效补证、正式库切换、真实邮件/履约、论文正文与完整视频的未验事项没有在本轮变成通过。
- 瘦身完整保留判定依据；pack只做本地存储优化。分支保持main，本轮提交号以最终交付回报和git log核对；报告不编造自身提交ID。提交前原有8项未跟踪资料保留，提交后不能谎称全仓干净。
- pack仍为80.45MiB，约60MiB目标未达。若owner坚持更小交付体积，需另行明确可处理的历史/大资产范围；本轮没有把该目标伪报成通过。
- **未push、未开始下一轮。**
