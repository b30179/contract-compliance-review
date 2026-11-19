# 合同规则审查报告

当前为规则实现，未接 LLM。

- 合同：w50-v1
- 标识：local:3b8945f58192d6c6f151ae52
- 类型：其他
- 场景：采购（判定方法：text_evidence_v1，置信度：0.93）
- 审查日期：2026-11-01
- 文档性质：未提供签署状态
- 来源：.runtime/w31/receipt/data/reviews/0017e9ef-40af-4dd5-9255-0c9540b6a3a3/input.txt

## 汇总

抽取条款：3；完成校验条款：3。

| 风险信号等级 | 条款数 |
| --- | ---: |
| 高 | 0 |
| 中 | 0 |
| 低 | 0 |
| 未判定 | 3 |

规则风险指数：未判定（null）。
本次状态：已检查，未命中规则信号。
本次已逐条校验可校验条款，未命中任何固定规则信号；规则覆盖有限，未命中不等于合同没有风险。
指数是命中规则固定优先级权重的最大值；不是违法概率，也不是 CCL 的 0–4 上游评分。


## 检索边界

候选法条仅表示词法相似，均为 candidate_only，未经适用性确认；相似度不是法律效力或风险概率。
法规状态和日期来自本地来源快照；筛选结果不等于已联网核验审查日全部现行法律。
所引条文的现行有效性未经核验：可能已被修订、废止或被新规替代，引用前请人工确认。
检索配置：{'indexed_count': 23784, 'as_of': '2026-11-01', 'top_k': 3, 'queried_clause_count': 3, 'candidate_count': 9, 'unique_candidate_count': 6, 'source_sha256': '648b74321051b37a48a621bee6afbcc6dacde64c3c377d7ad1d9eb6a4cc7a151', 'source_fingerprint': '32fea387ecdd37e0b4a3c1bb1175d5ea3aa0c2382b1b8123c2f06d520ddab762', 'index_directory': 'D:\\ZM\\codex-w50-ill_ut94\\w50-audit-jpt96x5_\\project\\.runtime\\w28\\retrieve-pvejglpd\\snapshot-32fea387ecdd37e0b4a3c1bb', 'vector_config': {'kind': 'HashingVectorizer', 'analyzer': 'char', 'ngram_range': [2, 4], 'n_features': 2048, 'alternate_sign': False, 'norm': 'l2', 'lowercase': True, 'dtype': 'float32'}, 'filter_policy': 'sqlite-current-three-dates-v1', 'storage_policy': 'project-cwd-ascii-relative-v1', 'similarity_threshold': 0.12, 'min_bigram_overlap': 3, 'validity_scope': '上游快照状态与日期筛选；未联网认证审查日法律时效。', 'candidate_filter': {'policy': 'business-law-title-allowlist-v1', 'kept_candidate_count': 9, 'removed_candidate_count': 0, 'meaning': '仅保守过滤法律名称主题，不是法律适用性验证；允许无候选。'}}

抽取 confidence 为结构/关键词规则启发值，未经概率校准；未判定不能当作低风险。

## 条款级结果

### 1. 标的交付

原文偏移：[0, 33)，按 Python Unicode 字符计数。

> W50验收采购合同
> 采购人：采购测试甲方。供货方：供货测试乙方。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国政府采购法 / 第四十二条；相似度：0.165707；candidate_only。
> 采购人、采购代理机构对政府采购项目每项采购活动的采购文件应当妥善保存，不得伪造、变造、隐匿或者销毁。采购文件的保存期限为从采购结束之日起至少保存十五年。
> 采购文件包括采购活动记录、采购预算、招标文件、投标文件、评标标准、评估报告、定标文件、合同文本、验收证明、质疑答复、投诉处理决定及其他有关文件、资料。
> 采购活动记录至少应当包括下列内容：
> （一）采购项目类别、名称；
> （二）采购项目预算、资金构成和合同价格；
> （三）采购方式，采用公开招标以外的采购方式的，应当载明原因；
> （四）邀请和选择供应商的条
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11172, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四十三条；相似度：0.234321；candidate_only。
> 政府采购合同适用合同法。采购人和供应商之间的权利和义务，应当按照平等、自愿的原则以合同方式约定。
> 采购人可以委托采购代理机构代表其与供应商签订政府采购合同。由采购代理机构以采购人名义签订合同的，应当提交采购人的授权委托书，作为合同附件。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11173, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四十一条；相似度：0.137158；candidate_only。
> 采购人或者其委托的采购代理机构应当组织对供应商履约的验收。大型或者复杂的政府采购项目，应当邀请国家认可的质量检测机构参加验收工作。验收方成员应当在验收书上签字，并承担相应的法律责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11171, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四条；相似度：0.569495；candidate_only。；场景补充候选
> 政府采购工程进行招标投标的，适用招标投标法。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11134, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国招标投标法 / 第七条；相似度：0.440831；candidate_only。；场景补充候选
> 招标投标活动及其当事人应当接受依法实施的监督。
> 有关行政监督部门依法对招标投标活动实施监督，依法查处招标投标活动中的违法行为。
> 对招标投标活动的行政监督及有关部门的具体职权划分，由国务院规定。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11006, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四十四条；相似度：0.392232；candidate_only。；场景补充候选
> 政府采购合同应当采用书面形式。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11174, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 2. 付款

原文偏移：[35, 69)，按 Python Unicode 字符计数。

> 第一条 采购与价款
> 采购合同价款为人民币1000元，按验收单付款。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国政府采购法 / 第四十二条；相似度：0.128099；candidate_only。
> 采购人、采购代理机构对政府采购项目每项采购活动的采购文件应当妥善保存，不得伪造、变造、隐匿或者销毁。采购文件的保存期限为从采购结束之日起至少保存十五年。
> 采购文件包括采购活动记录、采购预算、招标文件、投标文件、评标标准、评估报告、定标文件、合同文本、验收证明、质疑答复、投诉处理决定及其他有关文件、资料。
> 采购活动记录至少应当包括下列内容：
> （一）采购项目类别、名称；
> （二）采购项目预算、资金构成和合同价格；
> （三）采购方式，采用公开招标以外的采购方式的，应当载明原因；
> （四）邀请和选择供应商的条
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11172, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四十三条；相似度：0.162906；candidate_only。
> 政府采购合同适用合同法。采购人和供应商之间的权利和义务，应当按照平等、自愿的原则以合同方式约定。
> 采购人可以委托采购代理机构代表其与供应商签订政府采购合同。由采购代理机构以采购人名义签订合同的，应当提交采购人的授权委托书，作为合同附件。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11173, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四十四条；相似度：0.14932；candidate_only。
> 政府采购合同应当采用书面形式。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11174, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四条；相似度：0.569495；candidate_only。；场景补充候选
> 政府采购工程进行招标投标的，适用招标投标法。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11134, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国招标投标法 / 第七条；相似度：0.440831；candidate_only。；场景补充候选
> 招标投标活动及其当事人应当接受依法实施的监督。
> 有关行政监督部门依法对招标投标活动实施监督，依法查处招标投标活动中的违法行为。
> 对招标投标活动的行政监督及有关部门的具体职权划分，由国务院规定。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11006, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 3. 期限终止

原文偏移：[71, 113)，按 Python Unicode 字符计数。

> 第二条 履约期限
> 合同到期日：2026-12-09。乙方在约定期限内交付采购设备。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国政府采购法 / 第四十二条；相似度：0.178358；candidate_only。
> 采购人、采购代理机构对政府采购项目每项采购活动的采购文件应当妥善保存，不得伪造、变造、隐匿或者销毁。采购文件的保存期限为从采购结束之日起至少保存十五年。
> 采购文件包括采购活动记录、采购预算、招标文件、投标文件、评标标准、评估报告、定标文件、合同文本、验收证明、质疑答复、投诉处理决定及其他有关文件、资料。
> 采购活动记录至少应当包括下列内容：
> （一）采购项目类别、名称；
> （二）采购项目预算、资金构成和合同价格；
> （三）采购方式，采用公开招标以外的采购方式的，应当载明原因；
> （四）邀请和选择供应商的条
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11172, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第八百三十一条；相似度：0.164317；candidate_only。
> 收货人提货时应当按照约定的期限检验货物。对检验货物的期限没有约定或者约定不明确，依据本法第五百一十条的规定仍不能确定的，应当在合理期限内检验货物。收货人在约定的期限或者合理期限内对货物的数量、毁损等未提出异议的，视为承运人已经按照运输单证的记载交付的初步证据。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13870, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第六百零七条；相似度：0.142496；candidate_only。
> 出卖人按照约定将标的物运送至买受人指定地点并交付给承运人后，标的物毁损、灭失的风险由买受人承担。
> 当事人没有约定交付地点或者约定不明确，依据本法第六百零三条第二款第一项的规定标的物需要运输的，出卖人将标的物交付给第一承运人后，标的物毁损、灭失的风险由买受人承担。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13646, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四条；相似度：0.569495；candidate_only。；场景补充候选
> 政府采购工程进行招标投标的，适用招标投标法。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11134, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国招标投标法 / 第七条；相似度：0.440831；candidate_only。；场景补充候选
> 招标投标活动及其当事人应当接受依法实施的监督。
> 有关行政监督部门依法对招标投标活动实施监督，依法查处招标投标活动中的违法行为。
> 对招标投标活动的行政监督及有关部门的具体职权划分，由国务院规定。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11006, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四十三条；相似度：0.407541；candidate_only。；场景补充候选
> 政府采购合同适用合同法。采购人和供应商之间的权利和义务，应当按照平等、自愿的原则以合同方式约定。
> 采购人可以委托采购代理机构代表其与供应商签订政府采购合同。由采购代理机构以采购人名义签订合同的，应当提交采购人的授权委托书，作为合同附件。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11173, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四十四条；相似度：0.392232；candidate_only。；场景补充候选
> 政府采购合同应当采用书面形式。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11174, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}


## 场景判定与审查政策

- 判定场景：采购（判定方法：text_evidence_v1，置信度：0.93）
- 判定依据：标题命中「采购合同」，判定为「采购」场景。
- 证据：标题行「采购合同」（权重 4.0）；正文立场词「采购人」（权重 1.5）；正文主题词「采购」（权重 1.0）
- 审查侧重：重点核对交付验收、结算与发票、供货质量异议期、逾期交付违约金比例与上限。
- 提示词侧重：复核视角为采购人：交付与验收标准、结算与发票、供应商违约责任是否对采购人过轻。
- 政策依据：《民法典》合同编买卖合同章与《招标投标法》；采购场景的核心风险在验收结算与供货违约。
- 本场景重点检查项：R-OLD-CONTRACT-LAW、R-DAILY-PENALTY、R-TEMPLATE-BLANK、R-ABSOLUTE-EXEMPTION；本次命中其中：无
- 重点检查项说明：场景只标注复核侧重，不改变检查项本身；五条检查项对所有合同都会执行，命中与否与风险分不随场景改变。
- 场景补充检索：招标投标、采购合同；补充候选 9 条（不计入上方检索计数，不进入法条清单）
场景只选择审查政策（检索范围/规则侧重/提示词侧重），不替代合规判断；场景未确定时不省略规则校验与报告。
## 运行记录

阶段：supervisor → clause_extractor → compliance_checker → aggregate → report_generator → finalize

耗时明细（秒，perf_counter）：[{'stage': 'clause_extractor', 'started_at_utc': '2026-11-19T14:58:17.422953+00:00', 'elapsed_seconds': 0.002132, 'attempts': 1}, {'stage': 'compliance_checker', 'started_at_utc': '2026-11-19T14:58:17.428472+00:00', 'elapsed_seconds': 38.618653, 'attempts': 1}, {'stage': 'report_generator', 'started_at_utc': '2026-11-19T14:58:56.061109+00:00', 'elapsed_seconds': 0.00322, 'attempts': 1}]


## 服务层候选筛选

保留 9 条次商务法律主题候选；剔除 0 条次其他法律主题候选。原始 W2 结果完整保留于 rule_result；本筛选不代表已确认法律适用。

## LLM辅助复核

真实离线规则版

实际响应模型：未调用或无有效响应；本次尝试/通过证据校验的建议响应：0/0。
输入/输出/合计token：未知 / 未知 / 未知（仅供应商实际返回；未知不估算）。

LLM输出仅为建议，待人工确认；不是法律事实、违法认定或已确认适用的法条。

已选择规则模式；未读取专用key，也未发送LLM请求。
