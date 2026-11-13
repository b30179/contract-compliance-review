# W33 排序实现修改前逐条归因

实际在库46对中top3未命中35对；指令的“5条”不是总分母，以下列全，并选择五条代表项。

| 样本 | 期望法条 | record_id | 原top10位次 | 字面相似度 | 二元重合 | 归因 | 显式引文 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RS-01 | 保险法第十七条 | china-law:1958 | 6 | 0.144662 | 3 | eligible_but_ranked_below_top3 | False |
| RS-01 | 民法典第一千一百六十五条 | china-law:14204 | None | 0.079880 | 0 | lexical_threshold_excluded | False |
| RS-01 | 民法典第一千二百一十三条 | china-law:14252 | None | 0.123257 | 3 | eligible_but_ranked_below_top3 | False |
| RS-01 | 道交解释第十二条 | yuki-regulation:13ec382be14cbdc72db1b0fd48edc3eb | None | 0.093358 | 4 | lexical_threshold_excluded | False |
| RS-02 | 保险法第十七条 | china-law:1958 | 8 | 0.231011 | 9 | eligible_but_ranked_below_top3 | False |
| RS-03 | 民法典第四百九十六条 | china-law:13535 | None | 0.080514 | 1 | lexical_threshold_excluded | False |
| RS-04 | 保险法第十七条 | china-law:1958 | None | 0.122671 | 1 | bigram_overlap_excluded | False |
| RS-06 | 保险法第十七条 | china-law:1958 | None | 0.168947 | 2 | bigram_overlap_excluded | False |
| RS-07 | 保险法第十七条 | china-law:1958 | None | 0.138283 | 1 | bigram_overlap_excluded | False |
| RS-08 | 保险法第十七条 | china-law:1958 | None | 0.160398 | 5 | eligible_but_ranked_below_top3 | False |
| RS-08 | 保险法解释（二）第十一条 | yuki-regulation:e62466ffbeb49706775c9ce0224d42c6 | None | 0.160859 | 7 | eligible_but_ranked_below_top3 | False |
| RS-08 | 保险法解释（二）第十三条 | yuki-regulation:ea936b3540c8fc5117720588dc347a3b | None | 0.060342 | 1 | lexical_threshold_excluded | False |
| RS-09 | 保险法第十七条 | china-law:1958 | None | 0.090869 | 3 | lexical_threshold_excluded | False |
| RS-09 | 保险法解释（二）第十条 | yuki-regulation:60e748ebfa4be2f77d0a7b340f541461 | None | 0.078602 | 1 | lexical_threshold_excluded | False |
| RS-09 | 保险法解释（二）第十一条 | yuki-regulation:e62466ffbeb49706775c9ce0224d42c6 | None | 0.132848 | 3 | eligible_but_ranked_below_top3 | False |
| RS-10 | 保险法第十七条 | china-law:1958 | None | 0.095124 | 1 | lexical_threshold_excluded | False |
| RS-11 | 侵害消费者权益行为处罚办法第十二条 | yuki-regulation:d3bea2fd3f204dd6abd3645973a94356 | None | 0.160723 | 6 | eligible_but_ranked_below_top3 | False |
| RS-14 | 侵害消费者权益行为处罚办法第十五条 | yuki-regulation:1ed6e0966d735f9a4484bd3473458d01 | None | 0.104064 | 0 | lexical_threshold_excluded | False |
| reverse:case:9e070ddd0a8c0d813f729214 | 中华人民共和国行政诉讼法第十三条 | china-law:23206 | None | 0.185281 | 9 | eligible_but_ranked_below_top3 | True |
| reverse:case:c32e94528d34689e3623fb5d | 中华人民共和国行政诉讼法第八十九条 | china-law:23282 | None | 0.178659 | 9 | eligible_but_ranked_below_top3 | True |
| reverse:case:2eccc97bb732d4d5fb8f0832 | 中华人民共和国土地管理法第四条 | china-law:8262 | None | 0.091723 | 4 | lexical_threshold_excluded | True |
| reverse:case:4d5f4a08b85f97ebbbe778b0 | 中华人民共和国行政诉讼法第六十一条 | china-law:23254 | None | 0.198355 | 7 | eligible_but_ranked_below_top3 | True |
| reverse:case:5a30e554c861e2d5df9a3889 | 中华人民共和国行政诉讼法第五十四条 | china-law:23247 | None | 0.154155 | 5 | eligible_but_ranked_below_top3 | True |
| reverse:case:3dc3abd57c7381b488226cb4 | 行政复议条例第三十四条 | yuki-regulation:cfee50c11af58f1e9b8f149e844a9806 | None | 0.206845 | 18 | eligible_but_ranked_below_top3 | True |
| reverse:case:eeb28f3b4a79e88e43f8e39f | 行政诉讼法第五十四条 | china-law:23247 | None | 0.110777 | 6 | lexical_threshold_excluded | True |
| reverse:case:87c1fb5f4d81099666fe0659 | 中华人民共和国行政诉讼法第五十四条 | china-law:23247 | None | 0.109845 | 5 | lexical_threshold_excluded | True |
| reverse:case:9a83556e02b63afa0f847ee9 | 教育法第四十二条 | china-law:11303 | None | 0.157576 | 4 | eligible_but_ranked_below_top3 | True |
| reverse:case:1fc1bf9b74019915aaa3e1b6 | 中华人民共和国行政诉讼法第四十一条 | china-law:23234 | None | 0.135077 | 4 | eligible_but_ranked_below_top3 | True |
| reverse:case:cfed5784fe853fa5165b158c | 行政诉讼法第四十一条 | china-law:23234 | None | 0.239002 | 11 | eligible_but_ranked_below_top3 | True |
| reverse:case:1af98bf7604517354d13e233 | 中华人民共和国土地管理法第十六条 | china-law:8274 | 10 | 0.138620 | 6 | eligible_but_ranked_below_top3 | True |
| reverse:case:fb13aad15381bdbde6e69355 | 政府信息公开条例第十三条 | yuki-regulation:8916f5f5ea47a9a19d628b7e1755a996 | None | 0.245029 | 19 | eligible_but_ranked_below_top3 | True |
| reverse:case:201a9e3ce9d32e2ca2a7ddd2 | 中华人民共和国发票管理办法第二十二条 | yuki-regulation:8dd7a93d2ba61829022f01f1cc09da83 | None | 0.272140 | 15 | eligible_but_ranked_below_top3 | True |
| reverse:case:50d189a4b0e28a77aaa5aafc | 中华人民共和国土地管理法第十三条 | china-law:8271 | None | 0.290502 | 12 | eligible_but_ranked_below_top3 | True |
| reverse:case:1e2435f57a766d31717ff02b | 中华人民共和国行政诉讼法第五十四条 | china-law:23247 | None | 0.095824 | 3 | lexical_threshold_excluded | True |
| reverse:case:703df92b2884141bf872c12f | 中华人民共和国行政诉讼法第五十四条 | china-law:23247 | None | 0.116795 | 5 | lexical_threshold_excluded | True |

## 五条代表项

- RS-01 / 保险法第十七条：eligible_but_ranked_below_top3；原位次6；
  query原文：停运损失属于间接损失，依据保险条款不予赔偿
  候选原文：订立保险合同，采用保险人提供的格式条款的，保险人向投保人提供的投保单应当附格式条款，保险人应当向投保人说明合同的内容。 对保险合同中免除保险人责任的条款，保险人在订立合同时应当在投保单、保险单或者其他保险凭证上作出足以引起投保人注意的提示，并对该条款的内容以书面或者口头形式向投保人作出明确说明；未作提示或者明确说明的，该条款不产生效力。
- RS-01 / 民法典第一千一百六十五条：lexical_threshold_excluded；原位次None；
  query原文：停运损失属于间接损失，依据保险条款不予赔偿
  候选原文：行为人因过错侵害他人民事权益造成损害的，应当承担侵权责任。 依照法律规定推定行为人有过错，其不能证明自己没有过错的，应当承担侵权责任。
- RS-04 / 保险法第十七条：bigram_overlap_excluded；原位次None；
  query原文：发生事故后驾车逃逸，保险公司不负责赔偿
  候选原文：订立保险合同，采用保险人提供的格式条款的，保险人向投保人提供的投保单应当附格式条款，保险人应当向投保人说明合同的内容。 对保险合同中免除保险人责任的条款，保险人在订立合同时应当在投保单、保险单或者其他保险凭证上作出足以引起投保人注意的提示，并对该条款的内容以书面或者口头形式向投保人作出明确说明；未作提示或者明确说明的，该条款不产生效力。
- RS-01 / 民法典第一千二百一十三条：eligible_but_ranked_below_top3；原位次None；
  query原文：停运损失属于间接损失，依据保险条款不予赔偿
  候选原文：机动车发生交通事故造成损害，属于该机动车一方责任的，先由承保机动车强制保险的保险人在强制保险责任限额范围内予以赔偿；不足部分，由承保机动车商业保险的保险人按照保险合同的约定予以赔偿；仍然不足或者没有投保机动车商业保险的，由侵权人赔偿。
- RS-01 / 道交解释第十二条：lexical_threshold_excluded；原位次None；
  query原文：停运损失属于间接损失，依据保险条款不予赔偿
  候选原文：第十二条　因道路交通事故造成下列财产损失，当事人请求侵权人赔偿的，人民法院应予支持： （一）维修被损坏车辆所支出的费用、车辆所载物品的损失、车辆施救费用； （二）因车辆灭失或者无法修复，为购买交通事故发生时与被损坏车辆价值相当的车辆重置费用； （三）依法从事货物运输、旅客运输等经营性活动的车辆，因无法从事相应经营活动所产生的合理停运损失； （四）非经营性车辆因无法继续使用，所产生的通常替代性交通工具的合理费用。 三、关于责任承担的认定

不归因为标注错误，不改期望或删除缺失样本；未假定所有未命中都可仅靠重排解决。
