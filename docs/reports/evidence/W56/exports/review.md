# 合同规则审查报告

当前为规则实现，未接 LLM。

- 合同：W56-隔离采购合同-v1
- 标识：local:955e0aadd191e29641b60696
- 类型：其他
- 场景：采购（判定方法：text_evidence_v1，置信度：0.83）
- 审查日期：2026-11-24
- 文档性质：未提供签署状态
- 来源：data/reviews/37b5defd-3e4c-4f99-8f62-5e9b0f588727/input.txt

## 汇总

抽取条款：4；完成校验条款：4。

| 风险信号等级 | 条款数 |
| --- | ---: |
| 高 | 0 |
| 中 | 1 |
| 低 | 0 |
| 未判定 | 3 |

规则风险指数：50/100。
本次状态：已命中规则信号。
规则风险指数取命中规则中的最高权重，命中仍需人工复核。
指数是命中规则固定优先级权重的最大值；不是违法概率，也不是 CCL 的 0–4 上游评分。

本次在 1 条条款中检出待复核信号。应结合交易背景、完整原件和法律适用范围人工核对。

## 检索边界

候选法条仅表示词法相似，均为 candidate_only，未经适用性确认；相似度不是法律效力或风险概率。
法规状态和日期来自本地来源快照；筛选结果不等于已联网核验审查日全部现行法律。
所引条文的现行有效性未经核验：可能已被修订、废止或被新规替代，引用前请人工确认。
检索配置：{'indexed_count': 23160, 'as_of': '2026-11-24', 'top_k': 3, 'queried_clause_count': 4, 'candidate_count': 5, 'unique_candidate_count': 5, 'source_sha256': '2c4dd286ceddace1c79bc3c7660f3b4e4b674cedc719ad333b92cf7e37c465bc', 'source_fingerprint': '77b9dca1e83dbc29765edffce0b8d58c14ffb828435fde21107e9e2df17f3a5a', 'index_directory': 'D:\\Yuki\\tmp\\w50-audit-h4vwncc1\\project\\data\\indexes\\laws-chroma\\snapshot-77b9dca1e83dbc29765edffc', 'vector_config': {'kind': 'HashingVectorizer', 'analyzer': 'char', 'ngram_range': [2, 4], 'n_features': 2048, 'alternate_sign': False, 'norm': 'l2', 'lowercase': True, 'dtype': 'float32'}, 'filter_policy': 'sqlite-current-three-dates-v1', 'storage_policy': 'project-cwd-ascii-relative-v1', 'similarity_threshold': 0.12, 'min_bigram_overlap': 3, 'validity_scope': '上游快照状态与日期筛选；未联网认证审查日法律时效。', 'candidate_filter': {'policy': 'business-law-title-allowlist-v1', 'kept_candidate_count': 5, 'removed_candidate_count': 2, 'meaning': '仅保守过滤法律名称主题，不是法律适用性验证；允许无候选。'}}

抽取 confidence 为结构/关键词规则启发值，未经概率校准；未判定不能当作低风险。

## 条款级结果

### 1. 标的交付

原文偏移：[0, 31)，按 Python Unicode 字符计数。

> W56隔离验收采购合同
> 采购人：测试甲方。供货方：测试乙方。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国政府采购法 / 第四十三条；相似度：0.226891；candidate_only。
> 政府采购合同适用合同法。采购人和供应商之间的权利和义务，应当按照平等、自愿的原则以合同方式约定。
> 采购人可以委托采购代理机构代表其与供应商签订政府采购合同。由采购代理机构以采购人名义签订合同的，应当提交采购人的授权委托书，作为合同附件。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11173, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四十七条；相似度：0.159145；candidate_only。
> 政府采购项目的采购合同自签订之日起七个工作日内，采购人应当将合同副本报同级政府采购监督管理部门和有关部门备案。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11177, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四条；相似度：0.569495；candidate_only。；场景补充候选
> 政府采购工程进行招标投标的，适用招标投标法。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11134, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国建筑法 / 第十六条；相似度：0.44709；candidate_only。；场景补充候选
> 建筑工程发包与承包的招标投标活动，应当遵循公开、公正、平等竞争的原则，择优选择承包单位。
> 建筑工程的招标投标，本法没有规定的，适用有关招标投标法律的规定。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 10452, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四十四条；相似度：0.392232；candidate_only。；场景补充候选
> 政府采购合同应当采用书面形式。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11174, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 2. 付款

原文偏移：[33, 61)，按 Python Unicode 字符计数。

> 第一条 采购范围与价款
> 设备合同总价人民币1000元。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后无直接候选法条；场景补充候选仅供人工参考，不能据此判断没有法律风险。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国政府采购法 / 第四条；相似度：0.569495；candidate_only。；场景补充候选
> 政府采购工程进行招标投标的，适用招标投标法。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11134, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国建筑法 / 第十六条；相似度：0.44709；candidate_only。；场景补充候选
> 建筑工程发包与承包的招标投标活动，应当遵循公开、公正、平等竞争的原则，择优选择承包单位。
> 建筑工程的招标投标，本法没有规定的，适用有关招标投标法律的规定。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 10452, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四十三条；相似度：0.407542；candidate_only。；场景补充候选
> 政府采购合同适用合同法。采购人和供应商之间的权利和义务，应当按照平等、自愿的原则以合同方式约定。
> 采购人可以委托采购代理机构代表其与供应商签订政府采购合同。由采购代理机构以采购人名义签订合同的，应当提交采购人的授权委托书，作为合同附件。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11173, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四十四条；相似度：0.392232；candidate_only。；场景补充候选
> 政府采购合同应当采用书面形式。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11174, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 3. 期限终止

原文偏移：[63, 104)，按 Python Unicode 字符计数。

> 第二条 履约期限
> 合同到期日：2026-12-24。乙方负责交付并提供验收清单。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后无直接候选法条；场景补充候选仅供人工参考，不能据此判断没有法律风险。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国政府采购法 / 第四条；相似度：0.569495；candidate_only。；场景补充候选
> 政府采购工程进行招标投标的，适用招标投标法。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11134, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国建筑法 / 第十六条；相似度：0.44709；candidate_only。；场景补充候选
> 建筑工程发包与承包的招标投标活动，应当遵循公开、公正、平等竞争的原则，择优选择承包单位。
> 建筑工程的招标投标，本法没有规定的，适用有关招标投标法律的规定。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 10452, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四十三条；相似度：0.407542；candidate_only。；场景补充候选
> 政府采购合同适用合同法。采购人和供应商之间的权利和义务，应当按照平等、自愿的原则以合同方式约定。
> 采购人可以委托采购代理机构代表其与供应商签订政府采购合同。由采购代理机构以采购人名义签订合同的，应当提交采购人的授权委托书，作为合同附件。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11173, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四十四条；相似度：0.392232；candidate_only。；场景补充候选
> 政府采购合同应当采用书面形式。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11174, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 4. 违约责任

原文偏移：[106, 136)，按 Python Unicode 字符计数。

> 第三条 违约责任
> 逾期按未交付部分价款每日2%计收违约金。

风险等级：中（规则信号）。

审查意见：结合实际损失、计费基数、履行情况与累计上限人工复核，不能单靠该比例认定过高。 商务法律主题筛选后仍仅为候选依据，未确认适用。

- 命中规则：R-DAILY-PENALTY；原文证据：每日2%
判定口径依据：日违约金比例高于工程阈值（src/agents/compliance_checker.py::R-DAILY-PENALTY，验证样本 DP-P01）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国民法典 / 第五百八十二条；相似度：0.190687；candidate_only。
> 履行不符合约定的，应当按照当事人的约定承担违约责任。对违约责任没有约定或者约定不明确，依据本法第五百一十条的规定仍不能确定的，受损害方根据标的的性质以及损失的大小，可以合理选择请求对方承担修理、重作、更换、退货、减少价款或者报酬等违约责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13621, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第七百九十一条；相似度：0.171213；candidate_only。
> 发包人可以与总承包人订立建设工程合同，也可以分别与勘察人、设计人、施工人订立勘察、设计、施工承包合同。发包人不得将应当由一个承包人完成的建设工程支解成若干部分发包给数个承包人。
> 总承包人或者勘察、设计、施工承包人经发包人同意，可以将自己承包的部分工作交由第三人完成。第三人就其完成的工作成果与总承包人或者勘察、设计、施工承包人向发包人承担连带责任。承包人不得将其承包的全部建设工程转包给第三人或者将其承包的全部建设工程支解以后以分包的名义分别转包给第三人。
> 禁止承包人将工程分包给不具备相应资质条件的
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13830, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第八百七十三条；相似度：0.16603；candidate_only。
> 被许可人未按照约定支付使用费的，应当补交使用费并按照约定支付违约金；不补交使用费或者支付违约金的，应当停止实施专利或者使用技术秘密，交还技术资料，承担违约责任；实施专利或者使用技术秘密超越约定的范围的，未经许可人同意擅自许可第三人实施该专利或者使用该技术秘密的，应当停止违约行为，承担违约责任；违反约定的保密义务的，应当承担违约责任。
> 受让人承担违约责任，参照适用前款规定。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13912, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}


## 场景判定与审查政策

- 判定场景：采购（判定方法：text_evidence_v1，置信度：0.83）
- 判定依据：标题命中「采购合同」，判定为「采购」场景。正文另有「承揽」相关证据，区分度 0.85。
- 证据：标题行「采购合同」（权重 4.0）；正文立场词「采购人」（权重 1.5）；正文主题词「采购」（权重 1.0）
- 审查侧重：重点核对交付验收、结算与发票、供货质量异议期、逾期交付违约金比例与上限。
- 提示词侧重：复核视角为采购人：交付与验收标准、结算与发票、供应商违约责任是否对采购人过轻。
- 政策依据：《民法典》合同编买卖合同章与《招标投标法》；采购场景的核心风险在验收结算与供货违约。
- 本场景重点检查项：R-OLD-CONTRACT-LAW、R-DAILY-PENALTY、R-TEMPLATE-BLANK、R-ABSOLUTE-EXEMPTION；本次命中其中：R-DAILY-PENALTY
- 重点检查项说明：场景只标注复核侧重，不改变检查项本身；五条检查项对所有合同都会执行，命中与否与风险分不随场景改变。
- 场景补充检索：招标投标、采购合同；补充候选 11 条（不计入上方检索计数，不进入法条清单）
场景只选择审查政策（检索范围/规则侧重/提示词侧重），不替代合规判断；场景未确定时不省略规则校验与报告。
## 运行记录

阶段：supervisor → clause_extractor → compliance_checker → aggregate → report_generator → finalize

耗时明细（秒，perf_counter）：[{'stage': 'clause_extractor', 'started_at_utc': '2026-11-24T04:21:23.059410+00:00', 'elapsed_seconds': 0.000846, 'attempts': 1}, {'stage': 'compliance_checker', 'started_at_utc': '2026-11-24T04:21:23.061407+00:00', 'elapsed_seconds': 3.827535, 'attempts': 1}, {'stage': 'report_generator', 'started_at_utc': '2026-11-24T04:21:26.893337+00:00', 'elapsed_seconds': 0.000595, 'attempts': 1}]


## 服务层候选筛选

保留 5 条次商务法律主题候选；剔除 2 条次其他法律主题候选。原始 W2 结果完整保留于 rule_result；本筛选不代表已确认法律适用。

## LLM辅助复核

真实离线规则版

实际响应模型：未调用或无有效响应；本次尝试/通过证据校验的建议响应：0/0。
输入/输出/合计token：未知 / 未知 / 未知（仅供应商实际返回；未知不估算）。

LLM输出仅为建议，待人工确认；不是法律事实、违法认定或已确认适用的法条。

已选择规则模式；未读取专用key，也未发送LLM请求。
