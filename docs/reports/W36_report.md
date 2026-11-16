# W36 报告：规则对应依据法条

## 0.3 差异表 D1—D10

| 编号 | 指令参考 | 本轮实测 | 是否一致及说明 |
|---|---|---|---|
| D1 | 5条规则及既有ID | 5条，ID及顺序、pattern/weight/risk_level原值不变 | 一致；语义收据见rules_semantics.json。 |
| D2 | 窄库23784条/436标题 | 23784条/436标题 | 一致；按gate.load_corpus实算。 |
| D3 | A_SAMPLES共14条 | A=9、B=5，合计14 | 不一致；正式14条表使用现有A+B，不改样本。初次A-only的9条诊断与旧脚本另存保留。 |
| D4 | W12全组25条期望对 | 25 | 一致；沿用冻结gold中对应原始sample id。 |
| D5 | W12全组在库21 | 21在库、4不在库 | 一致；缺失仍保留，未补写入语料。 |
| D6 | 各规则命中条数自取 | {"R-OLD-CONTRACT-LAW": 0, "R-ABSOLUTE-EXEMPTION": 4, "R-UNILATERAL-DISCRETION": 1, "R-DAILY-PENALTY": 0, "R-TEMPLATE-BLANK": 0} | 一致（按要求实测）；统计样本条数，另存原始命中次数。 |
| D7 | W12公开依据去重13组法名+条号 | 14个legal_key；独立冻结的本轮映射为13个 | 不一致；不把W12依据盘点与本轮规则映射混为同一清单。 |
| D8 | W12公开依据12/13在库 | 11/14；本轮映射13/13 | 不一致；W12有3个不同缺失键，而非仅1个。本轮未保留这些缺失条文。 |
| D9 | 旧rule_basis映射5条且无法条 | 5条，仍只记录类别/定义/验证样本 | 一致；旧模块未改。 |
| D10 | 现有依据提示仅CANDIDATE_LAW_NOTICE一句 | 原来还有判定口径依据、LAW_CURRENCY_NOTICE及无匹配提示；没有规则法条节 | 不一致；本轮只追加独立节及调用，原文案原样保留。 |

原文引证口径：任务同时要求固定标题含“非违法认定”、法条首句原样摘录，以及不生成判定结论。法条原文里的“无效”“不予支持”“违法所得”等保留在明确的引用区，固定标题按任务保留；新增说明与note不输出针对输入合同的判定。既有报告中的风险刻度和文案未修改。

## 1. 实际HEAD与基线

开工HEAD：`a62ab985f980d28aefc35ce4aa61c8187e806222`，分支`main`。相对上一轮W34c归档2bb2e72，已存在106099a、3dc5177、a62ab98三次指令/资料提交；本轮不推进W37。任务表未给出新的HEAD哈希。保护基线严格取`docs/reports/evidence/W34c/boundaries.json::protected_after`，未使用W33旧SHA。

全量测试实际起点共1326个主测试，参考门槛1225已落后。初次实跑收据为1 failed, 1325 passed, 268 subtests passed in 512.67s (0:08:32)，唯一失败发生在未改代码时的W17并发锁初始化；原样单测复跑1 passed，未改锁实现或既有断言，不声称该既有间歇问题已修复。

## 2. 差异表结论

D1—D10逐项结果完整列于§0.3。主要差异是A/B样本分组、公开依据去重数量及在库数量；所有统计沿用legal_key与原冻结样本，未用family_key代替。

## 3. 映射表路径与条目数

映射：[rule_basis_map.json](evidence/W36/rule_basis_map.json)，5条规则、16条规则×法条记录、13个去重法名+条号。version=1，as_of=2026-11-01。

| rule_id | 依据条目数 |
|---|---:|
| R-ABSOLUTE-EXEMPTION | 9 |
| R-UNILATERAL-DISCRETION | 4 |
| R-DAILY-PENALTY | 1 |
| R-OLD-CONTRACT-LAW | 1 |
| R-TEMPLATE-BLANK | 1 |

映射冻结SHA：`de7835fccdf87262d09b93f30201af82ab7b88950f094823861eef5a4df4cef1`。collect_statutes/build_map对W12、gold、independent、CCL输入读取均为0；先读任务指定法条及公开原文，冻结映射后才做显式W12组诊断，未因评测答案增补映射。独立运行的排序基线按评测职责读取期望文件，与映射构建进程分开；上述零读取不冒充整个评测流程不读答案。

## 4. 每条依据的在库核对

| 法名 | 条号 | in_corpus | 语料record_id |
|---|---|---|---|
| 中华人民共和国保险法 | 第十七条 | true | china-law:1958 |
| 中华人民共和国民法典 | 第四百九十六条 | true | china-law:13535 |
| 中华人民共和国民法典 | 第五百零六条 | true | china-law:13545 |
| 中华人民共和国民法典 | 第五百四十三条 | true | china-law:13582 |
| 中华人民共和国民法典 | 第五百六十三条 | true | china-law:13602 |
| 中华人民共和国民法典 | 第五百八十五条 | true | china-law:13624 |
| 中华人民共和国民法典 | 第一千二百六十条 | true | china-law:14299 |
| 最高人民法院关于适用《中华人民共和国保险法》若干问题的解释（二） | 第九条 | true | yuki-regulation:688b7a5a89f0b7b1f48f190dbf3b0b50 |
| 最高人民法院关于适用《中华人民共和国保险法》若干问题的解释（二） | 第十条 | true | yuki-regulation:60e748ebfa4be2f77d0a7b340f541461 |
| 最高人民法院关于适用《中华人民共和国保险法》若干问题的解释（二） | 第十一条 | true | yuki-regulation:e62466ffbeb49706775c9ce0224d42c6 |
| 最高人民法院关于适用《中华人民共和国保险法》若干问题的解释（二） | 第十三条 | true | yuki-regulation:ea936b3540c8fc5117720588dc347a3b |
| 侵害消费者权益行为处罚办法 | 第十二条 | true | yuki-regulation:d3bea2fd3f204dd6abd3645973a94356 |
| 侵害消费者权益行为处罚办法 | 第十五条 | true | yuki-regulation:1ed6e0966d735f9a4484bd3473458d01 |

本轮映射无不在库条目。每条corpus_key都是gate.legal_key的JSON数组输出，[n,m]保留为数组；availability按key in normalized独立复算。16条记录的字段名、身份、可用性、首句逐字、正文SHA均复核通过，见map_checks.json。

W12原文依据中另有以下缺失键；它们不属于本轮映射，没有伪造条文首句或标成已收录：

- 《合同违法行为监督处理办法》第九条：窄库未收录，需人工核对原文；本轮未保留为产品映射。
- 《合同违法行为监督处理办法》第十二条：窄库未收录，需人工核对原文；本轮未保留为产品映射。
- 《合同违法行为监督处理办法》第十条：窄库未收录，需人工核对原文；本轮未保留为产品映射。

## 5. 来源逐条说明

来源全部是已有公开法条原文快照：保险法与民法典来自china-law-mcp的laws.db转换记录，保险法解释（二）来自国家法律法规数据库缓存，消费者权益规章来自中国政府网规章库缓存。没有把W12评测期望或人工标签当映射来源；没有联网核验法律时效。

共同语料定位：`.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl`；下表行号从1起。完整正文、首句、来源元数据和SHA在statute_texts.json，16个规则关联在rule_basis_sources.json。

| 法名/条号 | 窄库行号 | 记录ID | 上游公开源（缓存元数据） |
|---|---:|---|---|
| 中华人民共和国保险法 / 第十七条 | 1878 | china-law:1958 | [公开来源](https://github.com/thu-lawyer/china-law-mcp) |
| 中华人民共和国民法典 / 第四百九十六条 | 11664 | china-law:13535 | [公开来源](https://github.com/thu-lawyer/china-law-mcp) |
| 中华人民共和国民法典 / 第五百零六条 | 11674 | china-law:13545 | [公开来源](https://github.com/thu-lawyer/china-law-mcp) |
| 中华人民共和国民法典 / 第五百四十三条 | 11711 | china-law:13582 | [公开来源](https://github.com/thu-lawyer/china-law-mcp) |
| 中华人民共和国民法典 / 第五百六十三条 | 11731 | china-law:13602 | [公开来源](https://github.com/thu-lawyer/china-law-mcp) |
| 中华人民共和国民法典 / 第五百八十五条 | 11753 | china-law:13624 | [公开来源](https://github.com/thu-lawyer/china-law-mcp) |
| 中华人民共和国民法典 / 第一千二百六十条 | 12428 | china-law:14299 | [公开来源](https://github.com/thu-lawyer/china-law-mcp) |
| 最高人民法院关于适用《中华人民共和国保险法》若干问题的解释（二） / 第九条 | 23186 | yuki-regulation:688b7a5a89f0b7b1f48f190dbf3b0b50 | [公开来源](https://flk.npc.gov.cn/law-search/download/pc?bbbs=ff808181799def980179ac02b05c115a&format=docx) |
| 最高人民法院关于适用《中华人民共和国保险法》若干问题的解释（二） / 第十条 | 23187 | yuki-regulation:60e748ebfa4be2f77d0a7b340f541461 | [公开来源](https://flk.npc.gov.cn/law-search/download/pc?bbbs=ff808181799def980179ac02b05c115a&format=docx) |
| 最高人民法院关于适用《中华人民共和国保险法》若干问题的解释（二） / 第十一条 | 23188 | yuki-regulation:e62466ffbeb49706775c9ce0224d42c6 | [公开来源](https://flk.npc.gov.cn/law-search/download/pc?bbbs=ff808181799def980179ac02b05c115a&format=docx) |
| 最高人民法院关于适用《中华人民共和国保险法》若干问题的解释（二） / 第十三条 | 23189 | yuki-regulation:ea936b3540c8fc5117720588dc347a3b | [公开来源](https://flk.npc.gov.cn/law-search/download/pc?bbbs=ff808181799def980179ac02b05c115a&format=docx) |
| 侵害消费者权益行为处罚办法 / 第十二条 | 23664 | yuki-regulation:d3bea2fd3f204dd6abd3645973a94356 | [公开来源](http://www.gov.cn/zhengce/2020-11/03/content_5723724.htm) |
| 侵害消费者权益行为处罚办法 / 第十五条 | 23665 | yuki-regulation:1ed6e0966d735f9a4484bd3473458d01 | [公开来源](http://www.gov.cn/zhengce/2020-11/03/content_5723724.htm) |

## 6. 函数签名与幂等性

`statute_basis_for_rules(rule_ids) -> list[dict]`：返回按请求顺序去重的规则分组，每组保留rule_id与statutes，未知ID略过。不是平铺的检索候选列表。

`attach_statute_basis(finding) -> dict`：返回可赋给finding.statute_basis的version/as_of/entries值，不返回finding本身；已有字段直接返回原值且不再读取映射。没有已知规则、映射缺失、坏JSON或无效行时降级为空，不阻断审查。函数不修改finding、候选列表或映射，返回的派生数据独立复制。

运行读取审计：evaluation_input_reads=0，只读本映射文件，retrieval/evaluation imports=[]；已有字段幂等重入额外文件读取为0。见decision_audit.json。

## 7. 完整JSON样例

以下是合成接口验证文本，非真实交易；规则命中由现有evaluate_rules实际计算。此样例未执行检索，candidates=[]不表示实测检索无匹配；依据内容来自冻结的真实映射。完整文件为finding_example.json。

```json
{
  "text": "每逾期一天，甲方按逾期金额的千分之三支付违约金。",
  "matched_rules": [
    {
      "rule_id": "R-DAILY-PENALTY",
      "weight": 50,
      "risk_level": "中",
      "description": "每日违约金明示比例高于0.1%触发人工关注；此为工程阈值，并非法定上限。",
      "opinion": "结合实际损失、计费基数、履行情况与累计上限人工复核，不能单靠该比例认定过高。",
      "matched_text": "每逾期一天，甲方按逾期金额的千分之三",
      "start_offset": 0,
      "end_offset": 18,
      "daily_percent": 0.3,
      "review_threshold_percent": 0.1,
      "threshold_is_legal_limit": false
    }
  ],
  "candidates": [],
  "statute_basis": {
    "version": 1,
    "as_of": "2026-11-01",
    "entries": [
      {
        "rule_id": "R-DAILY-PENALTY",
        "statutes": [
          {
            "law_title": "中华人民共和国民法典",
            "article_number": "第五百八十五条",
            "law_ref_raw": "《中华人民共和国民法典》第五百八十五条",
            "article_head": "当事人可以约定一方违约时应当根据违约情况向对方支付一定数额的违约金，也可以约定因违约产生的损失赔偿额的计算方法。",
            "in_corpus": true,
            "corpus_key": [
              "中华人民共和国民法典",
              [
                585,
                0
              ]
            ],
            "basis_kind": "statute_text",
            "note": "结合完整原文核对违约金约定、损失及调整条件；工程日比例阈值不是法律上限。"
          }
        ]
      }
    ]
  }
}
```

## 8. Markdown呈现与并列证明

公开样本RS-03的完整渲染见[report_example.md](evidence/W36/report_example.md)，原渲染见report_before.md。新Markdown以实际起点代码生成的旧Markdown为精确前缀=True；status/events/message及输入不变。候选来自该样本本轮实跑的production_top3，未混入规则依据。

新增节片段（完整首句及全部依据见链接）：

```markdown
## 规则对应依据法条（复核线索，非违法认定）

以下来自规则映射快照，与检索候选分别列出，不表示本次检索已命中这些条文。适用性须结合合同类型、时间及具体事实人工核对。
所引条文的现行有效性未经核验：可能已被修订、废止或被新规替代，引用前请人工确认。

### 条款 1 / R-ABSOLUTE-EXEMPTION

- 中华人民共和国保险法 / 第十七条

条文原文摘录：

> 订立保险合同，采用保险人提供的格式条款的，保险人向投保人提供的投保单应当附格式条款，保险人应当向投保人说明合同的内容。

核对提示：保险合同采用保险人提供的格式条款时，核对提示与明确说明事项，适用性须人工确认。

- 中华人民共和国民法典 / 第四百九十六条

```

原候选节仍使用CANDIDATE_LAW_NOTICE及实际候选列表；新节只列规则关联的核对条文并单独保留LAW_CURRENCY_NOTICE。extra字段不进入candidates/law_ref，_display_result及candidate_filter原实现不动。HTTP、SQLite持久化、重读与缺失映射降级均有新测试。

## 9. W12全14条挂载表

| 样本ID | 命中规则 | 每规则依据条数 | 依据记录合计 | 去重法条数 |
|---|---|---|---:|---:|
| RS-01 | — | — | 0 | 0 |
| RS-02 | — | — | 0 | 0 |
| RS-03 | R-ABSOLUTE-EXEMPTION | R-ABSOLUTE-EXEMPTION=9 | 9 | 9 |
| RS-04 | R-ABSOLUTE-EXEMPTION | R-ABSOLUTE-EXEMPTION=9 | 9 | 9 |
| RS-06 | — | — | 0 | 0 |
| RS-07 | R-ABSOLUTE-EXEMPTION | R-ABSOLUTE-EXEMPTION=9 | 9 | 9 |
| RS-08 | — | — | 0 | 0 |
| RS-09 | R-ABSOLUTE-EXEMPTION | R-ABSOLUTE-EXEMPTION=9 | 9 | 9 |
| RS-10 | — | — | 0 | 0 |
| RS-11 | — | — | 0 | 0 |
| RS-12 | R-UNILATERAL-DISCRETION | R-UNILATERAL-DISCRETION=4 | 4 | 4 |
| RS-13 | — | — | 0 | 0 |
| RS-14 | — | — | 0 | 0 |
| RS-15 | — | — | 0 | 0 |

规则命中样本数：{"R-OLD-CONTRACT-LAW": 0, "R-ABSOLUTE-EXEMPTION": 4, "R-UNILATERAL-DISCRETION": 1, "R-DAILY-PENALTY": 0, "R-TEMPLATE-BLANK": 0}。合计带出40条次依据，未命中规则的样本不补依据。before/after规则命中与候选列表均不变。

原25条期望对的本轮基线：在库21、缺失4、top10=5、生产top3=3。这些是检索指标；规则挂载的40条次不计入检索命中，不拿它们声称召回提升。

## 10. 排序不变性

before/after均调用scripts/w31_ranking_bench.py原evaluate_gold/evaluate_independent，mode=prior_law；W31 CLI限制输出只能写W31，而本任务要求W31只读，因此用W36 wrapper调用原函数并把新收据放W36，未改评测函数、参数或数据。

| 集合 | 版本 | judged_pairs | hit@1/3/5/10 | MRR | production_hit@3 |
|---|---|---:|---|---:|---:|
| gold | before | 46 | 16/22/22/24 | 0.4157608695652173 | 22 |
| gold | after | 46 | 16/22/22/24 | 0.4157608695652173 | 22 |
| independent | before | 66 | 55/62/63/63 | 0.8868686868686869 | 62 |
| independent | after | 66 | 55/62/63/63 | 0.8868686868686869 | 62 |

checks.json关键字段与逐项对照：

```json
{
  "ranking_equality": true,
  "ranking_floors_passed": true,
  "datasets": {
    "gold": {
      "coverage_identical": true,
      "recall_identical": true,
      "candidate_id_order_identical": true,
      "frozen_gate_exit_code": 0
    },
    "independent": {
      "coverage_identical": true,
      "recall_identical": true,
      "candidate_id_order_identical": true,
      "frozen_gate_exit_code": 0
    }
  },
  "evaluation_frozen_sha256": {
    "gold_sha256": {
      "before": "db8bb0ca2e4791e6b665d00d5a89e93e065735e236a54267fbccb600f5259f35",
      "after": "db8bb0ca2e4791e6b665d00d5a89e93e065735e236a54267fbccb600f5259f35",
      "unchanged": true
    },
    "independent_freeze_sha256": {
      "before": "03e77ecfba48d6123f82fc2d493f8a19d3b9c026c102e3dc0107ecabca101b04",
      "after": "03e77ecfba48d6123f82fc2d493f8a19d3b9c026c102e3dc0107ecabca101b04",
      "unchanged": true
    }
  }
}
```

## 11. pytest、数字门禁及执行记录

- before首次全量：1 failed, 1325 passed, 268 subtests passed in 512.67s (0:08:32)；{"passed": 1325, "subtests": 268, "failed": 1, "errors": 0, "skipped": 0, "xfail": 0, "xpass": 0}。
- 唯一失败：tests/test_w17_adoption_log.py::test_concurrent_processes_share_the_existing_file_lock；human_review.py锁初始化stream.flush出现PermissionError，发生于产品代码改动前。原样单测复跑1 passed in 5.64s；失败日志保留，锁模块未改。
- after完整范围：1354 passed, 268 subtests passed in 341.05s (0:05:41)；{"passed": 1354, "subtests": 268, "failed": 0, "errors": 0, "skipped": 0, "xfail": 0, "xpass": 0}。
- 两次完整范围均为tests与docs/reports/evidence/W34/verification.py，python -B -m pytest后台nohup执行；未缩小范围或改旧断言。
- number_gate before：{"total": 43, "matches": 41, "mismatches": 0, "withdrawn": 2}；after：{"total": 43, "matches": 41, "mismatches": 0, "withdrawn": 2}。
- 完整退出收据峰值工作集：591331328 B；≤1.3GB=True，来源docs/reports/evidence/W36/after/pytest/command.json。各进程OS生命周期峰值不相加。
- external_requests=0、provider_response_calls=0、actual_model=null、blocked_external_attempts=0；网络拦截启用，无模型调用、无新增依赖、无索引重建、formal_writes=0。

## 12. 保护基线与批准例外

保护源：docs/reports/evidence/W34c/boundaries.json::protected_after。239/240逐个SHA未变；唯一变动是已批准的report_generator.py。2543个既有文件快照中，仅review.py与report_generator.py在授权范围内改变；既有测试、RAG、规则、旧证据及根配置未改。

```json
{
  "authorized_modified": [
    {
      "path": "src/agents/report_generator.py",
      "before": "61c7acce43c195bed0198aca62f1d529b8879da5c5cecdf8122f8a8b0073638d",
      "after": "d3f9047ab418e9dc1b0938873aae853e62a45a92e2a7d4dd40f25da4fa2804a6",
      "owner_approved_exception": "docs/plans/毕设-W36-Codex-开工指令-2026-11-15.md §0.7: only new statute rendering and required call"
    }
  ],
  "additive_source_diffs": {
    "src/agents/report_generator.py": {
      "added_lines": 35,
      "removed_or_replaced_operations": 0,
      "additive_only": true
    },
    "src/services/review.py": {
      "added_lines": 2,
      "removed_or_replaced_operations": 0,
      "additive_only": true
    }
  },
  "domain_tier_before": "c34726007ea6090708ec3004872370bb31afebd5bb3382bfef64aac3e5ddfb9e",
  "domain_tier_after": "c34726007ea6090708ec3004872370bb31afebd5bb3382bfef64aac3e5ddfb9e",
  "domain_tier_unchanged": true,
  "unauthorized_paths": []
}
```

## 13. 规则层语义校验

规则条数、ID顺序、pattern/weight/risk_level及RISK_SCALE逐项一致=True。compliance_checker.py整文件SHA也与开工相同。

| rule_id | 既有weight/risk_level | pattern SHA256（前后相同） |
|---|---|---|
| R-OLD-CONTRACT-LAW | 50/中 | c972a749b0168fa4c6a8d4974b5b74c75296e1a0521c7fc6a879fa3fbd03b7c3 |
| R-ABSOLUTE-EXEMPTION | 80/高 | a62b995e8730c6b8f843d94fabdf64c1bce773eaa46e6677105083bfbc049452 |
| R-UNILATERAL-DISCRETION | 50/中 | d154fca7a3a66ff381e72fc827e46d2b93ecaafe990a0b71ebe14371355097d0 |
| R-DAILY-PENALTY | 50/中 | 48e86e5f83db56e9deadef370e6a0d4d856d3d12a79f0508aaf1d0278f1659cd |
| R-TEMPLATE-BLANK | 20/低 | 1e72d89d962eaeafce8876bef62cf560f0d051c42adc11cc5f9c02f435220529 |

## 14. 一句话结论与提交

本轮补上了固定规则命中后可追溯到公开条文原文的复核依据挂载与报告呈现；没有提升检索召回、没有新增规则或替代人工适用性核对。答辩可表述为“规则层负责定位及给出待核对条文，检索层负责通用候选召回，两套输出并列，均需人工复核”。

- `509a7fdc9795a0e73e44fa8b6620d06cc01edc2a`：W36: 冻结公开法条规则映射与容错读取。
- `3294dcd5a50947356313fb596fa916f933f7df64`：W36: 在服务结果中挂载规则依据并验证持久化。
- 渲染、最终报告与完整原始收据为第三次独立提交；最终哈希在回报提供，避免自引用。

改后验收门禁passed=True。初次既有并发失败仍单独披露，未宣称修复。未push、未amend，未开始下一轮。
