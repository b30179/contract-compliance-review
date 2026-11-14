# 冻结标签逐项比较

| 集合 | hit@1/3/5/10 before | after | MRR before | after | recall@3 before | after |
| --- | --- | --- | --- | --- | --- | --- |
| gold | 8/11/11/14 | 16/22/22/24 | 0.21141304347826087 | 0.4157608695652173 | 0.2391304347826087 | 0.4782608695652174 |
| independent | 30/38/39/41 | 55/62/63/63 | 0.5200757575757576 | 0.8868686868686869 | 0.5757575757575758 | 0.9393939393939394 |

## gold top3变化

| 样本 | 法条 | record_id before | after | 位次 before | after | 变化 |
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

## independent top3变化

| 样本 | 法条 | record_id before | after | 位次 before | after | 变化 |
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

decision=adopt；regressions=[]；gold_goal_passed=True
