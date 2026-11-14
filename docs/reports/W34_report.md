# W34 语料补全与标题归一报告（2026-11-15）

本轮全部数字来自本次实跑；旧 W29 库和所有生产源码未改，候选未激活。硬门禁结果：未通过。
起点 HEAD `ad282ca3c9a716de802027e2b83f3d1b4429c189`，分支 `main`。当前已有后续轮指令仅作为原文件保留，未执行。

## 1. D1—D12 差异表

| 编号 | 实读问题 | 结论与本轮证据 |
| --- | --- | --- |
| D1 | 旧窄库 S0/S1/S2/S3、S2 只吃 W28 gold | 是。S0=23160，旧库23784行原字节前缀完整保留；S0_S3_preservation.json，旧selection.json来源链。 |
| D2 | 独立集进入过入库决策吗 | 否。S4与别名生成器不读取独立期望；规则/别名冻结后才做缺口诊断，见leak_audit.json、selection_frozen.json、aliases_frozen.json。 |
| D3 | 四域是否均覆盖 | 是。{"procedure": 3274, "contract": 7000, "admin": 10466, "labor": 1549}；selection.json。 |
| D4 | 括号变体是否只影响括号 | 是。新增60条；未改其它字符或旧别名字段，alias_generation.json、verification.py。 |
| D5 | loose剥前缀是否伤gold | 是。前缀only=45/55；复合title_key=39/55，原46/55；任务所写38未复现，不照抄。normalization_probes.json。 |
| D6 | 扩库后gold覆盖不变 | 是。{'expected_articles_total': 55, 'expected_articles_in_corpus': 46, 'expected_articles_missing': 9, 'coverage_rate': 0.8363636363636363}；coverage_matrix.json。 |
| D7 | 独立集覆盖变化 | 66/108→88/108；strict结果75/108，均为补全度。coverage_matrix.json。 |
| D8 | 召回/排序是否退化 | 有。完整before/after见第3、4节；原有在库对的下降见pair_changes.json。G1与原门槛状态：{'no_frozen_regression': False, 'G1_gold_hit_at_3': False, 'G1_gold_mrr': False, 'G1_independent_hit_at_3': True, 'G1_independent_mrr': False}；checks.json。 |
| D9 | 规模与内存 | 43905行；{'maximum_observed_working_set_bytes': 897843200, 'maximum_observed_commit_bytes': 1898467328, 'method': 'Windows per-process OS lifetime peaks; sampled descendants, not summed.'}；full_build.json、memory.json。 |
| D10 | 是否触发过旧30000门槛 | 新库规模超过原门槛，原逻辑会拒绝；没有先故意跑出失败。仅按§3.3授权放宽两处到50000；selection.json.threshold_changes。 |
| D11 | 是否有期望泄漏 | 本轮新增决策无。grep引用数0；历史S2原有gold参与如实保留，不把旧S2说成盲测。leak_audit.json。 |
| D12 | 原缺失42条真实构成 | {"同实体目标条文存在但域规则未纳入": 14, "上游同名仅有非现行或日期不合格版本": 4, "简称或标题写法差异，未获授权新增别名": 15, "上游采集缺口或非同名标题，离线证据不足": 9}；independent_missing_before.json完整42行。 |

[evidence/W34/start.json](evidence/W34/start.json) — SHA256 `3d027e977c55e40fd4c80b6997285681809dbe04a06ca5f50079851e96bb8b86`


[evidence/W34/before/baseline.json](evidence/W34/before/baseline.json) — SHA256 `e71c8f331e56bcedde894ecf85daa1e8b7794b21b858637d38ba16f01c12420c`

## 2. before / after 覆盖

| 语料/别名 | 集合 | 总期望 | 在库 | 缺失 | coverage_rate |
| --- | --- | --- | --- | --- | --- |
| before_strict | gold | 55 | 46 | 9 | 0.8363636363636363 |
| before_strict | independent | 108 | 66 | 42 | 0.6111111111111112 |
| before_bracket | gold | 55 | 46 | 9 | 0.8363636363636363 |
| before_bracket | independent | 108 | 66 | 42 | 0.6111111111111112 |
| after_strict | gold | 55 | 46 | 9 | 0.8363636363636363 |
| after_strict | independent | 108 | 75 | 33 | 0.6944444444444444 |
| after_bracket | gold | 55 | 46 | 9 | 0.8363636363636363 |
| after_bracket | independent | 108 | 88 | 20 | 0.8148148148148148 |

[evidence/W34/coverage_matrix.json](evidence/W34/coverage_matrix.json) — SHA256 `36d4240afe9e60f34a55b5593bdc2d11e106e3cae55dd5904ffe122e00f04f4b`

## 3. before / after 召回（默认lexical）

| 阶段/集合 | judged_pairs | hit@1/3/5/10 | recall@1/3/5/10 | MRR | production_top_k | production_hit_at_3 | production_recall_at_3 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| before/gold | 46 | 6/8/8/9 | 0.13043478260869565/0.17391304347826086/0.17391304347826086/0.1956521739130435 | 0.151268115942029 | 3 | 8 | 0.17391304347826086 |
| before/independent | 66 | 24/26/26/27 | 0.36363636363636365/0.3939393939393939/0.3939393939393939/0.4090909090909091 | 0.38131313131313127 | 3 | 26 | 0.3939393939393939 |
| after/gold | 46 | 4/7/8/8 | 0.08695652173913043/0.15217391304347827/0.17391304347826086/0.17391304347826086 | 0.12391304347826088 | 3 | 7 | 0.15217391304347827 |
| after/independent | 88 | 28/37/38/39 | 0.3181818181818182/0.42045454545454547/0.4318181818181818/0.4431818181818182 | 0.3696338383838383 | 3 | 37 | 0.42045454545454547 |

[evidence/W34/before/evaluation/lexical/gold.json](evidence/W34/before/evaluation/lexical/gold.json) — SHA256 `50c09b87f319180d4a71444bfdc57c6b5848a45cfa4d4ad2fb27f33669e6e78a`


[evidence/W34/before/evaluation/lexical/independent.json](evidence/W34/before/evaluation/lexical/independent.json) — SHA256 `c106debc22146597251e66e70b3b596ac3a384a62fa45602af639122f81e0a18`


[evidence/W34/after/evaluation/lexical/gold.json](evidence/W34/after/evaluation/lexical/gold.json) — SHA256 `017abe7b235dea85907ac1edb76697cf2afce4eef17878a26bcd27aab9978138`


[evidence/W34/after/evaluation/lexical/independent.json](evidence/W34/after/evaluation/lexical/independent.json) — SHA256 `32d1097e00c18a1e8948c2f711b07ae53377e3bcf57f30984ae29b9f16983c83`

## 4. before / after prior_law 排序

| 阶段/集合 | judged_pairs | hit@1/3/5/10 | MRR | recall@3 | production_hit_at_3 | production_recall_at_3 |
| --- | --- | --- | --- | --- | --- | --- |
| before/gold | 46 | 16/22/22/24 | 0.4157608695652173 | 0.4782608695652174 | 22 | 0.4782608695652174 |
| before/independent | 66 | 55/62/63/63 | 0.8868686868686869 | 0.9393939393939394 | 62 | 0.9393939393939394 |
| after/gold | 46 | 16/21/21/21 | 0.39855072463768115 | 0.45652173913043476 | 21 | 0.45652173913043476 |
| after/independent | 88 | 71/83/84/84 | 0.8753787878787879 | 0.9431818181818182 | 83 | 0.9431818181818182 |

[evidence/W34/before/evaluation/prior_law/gold.json](evidence/W34/before/evaluation/prior_law/gold.json) — SHA256 `5c2b8e7b03196b4c5f381a326fb179b44c361e6e6987cc68ab8fa3dc7382467f`


[evidence/W34/before/evaluation/prior_law/independent.json](evidence/W34/before/evaluation/prior_law/independent.json) — SHA256 `94edd85ac1719d7733a8b0c041abd63f931ef2dd9e0cf11b52d8ea68a3635660`


[evidence/W34/after/evaluation/prior_law/gold.json](evidence/W34/after/evaluation/prior_law/gold.json) — SHA256 `83068bb0e3481ffc894085b9fc891345b03eaa8929399099358c4bfcf0224a4f`


[evidence/W34/after/evaluation/prior_law/independent.json](evidence/W34/after/evaluation/prior_law/independent.json) — SHA256 `787c8b30dd8a6811261c3e90ed83b7e4afe9b99dc8e5e412595696d6cdab0597`

G1逐项：`{"G1_gold_hit_at_3": false, "G1_gold_mrr": false, "G1_independent_hit_at_3": true, "G1_independent_mrr": false}`。分母随覆盖变化，不能只比较命中条数。

原有在库对另固定before分母对照，防止新增覆盖掩盖退化：

| 模式/集合 | 旧在库分母 | 旧对MRR before | after | 旧对top3丢失 | 新覆盖对 |
| --- | --- | --- | --- | --- | --- |
| lexical/gold | 46 | 0.151268115942029 | 0.12391304347826088 | 1 | 0 |
| lexical/independent | 66 | 0.38131313131313127 | 0.2415824915824916 | 7 | 22 |
| prior_law/gold | 46 | 0.4157608695652173 | 0.39855072463768115 | 1 | 0 |
| prior_law/independent | 66 | 0.8868686868686869 | 0.8565656565656566 | 0 | 22 |

gold/prior_law的RS-14（侵害消费者权益行为处罚办法第十二条）由第2位掉出top10；其after前3含两条新增S4金融消费者条文。这里仅描述检索挤占，不判定法规法律适用性。


[evidence/W34/pair_changes.json](evidence/W34/pair_changes.json) — SHA256 `1e66038259795890ba520f25711981e63e726d70d331213da7c8a85e5546bfe6`

## 5. 语料、索引与内存

旧库：23784行，gate标题口径436；SHA256 `648b74321051b37a48a621bee6afbcc6dacde64c3c377d7ad1d9eb6a4cc7a151`。
新库：43905行，原始law_ref标题990；gate统计见after原件的corpus。SHA256 `158239851b7cdb44836b52f1001b09f0a53006c6539cb7a7d4589d72257f4cd4`。
S4实际追加20121行，涉及593个标题；“涉及标题数”不是净增标题数。
四分之一试跑10944行通过后完整构建。完整索引：`{'fingerprint': 'c4bbb846b565b3628b5fe69454648787169de7f739c1662cca95fa0aacf1cb11', 'indexed_count': 43905, 'build_mode': 'fresh', 'incremental_from': None, 'updated_record_count': 43905, 'removed_record_count': 0, 'embedding_batch_size': 64, 'max_embedding_batch_count': 64}`。
新目录固定为`.runtime/w34/narrow-20261114-v1/`；JSONL分片≤20000，原生批量64，完整语料未裁样。
索引落盘字节（包括旧目录两份快照）：`{'before': 836638585, 'pilot': 204076758, 'after': 806731281}`；文件清单与摘要见index_inventory.json。
内存：`{"maximum_observed_working_set_bytes": 897843200, "maximum_observed_commit_bytes": 1898467328, "method": "Windows per-process OS lifetime peaks; sampled descendants, not summed."}`。工作集与commit分别披露，不将commit称为工作集。


[evidence/W34/selection.json](evidence/W34/selection.json) — SHA256 `a82a6dbfce6a1f5b5f12c4014bac186b1fd8fccd6f1716e4c2cebb7938059742`


[evidence/W34/pilot_build.json](evidence/W34/pilot_build.json) — SHA256 `c7d50880ec5ca07e1848684fb5b00e730c923fb423effdbbeae4e543ce1cec2c`


[evidence/W34/full_build.json](evidence/W34/full_build.json) — SHA256 `8721a72be90aa51420e6c0915394c5bbb214ae592fd7e6a24398d0deace6fee9`


[evidence/W34/memory.json](evidence/W34/memory.json) — SHA256 `0ef2676cab87bc70f473e02c74296d7ecd51adf86fa885f6d39d2c007c3eb6ba`


[evidence/W34/index_inventory.json](evidence/W34/index_inventory.json) — SHA256 `1ca8e0c7dfa85c36f91195d817135a1262cc1dcbcb2d69745f8c703bb1f42858`

## 6. S4规则重算与entries逐条差异

规则文件整体SHA256 `195cfc161206229e2059306fe6a80f39384935bed6976753f432d6ab686885ed`；内嵌manifest_sha256 `1951381c0f37a02d70ba5a3e5c3ece33eb5d7a757d60d81971ae55eb49726b48`，两者不混用。
按规则字段选取，未按entries裁样。原始交叉比较包含NFKC标题格式和域列表顺序差异；规范比较只消除这两种表示差异，不改变任何入库决定。
描述性entries共18074行、17612个不重复项，含462个重复出现；实算20121行。
规范比较：遗漏描述性唯一项0，额外规则命中唯一项2509。每一额外项均附record_id、标题命中词、层级词、现行性、来源；没有猜测规则文件为何少列这些项。
两层统计：标题 `{'A': 580, 'B': 13}`；条文 `{'A': 19762, 'B': 359}`。与任务预估不同，保留实算值。


[evidence/W34/s4_entries_diff.json](evidence/W34/s4_entries_diff.json) — SHA256 `5754483151f451c1085ae4c3bc092374bc0024b559268f19774fbc3b10a002a5`


[evidence/W34/s4_recomputed_entries.json](evidence/W34/s4_recomputed_entries.json) — SHA256 `cf70c4cdcfc40532bc38e34f6aaed77e3869b4bea22ac02f1b647890f7355fb1`

## 7. 书名号别名生成

脚本：`scripts/w34_alias_variants.py`；遍历新语料每个法律标题，机械替换《》↔〈〉，标题和变体排序，UTF-8输出。
原W28全部字段/实体/旧变体保留；新增60条别名。新表SHA256 `528435d2d16bd91c10c5651aadf422ad5f668d0dcf15c2f7419674bffa275bba`。
默认bench和原别名路径均未改；W34专用评测适配器显式读取新表。原CLI身份锁会拒绝不同摘要，适配器保留新旧身份，原比较函数的数值门槛完全不变，未改旧基线文件。


[evidence/W34/alias_generation.json](evidence/W34/alias_generation.json) — SHA256 `d061ee95246f5f6fc8d6ed0ca37312219d6b06c394f1958de11ca8bdb7e9caa6`


[evidence/W34/alias_map_w34.json](evidence/W34/alias_map_w34.json) — SHA256 `528435d2d16bd91c10c5651aadf422ad5f668d0dcf15c2f7419674bffa275bba`


[evidence/W34/aliases_frozen.json](evidence/W34/aliases_frozen.json) — SHA256 `c2913752a6f2e72a6dfb0e2ef8279c2dc26cf6bd59f928da793800d3c5f4f931`

## 8. loose归一反例

实测：`{"strict": 46, "prefix_only": 45, "remove_brackets_only": 40, "citation_title_key_loose": 39}`，分母均55。
未复现指令所写46→38：只剥国家前缀得到45，现有citation.title_key同时移除书名号/空白并剥前缀得到39，不能把复合归一的影响全归因于前缀。逐条丢失项见原件。
以上反例只在冻结后的诊断中执行，均未写入W34别名或生产代码。机械生成括号变体保持gold=46/55。


[evidence/W34/normalization_probes.json](evidence/W34/normalization_probes.json) — SHA256 `3e5145f8789944ce6f3578a92bc9736cd1c25ce20695a349cf49ff5c0f26c1e4`

## 9. 泄漏审计

实际执行rg扫描规则输入与两份生成脚本，gold.json / freeze.json / expected字段引用数0，退出码1表示没有匹配；stdout、stderr和命令均保存。
生成器不读取独立期望；旧S2来自历史W28gold的事实保留。S4/别名冻结SHA在诊断前后相同。


[evidence/W34/leak_audit.json](evidence/W34/leak_audit.json) — SHA256 `fd1cda8463afffb83e8dace1fde102e64b5a95b4764a496b3a31178e8ad85e1f`


[evidence/W34/selection_frozen.json](evidence/W34/selection_frozen.json) — SHA256 `a030aaa9411ccd1ca4806714dc76ad328e8a3e05a764cd2a64296ffd5c546773`


[evidence/W34/S0_S3_preservation.json](evidence/W34/S0_S3_preservation.json) — SHA256 `1511ffee81d08c8a089aba01c3da4e27eb082d2046cd0967280740d27c1de47b`

## 10. 两处规模门槛批准记录

| 位置 | 原值 | 新值 | 理由/批准来源 |
| --- | --- | --- | --- |
| prepare candidate_rows upper bound | 30000 | 50000 | Owner-approved domain S4 expansion; no silent sampling. / docs/plans/毕设-W34-Codex-开工指令-2026-11-14.md §3.3 |
| admission index_below_30000 -> index_below_50000 | 30000 | 50000 | Same owner-approved S4 corpus size limit only. / docs/plans/毕设-W34-Codex-开工指令-2026-11-14.md §3.3 |

其它所有原门槛与新增G1逐项：`{"literal_coverage_0.8364": true, "coverage_at_least_exact_46_of_55": true, "no_frozen_regression": false, "index_below_50000": true, "hit_at_1_count": true, "hit_at_3_count": true, "hit_at_5_count": true, "hit_at_10_count": true, "recall_at_3": false, "mrr": false, "production_hit_count": true, "self_retrieval": true, "eligibility_coverage": true, "presence_coverage": true, "truly_missing": true, "G1_gold_hit_at_3": false, "G1_gold_mrr": false, "G1_independent_hit_at_3": true, "G1_independent_mrr": false, "gold_coverage_unchanged": true, "independent_self_retrieval": true, "pytest": true, "pytest_no_failures_or_skips": true, "number_gate": true, "pilot": true, "full_build": true, "protected_and_frozen": true, "no_external_attempts": true, "all_jobs_accepted": true, "leak_grep_zero": true, "S0_S3_preserved": true, "all_S4_rule_compliant": true, "selection_unchanged_after_diagnostics": true, "aliases_unchanged_after_diagnostics": true, "alias_deterministic_reproduction": true, "coverage_matrix_matches_fresh_gate": true, "peak_working_set_below_1_3GB": true}`。G2目标是否达到：True。

**扩库入库判定：not_admitted。未通过项：`['no_frozen_regression', 'recall_at_3', 'mrr', 'G1_gold_hit_at_3', 'G1_gold_mrr', 'G1_independent_mrr']`。技术构建成功不等于入库门禁通过。**

| 未通过的数值门槛 | 要求 | 实测 |
| --- | --- | --- |
| lexical gold recall@3 | >=0.1613 | 0.15217391304347827 |
| lexical gold MRR | >=0.14516 | 0.12391304347826088 |
| G1 gold hit@3 | >=22 | 21 |
| G1 gold MRR | >=0.4157608695652173 | 0.39855072463768115 |
| G1 independent MRR | >=0.8868686868686869 | 0.8753787878787879 |

原冻结回归比较也未通过，详见after/lexical/gold.json的baseline.comparison。本轮不修改排序、词表或阈值，也不依据期望裁样来救分；保留未获准候选，不切换正式库。


[evidence/W34/checks.json](evidence/W34/checks.json) — SHA256 `f45360639dbe8407e80a1f2f6f7fac853527aa64daaf3069a1483fcb065907d0`

## 11. pytest与number_gate

before：1225 passed, 268 subtests passed in 338.25s (0:05:38)。
after：1243 passed, 268 subtests passed in 450.43s (0:07:30)；`{'passed': 1243, 'subtests': 268, 'failed': 0, 'errors': 0, 'skipped': 0, 'xfail': 0, 'xpass': 0}`。原tests目录全部未改，新增定向18项放本轮证据目录；after命令同时运行两者。
number_gate：`{'total': 43, 'matches': 41, 'mismatches': 0, 'withdrawn': 2}`。external_requests=0，provider_response_calls=0，actual_model=null，human_reviewed=0。
保护文件240/240一致；另封存1293/1293文件一致，目录集合也相同。
pytest与长任务使用本机nohup后台执行、Windows逐进程峰值监控和外网审计。原始stdout与命令收据保留。


[evidence/W34/before/pytest/command.json](evidence/W34/before/pytest/command.json) — SHA256 `063dbe64cd25a7befd0652b62bee37eb16725d78bcfe5b802db662af5d274e37`


[evidence/W34/after/pytest/command.json](evidence/W34/after/pytest/command.json) — SHA256 `e21fe3aba69eb1554f8b7d4d189095c43577417e8442e3f1de3facf40141e0fa`


[evidence/W34/after/numbers/command.json](evidence/W34/after/numbers/command.json) — SHA256 `20cd599b90ebfc12c694ee4122c59282df4aa423fb6f47896d221256710ee1fd`


[evidence/W34/boundaries.json](evidence/W34/boundaries.json) — SHA256 `dbaec9747465dc9db95a3a17dbe1c6f38992ecd915aac9be96463b4f06867c77`

## 12. 独立集剩余缺口与原因

before缺失42条；after缺失20条。
分类仅依据缓存版本元数据和名称对照，未联网核定法律效力；可能同实体但未有获准别名的，仅列为诊断线索，不补别名。

| 样本 | 法律标题 | 条号 | 离线证据分类 |
| --- | --- | --- | --- |
| heldout:01f539e59a1cf333fb2d2b3c | 女职工劳动保护特别规定 | 第五条 | 同实体目标条文存在但域规则未纳入 |
| heldout:06d1be5a140c5b5a86d45b28 | 中华人民共和国物权法 | 第六十三条 | 上游同名仅有非现行或日期不合格版本 |
| heldout:09b746a7dd0f9bb6f3ab1dcf | 最高人民法院关于适用〈中华人民共和国民法典〉时间效力的若干规定 | 第一条 | 简称或标题写法差异，未获授权新增别名 |
| heldout:1988a7eb5f6aec73856356a7 | 最高人民法院关于适用〈中华人民共和国合同法〉若干问题的解释(二) | 第二十一条 | 上游采集缺口或非同名标题，离线证据不足 |
| heldout:297fbc5965a975dfccf5e33a | 最高人民法院关于审理民间借贷案件适用法律若干问题的规定 | 第十九条 | 同实体目标条文存在但域规则未纳入 |
| heldout:309279de6f6074e71dfccad3 | 女职工劳动保护特别规定 | 第六条 | 同实体目标条文存在但域规则未纳入 |
| heldout:37ae35b77fac085ed349a60a | 最高人民法院关于适用〈中华人民共和国民法典〉时间效力的若干规定 | 第三条 | 简称或标题写法差异，未获授权新增别名 |
| heldout:483e6bafff3cdbbec09e8cce | 中华人民共和国侵权责任法 | 第6条 | 上游同名仅有非现行或日期不合格版本 |
| heldout:4a9aafe605afd39524a6d00c | 刑事赔偿解释 | 第二十一条 | 上游采集缺口或非同名标题，离线证据不足 |
| heldout:50725a17b0a72bf6a44929ef | 信息网络传播权规定 | 第十五条 | 上游采集缺口或非同名标题，离线证据不足 |
| heldout:55c74a37e17f4d6e111c81f1 | 中华人民共和国民法总则 | 第一百五十三条 | 上游同名仅有非现行或日期不合格版本 |
| heldout:64a09406a5a33dbf8aabc9c9 | 江苏省人口与计划生育条例 | 第二十四条 | 上游采集缺口或非同名标题，离线证据不足 |
| heldout:7b92326e579f9956797e41e6 | 最高人民法院关于深入开展虚假诉讼整治工作的意见 | 第十六条 | 上游采集缺口或非同名标题，离线证据不足 |
| heldout:b2c2f839038b85f50082d69d | 条例 | 第四条 | 上游采集缺口或非同名标题，离线证据不足 |
| heldout:bb25ea1d2bc102b201aaedd1 | 最高人民法院、最高人民检察院、公安部、司法部关于进一步加强虚假诉讼犯罪惩治工作的意见 | 第十条 | 上游采集缺口或非同名标题，离线证据不足 |
| heldout:c912aa7ae9805ab06acc4c02 | 最高人民法院关于审理侵害信息网络传播权民事纠纷案件适用法律若干问题的规定 | 第十五条 | 同实体目标条文存在但域规则未纳入 |
| heldout:db6b2e9e7967708a9d936921 | 中华人民共和国合同法 | 第五十二条 | 上游同名仅有非现行或日期不合格版本 |
| heldout:ebb402f8707adb7f4f3d8dd5 | 中华人民共和国刑法 | 第六十八条 | 同实体目标条文存在但域规则未纳入 |
| heldout:f92a7ae29aee8ed7efd902c9 | 刑事赔偿解释 | 第六条 | 上游采集缺口或非同名标题，离线证据不足 |
| heldout:fe56aca81e6ec7665943acfe | 最高人民法院关于适用〈中华人民共和国合同法〉若干问题的解释（一） | 第十四条 | 上游采集缺口或非同名标题，离线证据不足 |

[evidence/W34/independent_missing_before.json](evidence/W34/independent_missing_before.json) — SHA256 `78fa71c4feb59ca7ebc77eddfb58907718bf9b5035f7e83dfcb1cbdbf3c8a1c8`


[evidence/W34/independent_missing_after.json](evidence/W34/independent_missing_after.json) — SHA256 `2ff8e943241ab32bc3d2054b55fd0203e51224d834278b188dd9e96677eb3bd5`

## 13. 诚实披露与非评测集对照

**S4域规则是在观察到覆盖缺口后制定的；independent coverage提升只能说明语料补全度，不能说明泛化能力提升。**
S1非评测对照取cases.jsonl正文紧邻法条引文；它参与过旧入库，只是sanity check，不是新的盲测。
| 阶段 | 引文总数（排噪后） | 命中次数 | 次数coverage | 唯一对 | 命中唯一对 | 对coverage |
| --- | --- | --- | --- | --- | --- | --- |
| before | 2969 | 1895 | 0.6382620410912765 | 1114 | 543 | 0.4874326750448833 |
| after | 2969 | 1895 | 0.6382620410912765 | 1114 | 543 | 0.4874326750448833 |

完整的legacy标题覆盖及原三项门槛见diagnostics.json。
本轮未更改规则、排序、检索参数、原评测集、标注、W28别名、既有证据或默认模式；没有联网、调用模型、重置历史账本、写正式库。
未达：G1的gold hit@3、gold MRR、independent MRR未过；lexical gold recall@3、MRR与原冻结回归未过，故本轮扩库失败，候选not_admitted。覆盖目标达成不能替代排序门禁。
其它差异：实算S4范围与entries预估不同；loose的38未复现；真实人工复核和模型方向质量仍pending。
候选未激活；没有push，没有下一阶段。用户原有collector及W30未跟踪产物不纳入本轮提交。

旧S1原始canonicalizer与reference_targets均直接复用，前后同一口径；严格gate.legal_key口径的额外对照保留于diagnostics.json，二者不混作同一分母。


[evidence/W34/S1_sanity.json](evidence/W34/S1_sanity.json) — SHA256 `9e941ba940f43752b3c99cb5aba51d2b45780faa2a7c53dff8020c4cc49c3e57`


[evidence/W34/diagnostics.json](evidence/W34/diagnostics.json) — SHA256 `341ac89bf7ab07605548056c72c28c3e586f26a359cc0db34b239fb344718450`
