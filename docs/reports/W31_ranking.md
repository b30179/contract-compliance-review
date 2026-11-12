# W31 排序任务验收（2026-11-12）

开工HEAD为4189ac8；动手前目标见[冻结计划](W31_plan.md)及[evidence/W31/start.json](evidence/W31/start.json)。正式库未转正，默认仍lexical，旧B行为未变。新增模式prior_law没有读取gold、独立集或评测别名表；名称只从当前语料标题和query字面抽取。

书名号标题或“法名紧邻第X条”才识别；司法解释仅机械派生“最高人民法院关于适用…若干问题的解释”这一标题格式的短名。使用原title_key/family_key，不做继受法替换。单一可确定法名才启用分层排序：原文cos≥0.999为层2，同法为层1，其余层0，层内完全沿用B分值与record_id。多法或歧义退回B；条号不参与得分。新层级、0.999、单法上限1、条号加分0及20000行评分分片均在checks.parameters.law_priority。B的0.16/0.08/0.12/0.18、char2048/(2,4)、阈值0.12、bigram3、batch64、as_of均未动。

## 实测结果

全部三组用相同23784条候选、同一快照、同一top10与独立top3调用。逐组原始结果见[evidence/W31/ranking](evidence/W31/ranking/comparison.json)，完整输入身份与冻结门禁见每组retrieval_checks.json。正式默认收据单独刷新到formal_readonly，并更新CI引用；该正式旧库只有31/55，不能与候选46/55混用。

| 数据集/方案 | hit@1/3/5/10 | MRR | production hit@3 | coverage | self |
| --- | --- | --- | --- | --- | --- |
| gold lexical | 6/8/8/9 | 0.151268115942029 | 8 | 46/55 | 6/6 |
| gold B | 8/10/10/12 | 0.1983695652173913 | 10 | 46/55 | 6/6 |
| gold B+法名 | 8/11/11/14 | 0.21141304347826087 | 11 | 46/55 | 6/6 |
| independent lexical | 24/26/26/27 | 0.38131313131313127 | 26 | 66/108 | 6/6 |
| independent B | 28/36/38/40 | 0.49179292929292934 | 36 | 66/108 | 6/6 |
| independent B+法名 | 30/38/39/41 | 0.5200757575757576 | 38 | 66/108 | 6/6 |

各recall@k=对应hit/46或hit/66，全部未舍入值保留在每组checks.recall。B和新模式hard_checks全部true、regressions=[]；六组frozen gate退出码均0。lexical是对照，明确低于本轮B采用线，其checks保留失败项，不据此放宽门禁或声称该组达标。新模式gold/独立耗时23.962/31.445秒，生命周期工作集峰值566521856/563818496B，提交峰值1322192896/1319002112B。

[逐期望对可读表](evidence/W31/ranking/rank_changes.md)覆盖全部55+108对，并单列下降样本。gold 2升/0降/44持平/9不在库；独立7升/0降/59持平/42不在库。这里是top10观测窗口；双>10的“持平”是截断档位一致，不能证明全库精确排名一致。旧lexical和B在改动前后的cases/coverage/recall逐字段相等，见comparison.before_after_controls_equal。

## 门禁、目标与限制

新模式通过本轮B硬线。gold未达12/46、MRR0.25目标，独立未达事前40/66、MRR0.55目标；保留实测，不据独立集改规则。新的production_failure_classes逐条列在comparison.json；历史37个miss的W29收据口径是10同法/27跨法，W30全库扫描口径是7/30，二者不混用。当前只做保守单法排序，不能解决多法题面与同法异条的内容辨别；下一步需另行冻结独立研究方案，禁止从本轮标签反调规则。

108对、其中42条不在库原样保留；freeze、query偏移及源文件SHA全部由既有load_frozen复验，语料与候选/正式索引前后摘要另审。抽检为全108条自动原文定位、既有20条机器检查；human_reviewed仍0、agreement=null，不代表人工法律核验。limits见comparison.json及scoring_validation/boundaries.json。

改动前全量1168 passed/268 subtests，改动后1178 passed/268 subtests，failed/skipped均0；number gate均43/41/0/2。完整原始输出分别在before_validation和scoring_validation。新测试覆盖引用歧义、多法回退、原文置顶、词法拒绝与mode隔离；首次两项合成测试夹具预期写错，已按真实归一化和旧B行为修正，旧测试未改。

## 内存

先真实1/4缓存构建5946行（23784/4，非历史5932行），再独立进程20000+3784两片，batch64。OS生命周期峰值工作集分别199958528、229371904、197062656B；提交峰值923033600、924909568、925245440B，见memory_profiles。它们是实际新建主题CSR缓存的逐片独立峰值，未重建原生Chroma/语义索引；检索仍查完整23784候选。新模式搜索评分按≤20000行切片，既有B的磁盘CSR流式读取不变。峰值工作集均低于十进制1.3GB；gold/独立提交峰值超过1.3GB，完整保留，不混淆工作集与提交。
