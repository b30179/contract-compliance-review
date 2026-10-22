# 合同规则审查报告

当前为规则实现，未接 LLM。

- 合同：67e646e941ecec12898cad9e
- 标识：local:2ee91408addfd74a259c3c81
- 类型：其他
- 审查日期：2026-10-22
- 文档性质：未提供签署状态
- 来源：data/reviews/0d4c635d-14ea-4a53-af56-3e784b86e728/input.pdf

## 汇总

抽取条款：13；完成校验条款：13。

| 风险信号等级 | 条款数 |
| --- | ---: |
| 高 | 0 |
| 中 | 1 |
| 低 | 0 |
| 未判定 | 12 |

规则风险指数：50/100。
指数是命中规则固定优先级权重的最大值；不是违法概率，也不是 CCL 的 0–4 上游评分。

本次在 1 条条款中检出待复核信号；应结合交易背景、完整原件和法律适用范围人工核对。

## 检索边界

候选法条仅表示词法相似，均为 candidate_only，未经适用性确认；相似度不是法律效力或风险概率。
法规状态和日期来自本地来源快照；筛选结果不等于已联网核验审查日全部现行法律。
检索配置：{'indexed_count': 23039, 'as_of': '2026-10-22', 'top_k': 3, 'queried_clause_count': 13, 'candidate_count': 10, 'unique_candidate_count': 8, 'source_sha256': '2c4dd286ceddace1c79bc3c7660f3b4e4b674cedc719ad333b92cf7e37c465bc', 'source_fingerprint': '2cb00315fd5d5761b4af8a4c4f41086e69d8bb0d9a592d8166130cd80bad1c88', 'index_directory': 'D:\\ZM\\基于多Agent协作的合同合规审查系统\\data\\indexes\\laws-chroma\\snapshot-2cb00315fd5d5761b4af8a4c', 'vector_config': {'alternate_sign': False, 'analyzer': 'char', 'dtype': 'float32', 'kind': 'HashingVectorizer', 'lowercase': True, 'n_features': 2048, 'ngram_range': [2, 4], 'norm': 'l2'}, 'filter_policy': 'sqlite-current-three-dates-v1', 'storage_policy': 'project-cwd-ascii-relative-v1', 'similarity_threshold': 0.12, 'min_bigram_overlap': 3, 'validity_scope': '上游快照状态与日期筛选；未联网认证审查日法律时效。', 'candidate_filter': {'policy': 'business-law-title-allowlist-v1', 'kept_candidate_count': 10, 'removed_candidate_count': 15, 'meaning': '仅保守过滤法律名称主题，不是法律适用性验证；允许无候选。'}}

抽取 confidence 为结构/关键词规则启发值，未经概率校准；未判定不能当作低风险。
输入边界：PDF 仅读取现有文字层；阅读顺序、表格与文字层正确性需人工核对，未做 OCR。

## 条款级结果

### 1. 其他

原文偏移：[0, 208)，按 Python Unicode 字符计数。

> 1
> BF——2014——0214
> 合同编号：
> 北京市建设工程施工专业承包合同
> 北京市住房和城乡建设委员会
> 北 京 市 工 商 行 政 管 理 局
> 二〇一四年八月
> 
> 2
> 第一部分 协议书
> 发包人（全称）：
> 承包人（全称）：
> 依照《中华人民共和国合同法》、《中华人民共和国建筑法》等相关法律、法规、规章和规范
> 性文件的规定，发包人和承包人在自愿、平等、公平、诚实信用的基础上，就本工程施工事项协
> 商达成一致，订立本合同。

风险等级：中（规则信号）。

审查意见：核对合同签订和履行时间，人工确认是否应调整引用；单凭名称不判断合同无效。 商务法律主题筛选后仍仅为候选依据，未确认适用。

- 命中规则：R-OLD-CONTRACT-LAW；原文证据：《中华人民共和国合同法》
依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国民法典 / 第一千二百六十条；相似度：0.38456；candidate_only。
> 本法自2021年1月1日起施行。《中华人民共和国婚姻法》、《中华人民共和国继承法》、《中华人民共和国民法通则》、《中华人民共和国收养法》、《中华人民共和国担保法》、《中华人民共和国合同法》、《中华人民共和国物权法》、《中华人民共和国侵权责任法》、《中华人民共和国民法总则》同时废止。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 14299, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 2. 其他

原文偏移：[209, 233)，按 Python Unicode 字符计数。

> 一、工程概况
> 工程名称：
> 工程地点：
> 工程规模：

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后无可展示候选法条，不能据此判断没有法律风险。

依据法条：无匹配法条；未凑入无关条文。

### 3. 其他

原文偏移：[234, 246)，按 Python Unicode 字符计数。

> 二、承包范围
> 承包范围：

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后无可展示候选法条，不能据此判断没有法律风险。

依据法条：无匹配法条；未凑入无关条文。

### 4. 其他

原文偏移：[247, 296)，按 Python Unicode 字符计数。

> 三、签约合同价
> 人民币（大写）： （￥ 元）；
> 其中：安全文明施工费人民币（大写）： （￥ 元）。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后无可展示候选法条，不能据此判断没有法律风险。

依据法条：无匹配法条；未凑入无关条文。

### 5. 其他

原文偏移：[297, 338)，按 Python Unicode 字符计数。

> 四、工期
> 计划开工日期： 年 月 日；
> 计划竣工日期： 年 月 日；
> 工期： 天。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后无可展示候选法条，不能据此判断没有法律风险。

依据法条：无匹配法条；未凑入无关条文。

### 6. 标的交付

原文偏移：[339, 353)，按 Python Unicode 字符计数。

> 五、质量标准
> 工程质量标准：

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后无可展示候选法条，不能据此判断没有法律风险。

依据法条：无匹配法条；未凑入无关条文。

### 7. 其他

原文偏移：[354, 442)，按 Python Unicode 字符计数。

> 六、合同文件的组成
> 1.本协议书；
> 2.专用合同条款；
> 3.通用合同条款；
> 4.工程预算书或已标价的工程量清单；
> 5.技术标准和要求；
> 
> 3
> 6.合同图纸；
> 7.其他合同文件。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国劳动法 / 第十九条；相似度：0.249487；candidate_only。
> 劳动合同应当以书面形式订立，并具备以下条款：
> （一）劳动合同期限；
> （二）工作内容；
> （三）劳动保护和劳动条件；
> （四）劳动报酬；
> （五）劳动纪律；
> （六）劳动合同终止的条件；
> （七）违反劳动合同的责任。
> 劳动合同除前款规定的必备条款外，当事人可以协商约定其他内容。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 5724, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 8. 其他

原文偏移：[443, 468)，按 Python Unicode 字符计数。

> 七、本协议书中有关词语定义与合同条款中的定义相同。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后无可展示候选法条，不能据此判断没有法律风险。

依据法条：无匹配法条；未凑入无关条文。

### 9. 标的交付

原文偏移：[469, 512)，按 Python Unicode 字符计数。

> 八、承包人承诺按合同约定进行施工、竣工、交付并在缺陷责任期内对工程缺陷承担维修责
> 任。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国建筑法 / 第三十二条；相似度：0.209676；candidate_only。
> 建筑工程监理应当依照法律、行政法规及有关的技术标准、设计文件和建筑工程承包合同，对承包单位在施工质量、建设工期和建设资金使用等方面，代表建设单位实施监督。
> 工程监理人员认为工程施工不符合工程设计要求、施工技术标准和合同约定的，有权要求建筑施工企业改正。
> 工程监理人员发现工程设计不符合建筑工程质量标准或者合同约定的质量要求的，应当报告建设单位要求设计单位改正。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 10468, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国建筑法 / 第七十五条；相似度：0.198582；candidate_only。
> 建筑施工企业违反本法规定，不履行保修义务或者拖延履行保修义务的，责令改正，可以处以罚款，并对在保修期内因屋顶、墙面渗漏、开裂等质量缺陷造成的损失，承担赔偿责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 10511, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 10. 付款

原文偏移：[513, 545)，按 Python Unicode 字符计数。

> 九、发包人承诺按合同约定的条件、期限和方式向承包人支付合同价款。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国保险法 / 第三十六条；相似度：0.249768；candidate_only。
> 合同约定分期支付保险费，投保人支付首期保险费后，除合同另有约定外，投保人自保险人催告之日起超过三十日未支付当期保险费，或者超过约定的期限六十日未支付当期保险费的，合同效力中止，或者由保险人按照合同约定的条件减少保险金额。
> 被保险人在前款规定期限内发生保险事故的，保险人应当按照合同约定给付保险金，但可以扣减欠交的保险费。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 1977, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第七百九十一条；相似度：0.22403；candidate_only。
> 发包人可以与总承包人订立建设工程合同，也可以分别与勘察人、设计人、施工人订立勘察、设计、施工承包合同。发包人不得将应当由一个承包人完成的建设工程支解成若干部分发包给数个承包人。
> 总承包人或者勘察、设计、施工承包人经发包人同意，可以将自己承包的部分工作交由第三人完成。第三人就其完成的工作成果与总承包人或者勘察、设计、施工承包人向发包人承担连带责任。承包人不得将其承包的全部建设工程转包给第三人或者将其承包的全部建设工程支解以后以分包的名义分别转包给第三人。
> 禁止承包人将工程分包给不具备相应资质条件的
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13830, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 11. 其他

原文偏移：[546, 597)，按 Python Unicode 字符计数。

> 十、本协议书连同其他合同文件正本一式两份，双方各执一份；副本一式 份，其中，发
> 包人 份，承包人 份。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国民法典 / 第七百九十一条；相似度：0.169316；candidate_only。
> 发包人可以与总承包人订立建设工程合同，也可以分别与勘察人、设计人、施工人订立勘察、设计、施工承包合同。发包人不得将应当由一个承包人完成的建设工程支解成若干部分发包给数个承包人。
> 总承包人或者勘察、设计、施工承包人经发包人同意，可以将自己承包的部分工作交由第三人完成。第三人就其完成的工作成果与总承包人或者勘察、设计、施工承包人向发包人承担连带责任。承包人不得将其承包的全部建设工程转包给第三人或者将其承包的全部建设工程支解以后以分包的名义分别转包给第三人。
> 禁止承包人将工程分包给不具备相应资质条件的
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13830, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 12. 其他

原文偏移：[598, 632)，按 Python Unicode 字符计数。

> 十一、合同未尽事宜，双方另行签订补充协议，补充协议是合同的组成部分。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国仲裁法 / 第二十九条；相似度：0.239377；candidate_only。
> 仲裁协议对仲裁事项或者仲裁机构没有约定或者约定不明确的，当事人可以补充协议；达不成补充协议的，仲裁协议无效。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 1148, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 13. 期限终止

原文偏移：[633, 13692)，按 Python Unicode 字符计数。

> 十二、本合同自 生效。
> 发包人： （盖单位章） 承包人： （盖单位章）
> 住 所： 住 所：
> 法定代表人或其
> 委托代理人： （签字）
> 法定代表人或其
> 委托代理人： （签字）
> 年 月 日 年 月 日
> 签约地点：
> 
> 4
> 第二部分 通用合同条款
> 1. 词语定义
> 协议书、通用合同条款、专用合同条款中的下列词语应具有本款所赋予的含义：
> 1.1 合同文件（合同）：构成本合同的所有文件，即协议书中约定的组成本合同的所有文件。
> 1.2 协议书：是由发包人和承包人共同签署的用于明确当事人合同关系的文件。
> 1.3 技术标准和要求：指构成合同文件组成部分的名为技术标准和要求的文件，以及双方当事
> 人约定对其所作的修改或补充。
> 1.4 图纸：指包含在合同中的工程图纸，以及由发包人按合同约定提供的任何补充和修改的图
> 纸，包括配套的说明。
> 1.5 发包人：指协议书中指明并与承包人签订协议书的当事人，以及取得该当事人资格的
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国民法典 / 第七百九十一条；相似度：0.503684；candidate_only。
> 发包人可以与总承包人订立建设工程合同，也可以分别与勘察人、设计人、施工人订立勘察、设计、施工承包合同。发包人不得将应当由一个承包人完成的建设工程支解成若干部分发包给数个承包人。
> 总承包人或者勘察、设计、施工承包人经发包人同意，可以将自己承包的部分工作交由第三人完成。第三人就其完成的工作成果与总承包人或者勘察、设计、施工承包人向发包人承担连带责任。承包人不得将其承包的全部建设工程转包给第三人或者将其承包的全部建设工程支解以后以分包的名义分别转包给第三人。
> 禁止承包人将工程分包给不具备相应资质条件的
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13830, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第八百零六条；相似度：0.468207；candidate_only。
> 承包人将建设工程转包、违法分包的，发包人可以解除合同。
> 发包人提供的主要建筑材料、建筑构配件和设备不符合强制性标准或者不履行协助义务，致使承包人无法施工，经催告后在合理期限内仍未履行相应义务的，承包人可以解除合同。
> 合同解除后，已经完成的建设工程质量合格的，发包人应当按照约定支付相应的工程价款；已经完成的建设工程质量不合格的，参照本法第七百九十三条的规定处理。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13845, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

## 运行记录

阶段：supervisor → clause_extractor → compliance_checker → aggregate → report_generator → finalize

耗时明细（秒，perf_counter）：[{'stage': 'clause_extractor', 'started_at_utc': '2026-10-22T11:10:07.962265+00:00', 'elapsed_seconds': 0.000595}, {'stage': 'compliance_checker', 'started_at_utc': '2026-10-22T11:10:07.963264+00:00', 'elapsed_seconds': 5.357613}, {'stage': 'report_generator', 'started_at_utc': '2026-10-22T11:10:13.323608+00:00', 'elapsed_seconds': 0.000408}]


## 服务层候选筛选

保留 10 条次商务法律主题候选；剔除 15 条次其他法律主题候选。原始 W2 结果完整保留于 rule_result；本筛选不代表已确认法律适用。

## LLM辅助复核

真实规则 \+ LLM辅助建议（待人工确认）

实际响应模型：deepseek\-flash；本次尝试/通过证据校验的建议响应：1/1。
输入/输出/合计token：19554 / 251 / 19805（仅供应商实际返回；未知不估算）。

LLM输出仅为建议，待人工确认；不是法律事实、违法认定或已确认适用的法条。

prompt\_tokens已包含缓存命中与未命中；cache\_usage为供应商实际计数，不重复相加，不是账单。

供应商原始用量计数：\{\}

提供给模型：13/13条；原文字符：13680/13680。超出条款数或每条片段上限的内容未覆盖。

### 条款 13（原始clause_index=12）：待人工确认

建议分类：期限终止；建议等级：未判定。

原文证据：十二、本合同自 生效。

复核意见：请人工核对合同生效条件是否已明确填写（如双方签字盖章之日等），并确认与专用合同条款中相关约定一致。

候选法条ID：无

### 条款 10（原始clause_index=9）：待人工确认

建议分类：付款；建议等级：未判定。

原文证据：九、发包人承诺按合同约定的条件、期限和方式向承包人支付合同价款。

复核意见：请人工核对付款条件、期限和方式是否在专用合同条款中具体约定，避免仅作原则性承诺导致付款依据不明。

候选法条ID：无

### 条款 4（原始clause_index=3）：待人工确认

建议分类：付款；建议等级：未判定。

原文证据：三、签约合同价
人民币（大写）： （￥ 元）；
其中：安全文明施工费人民币（大写）： （￥ 元）。

复核意见：请人工核对签约合同价及安全文明施工费的大小写金额是否已填写且一致，并确认与专用合同条款价格形式约定衔接。

候选法条ID：无
