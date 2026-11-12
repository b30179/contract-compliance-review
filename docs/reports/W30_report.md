# W30 十项回报（2026-11-12）

自动化实现、对比、独立文书评测与端到端产物已交付；正式库未激活，人类抽检未执行，未宣称全部目标达标。

## 1 每笔提交与diff摘要

| 任务 | hash | diff摘要 |
| --- | --- | --- |
| 一：口径 | `b14613ad4b325e37888fbb002485e81d3c317754` | 只改46/55判定、增加正反测试及实跑收据（7文件） |
| 一：转正预案 | `95d1fda38348bf31a686fefb441533d9928f3d54` | 只读转正核验脚本、步骤、测试及计划（5文件） |
| 二：排序 | `f15599eae6a9e59088b1a6c7966fa2357c48412d` | 离线语义A/主题B、只读扫描、隔离评分、CI收据与比较（39文件） |
| 三：独立评测 | `6e1ab4a601eb58f8c9d32294e0780351faf779bd` | 108对新文书冻结、20条机器定位/待人工表、三方案评测（16文件） |
| 四：demo | `197f78fe9086e043a2c85009e680fbda799e7394` | 真实multipart上传、未改规则图、SQLite隔离、单文件离线报告及日志（21文件） |

最终全量、边界审计和本报告另作纯文档/证据归档提交；其hash以本报告所在提交和最终回报为准。所有提交均未push；完整逐文件清单由最终回报附本机commit_files.json。

## 2 门禁口径修正与候选转正

采用coverage >= 46/55，保留历史检查键名以兼容；46/55与45/55的实际准入输出各有测试。分数46/55，小数0.8363636363636363，最终采用精确分数条件。阈值、样本、gold、归一化、FLK及规则均未松动。新收据status=candidate_ready、activated=false：[checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/threshold_20261112/checks.json:3>)；[checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/threshold_20261112/checks.json:22>)。
仓库没有既定promotion事务，按§2.4只交可执行核验/步骤，不直接切正式库。排序后已用B的当前收据重新生成计划，status=awaiting_owner_confirmation，formal_writes=0：[promotion_plan_after_ranking.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/final_validation_20261112/promotion_plan_after_ranking.json:3>)。当前正式运行默认仍为lexical；B为显式启用的已验证方案，后续真正转正还需确认具体入口、模式和回滚步骤。

```powershell
.venv/Scripts/python.exe -B scripts/w30_candidate_promotion.py --receipt docs/reports/evidence/W30/ranking_20261112/release_candidate.json --out .runtime/w30/promotion-plan-new.json
```

## 3 全库名次扫描与瓶颈

原2048维字面空间全库精确cosine扫描，未改打分。55个期望对、在库46；命中率两个分母均列：[diagnosis.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/diagnosis.json:17>)。

| 名次上限 | 命中数 | /55全部期望 | /46在库期望 |
| --- | ---: | ---: | ---: |
| 1 | 6 | 10.909091% | 13.043478% |
| 10 | 8 | 14.545455% | 17.391304% |
| 50 | 9 | 16.363636% | 19.565217% |
| 100 | 11 | 20.000000% | 23.913043% |
| 200 | 14 | 25.454545% | 30.434783% |
| 500 | 20 | 36.363636% | 43.478261% |

| 原37个miss | ≤100 | 101–200 | 201–500 | >500 |
| --- | ---: | ---: | ---: | ---: |
| 同法异条 | 2 | 1 | 2 | 2 |
| 跨法 | 0 | 2 | 4 | 24 |

35/37的正确条文在100名之后，主要为召回瓶颈，B因此覆盖全候选而非只重排前12。当前收据实际同法7/跨法30，不等于任务稿10/27；保留逐项明细。精确top10=8与原HNSW近似top10=9不同，不替换原生产门禁：[diagnosis.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/diagnosis.json:58>)；[diagnosis.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/diagnosis.json:41>)。

## 4 gold55对的before/after

| 方案 | hit@1/3/5/10 | recall@3 | MRR | production hit@3 | self | coverage | regressions |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| 原字面 [checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/lexical_final/checks.json:12>) | 6/8/8/9 | 0.173913043478 | 0.151268115942 | 8 | 6/6 | 46/55 | [] |
| A语义RRF [checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/rrf/checks.json:12>) | 5/8/9/11 | 0.173913043478 | 0.144228778468 | 8 | 6/6 | 46/55 | ["hit_at_1", "mrr", "frozen_baseline"] |
| B主题先验 [checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/prior_final/checks.json:12>) | 8/10/10/12 | 0.217391304348 | 0.198369565217 | 10 | 6/6 | 46/55 | [] |

选中B全部W30硬指标满足，regressions=[]。另一个引用标题统计分母8523次书名号引用，presence=eligibility=0.345418279948375、truly_missing4265、alias92次/18标题、supersession286次、noise907、version29；候选和v3映射未变，不混同gold覆盖：[checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/threshold_20261112/checks.json:33>)。

MRR沿用原门禁的top10截断计算；排名指标只以在库期望作分母，未改判分口径。

## 5 两套方案横向比较与采用理由

A：BAAI/bge-small-zh-v1.5的Xenova int8 ONNX转换，外置本地权重、512维独立索引、CLS/L2、查询指令、top50两路RRF(k=60)。不写原Chroma，评测禁网。模型revision、每文件SHA和上游MIT许可声明见[model_manifest.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/model_manifest.json:8>)；[上游模型卡](https://huggingface.co/BAAI/bge-small-zh-v1.5)。转换仓库README未另列许可，本轮未分发权重。
B：真实章节字段、条首主题与法名先验，在全候选计算，再保留原字面阈值/真实bigram守门。零新依赖，画像和CSR磁盘映射。B比A多2个hit@3、MRR高约0.05414；比原字面多2个hit@3、MRR高约0.04710。A的hit@1和MRR退步，故不采用。[comparison.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/comparison.json:22>)。
A原始语义top50能覆盖18对，其中15对保留原字面守门后仍可用，融合后仅8对进前三，说明召回与融合排序都尚有缺口；不是以“预计提升”代替实测。[semantic_diagnostics.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/semantic_diagnostics.json:3>)；[semantic_diagnostics.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/semantic_diagnostics.json:4>)。

## 6 检索参数前后

| 参数 | before | after |
| --- | --- | --- |
| similarity_threshold | 0.12 | 0.12 |
| min_bigram_overlap | 3 | 3 |
| n_features | 2048 | 2048 |
| char ngram_range | (2,4) | (2,4) |
| char dtype | float32 | float32 |

没有改上述参数；新增模型/RRF/主题画像的固定设置是单独评分提交的一部分。没有逐参数调优提交。[comparison.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/comparison.json:8>)；[comparison.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/comparison.json:7>)。

## 7 独立文书评测与抽检

冻结108个不同标题—条号对、96个不同段落，实际来自22个公开页面；共44个不同页面、45份抓取记录。不把汇编数当案件数。旧417案law_ref全空且正文已参与S1，主人明确批准另取新公开文书。新集选择未看语料命中/得分，未参与入库或调参。来源是法院公开典型/指导案例裁判摘编，未把每条回溯为完整原判全文。[summary.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/independent_20261112/summary.json:2>)。

| 独立集方案 | coverage | hit@1 | hit@3 | hit@10 | MRR |
| --- | --- | --- | --- | --- | ---: |
| 原字面 [checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/independent_20261112/lexical_verified/checks.json:13>) | 66/108 | 24/66 | 26/66 | 27/66 | 0.381313131313 |
| A [checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/independent_20261112/rrf_verified/checks.json:13>) | 66/108 | 23/66 | 28/66 | 40/66 | 0.416997354497 |
| B [checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/independent_20261112/prior_verified/checks.json:13>) | 66/108 | 28/66 | 36/66 | 40/66 | 0.491792929293 |

B在gold为46/55覆盖、hit@3=10/46、MRR0.198369565217；独立集为66/108覆盖、hit@3=36/66、MRR0.491792929293；无条件hit@3为36/108。题面保留显式引文，属于新文书上的自监督检索，不代表真实无引文合同或法律判断准确率。42个不在库的期望未删除、未回灌。
已做20条原文位置/字面引用机器检查；人类抽检0条、一致率null，未完成“人工抽检”要求。人工表留空，不能由自动化代签：[sample_checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/independent_20261112/sample_checks.json:4>)；[sample_checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/independent_20261112/sample_checks.json:7>)。

## 8 一条命令demo、产物与离线验证

```powershell
.venv/Scripts/python.exe -B scripts/w30_demo.py --input data/raw/chinese_contracts/beijing-market-contracts/texts/t20191129_722937.txt
```

实际当前HTTP multipart上传200，抽取7条、标注2条中等复核信号（均为旧《合同法》引用，非违法结论）、优先级50、21条次真实候选。真实下载Markdown后导出单文件HTML。[checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/demo/20261112T141534-e9c9dc9a/checks.json:35>)；[latest.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/demo/latest.json:7>)。
产物：[report.html](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/demo/20261112T141534-e9c9dc9a/report.html>)，SHA256 `654e365d5fdb8f0c3d17d075cc05415f9037bd8579b133545b2b6a88b5444d40`。[checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/demo/20261112T141534-e9c9dc9a/checks.json:62>)。
断网Chrome：navigator_online=false、external_requests=0、resource_entries=0、主动资源0、溯源面板21。[checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/demo/20261112T141534-e9c9dc9a/checks.json:39>)。
上传审查请求6.121857秒；完整命令外层49.665秒（含启动/导入与准备/浏览器验证），不同口径不混用。默认采购范本也已跑通：13条、39条次候选、未命中时risk_score=null，未造风险。采用真实API边界/未改规则图和独立SQLite夹具，不冒充UI点击验收或生产MySQL验收。原料来源许可见source_attribution.json；依赖清单[checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/demo/20261112T141534-e9c9dc9a/checks.json:79>)；完整日志/命令/退出码[executions.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/demo/executions.json:20>)。

## 9 内存峰值与构建耗时

下表均为OS记录的单进程生命周期峰值（字节），不是整机峰值；子进程另列，不把非同时峰值相加：

| 阶段 | 秒 | 峰值工作集B | 峰值提交B |
| --- | ---: | ---: | ---: |
| 全库精确扫描（只读） [diagnosis.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/diagnosis.json:868>) | 9.781 | 491577344 | 1231785984 |
| 语义1/4试跑5932条 [semantic_pilot.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/semantic_pilot.json:60>) | 446.989 | 562245632 | 1278152704 |
| 语义全量23784条 [semantic_full.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/semantic_full.json:66>) | 1775.805 | 549740544 | 1301786624 |
| B最终门禁 [checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/prior_final/checks.json:45>) | 44.862 | 506925056 | 1261563904 |
| A最终门禁父进程 [checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/rrf/checks.json:49>) | 49.387 | 530722816 | 1286053888 |
| 端到端ASGI演示父进程 [checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/demo/20261112T141534-e9c9dc9a/checks.json:48>) | 32.059763 | 595075072 | 1351585792 |

A编码子进程峰值工作集102981632B、峰值提交485834752B，已包含实际查询加载。[checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/rrf/checks.json:55>)。
语义构建每片≤20000行、批量16，127条语义输入超512 token被截断；均记录而未隐去。全构建峰值提交1,301,786,624B，按十进制GB略高于1.3GB目标1,786,624B；没有逐片独立峰值，不能宣称全部内存目标已验收。未将GiB换算或四舍五入当达标。[semantic_full.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/ranking_20261112/semantic_full.json:64>)。

## 10 未达项、验证结论与下一步

未达目标：B的hit@3=10<12、MRR0.19837<0.25；A有硬回归未采用；人工抽检仍0；构建全进程提交峰值略超1.3GB且没有逐片独立峰值。下一步优先真实人审20条、核对摘编与原判依据，再改善融合/法名约束或领域召回；冻结独立集继续只用于验收，不回灌/调参。内存可进一步拆编码工作进程与元数据流式写入，但本轮不编造未跑的优化数字。
事实差异：S1同源造成原独立集要求不可成立，按主人授权换新公开文书；失败归因实测7/30而非10/27；精确全库与近似HNSW名次不同；A没有达到预期；B初版浮点边界拒绝与demo首轮日期503均保留原始失败证据，修复不放宽守门。
最终全量1168 passed / 268 subtests / 0 failed / 0 skipped，382.36秒；number_gate43/41/0/2。291份源码/配置SHA与被测版本相同，70份保护文件（正式库/索引、gold、归一化、FLK、规则等）前后SHA一致。[checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/final_validation_20261112/checks.json:31>)；[checks.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/final_validation_20261112/checks.json:56>)；[boundaries.json](<D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W30/final_validation_20261112/boundaries.json:355>)。
任务书禁止项保持；不push、不安装新依赖、不stage data/.runtime/模型/原始文书、不删旧证据。已有他方W12采集及W30失败归因未跟踪材料保留，不夹带。本报告的逐项数字文件、JSON pointer、准确行号与SHA另列final_validation_20261112/facts.json。正式切换按任务书保留待主人确认。
