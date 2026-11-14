# W33 排序优化报告（2026-11-14）

显式prior_law排序达到本轮目标，独立集各指标均未退步；默认lexical与prior控制指标、期望位次和生产top3不变。lexical两条top10尾部差异单独保留，不称全部原始候选逐字相同。所有before数字均由本轮实跑取得。

## §0.1 实跑基线

1210 passed, 268 subtests passed in 432.63s (0:07:12)
gold prior_law=8/11/11/14，MRR=0.21141304347826087；independent prior_law=30/38/39/41，MRR=0.5200757575757576。

## §0.5 任务书数字与仓库实读差异表

| 编号 | 指标 | 指令写的 | 本轮实测 | 来源字段 / 文件 | 一致 |
| --- | --- | --- | --- | --- | --- |
| D1 | gold hit@1/3/5/10 | [8, 11, 11, 14] | [8, 11, 11, 14] | gold_ranking.json / recall.hit_at_1/3/5/10 | 是 |
| D2 | gold MRR | 0.21141304347826087 | 0.21141304347826087 | gold_ranking.json / recall.mrr | 是 |
| D3 | gold recall@3 | 0.2391304347826087 | 0.2391304347826087 | gold_ranking.json / recall.recall_at_3 | 是 |
| D4 | gold production_hit_at_3 | 11 | 11 | gold_ranking.json / recall.production_hit_at_3 | 是 |
| D5 | gold literal_coverage | [46, 55] | [46, 55] | gold_ranking.json / coverage | 是 |
| D6 | independent hit@1/3/5/10 | [30, 38, 39, 41] | [30, 38, 39, 41] | independent_ranking.json / recall.hit_at_1/3/5/10 | 是 |
| D7 | independent MRR | 0.5200757575757576 | 0.5200757575757576 | independent_ranking.json / recall.mrr | 是 |
| D8 | independent production_hit_at_3 | 38 | 38 | independent_ranking.json / recall.production_hit_at_3 | 是 |
| D9 | independent literal_coverage | [66, 108] | [66, 108] | independent_ranking.json / coverage | 是 |
| D10 | number_gate | {"total": 43, "matches": 41, "mismatches": 0, "withdrawn": 2} | {"total": 43, "matches": 41, "mismatches": 0, "withdrawn": 2} | number_gate.json / matches/mismatches/withdrawn_count/checks | 是 |
| D11 | pytest | [1210, 268] | [1210, 268] | pytest/command.json / pytest.passed/subtests | 是 |
| D12 | ranking modes | ["lexical", "prior", "prior_law", "rrf"] | ["lexical", "prior", "prior_law", "rrf"] | src/rag/index.py / ranking_policy allowed set | 是 |

[docs/reports/evidence/W33/before/baseline.md](evidence/W33/before/baseline.md) — SHA256 `1395fd8d1b6431cc0d24b4211c457df6ff30907db01030a9a6eac2229accc839`

[docs/reports/evidence/W33/before/measurements.json](evidence/W33/before/measurements.json) — SHA256 `d7488734fbe63965ca81a710625db0e7b48381e80f7a046c64e3079596843d61`

新增差异：实际起点为W32收尾7fdba8c；主分支main及必要排序文件保护例外已由主人明确确认。任务称“五条未命中”，实际在库46对有35对未进top3，全部归因保留。当前使用的citation_map含22条alias规则；不将其与历史1886个短名候选清单混作同一分母。
本轮约束、取舍和十二条冻结边界见[docs/reports/evidence/W33/plan.md](evidence/W33/plan.md) — SHA256 `22162bfde2255ace07b5c3e513cbe3f936aa3aec6d7d7ad3b8cf61baecb11267`

## 1. 差异表

D1—D12全部填写于上表，数值取自before实跑原件；没有复用W31/W32旧JSON冒充本轮基线。

[src/rag/index.py](../../src/rag/index.py) — SHA256 `5dc6fb2593320633169def6d20bc2377b615dbe807653f606150699dd890bd85`

## 2. before原始收据

[docs/reports/evidence/W33/before/gold_ranking.json](evidence/W33/before/gold_ranking.json) — SHA256 `c6cf73da2385e9c1cfd0a6b8f8171e6dae94f5f59e28afd5c038ff3d43103f96`

[docs/reports/evidence/W33/before/independent_ranking.json](evidence/W33/before/independent_ranking.json) — SHA256 `86c38397e8a14789f4cda5326863717e5f95ef4ea423191e1fb46dbabe6758ca`

[docs/reports/evidence/W33/before/number_gate.json](evidence/W33/before/number_gate.json) — SHA256 `7a90e048fd70ca221eaf1f01990a55fc02c42b5698ff4e6cf7a7c01ecda2c912`

[docs/reports/evidence/W33/before/retrieval_gate.json](evidence/W33/before/retrieval_gate.json) — SHA256 `01ba82b8d407e96f0c5b4e135ed404cb373d8fa529cd05b3ee82ffb80c0a2276`

## 3. after原始收据

[docs/reports/evidence/W33/after/gold_ranking.json](evidence/W33/after/gold_ranking.json) — SHA256 `2064724e86295f21581421f01e9ef9078c77224444e442f744b372c65e066de1`

[docs/reports/evidence/W33/after/independent_ranking.json](evidence/W33/after/independent_ranking.json) — SHA256 `f6f725db237bdc57daeb3a2ab3bbfc836fbfc2a92634f713bedf17772bad3a7f`

[docs/reports/evidence/W33/after/number_gate.json](evidence/W33/after/number_gate.json) — SHA256 `7a90e048fd70ca221eaf1f01990a55fc02c42b5698ff4e6cf7a7c01ecda2c912`

[docs/reports/evidence/W33/after/retrieval_gate.json](evidence/W33/after/retrieval_gate.json) — SHA256 `47a00718445d19f14de6303dc1d25fd4a5bb6545ab9170838be0cfa2f536001e`

## 4. 完整排序指标

| 集合 | coverage | hit@1/3/5/10 before | after | MRR before | after | recall@3 before | after |
| --- | --- | --- | --- | --- | --- | --- | --- |
| gold | 46/55 | 8/11/11/14 | 16/22/22/24 | 0.21141304347826087 | 0.4157608695652173 | 0.2391304347826087 | 0.4782608695652174 |
| independent | 66/108 | 30/38/39/41 | 55/62/63/63 | 0.5200757575757576 | 0.8868686868686869 | 0.5757575757575758 | 0.9393939393939394 |

production hit@3：gold=22；independent=62。self两组均6/6，frozen两组均exit0，regressions=[]。

## 5. gold逐条命中变化

| 样本 | 法条 | record_id before | after | 位次 before | after | top3变化 |
| --- | --- | --- | --- | --- | --- | --- |
| reverse:case:9e070ddd0a8c0d813f729214 | 中华人民共和国行政诉讼法第十三条 |  | china-law:23206 | None | 2 | wrong_to_correct |
| reverse:case:c32e94528d34689e3623fb5d | 中华人民共和国行政诉讼法第八十九条 |  | china-law:23282 | None | 1 | wrong_to_correct |
| reverse:case:4d5f4a08b85f97ebbbe778b0 | 中华人民共和国行政诉讼法第六十一条 |  | china-law:23254 | None | 1 | wrong_to_correct |
| reverse:case:5a30e554c861e2d5df9a3889 | 中华人民共和国行政诉讼法第五十四条 |  | china-law:23247 | None | 1 | wrong_to_correct |
| reverse:case:9a83556e02b63afa0f847ee9 | 教育法第四十二条 |  | china-law:11303 | None | 1 | wrong_to_correct |
| reverse:case:1fc1bf9b74019915aaa3e1b6 | 中华人民共和国行政诉讼法第四十一条 |  | china-law:23234 | None | 1 | wrong_to_correct |
| reverse:case:cfed5784fe853fa5165b158c | 行政诉讼法第四十一条 |  | china-law:23234 | None | 2 | wrong_to_correct |
| reverse:case:1af98bf7604517354d13e233 | 中华人民共和国土地管理法第十六条 | china-law:8274 | china-law:8274 | 10 | 1 | wrong_to_correct |
| reverse:case:fb13aad15381bdbde6e69355 | 政府信息公开条例第十三条 |  | yuki-regulation:8916f5f5ea47a9a19d628b7e1755a996 | None | 3 | wrong_to_correct |
| reverse:case:201a9e3ce9d32e2ca2a7ddd2 | 中华人民共和国发票管理办法第二十二条 |  | yuki-regulation:8dd7a93d2ba61829022f01f1cc09da83 | None | 2 | wrong_to_correct |
| reverse:case:50d189a4b0e28a77aaa5aafc | 中华人民共和国土地管理法第十三条 |  | china-law:8271 | None | 2 | wrong_to_correct |

{"wrong_to_correct": 11, "correct_to_wrong": 0}

[docs/reports/evidence/W33/after/comparison/gold_changes.json](evidence/W33/after/comparison/gold_changes.json) — SHA256 `cb30f20b7aea39cebf93900052e649be9c15b3d5606680d2383f9e9717651341`

全部位次变化（不限top3）中下降项数=0；完整JSON保留每对位次及倒数位次差。

## 6. 独立集逐条命中变化

| 样本 | 法条 | record_id before | after | 位次 before | after | top3变化 |
| --- | --- | --- | --- | --- | --- | --- |
| heldout:0044adc3e58ef72ed8d3f93f | 民法典第三十四条 |  | china-law:13073 | None | 1 | wrong_to_correct |
| heldout:028a8b105dbcb9e924f33574 | 中华人民共和国未成年人保护法第37条 |  | china-law:11879 | None | 2 | wrong_to_correct |
| heldout:0404ea56dcdf2648a90d5f61 | 民法典第三百二十二条 |  | china-law:13361 | None | 1 | wrong_to_correct |
| heldout:2a5a81611bfc371ab136b1cb | 民法典第七条 |  | china-law:13046 | None | 1 | wrong_to_correct |
| heldout:347a400fd0779fda04ba2240 | 中华人民共和国著作权法第十条 | china-law:22806 | china-law:22806 | 8 | 1 | wrong_to_correct |
| heldout:384480496160a5909a996908 | 中华人民共和国民法典第五百零九条 |  | china-law:13548 | None | 1 | wrong_to_correct |
| heldout:3b0d8d5f6854491a2808e0d5 | 民法典第一千一百三十五条 |  | china-law:14174 | None | 2 | wrong_to_correct |
| heldout:3b4eae1b27c7d6e053b5bcbc | 中华人民共和国民法典第一千零三十二条 |  | china-law:14071 | None | 3 | wrong_to_correct |
| heldout:40753ad3e9bf276cbd958000 | 劳动合同法第三十九条 |  | china-law:5646 | None | 1 | wrong_to_correct |
| heldout:520a119905c6ad70f5570799 | 中华人民共和国国家赔偿法第十八条 |  | china-law:7726 | None | 1 | wrong_to_correct |
| heldout:5e8aad59d343c7c860961df2 | 中华人民共和国消费者权益保护法第二十六条 |  | china-law:17032 | None | 2 | wrong_to_correct |
| heldout:673f8863c10204327f700e80 | 中华人民共和国民事诉讼法第十三条 |  | china-law:12540 | None | 1 | wrong_to_correct |
| heldout:73f1b5fc4bf89f8b98be059d | 民法典第一百八十三条 |  | china-law:13222 | None | 1 | wrong_to_correct |
| heldout:7802ec4be2b4bd30dc0b35a3 | 民法典第五百六十一条 | china-law:13600 | china-law:13600 | 5 | 1 | wrong_to_correct |
| heldout:82ae55a664577d3cba8c966d | 民法典第一千零四十五条 |  | china-law:14084 | None | 1 | wrong_to_correct |
| heldout:9ed143bb9e187a05837ef31c | 中华人民共和国无障碍环境建设法第四条 |  | china-law:11619 | None | 2 | wrong_to_correct |
| heldout:a1416be54160a69f7f7e5b37 | 民法典第一百四十八条 |  | china-law:13187 | None | 1 | wrong_to_correct |
| heldout:a4f99a22696c1526b433783b | 中华人民共和国民法典第五百零六条 | china-law:13545 | china-law:13545 | 6 | 1 | wrong_to_correct |
| heldout:aad52145e9dc58fc30007c35 | 中华人民共和国民法典第一千一百七十六条 |  | china-law:14215 | None | 1 | wrong_to_correct |
| heldout:abcb563f79266bad9e4fee23 | 中华人民共和国电子商务法第四十九条 |  | china-law:19661 | None | 1 | wrong_to_correct |
| heldout:b596163dac6e87b894699195 | 中华人民共和国未成年人保护法第59条 |  | china-law:11901 | None | 1 | wrong_to_correct |
| heldout:c351914c61767aa560e782bb | 民法典第十条 |  | china-law:13049 | None | 1 | wrong_to_correct |
| heldout:eb82947ebf1c05de5932c0b8 | 民法典第一百一十条 |  | china-law:13149 | None | 1 | wrong_to_correct |
| heldout:f2103fc239bd4ce9c2631011 | 民事诉讼法第一百一十二条 |  | china-law:12639 | None | 2 | wrong_to_correct |

{"wrong_to_correct": 24, "correct_to_wrong": 0}

[docs/reports/evidence/W33/after/comparison/independent_changes.json](evidence/W33/after/comparison/independent_changes.json) — SHA256 `9b72f3ed226a876fd7ac48d82372255cc3dc3e64de7d54c8d77a7381aaceefbf`

全部位次变化（不限top3）中下降项数=0；完整JSON保留每对位次及倒数位次差。

## 7. 实现前五条代表归因

以下内容在实现前由diagnosis_r2逐条测得；完整35个在库未命中与9个未入库对均保留。

- RS-01 / 保险法第十七条 / china-law:1958：eligible_but_ranked_below_top3，原位次6，cos=0.1446623057126999，bigram=3；query显式引用=False。
- RS-01 / 民法典第一千一百六十五条 / china-law:14204：lexical_threshold_excluded，原位次None，cos=0.07988020032644272，bigram=0；query显式引用=False。
- RS-04 / 保险法第十七条 / china-law:1958：bigram_overlap_excluded，原位次None，cos=0.12267138808965683，bigram=1；query显式引用=False。
- reverse:case:9e070ddd0a8c0d813f729214 / 中华人民共和国行政诉讼法第十三条 / china-law:23206：eligible_but_ranked_below_top3，原位次None，cos=0.1852813959121704，bigram=9；query显式引用=True。
- reverse:case:2eccc97bb732d4d5fb8f0832 / 中华人民共和国土地管理法第四条 / china-law:8262：lexical_threshold_excluded，原位次None，cos=0.09172316640615463，bigram=4；query显式引用=True。

[docs/reports/evidence/W33/diagnosis_r2/attribution.md](evidence/W33/diagnosis_r2/attribution.md) — SHA256 `2159f94ff9b7831d810ab2abe2395af4da14af3996f8555da2f26a868726902a`

[docs/reports/evidence/W33/diagnosis_r2/attribution.json](evidence/W33/diagnosis_r2/attribution.json) — SHA256 `37ec144df501bbdce1d078bd7efb1d1701dbda94abb80faee94d230a1938c41d`

## 8. 采纳方案与回滚

仅采纳方案一：新增src/rag/article_priority.py的article_key与literal_article_references；修改PriorRanking.__init__/search/metrics。仅从合格语料法名与query字面提取法名-条号对，加入可解释排序层；多个并列引文仍沿用原分值，不按答案或引用序号选。
精确原文匹配优先；原0.12、bigram3、vector、top_k、as_of和语料范围不变。未知/歧义名称及异常数字不推断。生产排序不读gold、独立集、评测alias_map、样本ID或record_id白名单。
最终针对性32项通过；同版本两集合通过，top3变化为{"gold": {"wrong_to_correct": 11, "correct_to_wrong": 0}, "independent": {"wrong_to_correct": 24, "correct_to_wrong": 0}}。
方案提交 b6cdf63b3117fe84b2b0899927141bbfb89bc2d7；需要回滚时用git revert b6cdf63b3117fe84b2b0899927141bbfb89bc2d7创建反向提交，不重写历史；该提交将排序实现恢复到方案前并撤销配套新测试，原始评测证据仍可按原提交读取。

[docs/reports/evidence/W33/experiments/literal_article/comparison_final/comparison.json](evidence/W33/experiments/literal_article/comparison_final/comparison.json) — SHA256 `915ef10373f124bcdfd23273707199d2fa9db6361747495454587215bf748de6`

## 9. 否决方案与重验

- 验证过的别名扩展：reject；gold=8/11/11/14，MRR=0.21141304347826087；independent=30/38/39/41，MRR=0.5200757575757576；regressions=[]。

[docs/reports/evidence/W33/rechecks/alias_comparison/comparison.json](evidence/W33/rechecks/alias_comparison/comparison.json) — SHA256 `13f6f75eb332a58b2e1e75614ae3ec7968c550ef3d001c8e3c0df70035a18f45`

- 既有BGE int8 RRF重验：reject；gold=5/8/9/11，MRR=0.1442287784679089；independent=23/28/34/40，MRR=0.4169973544973545；regressions=['gold.hit_at_1', 'gold.hit_at_3', 'gold.hit_at_5', 'gold.hit_at_10', 'gold.mrr', 'gold.recall_at_3', 'gold.production_hit_at_3', 'independent.hit_at_1', 'independent.hit_at_3', 'independent.hit_at_5', 'independent.hit_at_10', 'independent.mrr', 'independent.recall_at_3', 'independent.production_hit_at_3']。

[docs/reports/evidence/W33/rechecks/rrf_comparison/comparison.json](evidence/W33/rechecks/rrf_comparison/comparison.json) — SHA256 `fe846801713ce6bb2de29d64285f739c80baf2ae38647466dd03ba713e1f6ad9`

别名扩展两集均零增量，未保留进生产；RRF两集合退步且冻结门禁失败，继续否决。最终RRF引用rrf_r2带源码快照与运行期校验的收据。旧RRF首次复核与诊断探针首次失败均保留，不充当最终通过证据。

[docs/reports/evidence/W33/rechecks/alias_audit/checks.json](evidence/W33/rechecks/alias_audit/checks.json) — SHA256 `855f0f591826e9867ac2dffee85c1b32efb71ab493d235f0d2e4507022e52a86`

## 10. 提交列表

- 19d246d85a3447c6f78398a13276f528df975849 W33: 封存实跑基线、逐条归因与否决方案复核
- b6cdf63b3117fe84b2b0899927141bbfb89bc2d7 W33: 方案一按字面法名与条号配对排序，保留原召回门槛

随后只归档本报告、最终收据与评测辅助脚本；最终归档提交号见交付回复/Git日志，受测排序代码HEAD为b6cdf63b3117fe84b2b0899927141bbfb89bc2d7。

## 11. 四项最终门禁

1225 passed, 268 subtests passed in 337.03s (0:05:37)；failed/errors/skipped/xfail/xpass均0。
number_gate={"total": 43, "matches": 41, "mismatches": 0, "withdrawn": 2}；gold目标hit@3≥12且MRR≥0.25均满足，独立集不退步。
external_requests=0、provider_response_calls=0；全部监督作业禁外部socket和DNS，网络记录为空；pytest确实通过本机D:/Git/usr/bin/nohup.exe后台运行并落原始日志。

[docs/reports/evidence/W33/final_validation/checks.json](evidence/W33/final_validation/checks.json) — SHA256 `bdcaee45e53d4d154706b359b5e57f5c6f4bd7d52dc99e1bd0e1df297cc03267`

[docs/reports/evidence/W33/after/pytest_r2/command.json](evidence/W33/after/pytest_r2/command.json) — SHA256 `b27a44a8e3908396f0cc71813e68067ac18749427ff293029730034a1a52aa4f`

[docs/reports/evidence/W33/after/pytest_r2/stdout.log](evidence/W33/after/pytest_r2/stdout.log) — SHA256 `296a1acd7465980bffc233d528c77d3ec0971e0e3c2dcf6178af227a7220d1f0`

[docs/reports/evidence/W33/before/pytest/stdout.log](evidence/W33/before/pytest/stdout.log) — SHA256 `2407af73f140f8ee9d3dd4cb8342f8ddaeb453747bbd497fb5fda7bd298f9e6f`

[docs/reports/evidence/W33/after/numbers/command.json](evidence/W33/after/numbers/command.json) — SHA256 `3a69fe2015eeca723c050166c8379661b7d70d611d401a0f934ab2ad1d4dd75b`

[docs/reports/evidence/W33/after/ranking/retrieval_gate.json](evidence/W33/after/ranking/retrieval_gate.json) — SHA256 `47a00718445d19f14de6303dc1d25fd4a5bb6545ab9170838be0cfa2f536001e`

首次后测pytest仅有部分日志且无终态收据，未计为通过；代码与已完成排序收据逐字节核对后，在新目录完整重跑，旧日志保留。

## 12. 零改动与内存证明

240份原保护文件中239份逐字节未变，唯一修改是主人授权的src/rag/ranking.py；新增article_priority.py属于必要排序模块。原307份源码中306份未变，原有测试期望全部未变。另451份规则/文档/旧证据/环境等全冻结文件均前后SHA一致，索引、账本、W31/W32目录文件集合一致。
git diff --stat 7fdba8cc4de1929bb6eec991a2aafc691428a48e b6cdf63b3117fe84b2b0899927141bbfb89bc2d7 的完整输出见下面原文文件；对冻结路径的git diff --name-only输出为空。新增源文件仅排序模块、排序测试及评测脚本，文档仅W33目录和本报告。

[docs/reports/evidence/W33/final_validation/git_diff_stat.txt](evidence/W33/final_validation/git_diff_stat.txt) — SHA256 `5742431da9234d7e5009eace2da22cb439f56e225c887b5c5988a17ef0d3b90d`

[docs/reports/evidence/W33/final_validation/zero_change.txt](evidence/W33/final_validation/zero_change.txt) — SHA256 `c3ae093effb2065a6db2fca0f69f158e794aae1e86e3c84ebc17291c2b585971`

[docs/reports/evidence/W33/final_validation/boundaries.json](evidence/W33/final_validation/boundaries.json) — SHA256 `77cd2d1a24b711083efcbde1879153e0a2078cd4b10df419aa19dffa3a4a4f7a`

内存方法为Windows GetProcessMemoryInfo逐进程OS生命周期峰值，子进程采样且不相加。最大观测工作集594149376B，最大观测提交1325023232B；工作集均低于十进制1.3GB，提交超过1.3GB原样披露；没有索引重建或全量语义构建。

[docs/reports/evidence/W33/final_validation/memory.json](evidence/W33/final_validation/memory.json) — SHA256 `da0bb0dff28587c8c7338a07decf5921e6be30d69c39847212b901ef66483bfa`

| 冻结项 | 核验结果 |
| --- | --- |
| 1 规则、RISK_SCALE及保险正则 | 原文件SHA256相同 |
| 2 advisory_policy定性词关卡 | 原文件SHA256相同 |
| 3 gold、独立冻结集与标注 | 原件SHA256相同，样本/期望未改 |
| 4 number_gate期望 | 原脚本SHA256相同，实跑四数相同 |
| 5 W31/W32既有证据 | 全部文件SHA256及路径集合相同 |
| 6 direction及W32接口 | 原源码SHA256相同，效果pending |
| 7 .env | 仅摘要核验，内容未写未输出 |
| 8 daily脚本与仓库外脚本 | 未执行未修改；RRF仅只读外置模型文件 |
| 9 README/runtime | 原件SHA256相同 |
| 10 W31/W32报告 | 原件SHA256相同 |
| 11 240/307保护范围 | 仅主人批准的ranking.py变化，其余原件相同 |
| 12 分支/远程/后续阶段 | 按主人确认留在main；无push或远程操作，无下一阶段 |

## 13. 未达项与限制

本轮排序目标与门禁无未达项。保留限制：gold仍有9对、独立集42对未入库，未删除或入库补答案；原门槛排除的条款不靠降低阈值救回。
反向案例及独立集保留原文引文，改善包含字面引用定位带来的收益，不等于不含引文合同的法律适用准确率。人工复核human_reviewed仍0；W32真实模型与方向效果继续pending。默认lexical和正式库切换状态不变，formal_writes=0；不把实验模式指标写成线上默认效果。
提交后停在本轮，不push、不动远程、不开始下一阶段。
额外控制诊断：lexical独立集两条top10尾部候选不同，全部指标、期望命中位次与生产top3相同；prior两集合逐条相同。首次归档校验额外要求所有控制候选JSON完全一致，因上述差异中止；现按任务要求核验指标和冻结内容，并将原始差异作为非隐藏的诊断事实保留，没有修改测试、指标阈值或原始收据。

[docs/reports/evidence/W33/final_validation/control_comparison.json](evidence/W33/final_validation/control_comparison.json) — SHA256 `29db3fd83c71204d10d8a56128ddd104ae04294abf2780820007a5df789dc83c`

[docs/reports/evidence/W33/controls/lexical_repeats/checks.json](evidence/W33/controls/lexical_repeats/checks.json) — SHA256 `c4bc0c3c535a28d2b442058217014cf1249a6f27a4cbef6c71274ce6a49da498`

| gold原始来源分组（额外诊断，非替换总分母） | 在库期望 | hit@3 before | after | MRR before | after |
| --- | --- | --- | --- | --- | --- |
| reverse_case | 25 | 8 | 19 | 0.2773333333333333 | 0.6533333333333334 |
| w12 | 21 | 3 | 3 | 0.13293650793650794 | 0.13293650793650794 |

该分组直接来自冻结gold的source.kind；不把字面引文定位的增量称为无引文合同语义理解提升。

[docs/reports/evidence/W33/final_validation/stratified_metrics.json](evidence/W33/final_validation/stratified_metrics.json) — SHA256 `dca45168bba09bdf42179721baeae81d316620f79f737b05d10177259411337d`

后续若要提高无引文合同组，应另建人工核验评测并单独立项；本轮不追加执行。

## 14. 一句话结论

本轮显式prior_law排序变好：gold hit@3 11→22/46、MRR 0.21141304347826087→0.4157608695652173；独立集hit@3 38→62/66、MRR 0.5200757575757576→0.8868686868686869，各项均未退步。
