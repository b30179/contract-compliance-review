# 冻结标签逐项比较

| 集合 | hit@1/3/5/10 before | after | MRR before | after | recall@3 before | after |
| --- | --- | --- | --- | --- | --- | --- |
| gold | 8/11/11/14 | 5/8/9/11 | 0.21141304347826087 | 0.1442287784679089 | 0.2391304347826087 | 0.17391304347826086 |
| independent | 30/38/39/41 | 23/28/34/40 | 0.5200757575757576 | 0.4169973544973545 | 0.5757575757575758 | 0.42424242424242425 |

## gold top3变化

| 样本 | 法条 | record_id before | after | 位次 before | after | 变化 |
| --- | --- | --- | --- | --- | --- | --- |
| RS-08 | 保险法解释（二）第十一条 |  | yuki-regulation:e62466ffbeb49706775c9ce0224d42c6 | None | 3 | wrong_to_correct |
| RS-14 | 侵害消费者权益行为处罚办法第十二条 | yuki-regulation:d3bea2fd3f204dd6abd3645973a94356 |  | 2 | None | correct_to_wrong |
| reverse:case:45dae294eb13ccf18eb825cb | 中华人民共和国行政诉讼法第七十条 | china-law:23263 |  | 3 | None | correct_to_wrong |
| reverse:case:809343b9fcbcc7871df16c90 | 建设工程安全生产管理条例第五十六条 | yuki-regulation:ca3ea9d106e4b63982e58d9048c43b23 | yuki-regulation:ca3ea9d106e4b63982e58d9048c43b23 | 2 | 7 | correct_to_wrong |
| reverse:case:c72b385805e2a7152c3d1767 | 商标法第五十二条 | yuki-regulation:d53f4cdaa340d37f6d44b1bc77ba94dd | yuki-regulation:d53f4cdaa340d37f6d44b1bc77ba94dd | 1 | 8 | correct_to_wrong |

## independent top3变化

| 样本 | 法条 | record_id before | after | 位次 before | after | 变化 |
| --- | --- | --- | --- | --- | --- | --- |
| heldout:0404ea56dcdf2648a90d5f61 | 民法典第三百二十二条 |  | china-law:13361 | None | 2 | wrong_to_correct |
| heldout:21b6ee77d317f46dee245b3c | 中华人民共和国中国人民银行法第十六条 | china-law:321 | china-law:321 | 1 | 4 | correct_to_wrong |
| heldout:2b8685863260b3a1d2dd503b | 民法典第一百八十五条 | china-law:13224 |  | 2 | None | correct_to_wrong |
| heldout:2f08ae697dac6b6b87ebc629 | 中华人民共和国消费者权益保护法第五十五条 | china-law:17061 |  | 2 | None | correct_to_wrong |
| heldout:4f7579e8bf42297b0e08ded5 | 中华人民共和国民法典第一千一百六十五条 | china-law:14204 |  | 2 | None | correct_to_wrong |
| heldout:5eec896b52b2aea38a8e5276 | 劳动合同法第三十七条 | china-law:5644 |  | 1 | None | correct_to_wrong |
| heldout:712356e4bf53e54870d8929c | 民法典第一千零八十四条 | china-law:14123 | china-law:14123 | 1 | 7 | correct_to_wrong |
| heldout:73f1b5fc4bf89f8b98be059d | 民法典第一百八十三条 |  | china-law:13222 | None | 1 | wrong_to_correct |
| heldout:7802ec4be2b4bd30dc0b35a3 | 民法典第五百六十一条 | china-law:13600 | china-law:13600 | 5 | 2 | wrong_to_correct |
| heldout:82b34e83a2c8a3608bea9ec6 | 劳动合同法第三十条 | china-law:5637 | china-law:5637 | 1 | 10 | correct_to_wrong |
| heldout:9acbc3be58350dd446e262b9 | 中华人民共和国民法典第一千零八十六条 | china-law:14125 | china-law:14125 | 1 | 8 | correct_to_wrong |
| heldout:9c13aa4a1edf372fcaf57c80 | 民法典第一千一百九十八条 | china-law:14237 | china-law:14237 | 1 | 5 | correct_to_wrong |
| heldout:ca68476215e436c676d4d39f | 民法典第一千一百二十五条 | china-law:14164 |  | 2 | None | correct_to_wrong |
| heldout:ca7a7a119d2977e8326f66f1 | 中华人民共和国妇女权益保障法第四十八条 | china-law:9231 | china-law:9231 | 3 | 5 | correct_to_wrong |
| heldout:cde31f879e629214d15e09e0 | 中华人民共和国反外国制裁法第十二条 | china-law:6267 |  | 1 | None | correct_to_wrong |
| heldout:dc7e13236a52078b1d3e5a5f | 民法典第一千零五十三条 | china-law:14092 | china-law:14092 | 1 | 4 | correct_to_wrong |

decision=reject；regressions=['gold.hit_at_1', 'gold.hit_at_3', 'gold.hit_at_5', 'gold.hit_at_10', 'gold.mrr', 'gold.recall_at_3', 'gold.production_hit_at_3', 'independent.hit_at_1', 'independent.hit_at_3', 'independent.hit_at_5', 'independent.hit_at_10', 'independent.mrr', 'independent.recall_at_3', 'independent.production_hit_at_3']；gold_goal_passed=False
