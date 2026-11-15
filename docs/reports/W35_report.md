# W35 第三方公开检索基准报告（2026-11-15）

所有分数来自本轮完整实跑。CCL相对红线：True；整体门禁：not_all_gates_passed。
W34候选未获准入库的事实保留；本轮仅增加评测与溯源，不启用候选。

## 1. 起点HEAD与差异

起点HEAD `a6f8e10fe29fee524502538c4e1bf64c37351b09`，分支`main`；任务书要求以开工git日志为准，无固定旧HEAD。
W34已经提交，但并未通过其排序门禁。r5与W34候选的既有gold/独立集分别重新实跑，结果分开记录，不将r5的通过转写为W34通过。

## 2. §0.3 D1—D10差异表原文

| 编号 | 指令书所写 | 本轮实读/实测 | 差异原因与证据 |
| --- | --- | --- | --- |
| D1 | 开工时git log为准 | a6f8e10fe29fee524502538c4e1bf64c37351b09 | start.json |
| D2 | before r5=23784行/436标题；after以W34收据为准 | {'r5': {'path': '.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl', 'rows': 23784, 'raw_law_titles': 436, 'sha256': '648b74321051b37a48a621bee6afbcc6dacde64c3c377d7ad1d9eb6a4cc7a151', 'index_root': '.runtime/w29/narrow-20261111-r5/indexes'}, 'w34': {'path': '.runtime/w34/narrow-20261114-v1/data/processed/laws.jsonl', 'rows': 43905, 'raw_law_titles': 990, 'sha256': '158239851b7cdb44836b52f1001b09f0a53006c6539cb7a7d4589d72257f4cd4', 'index_root': '.runtime/w34/narrow-20261114-v1/indexes'}} | 两套语料只读，data_inventory.json |
| D3 | r5 SHA648b...；W34以产出为准 | 648b74321051b37a48a621bee6afbcc6dacde64c3c377d7ad1d9eb6a4cc7a151 / 158239851b7cdb44836b52f1001b09f0a53006c6539cb7a7d4589d72257f4cd4 | 本轮逐字节重算，非假定W34预估规模 |
| D4 | test1946/1944唯一；dev976/976；跨split5/13/0 | {'test': {'rows': 1946, 'unique_clauses': 1944}, 'dev': {'rows': 976, 'unique_clauses': 976}}；{'train_dev': 5, 'train_test': 13, 'dev_test': 0} | 一致；派生manifest另为29重复组，其中18跨split、11组内，非29跨split |
| D5 | 参考分母test1946/dev976 | {'test': {'rows': 1946, 'parsed_rows': 1946, 'unparsed_rows': 0}, 'dev': {'rows': 976, 'parsed_rows': 976, 'unparsed_rows': 0}} | 解析失败显式排除，不猜条号；data_inventory.json与完整收据 |
| D6 | r5覆盖1833/1946、919/976 | {'test': {'expected_articles_total': 1946, 'expected_articles_in_corpus': 1881, 'expected_articles_missing': 65, 'coverage_rate': 0.9665981500513875}, 'dev': {'expected_articles_total': 976, 'expected_articles_in_corpus': 946, 'expected_articles_missing': 30, 'coverage_rate': 0.9692622950819673}} | W34语料扩充；r5控制组独立复算保留 |
| D7 | r5 test hit@1=396/473/564；dev178/229/269 | {'test': {'lexical': 295, 'prior': 429, 'prior_law': 523}, 'dev': {'lexical': 142, 'prior': 220, 'prior_law': 258}} | 实际W34口径；r5参考是否复现见comparison.json |
| D8 | r5 test hit@3=504/643/714；dev235/322/350 | {'test': {'lexical': 405, 'prior': 601, 'prior_law': 672}, 'dev': {'lexical': 209, 'prior': 296, 'prior_law': 324}} | 同上，不换库追分 |
| D9 | r5 test MRR=.2505/.3136/.3563；dev.2285/.3117/.3467 | {'test': {'lexical': 0.1908413711045288, 'prior': 0.2818652270406654, 'prior_law': 0.32457406141616646}, 'dev': {'lexical': 0.18757508641229562, 'prior': 0.2855351689654015, 'prior_law': 0.31810505386086796}} | W34实测保留全精度；r5按参考4位小数另比 |
| D10 | prior_law hit@3必须高于lexical | {'test': {'成立': True, '差值': 267}, 'dev': {'成立': True, '差值': 115}} | 若不成立如实记录，不调参数；comparison.json |

[evidence/W35/start.json](evidence/W35/start.json) — SHA256 `f6d11838d1076eae0a932d97019e11f9b2b62cb3e7fb0e98c7a0630307f801be`


[evidence/W35/before/baseline.json](evidence/W35/before/baseline.json) — SHA256 `bdff44d9ea40afc1a418965045ed9cd539329bde6179159263950c15e3d0a8e1`

## 3. 数据文件SHA256与可用性

数据集CCL-DRR，上游<https://github.com/im1129/CCL-DRR>，本地`data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main`，MIT许可。
本轮未联网。复现者可自行从上游下载main分支ZIP或clone，再按原目录放置；必须核对下面内容摘要。若上游更新导致摘要不同，应报告版本不一致，不能猜commit或宣称相同数据复现。
raw与processed数据均未纳入Git，未重新预处理。Git clone本仓库并不自带这些本机数据或法规索引。
复现还需同SHA的r5/W34法规语料和已完成的对应索引：可按原入库收据在授权环境重建，或使用持有者核验后的本机副本。仅下载CCL文件不能直接复现本轮全部结果；本轮没有联网分发这些材料。

| 本地相对路径 | 本轮SHA256 |
| --- | --- |
| data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main/train.json | `98ea37b560c94ff2afe8b8914a62bcfa8bb5599b8136c91432f37cb8dfd94a36` |
| data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main/dev.json | `8108045829a91d49749de8baba33fc5ee671757f7ab3b73a26f570f7f4c253b1` |
| data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main/test.json | `31b8f9ef1fb3ae93421d1643ccad18813275cbe69474a1030fdfa6eaa96b8fa4` |
| data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main/candidate_law_4327.json | `3bff8352019cf28ec4306ad3aaf2768cb24fef610a50a7761fee58a74f1eeee4` |
| data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main/README.md | `fe568702f038b8855b579d3f40242bfb87b6fde539dfa80ae44fb34457260b23` |
| data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main/LICENSE | `0019d57fafdeee63e2320b7ce935f688ad31120d5a7f266c071d78098d59ff62` |

[evidence/W35/data_inventory.json](evidence/W35/data_inventory.json) — SHA256 `12a2a3534e1fc64de67a24c3d1d7defc1304015d3af69f7ac36116e4aa550e52`


[evidence/W35/candidate_inventory.json](evidence/W35/candidate_inventory.json) — SHA256 `0c4ccaafa022368e05e8a162b2c1459f06cd3be3c5b1ed9e076bfb8aedb19e05`

## 4. 原始行数、唯一条款与交集

| split | 原始行数 | 精确原文唯一条款 | 重复出现 |
| --- | --- | --- | --- |
| train | 6794 | 6785 | 9 |
| dev | 976 | 976 | 0 |
| test | 1946 | 1944 | 2 |

交集（精确原文UTF-8 SHA256）：`{'train_dev': 5, 'train_test': 13, 'dev_test': 0}`。
派生manifest只读核对：`{'path': 'data/processed/ccl_split_manifest.json', 'sha256': '91ed606b16c82175f2f83ea1abb90033294b4fbaf106e22e810e23d43904538c', 'source_records': 9716, 'unique_groups': 9687, 'duplicate_groups': 29, 'cross_split_groups': 18, 'within_split_duplicate_groups': 11, 'reprocessed': False}`。原始split所有行均按原权重评测，未应用no_leakage视图，也未做训练。

## 5. law_reference解析

首个书名号内法名与相邻首个非分隔token；条号复用gate.article_key，仅接受可解析条号。不以正文、标注或候选法条猜测。

| split | 原始行 | 解析成功 | unparsed | 成功率 |
| --- | --- | --- | --- | --- |
| test | 1946 | 1946 | 0 | 1.0 |
| dev | 976 | 976 | 0 | 1.0 |

解析失败保留原行定位与引用摘要，排除judged；全部失败时coverage/recall为null，状态no_parseable_references，绝不写成0命中。对应37项单测及无本地数据读取审计见no_data_unit.json。


[evidence/W35/no_data_unit.json](evidence/W35/no_data_unit.json) — SHA256 `fb3f54db40b3aa960a8e893da9faa6d47efd34e45cdfec83cbd19a83a8683382`

## 6. coverage

| 语料 | split | expected_articles_total | expected_articles_in_corpus | missing | coverage_rate |
| --- | --- | --- | --- | --- | --- |
| r5 | test | 1946 | 1833 | 113 | 0.9419321685508736 |
| r5 | dev | 976 | 919 | 57 | 0.9415983606557377 |
| w34 | test | 1946 | 1881 | 65 | 0.9665981500513875 |
| w34 | dev | 976 | 946 | 30 | 0.9692622950819673 |

[evidence/W35/measurements.json](evidence/W35/measurements.json) — SHA256 `e54b237410928474faad9a6fd4f7c0db9317174ffdd3126800ebb1e75c50391e`

## 7. 三档完整指标（test/dev各三档，含r5控制）

| 语料 | split | mode | judged | hit@1/3/5/10 | recall@3 | MRR | production_hit_at_3 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| r5 | test | lexical | 1833 | 396/504/545/589 | 0.27495908346972175 | 0.250510482425376 | 504 |
| r5 | test | prior | 1833 | 473/643/705/806 | 0.3507910529187125 | 0.3136197923431965 | 643 |
| r5 | test | prior_law | 1833 | 564/714/768/853 | 0.3895253682487725 | 0.3563279903705437 | 714 |
| r5 | dev | lexical | 919 | 178/235/251/272 | 0.25571273122959737 | 0.22850665837608172 | 235 |
| r5 | dev | prior | 919 | 229/322/363/416 | 0.35038084874863984 | 0.31170872411351175 | 322 |
| r5 | dev | prior_law | 919 | 269/350/385/431 | 0.3808487486398259 | 0.3467165828972139 | 350 |
| w34 | test | lexical | 1881 | 295/405/446/498 | 0.215311004784689 | 0.1908413711045288 | 405 |
| w34 | test | prior | 1881 | 429/601/663/756 | 0.31951089845826686 | 0.2818652270406654 | 601 |
| w34 | test | prior_law | 1881 | 523/672/727/804 | 0.3572567783094099 | 0.32457406141616646 | 672 |
| w34 | dev | lexical | 946 | 142/209/222/249 | 0.22093023255813954 | 0.18757508641229562 | 209 |
| w34 | dev | prior | 946 | 220/296/340/392 | 0.3128964059196617 | 0.2855351689654015 | 296 |
| w34 | dev | prior_law | 946 | 258/324/361/405 | 0.34249471458773784 | 0.31810505386086796 | 324 |

production_top_k固定3，评测top_k固定10。原ranking_policy、gate.ranked分别调用top10与top3，不以top10的切片冒充生产结果。
MRR沿用原门禁的top10截断口径：目标未进入top10时贡献0；未在库对排除judged，coverage另报。所有阈值、向量和排序实现均未修改。


[evidence/W35/benchmarks/r5/test/lexical/checks.json](evidence/W35/benchmarks/r5/test/lexical/checks.json) — SHA256 `41385d9beb0b3be6ce634517f5b8a1faf1352a0b2b1534cd66ff9357802cee97`


[evidence/W35/benchmarks/r5/test/prior/checks.json](evidence/W35/benchmarks/r5/test/prior/checks.json) — SHA256 `ad619c09069bfcbebe5cc4eaae8a33d15b95a6c1dd0baf863e63c7c316f5749b`


[evidence/W35/benchmarks/r5/test/prior_law/checks.json](evidence/W35/benchmarks/r5/test/prior_law/checks.json) — SHA256 `81e4d982ffeb667fc1da84a7771274b3141fead714fdb5526df7b8e48a8821cb`


[evidence/W35/benchmarks/r5/dev/lexical/checks.json](evidence/W35/benchmarks/r5/dev/lexical/checks.json) — SHA256 `907ddb57d327d144049b8c1a5984023ce64d27a2f672acc6bbbfb145f2840cd0`


[evidence/W35/benchmarks/r5/dev/prior/checks.json](evidence/W35/benchmarks/r5/dev/prior/checks.json) — SHA256 `4b0824558e95c29bb8b2f99fcfe1766e8416e426bdae6c0b9d4a73ed1ae7bdff`


[evidence/W35/benchmarks/r5/dev/prior_law/checks.json](evidence/W35/benchmarks/r5/dev/prior_law/checks.json) — SHA256 `b4b3d60d726bcb2d154e956ae3cac51c30e4bd96872055fa5b959cc5381012bf`


[evidence/W35/benchmarks/w34/test/lexical/checks.json](evidence/W35/benchmarks/w34/test/lexical/checks.json) — SHA256 `abf22fe3cf20f6a51413583fb408f0cfcdac9a9e0c8b16539f6289e423c61fd8`


[evidence/W35/benchmarks/w34/test/prior/checks.json](evidence/W35/benchmarks/w34/test/prior/checks.json) — SHA256 `4ae623c9cfcbcaae393975147d59f14e65c7679f8af32ef08d531070621826c8`


[evidence/W35/benchmarks/w34/test/prior_law/checks.json](evidence/W35/benchmarks/w34/test/prior_law/checks.json) — SHA256 `50dcf80708b717767c382ac0c6b670a1b366f517427217264be2a5a59f0ad9f5`


[evidence/W35/benchmarks/w34/dev/lexical/checks.json](evidence/W35/benchmarks/w34/dev/lexical/checks.json) — SHA256 `e4d9c2b7f2bfaa6a8a438183235f82b3d35113daabc5c5e6be73c75c2f9fc31e`


[evidence/W35/benchmarks/w34/dev/prior/checks.json](evidence/W35/benchmarks/w34/dev/prior/checks.json) — SHA256 `92c64b9f7b270d2c0b0d4d2456f57fe2104ddd23967b7fb9fd1ac6433924bbb3`


[evidence/W35/benchmarks/w34/dev/prior_law/checks.json](evidence/W35/benchmarks/w34/dev/prior_law/checks.json) — SHA256 `d7f8ce382453211961e5d9d41a0d63e95da7874d96f9ab6dc71b813fe3c34ee7`

## 8. prior_law与lexical的绝对差/相对差

以下主表为W34默认语料；相对差=(prior_law-lexical)/lexical，分母为0时为null，不伪造比例。r5完整对照同存comparison.json。

| split | 指标 | lexical | prior_law | 绝对差 | 相对差 |
| --- | --- | --- | --- | --- | --- |
| test | hit_at_1 | 295 | 523 | 228 | 0.7728813559322034 |
| test | hit_at_3 | 405 | 672 | 267 | 0.6592592592592592 |
| test | hit_at_5 | 446 | 727 | 281 | 0.6300448430493274 |
| test | hit_at_10 | 498 | 804 | 306 | 0.6144578313253012 |
| test | recall_at_3 | 0.215311004784689 | 0.3572567783094099 | 0.14194577352472088 | 0.6592592592592591 |
| test | mrr | 0.1908413711045288 | 0.32457406141616646 | 0.13373269031163765 | 0.7007531414055328 |
| test | production_hit_at_3 | 405 | 672 | 267 | 0.6592592592592592 |
| dev | hit_at_1 | 142 | 258 | 116 | 0.8169014084507042 |
| dev | hit_at_3 | 209 | 324 | 115 | 0.5502392344497608 |
| dev | hit_at_5 | 222 | 361 | 139 | 0.6261261261261262 |
| dev | hit_at_10 | 249 | 405 | 156 | 0.6265060240963856 |
| dev | recall_at_3 | 0.22093023255813954 | 0.34249471458773784 | 0.1215644820295983 | 0.5502392344497608 |
| dev | mrr | 0.18757508641229562 | 0.31810505386086796 | 0.13052996744857234 | 0.6958811532234275 |
| dev | production_hit_at_3 | 209 | 324 | 115 | 0.5502392344497608 |

同向判断：`{'test': True, 'dev': True}`；不成立时不作通过结论，不更换语料或阈值。


[evidence/W35/comparison.json](evidence/W35/comparison.json) — SHA256 `b6f142d7598562eb391fbaadee3256b866bd2bf8c8afe980e488060037feb977`

## 9. 语料路径与SHA256

| 标签 | 本机路径 | 行数/标题 | SHA256 |
| --- | --- | --- | --- |
| r5 | .runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl | 23784/436 | 648b74321051b37a48a621bee6afbcc6dacde64c3c377d7ad1d9eb6a4cc7a151 |
| w34 | .runtime/w34/narrow-20261114-v1/data/processed/laws.jsonl | 43905/990 | 158239851b7cdb44836b52f1001b09f0a53006c6539cb7a7d4589d72257f4cd4 |

脚本缺省指向W34候选；r5只作明确标记的参考口径控制，未切换默认值或产品活动库。所有语料、索引与CCL来源文件前后哈希不变；没有把law_reference用于入库。


[evidence/W35/boundaries.json](evidence/W35/boundaries.json) — SHA256 `76b7a7d76a42464bb2b75aa43152fbddce5383b6610497a8b2adbf4ee0d06b7b`

## 10. 封网与内存

每次CLI均调用仓库原block_network；network_access=false、external_requests=0、provider_response_calls=0。
无模型调用、无索引重建；只在原门禁内部新建读取副本，原索引只读。OS监督按单进程生命周期峰值记录，子进程采样，不把各进程峰值相加。

| 语料/split/mode | seconds | peak working set B | peak commit B | network_access |
| --- | --- | --- | --- | --- |
| r5/test/lexical | 88.675538 | 471867392 | 1276952576 | False |
| r5/test/prior | 455.374332 | 516268032 | 1276997632 | False |
| r5/test/prior_law | 616.536143 | 571682816 | 1341947904 | False |
| r5/dev/lexical | 52.678305 | 458682368 | 1263423488 | False |
| r5/dev/prior | 212.935802 | 511135744 | 1267310592 | False |
| r5/dev/prior_law | 325.259001 | 570368000 | 1327153152 | False |
| w34/test/lexical | 198.637946 | 674394112 | 1584816128 | False |
| w34/test/prior | 814.756924 | 763154432 | 1596809216 | False |
| w34/test/prior_law | 1124.680219 | 836526080 | 1667268608 | False |
| w34/dev/lexical | 117.376918 | 669929472 | 1581559808 | False |
| w34/dev/prior | 423.456673 | 768294912 | 1586409472 | False |
| w34/dev/prior_law | 511.077317 | 837267456 | 1655599104 | False |

全部监督作业最大观测工作集/commit：`{'maximum_observed_working_set_bytes': 837267456, 'maximum_observed_commit_bytes': 1667268608, 'method': 'Windows per-process lifetime peaks; sampled descendants, not summed.'}`；工作集与commit分开披露。


[evidence/W35/memory.json](evidence/W35/memory.json) — SHA256 `ead6d7a933b4b485b7636f095b719e6d30c0364a0e1994294ed94557026da540`

## 11. 口径限制（按任务书§2.3原文）

以下四条为任务书要求的原文。关于论文正文可获取性的句子未由本轮联网验证；本地README确实只列指标定义，本轮离线执行。

1. CCL-DRR 条款由法条生成，词面重合度天然偏高 ⇒ 只能说明「标准配对任务上的词面+排序管线表现」。
2. 该数据集不是真实合同，不构成「真实合同语义审查能力」的证据。
3. 论文 README 未给基线数字、正文不可得 ⇒ 不得与 SOTA 比较，只能与自己三档对照。
4. coverage 判据是「期望条号是否在语料」，不是准确率。

额外事实：原始query中含书名号紧邻条号结构的条数为test 202、dev 86。本轮只是不注入law_reference，不能把所有原文称为无引文；也未删掉这些行。
上游README所述人工质检是上游描述；本轮human_reviewed=0。原候选文件含4327法条，本轮检索库更大，只作同库三档对照。

## 12. 文件清单、SHA256与提交

完整新增/修改文件路径及SHA256见本目录file_manifest.json，包含源脚本、测试、data/README.md、报告、原始收据与日志。manifest排除自身；报告自身摘要及最终提交号另见交付回复与Git日志，避免自引用循环。
本轮只允许脚本/测试/数据README/W35报告与证据；不提交raw、processed、runtime或collector。不amend、不push。

- `scripts/w35_ccl_bench.py` — SHA256 `9058e24d6fe8f077ee018e9e6851002b2e4f61e55c5c5a2c465f177086666cd0`
- `tests/test_w35_ccl_bench.py` — SHA256 `d5819ac8bf16adc887ed3163c01d8bbf28f58f93c37ec6e9ab1fecf2783f3bf9`
- `data/README.md` — SHA256 `064d3b8b5a71035254d2394cee570b4acb61fcafd1b96874a0f68f016a1b7d0f`

## 13. pytest、number_gate与既有回归

before：1243 passed, 268 subtests passed in 354.84s (0:05:54)。after：1280 passed, 268 subtests passed in 355.34s (0:05:55)。
命令显式包含tests及W34证据目录的18项专项；新增W35测试37项均不读取本机原始数据。最终计数：`{'passed': 1280, 'subtests': 268, 'failed': 0, 'errors': 0, 'skipped': 0, 'xfail': 0, 'xpass': 0}`。
number_gate：`{'total': 43, 'matches': 41, 'mismatches': 0, 'withdrawn': 2}`。
r5实跑门禁：`{'gold_hit_at_3': True, 'gold_mrr': True, 'independent_hit_at_3': True, 'independent_mrr': True}`。W34候选实跑门禁：`{'gold_hit_at_3': False, 'gold_mrr': False, 'independent_hit_at_3': True, 'independent_mrr': False}`。
整体判定：`not_all_gates_passed`；未通过项：`['W34_candidate_existing_gates']`。W34遗留失败不得因CCL相对红线通过而转写为入库通过。

| 既有回归使用的语料 | 集合 | hit@3 | MRR |
| --- | --- | --- | --- |
| r5 | gold | 22 | 0.4157608695652173 |
| r5 | independent | 62 | 0.8868686868686869 |
| w34 | gold | 21 | 0.39855072463768115 |
| w34 | independent | 83 | 0.8753787878787879 |

[evidence/W35/after/pytest/command.json](evidence/W35/after/pytest/command.json) — SHA256 `aa72705593730180cc5a03834b98dd2ab65155fd40517cb63646ebe929235c2c`


[evidence/W35/after/numbers/command.json](evidence/W35/after/numbers/command.json) — SHA256 `e8a4987857478ddb0b721ffaec241c698bbebd32528c87d579d37d2c3af56ec1`


[evidence/W35/before/r5/checks.json](evidence/W35/before/r5/checks.json) — SHA256 `48b194f2e09d4be1a291b7f980e0cbaf39e740470fc4c22709f6e3a8e3388297`


[evidence/W35/before/w34/checks.json](evidence/W35/before/w34/checks.json) — SHA256 `d65b66d29a24eb6abf644e944a5a7c6624bcf65bbb7f8108bf04adcc8b5f91c9`


[evidence/W35/checks.json](evidence/W35/checks.json) — SHA256 `9bb7d1285c0adbf0f6fc50b902139c09c06155761c3b166593e9de25b4806fb0`

## 14. 下一轮建议（只建议，未执行）

建议先处理W34候选在既有gold上的回归，再决定是否进入规则依据展示。需先由owner确认独立于CCL期望的域规则或排序评估方案，继续保留旧库与冻结集；CCL三档对照仅作补充证据，不替代候选入库门禁。本轮未执行后续工作。
