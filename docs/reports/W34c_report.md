# W34c 报告：条文级豁免收紧与同分母复核

## 1. 结论与 G1—G4

v2豁免粒度已真正收紧，但不把豁免数量下降等同于位次恢复；硬门禁失败项保留，候选未准入、未激活。

| 门禁 | 固定分母 | 本轮r5实跑 hit@3 / MRR | v1鲜跑 | v2鲜跑 | 通过 |
|---|---:|---|---|---|---|
| G1 | 46 | 22 / 0.4157608695652173 | 22 / 0.4157608695652173 | 22 / 0.4157608695652173 | True |
| G2 | 66 | 62 / 0.8868686868686869 | 62 / 0.8565656565656566 | 62 / 0.8565656565656566 | False |
| G3 | 1833 | 714 / 0.3563279903705437 | 713 / 0.3559339793382348 | 713 / 0.3559339793382348 | False |
| G4 | 919 | 350 / 0.3467165828972139 | 350 / 0.3456284436153858 | 350 / 0.3456284436153858 | False |

r5与扩库的v1/v2、test/dev×三模式全部重新检索，共24组CCL；内部gold/独立集还有12组（含完整原型）。不以旧W34b收据替代本轮基线。固定分母使用本轮r5/v1可用的case id＋期望序号；保留重复行权重，不把新增覆盖混入旧对召回。

任务书的残余成因预期与原始查询信号并不完全相符：4个CCL残余中3个只有法名，没有可解析条号；另1个明确点名前移的新条文第三十九条。按D3/D1必须继续豁免，不从law_reference答案补条号。完整信号见residual_query_signals.json。

## 2. 豁免集合大小

豁免随查询变化，不能伪装成一份固定全库名单。以下分开给原始查询行加权的“查询×新记录”次数和跨查询唯一ID并集；gold多期望的一次查询只算一次，重复case行保留权重，自检索probe排除。

四集合prior_law合计：加权次数 3916 → 388，减少 3528；唯一新ID并集 1376 → 78，减少 1298。

| 集合/模式 | 加权v1 | 加权v2 | 减少 | 唯一ID并集v1/v2 | 至少一查询被收紧的唯一ID |
|---|---:|---:|---:|---|---:|
| gold/prior | 287 | 0 | 287 | 287/0 | 287 |
| gold/prior_law | 287 | 0 | 287 | 287/0 | 287 |
| independent/prior | 2913 | 28 | 2885 | 998/22 | 988 |
| independent/prior_law | 2913 | 28 | 2885 | 998/22 | 988 |
| test/prior | 501 | 261 | 240 | 81/45 | 81 |
| test/prior_law | 501 | 261 | 240 | 81/45 | 81 |
| dev/prior | 215 | 99 | 116 | 91/54 | 79 |
| dev/prior_law | 215 | 99 | 116 | 91/54 | 79 |

同一记录可能在甲查询被降级、在乙查询仍豁免，因此“至少一次收紧ID数”不必等于两个并集大小之差。缺失观察的查询SHA也显式记录在exemption_statistics.json，不把缺测当成0。

## 3. 因收紧而降级的新记录逐条清单

[完整逐条清单](evidence/W34c/tightened_with_returned_ranks.jsonl)：5562 条查询×新记录观察。每条包含真实law_title、article_number、record_id、family_article_named、v1/v2完整排序键位置，以及各原始case中实际top10返回名次。

[逐条可读表](evidence/W34c/tightened_records.md)将每个case的法名、条号、点名标志、完整键位置和实际返回名次完整展开；机器原件仍为上面的JSONL。

完整排序键位置发生在相似度/字符重叠门槛之前，不是过滤后的名次；returned_rank=None表示没进返回top10或被门槛排除，不伪造具体第11名。原始query_effects.jsonl、tightened_records.jsonl连同probe观察均保留；主清单不把仅probe观察混成评测case。

## 4. 8条残余反例逐条

| 集合/id | r5鲜跑 | W34b归档 | v1鲜跑 | v2鲜跑 | 成因 |
|---|---:|---:|---:|---:|---|
| independent / heldout:21b6ee77d317f46dee245b3c | 1 | 2 | 2 | 2 | explicit new law/article exemption required by D1 |
| independent / heldout:347a400fd0779fda04ba2240 | 1 | 2 | 2 | 2 | explicit new law/article exemption required by D1 |
| independent / heldout:5ebed347fefc2215c82a3a5f | 1 | 2 | 2 | 2 | explicit new law/article exemption required by D1 |
| independent / heldout:7802ec4be2b4bd30dc0b35a3 | 1 | 2 | 2 | 2 | explicit new law/article exemption required by D1 |
| test / ccl:test:row-000010 | 1 | 2 | 2 | 2 | law-name-only exemption required by D3 |
| test / ccl:test:row-000316 | 3 | 9 | 9 | 9 | law-name-only exemption required by D3 |
| dev / ccl:dev:row-000152 | 1 | 2 | 2 | 2 | explicit new law/article exemption required by D1 |
| dev / ccl:dev:row-000192 | 1 | 2 | 2 | 2 | law-name-only exemption required by D3 |

G6完整8条不差于r5=False；实际满足‘该family已点具体条、却被同法其他未点名新条文挤位’的残余数=0。没有符合条件的子集时记为不适用，不伪装成修复成功。task表中‘全都只差1位’也不符合test一对3→9的原始记录。

## 5. multiple回退诊断与是否修改

| 集合 | 固定旧对 | 固定case行 | 单family→multiple查询行/唯一SHA | 关联变位v1/v2 | v2最大可观测差 | 与收紧重叠查询行 | 唯一更强条号family |
|---|---:|---:|---|---|---:|---:|---:|
| gold | 46 | 36 | 0/0 | 0/0 | 0 | 0 | 0 |
| independent | 66 | 66 | 3/3 | 3/3 | 1 | 3 | 0 |
| test | 1833 | 1833 | 0/0 | 0/0 | 0 | 0 | 0 |
| dev | 919 | 919 | 0/0 | 0/0 | 0 | 0 | 0 |

未改法名识别或选择逻辑。独立集3个转multiple查询都同时有两个family的具体条号，不能依期望挑选优先family。这里只报告关联与逐对位次，不冒称完成单变量因果隔离。按§3.3风险退路仅交诊断，建议下一轮单独处理；相关判断在selection_decision.md。law_names.py、LAW_PRIORITY_PARAMETERS及ranking.py原字节不变。

## 6. 旧对名次变化统计

| 集合/模式 | 固定分母 | r5→v1变位 | r5→v2变位 | v2最大可观测绝对差 | v2掉出top3 | 双方均没返回 |
|---|---:|---:|---:|---:|---:|---:|
| gold/lexical | 46 | 4 | 4 | 2 | 1 | 37 |
| gold/prior | 46 | 1 | 0 | 0 | 0 | 34 |
| gold/prior_law | 46 | 0 | 0 | 0 | 0 | 22 |
| independent/lexical | 66 | 14 | 14 | 3 | 7 | 38 |
| independent/prior | 66 | 3 | 3 | 1 | 0 | 26 |
| independent/prior_law | 66 | 4 | 4 | 1 | 0 | 3 |
| test/lexical | 1833 | 326 | 327 | 8 | 149 | 1214 |
| test/prior | 1833 | 4 | 2 | 6 | 1 | 1027 |
| test/prior_law | 1833 | 2 | 2 | 6 | 1 | 980 |
| dev/lexical | 919 | 160 | 160 | 8 | 59 | 625 |
| dev/prior | 919 | 1 | 1 | 1 | 0 | 503 |
| dev/prior_law | 919 | 2 | 2 | 1 | 0 | 488 |

全部逐对结果及删失下界见comparisons.json。双方都未返回时，实际全局名次未知；未据此宣布所有名次完全不变。

内部两集合的完整同分母召回：hit依次为@1/@3/@5/@10；三列均固定为本轮r5可用旧对。

| 集合/模式 | 固定分母 | r5 hit / MRR / prod@3 | 扩库v1 hit / MRR / prod@3 | 扩库v2 hit / MRR / prod@3 |
|---|---:|---|---|---|
| gold/lexical | 46 | 6/8/8/9 / 0.1512681159420290 / 8 | 4/7/8/8 / 0.1239130434782609 / 7 | 4/7/8/8 / 0.1239130434782609 / 7 |
| gold/prior | 46 | 8/10/10/12 / 0.1983695652173913 / 10 | 7/9/9/12 / 0.1793478260869565 / 9 | 8/10/10/12 / 0.1983695652173913 / 10 |
| gold/prior_law | 46 | 16/22/22/24 / 0.4157608695652173 / 22 | 16/22/22/24 / 0.4157608695652173 / 22 | 16/22/22/24 / 0.4157608695652173 / 22 |
| independent/lexical | 66 | 24/26/26/27 / 0.3813131313131313 / 26 | 12/20/20/21 / 0.2415824915824916 / 20 | 12/20/20/21 / 0.2415824915824916 / 20 |
| independent/prior | 66 | 28/36/38/40 / 0.4917929292929293 / 36 | 27/35/37/38 / 0.4722222222222222 / 35 | 27/36/38/40 / 0.4814814814814815 / 36 |
| independent/prior_law | 66 | 55/62/63/63 / 0.8868686868686869 / 62 | 51/62/63/63 / 0.8565656565656566 / 62 | 51/62/63/63 / 0.8565656565656566 / 62 |

降级与本轮收紧的恢复量（prior_law、同一批旧对）：

| 集合 | 未降级历史top3损失 | v1鲜跑剩余 | v2鲜跑剩余 | W34b降级补回 | 本轮收紧再补回 |
|---|---:|---:|---:|---:|---:|
| gold | 1 | 0 | 0 | 1 | 0 |
| independent | 0 | 0 | 0 | 0 | 0 |
| test | 70 | 1 | 1 | 69 | 0 |
| dev | 40 | 0 | 0 | 40 | 0 |

未降级列由W34b/W35只读原始检索归档重新汇总，不冒称本轮再跑第三种排序；本轮v1/v2及r5分母均鲜跑。逐对历史参照与SHA见recovery_history.json。

## 7. 新增覆盖对位置与MRR

| 集合/模式 | 新增覆盖 | 1—3 | 4—10 | >10/未返回 | 新增对MRR |
|---|---:|---:|---:|---:|---:|
| gold/lexical | 0 | 0 | 0 | 0 | —（无新增对） |
| gold/prior | 0 | 0 | 0 | 0 | —（无新增对） |
| gold/prior_law | 0 | 0 | 0 | 0 | —（无新增对） |
| independent/lexical | 22 | 17 | 1 | 4 | 0.7537878787878789 |
| independent/prior | 22 | 21 | 0 | 1 | 0.9015151515151516 |
| independent/prior_law | 22 | 21 | 0 | 1 | 0.9318181818181818 |
| test/lexical | 48 | 25 | 5 | 18 | 0.49082341269841273 |
| test/prior | 48 | 3 | 0 | 45 | 0.0625 |
| test/prior_law | 48 | 3 | 0 | 45 | 0.0625 |
| dev/lexical | 27 | 18 | 2 | 7 | 0.6123456790123456 |
| dev/prior | 27 | 4 | 0 | 23 | 0.14814814814814814 |
| dev/prior_law | 27 | 4 | 0 | 23 | 0.14814814814814814 |

覆盖指语料中存在，不等于已被正确召回，更不等于合同法律适用性已获人工验证。

## 8. 两套覆盖率与单独归一效果

| 语料/别名 | gold | 独立集 |
|---|---:|---:|
| r5/default | 46/55 | 66/108 |
| r5/extra | 46/55 | 66/108 |
| w34/default | 46/55 | 75/108 |
| w34/extra | 46/55 | 88/108 |

书名号归一单独在旧语料上不产生覆盖增益。直接只读使用W34b的60变体附加表，未改别名、域规则、语料或入库状态。

## 9. CCL-DRR十二组同分母完整对照

before=v1本轮实跑，after=v2本轮实跑；每行hit依次@1/@3/@5/@10，test固定1833、dev固定919。表中的r5两版本也分别真正检索，并未复制一份结果。

| 语料 | split/模式 | before hit | after hit | before MRR | after MRR | prod@3 before/after |
|---|---|---|---|---:|---:|---|
| r5 | test/lexical | 396/504/544/588 | 396/504/545/589 | 0.2503740939911152 | 0.2505104824253760 | 504/504 |
| r5 | test/prior | 473/643/705/806 | 473/643/705/806 | 0.3136197923431965 | 0.3136197923431965 | 643/643 |
| r5 | test/prior_law | 564/714/768/853 | 564/714/768/853 | 0.3563279903705437 | 0.3563279903705437 | 714/714 |
| r5 | dev/lexical | 178/235/251/272 | 178/235/251/272 | 0.2285066583760817 | 0.2285066583760817 | 235/235 |
| r5 | dev/prior | 229/322/363/416 | 229/322/363/416 | 0.3117087241135117 | 0.3117087241135117 | 322/322 |
| r5 | dev/prior_law | 269/350/385/431 | 269/350/385/431 | 0.3467165828972139 | 0.3467165828972139 | 350/350 |
| w34 | test/lexical | 275/380/418/468 | 276/380/418/469 | 0.1832683864598758 | 0.1836403155552091 | 380/380 |
| w34 | test/prior | 470/642/704/806 | 472/642/704/806 | 0.3125893019510039 | 0.3132257813108876 | 642/642 |
| w34 | test/prior_law | 563/713/767/853 | 563/713/767/853 | 0.3559339793382348 | 0.3559339793382348 | 713/713 |
| w34 | dev/lexical | 127/191/204/229 | 127/192/204/230 | 0.1751783339378551 | 0.1756394977287251 | 191/192 |
| w34 | dev/prior | 228/322/363/416 | 228/322/363/416 | 0.3111646544725978 | 0.3111646544725978 | 322/322 |
| w34 | dev/prior_law | 267/350/385/431 | 267/350/385/431 | 0.3456284436153858 | 0.3456284436153858 | 350/350 |

lexical直接绕过ranking.py，未接入该独立降级键，保持控制组；其原生候选复跑变化不归功于v2，不修改其检索参数来消除波动。prior/prior_law为真正生效的后端。

## 10. 峰值工作集、语料和索引规模

完整退出收据中的最大工作集 900,395,008 B，来源 docs/reports/evidence/W34c/jobs/w34/v2/test/prior_law/command.json，≤1.3GB=True。峰值提交量另记 1,726,316,544 B；不同进程生命周期峰值不相加。中断进程无最终OS峰值收据，不能把该最大值宣称为这些进程的完整测量。

| 语料 | 行数/标题数 | SHA256 |
|---|---|---|
| r5 | 23784/436 | 648b74321051b37a48a621bee6afbcc6dacde64c3c377d7ad1d9eb6a4cc7a151 |
| w34 | 43905/990 | 158239851b7cdb44836b52f1001b09f0a53006c6539cb7a7d4589d72257f4cd4 |

- .runtime/w29/narrow-20261111-r5/indexes/snapshot-32fea387ecdd37e0b4a3c1bb：23784条，426,847,003 B。
- .runtime/w29/narrow-20261111-r5/indexes/snapshot-77b9dca1e83dbc29765edffc：23160条，409,791,582 B。
- .runtime/w34/narrow-20261114-v1/indexes/snapshot-c4bbb846b565b3628b5fe694：43905条，806,731,281 B。

计划后台作业35组全部完成，另含完整原型；可确证执行时长下界5929.931秒，计时范围：lower bound: prior recorded execution intervals plus this recovery; excludes pause and uncaptured interrupted tail；批次槽数3。nohup原始日志、进程峰值与命令全部归档。既有画像batch仍64，prior_law分片仍20000；仅复用现有索引的隔离副本，未重建、未激活，formal_writes=0。

首次矩阵的扩库v1/test/prior在替换进度JSON时出现WinError 5，原失败收据与batch_status.json保留；共享读取探针也未通过。最终仅将本轮进度发布改成追加JSONL，journal_probe.json通过；resume_plan.json校验查询和评分源码不变，复用10组成功结果，将失败组改在新目录重跑。有效完成收据为completion_status.json，run_overrides.json记录重跑路径；不覆盖旧失败，不把遥测修复当作排序改进。完整报错见原job日志与tooling_notes.md。

随后工具会话重置后发现3个测量进程、第一次续跑监督进程和pytest-io进程均已不存在，且没有退出收据。interruption.json逐PID保留OpenProcess=87的检查，退出码记null，不猜测终止原因。第二次续跑复用11组完整结果，在retry2新目录重跑中断测量；pytest在pytest-io-retry1重新完整执行。旧日志保留，未把中断的78%进度算作通过。

## 11. 剩余缺口与原因

仅按本机缓存元数据分类，未联网核定法律效力，不用缺口清单反推豁免或新增规则。

| 集合 | id/期望序号 | 法名与条号 | 类别 |
|---|---|---|---|
| gold | RS-12/0 | 合同违法行为监督处理办法 第九条 | 采集缺口或不同名标题，离线证据不足 |
| gold | RS-12/1 | 合同违法行为监督处理办法 第十二条 | 采集缺口或不同名标题，离线证据不足 |
| gold | RS-13/0 | 合同违法行为监督处理办法 第十条 | 采集缺口或不同名标题，离线证据不足 |
| gold | RS-13/1 | 合同违法行为监督处理办法 第十二条 | 采集缺口或不同名标题，离线证据不足 |
| gold | reverse:case:5cf676efbd9c850e842324db/0 | 食品药品行政处罚程序规定 第二十条 | 采集缺口或不同名标题，离线证据不足 |
| gold | reverse:case:2a3ae8c80ff768b660008650/0 | 中华人民共和国道路交通管理条例 第十七条 | 采集缺口或不同名标题，离线证据不足 |
| gold | reverse:case:2f0e98e3f7956d9e5f9158de/0 | 劳动教养试行办法 第十二条 | 采集缺口或不同名标题，离线证据不足 |
| gold | reverse:case:77fe234bd1d19c3f0448e7d1/0 | 公安机关录用人民警察体检项目和标准 第二十一条 | 采集缺口或不同名标题，离线证据不足 |
| gold | reverse:case:c4cdddeed9f9b715ef8ee4cc/0 | 关于执行《中华人民共和国行政诉讼法》若干问题的解释 第44条 | 采集缺口或不同名标题，离线证据不足 |
| independent | heldout:01f539e59a1cf333fb2d2b3c/0 | 女职工劳动保护特别规定 第五条 | 同名实体目标条文未纳入域规则 |
| independent | heldout:06d1be5a140c5b5a86d45b28/0 | 中华人民共和国物权法 第六十三条 | 期望指向已废止法（缓存元数据） |
| independent | heldout:09b746a7dd0f9bb6f3ab1dcf/0 | 最高人民法院关于适用〈中华人民共和国民法典〉时间效力的若干规定 第一条 | 同名实体目标条文未纳入域规则 |
| independent | heldout:1988a7eb5f6aec73856356a7/0 | 最高人民法院关于适用〈中华人民共和国合同法〉若干问题的解释(二) 第二十一条 | 期望指向已废止法（缓存元数据） |
| independent | heldout:297fbc5965a975dfccf5e33a/0 | 最高人民法院关于审理民间借贷案件适用法律若干问题的规定 第十九条 | 同名实体目标条文未纳入域规则 |
| independent | heldout:309279de6f6074e71dfccad3/0 | 女职工劳动保护特别规定 第六条 | 同名实体目标条文未纳入域规则 |
| independent | heldout:37ae35b77fac085ed349a60a/0 | 最高人民法院关于适用〈中华人民共和国民法典〉时间效力的若干规定 第三条 | 同名实体目标条文未纳入域规则 |
| independent | heldout:483e6bafff3cdbbec09e8cce/0 | 中华人民共和国侵权责任法 第6条 | 期望指向已废止法（缓存元数据） |
| independent | heldout:4a9aafe605afd39524a6d00c/0 | 刑事赔偿解释 第二十一条 | 采集缺口或不同名标题，离线证据不足 |
| independent | heldout:50725a17b0a72bf6a44929ef/0 | 信息网络传播权规定 第十五条 | 采集缺口或不同名标题，离线证据不足 |
| independent | heldout:55c74a37e17f4d6e111c81f1/0 | 中华人民共和国民法总则 第一百五十三条 | 期望指向已废止法（缓存元数据） |
| independent | heldout:64a09406a5a33dbf8aabc9c9/0 | 江苏省人口与计划生育条例 第二十四条 | 采集缺口或不同名标题，离线证据不足 |
| independent | heldout:7b92326e579f9956797e41e6/0 | 最高人民法院关于深入开展虚假诉讼整治工作的意见 第十六条 | 采集缺口或不同名标题，离线证据不足 |
| independent | heldout:b2c2f839038b85f50082d69d/0 | 条例 第四条 | 采集缺口或不同名标题，离线证据不足 |
| independent | heldout:bb25ea1d2bc102b201aaedd1/0 | 最高人民法院、最高人民检察院、公安部、司法部关于进一步加强虚假诉讼犯罪惩治工作的意见 第十条 | 采集缺口或不同名标题，离线证据不足 |
| independent | heldout:c912aa7ae9805ab06acc4c02/0 | 最高人民法院关于审理侵害信息网络传播权民事纠纷案件适用法律若干问题的规定 第十五条 | 同名实体目标条文未纳入域规则 |
| independent | heldout:db6b2e9e7967708a9d936921/0 | 中华人民共和国合同法 第五十二条 | 期望指向已废止法（缓存元数据） |
| independent | heldout:ebb402f8707adb7f4f3d8dd5/0 | 中华人民共和国刑法 第六十八条 | 同名实体目标条文未纳入域规则 |
| independent | heldout:f92a7ae29aee8ed7efd902c9/0 | 刑事赔偿解释 第六条 | 采集缺口或不同名标题，离线证据不足 |
| independent | heldout:fe56aca81e6ec7665943acfe/0 | 最高人民法院关于适用〈中华人民共和国合同法〉若干问题的解释（一） 第十四条 | 期望指向已废止法（缓存元数据） |

CCL完整逐条缺口见ccl_remaining_gaps.json：
- test：65条；{"同名实体目标条文未纳入域规则": 56, "上游只有非现行或日期不合格版本": 9}。
- dev：30条；{"同名实体目标条文未纳入域规则": 27, "上游只有非现行或日期不合格版本": 3}。

## 12. 泄漏审计与外部调用

决策源码期望清单引用=0，决策构造/版本执行读取期望文件=0。评测与诊断读取答案仅用于固定分母及指标，不导入决策模块；观察器接收不可变数据，返回值不用于排序。

external_requests=0，provider_response_calls=0，actual_model=null。所有后台作业阻断非本机连接；未联网、未调用模型、未安装依赖。脚本输出和报错原件保留，审计范围不伪装成“全仓库没有任何评测字段”。

## 13. 240份受保护文件与例外

以W33的240个路径为清单、以W34b批准后的SHA为开工状态，逐个核对：240/240不变。本轮authorized_modified=[]。ranking.py新增0行、删除/替换0行。

W34b的历史唯一例外被保留，不伪装成本轮新增批准：
- src/rag/ranking.py：历史before `299940955501c74ad87fd0246d0a1f4afcc6af0740e9c29edd9aac388c8b2149` → 开工及本轮after `eb856a4d57f4162a933c568cbc1ca0daeed6b22dbc0383f6d316f599d4577d3e`。

主改动domain_tier.py（不在该240份中）的SHA：`c7a0023c4c9c8f88e324931b1ded68daa57c88c83114de4c452c1dd4b482afb8` → `c34726007ea6090708ec3004872370bb31afebd5bb3382bfef64aac3e5ddfb9e`。1896个起点快照除授权主模块外保持原字节；原始W34/W34b/W35收据、评测、规则、索引与法名库未改。详见boundaries.json。

## 14. 验证、提交与停止边界

- pytest before：1308 passed, 268 subtests passed in 337.91s (0:05:37)；{"passed": 1308, "subtests": 268, "failed": 0, "errors": 0, "skipped": 0, "xfail": 0, "xpass": 0}。
- pytest after：1326 passed, 268 subtests passed in 391.16s (0:06:31)；{"passed": 1326, "subtests": 268, "failed": 0, "errors": 0, "skipped": 0, "xfail": 0, "xpass": 0}。
- 两次完整范围均为 tests 与 docs/reports/evidence/W34/verification.py；没有缩小范围迁就通过。
- number_gate before/after：{"total": 43, "matches": 41, "mismatches": 0, "withdrawn": 2} / {"total": 43, "matches": 41, "mismatches": 0, "withdrawn": 2}。
- 主模式prior_law frozen_gate_exit_code=0；全模式最大值=1，逐份控制组非零收据保留，阈值未改。
- 扩库lexical的v1/v2两组均为gold=1、independent=1，其余内部组合为0；不把控制组报红写成全模式门禁通过。
- 全12个集合/模式的固定judged_pairs前后相同=True；新增覆盖对另列，不扩充旧对分母。
- G7 v1回退复现=True，四集合指标及候选ID顺序对照见rollback.json。

坐标纠错：开工HEAD为4a9e174188a6c0b27908c3132a2b4a9bbe2c1442；旧W34b_report.md实际20333字节、14节，并非参考表的12875字节/7节。

差异表：

| 编号 | 实跑与处置 |
|---|---|
| D1 | 有具体family/article时仅该条豁免，真实观察留痕。 |
| D2 | 同法其他新条降级；精确文本不能绕过该具体点名限制，既有阈值未改。 |
| D3 | 仅法名无可解析条号时仍全family豁免，3个CCL残余正属于此情况。 |
| D4 | 新脚本默认显式v2；旧API默认v1兼容既有断言，可显式切回v1。 |
| D5 | 逐查询次数、带权次数与唯一ID并集分别见第2节，未混淆口径。 |
| D6 | 8例逐条见第4节；task“全差1”不实，含3→9；按真实查询信号判断收紧是否适用。 |
| D7 | 全固定分母的multiple数量/关联位次/收紧重叠见第5节，不猜唯一family。 |
| D8 | gold门禁和实测见第1节，未放宽。 |
| D9 | 独立集按真实r5 66对比较，不用旧38阈值。 |
| D10 | CCL按本轮r5鲜跑固定分母，完整前后12行见第9节。 |
| D11 | 覆盖四格鲜跑见第8节，不以排序数字代替覆盖。 |
| D12 | ranking.py本轮优先完全不动；历史owner例外及全部哈希明确留痕。 |

诚实披露：扩库换覆盖、代价是同分母位次；W34b降级及本轮收紧补回/残余数量见第6节，未把豁免数减少当成召回提高。书名号归一单独在旧语料上不产生覆盖增益。

最可能出问题的地方：指标要求恢复旧对绝对位次，但D3仍允许仅法名时的所有新增条文竞争，且明确点名的新条文必须豁免；不能用评测答案替查询补信号。法名选择存在多个同等明确条号时，同样不能凭期望猜优先法。

评测冻结文件SHA（before与after逐字一致）：

- docs/reports/evidence/W28/retrieval_gate_20261110/gold.json：`db8bb0ca2e4791e6b665d00d5a89e93e065735e236a54267fbccb600f5259f35` → `db8bb0ca2e4791e6b665d00d5a89e93e065735e236a54267fbccb600f5259f35`；unchanged=True。
- docs/reports/evidence/W30/independent_20261112/freeze.json：`03e77ecfba48d6123f82fc2d493f8a19d3b9c026c102e3dc0107ecabca101b04` → `03e77ecfba48d6123f82fc2d493f8a19d3b9c026c102e3dc0107ecabca101b04`；unchanged=True。

所有完整执行收据中的blocked_external_attempts合计=0。

- `a99c6499805238651c15bb44b22972ba311dbcb8`：W34c: 收紧条文级豁免并保留 v1 回退。
- `6b62b854707007fb7591db19b144e081cd7ba531`：W34c: 接入 v1/v2 同分母评测与逐条审计。
- 本报告与完整原始收据另作归档提交，最终哈希在回报提供，避免自引用。

未 push，未开始下一阶段。候选仍status=not_admitted、activated=false、formal_writes=0。
