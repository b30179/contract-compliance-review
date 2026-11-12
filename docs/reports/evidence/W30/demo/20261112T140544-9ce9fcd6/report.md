# 合同规则审查报告

当前为规则实现，未接 LLM。

- 合同：北京市预拌混凝土矿物掺合料采购合同
- 标识：beijing-market-contracts-t20221017_2837494
- 类型：采购
- 场景：未确定（本次未判定出唯一场景，按通用政策审查）
- 审查日期：2026-11-01
- 文档性质：公开示范模板，非已签署交易合同
- 来源：https://scjgj.beijing.gov.cn/bsfw/bmfw/sfwbbm/jzgcl/202210/t20221017_2837494.html

## 汇总

抽取条款：13；完成校验条款：13。

| 风险信号等级 | 条款数 |
| --- | ---: |
| 高 | 0 |
| 中 | 0 |
| 低 | 0 |
| 未判定 | 13 |

规则风险指数：未判定（null）。
本次状态：已检查，未命中规则信号。
本次已逐条校验可校验条款，未命中任何固定规则信号；规则覆盖有限，未命中不等于合同没有风险。
指数是命中规则固定优先级权重的最大值；不是违法概率，也不是 CCL 的 0–4 上游评分。


## 检索边界

候选法条仅表示词法相似，均为 candidate_only，未经适用性确认；相似度不是法律效力或风险概率。
法规状态和日期来自本地来源快照；筛选结果不等于已联网核验审查日全部现行法律。
所引条文的现行有效性未经核验：可能已被修订、废止或被新规替代，引用前请人工确认。
检索配置：{'indexed_count': 23784, 'as_of': '2026-11-01', 'top_k': 3, 'queried_clause_count': 13, 'candidate_count': 27, 'unique_candidate_count': 24, 'source_sha256': '648b74321051b37a48a621bee6afbcc6dacde64c3c377d7ad1d9eb6a4cc7a151', 'source_fingerprint': '32fea387ecdd37e0b4a3c1bb1175d5ea3aa0c2382b1b8123c2f06d520ddab762', 'index_directory': 'D:\\ZM\\基于多Agent协作的合同合规审查系统\\.runtime\\w28\\retrieve-e41dxm5t\\snapshot-32fea387ecdd37e0b4a3c1bb', 'vector_config': {'kind': 'HashingVectorizer', 'analyzer': 'char', 'ngram_range': [2, 4], 'n_features': 2048, 'alternate_sign': False, 'norm': 'l2', 'lowercase': True, 'dtype': 'float32'}, 'filter_policy': 'sqlite-current-three-dates-v1', 'storage_policy': 'project-cwd-ascii-relative-v1', 'similarity_threshold': 0.12, 'min_bigram_overlap': 3, 'validity_scope': '上游快照状态与日期筛选；未联网认证审查日法律时效。', 'candidate_filter': {'policy': 'business-law-title-allowlist-v1', 'kept_candidate_count': 27, 'removed_candidate_count': 12, 'meaning': '仅保守过滤法律名称主题，不是法律适用性验证；允许无候选。'}}

抽取 confidence 为结构/关键词规则启发值，未经概率校准；未判定不能当作低风险。

## 条款级结果

### 1. 其他

原文偏移：[0, 236)，按 Python Unicode 字符计数。

> BF——2022——
> 0145
> 合同编号：
> 北京市
> 预拌混凝土矿物掺合料
> 采购合同
> 买方（甲方）：
> 卖方（乙方）：
> 北京市住房和城乡建设委员会
> 北京市市场监督管理局
> 202
> 2
> 年
> 9
> 月
> 北京市预拌混凝土矿物掺合料采购合同
> 买方（甲方）：
> 卖方（乙方）：
> 依照《中华人民共和国民法典》《中华人民共和国建筑法》等相关法律法规的规定，甲乙双方在自愿、平等、公平、诚实信用的基础上，就甲方向乙方采购预拌混凝土矿物掺合料（以下简称为矿物掺合料）事宜，经双方协商一致，订立本合同。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国民法典 / 第四百九十四条；相似度：0.206418；candidate_only。
> 国家根据抢险救灾、疫情防控或者其他需要下达国家订货任务、指令性任务的，有关民事主体之间应当依照有关法律、行政法规规定的权利和义务订立合同。
> 依照法律、行政法规的规定负有发出要约义务的当事人，应当及时发出合理的要约。
> 依照法律、行政法规的规定负有作出承诺义务的当事人，不得拒绝对方合理的订立合同要求。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13533, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第二百七十七条；相似度：0.198462；candidate_only。
> 业主可以设立业主大会，选举业主委员会。业主大会、业主委员会成立的具体条件和程序，依照法律、法规的规定。
> 地方人民政府有关部门、居民委员会应当对设立业主大会和选举业主委员会给予指导和协助。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13316, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第一千一百零九条；相似度：0.22387；candidate_only。
> 外国人依法可以在中华人民共和国收养子女。
> 外国人在中华人民共和国收养子女，应当经其所在国主管机关依照该国法律审查同意。收养人应当提供由其所在国有权机构出具的有关其年龄、婚姻、职业、财产、健康、有无受过刑事处罚等状况的证明材料，并与送养人签订书面协议，亲自向省、自治区、直辖市人民政府民政部门登记。
> 前款规定的证明材料应当经收养人所在国外交机关或者外交机关授权的机构认证，并经中华人民共和国驻该国使领馆认证，但是国家另有规定的除外。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 14148, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 2. 付款

原文偏移：[237, 604)，按 Python Unicode 字符计数。

> 第一条
> 基本情况
> 1.1矿物掺合料及其数量、价格
> 序号
> 名称
> 规格型号
> 生产厂家
> 执行标准
> 数量（吨）
> 不含税单价（元
> /
> 吨）
> 含税单价
> （元
> /
> 吨）
> 不含税总价（元）
> 总税额（元）
> 含税总价
> （元）
> 合计
> 合计含税总价人民币大写：
> 				        小写：
> 备注：本合同数量为暂估数量，双方按乙方实际供货量对账结算支付货款。
> 1.2
> 其他约定
> 1.2.1
> 甲方支付的
> 矿物掺合料价款：甲方签收确认矿物掺合料前所发生的费用，包括
> □材料费
> □运费
> □装卸费
> □出库费
> □运输保险费
> □企业管理费
> □利润
> □税金
> □其他：
> 。
> 1.2.2本合同签订后如矿物掺合料
> 品种、型号
> 、
> 数量
> 及
> 约定价款需调整的，双方协商一致后应另行签订
> 书面
> 补充协议（格式见附件）并据此执行；未签订
> 书面
> 补充协议的，按照本合同约定的价款执行。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国保险法 / 第七十条；相似度：0.220522；candidate_only。
> 申请设立保险公司，应当向国务院保险监督管理机构提出书面申请，并提交下列材料：
> （一）设立申请书，申请书应当载明拟设立的保险公司的名称、注册资本、业务范围等；
> （二）可行性研究报告；
> （三）筹建方案；
> （四）投资人的营业执照或者其他背景资料，经会计师事务所审计的上一年度财务会计报告；
> （五）投资人认可的筹备组负责人和拟任董事长、经理名单及本人认可证明；
> （六）国务院保险监督管理机构规定的其他材料。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2011, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国保险法 / 第一百三十八条；相似度：0.211701；candidate_only。
> 对偿付能力不足的保险公司，国务院保险监督管理机构应当将其列为重点监管对象，并可以根据具体情况采取下列措施：
> （一）责令增加资本金、办理再保险；
> （二）限制业务范围；
> （三）限制向股东分红；
> （四）限制固定资产购置或者经营费用规模；
> （五）限制资金运用的形式、比例；
> （六）限制增设分支机构；
> （七）责令拍卖不良资产、转让保险业务；
> （八）限制董事、监事、高级管理人员的薪酬水平；
> （九）限制商业性广告；
> （十）责令停止接受新业务。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2079, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国保险法 / 第一百一十六条；相似度：0.291478；candidate_only。
> 保险公司及其工作人员在保险业务活动中不得有下列行为：
> （一）欺骗投保人、被保险人或者受益人；
> （二）对投保人隐瞒与保险合同有关的重要情况；
> （三）阻碍投保人履行本法规定的如实告知义务，或者诱导其不履行本法规定的如实告知义务；
> （四）给予或者承诺给予投保人、被保险人、受益人保险合同约定以外的保险费回扣或者其他利益；
> （五）拒不依法履行保险合同约定的赔偿或者给付保险金义务；
> （六）故意编造未曾发生的保险事故、虚构保险合同或者故意夸大已经发生的保险事故的损失程度进行虚假理赔，骗取保险金或者牟取其他不正
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2057, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 3. 标的交付

原文偏移：[605, 1016)，按 Python Unicode 字符计数。

> 第二条
> 质量条款
> 2.1乙方在
> 供货前
> 日内
> 将具有资质的检测机构出具的
> 同批次产品的
> 型式检验报告提供给甲方，经销单位还需提供厂家授权资料。乙方在每批次供货时随车将所供应的产品的合格证书、出厂检测报告提供给甲方。
> 2.
> 2
> 乙方提供的矿物掺合料的各项性能指标需符合标准中的质量要求。上述执行标准如有变动的，以乙方供货时现行
> 国家、地方和行业
> 标准为准。若不符合上述要求，甲方有权向乙方索赔由此造成的经济损失。
> 2.3甲方应按照《预拌混凝土质量管理规程》（DB11/T 385）标准或
> 其他不低于《预拌混凝土质量管理规程》（
> DB11/T 385）的技术标准要求取样复试。
> 2.4甲方当日验收合格入库，并不免除乙方日后经甲方或第三方抽样结果不合格的责任。
> 2.5若甲方对矿物掺合料有特殊要求或乙方就矿物掺合料向甲方做出特殊承诺的，双方协商一致后应另行签订
> 书面
> 补充协议（格式见附件）并据此执行。
> 2
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国民法典 / 第五百一十二条；相似度：0.243473；candidate_only。
> 通过互联网等信息网络订立的电子合同的标的为交付商品并采用快递物流方式交付的，收货人的签收时间为交付时间。电子合同的标的为提供服务的，生成的电子凭证或者实物凭证中载明的时间为提供服务时间；前述凭证没有载明时间或者载明时间与实际提供服务时间不一致的，以实际提供服务的时间为准。
> 电子合同的标的物为采用在线传输方式交付的，合同标的物进入对方当事人指定的特定系统且能够检索识别的时间为交付时间。
> 电子合同当事人对交付商品或者提供服务的方式、时间另有约定的，按照其约定。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13551, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 4. 标的交付

原文偏移：[1017, 1692)，按 Python Unicode 字符计数。

> 第三条
> 供货期
> 、地点和数量
> 3.1
> 供货期
> ：
> 自
> 年
> 月
> 日至
> 年
> 月
> 日
> 为
> 矿物掺合料
> 的供货期，在供货期内不同批次
> 矿物掺合料
> 的具体交付时间以甲方通知为准。
> 3.2交付地点：
> 。
> 乙方负责将矿物掺合料运送到该交付地并交付甲方，甲方收到乙方货物后应向乙方出具收货凭证，该凭证将作为甲乙双方对账的依据。
> 3
> .3
> 甲方授权指定的签收人：
> 姓名
> 联系电话
> 身份证号
> 签字笔迹
> 3.
> 4
> 甲方授权指定的对账结算人：
> 姓名
> 联系电话
> 身份证号
> 签字笔迹
> 3.
> 5
> 乙方授权指定的对账结算人：
> 姓名
> 联系电话
> 身份证号
> 签字笔迹
> 3.
> 6
> 指定矿物掺合料签收人、对账结算人变更约定：
> 为防止日后对账结算纠纷，若指定的矿物掺合料签收人、对账结算人出现变更，则变更的一方应当在变更当日向对方提供变更后的矿物掺合料签收人、对账结算人的授权书，以及变更后矿物掺合料签收人、对账结算人的姓名、联系电话、身份证号
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国民法典 / 第五百一十一条；相似度：0.238026；candidate_only。
> 当事人就有关合同内容约定不明确，依据前条规定仍不能确定的，适用下列规定：
> （一）质量要求不明确的，按照强制性国家标准履行；没有强制性国家标准的，按照推荐性国家标准履行；没有推荐性国家标准的，按照行业标准履行；没有国家标准、行业标准的，按照通常标准或者符合合同目的的特定标准履行。
> （二）价款或者报酬不明确的，按照订立合同时履行地的市场价格履行；依法应当执行政府定价或者政府指导价的，依照规定履行。
> （三）履行地点不明确，给付货币的，在接受货币一方所在地履行；交付不动产的，在不动产所在地履行；其他标的
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13550, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 5. 付款

原文偏移：[1693, 2788)，按 Python Unicode 字符计数。

> 第四条
> 对账、结算、付款及发票
> 4.1对账周期：双方约定每月
> 日
> 为对账日。
> 4.2对账、结算
> 每个对账周期结束后双方应对上一对账周期中乙方货款进行对账并签署对账单，对账单一式四份，双方各执两份，对账单由
> 双方加盖公章，或由本合同指定的对账结算人或授权的代表签字确认。
> 对账单是双方结算后付款的凭证。供货结束后，在
> 日内进行结算，结算单须由双方盖章或授权代表签字
> 。
> 如到期未结算的
> ，
> 以月度对账单
> 或
> 供货小票作为结算依据
> 。
> 4.3付款
> 4.3.1本合同货款支付方式为：□电汇转账  □支票  □银行承兑汇票  □商业承兑  □其他：
> 。
> 4.3.2双方约定按以下第
> 种方式付款：
> （
> 1）一次性付款：本合同约定的货物全部供应完毕且货物验收合格，经双方结算后
> 日内，甲方一次性支付全部货款。
> （
> 2）分阶段付款：本合同签订后
> 日内甲方向乙方支付
> 元
> 作为预付款，本合同约定的货物全部供应完毕且货
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国民法典 / 第五百一十一条；相似度：0.326504；candidate_only。
> 当事人就有关合同内容约定不明确，依据前条规定仍不能确定的，适用下列规定：
> （一）质量要求不明确的，按照强制性国家标准履行；没有强制性国家标准的，按照推荐性国家标准履行；没有推荐性国家标准的，按照行业标准履行；没有国家标准、行业标准的，按照通常标准或者符合合同目的的特定标准履行。
> （二）价款或者报酬不明确的，按照订立合同时履行地的市场价格履行；依法应当执行政府定价或者政府指导价的，依照规定履行。
> （三）履行地点不明确，给付货币的，在接受货币一方所在地履行；交付不动产的，在不动产所在地履行；其他标的
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13550, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国税收征收管理法 / 第三十八条；相似度：0.324176；candidate_only。
> 税务机关有根据认为从事生产、经营的纳税人有逃避纳税义务行为的，可以在规定的纳税期之前，责令限期缴纳应纳税款；在限期内发现纳税人有明显的转移、隐匿其应纳税的商品、货物以及其他财产或者应纳税的收入的迹象的，税务机关可以责成纳税人提供纳税担保。如果纳税人不能提供纳税担保，经县以上税务局（分局）局长批准，税务机关可以采取下列税收保全措施：
> （一）书面通知纳税人开户银行或者其他金融机构冻结纳税人的金额相当于应纳税款的存款；
> （二）扣押、查封纳税人的价值相当于应纳税款的商品、货物或者其他财产。
> 纳税人在前款
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 21254, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 6. 权利义务

原文偏移：[2789, 3727)，按 Python Unicode 字符计数。

> 第五条
> 双方义务
> 5.1甲方义务
> 5.1.1甲方应当提前
> 日就送货的具体时间、地点及收货人等情况与乙方进行确认，
> 以保证乙方有足够的供货准备时间，
> 并提供必要的协助。
> 5.1.2甲方应当按照合同约定办理货款对账、结算并支付货款。
> 5.1.3甲方应根据生产需要，提前
> 小时以书面传真或其他有效方式向乙方提出采购计划，以保证乙方有足够的供货准备时间。在原材料供应紧张时，双方
> 可
> 协商确定供货量。
> 5.1.4 甲方应对乙
> 方做好质量、环境、安全、职业健康相关交底。
> 5.1.5 甲方应遵守国家和北京市的相关安全生产、环境保护和交通安全方面的法律法规。安排专人负责厂区调度指挥，并应提供充分的安全作业环境和通行条件，保证乙方车辆及人员进出现场的安全，以及安排必要的冲洗设备和场地，确保车辆驶出现场达到环保要求。
> 5.1.6甲方应指派专人负责对交付的原材料发货单载明的内容进行核实确认。
> 5.1.7 甲方应严
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国政府采购法 / 第七十一条；相似度：0.324684；candidate_only。
> 采购人、采购代理机构有下列情形之一的，责令限期改正，给予警告，可以并处罚款，对直接负责的主管人员和其他直接责任人员，由其行政主管部门或者有关机关给予处分，并予通报：
> （一）应当采用公开招标方式而擅自采用其他方式采购的；
> （二）擅自提高采购标准的；
> （三）以不合理的条件对供应商实行差别待遇或者歧视待遇的；
> （四）在招标采购过程中与投标人进行协商谈判的；
> （五）中标、成交通知书发出后不与中标、成交供应商签订采购合同的；
> （六）拒绝有关部门依法实施监督检查的。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11201, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四十二条；相似度：0.322238；candidate_only。
> 采购人、采购代理机构对政府采购项目每项采购活动的采购文件应当妥善保存，不得伪造、变造、隐匿或者销毁。采购文件的保存期限为从采购结束之日起至少保存十五年。
> 采购文件包括采购活动记录、采购预算、招标文件、投标文件、评标标准、评估报告、定标文件、合同文本、验收证明、质疑答复、投诉处理决定及其他有关文件、资料。
> 采购活动记录至少应当包括下列内容：
> （一）采购项目类别、名称；
> （二）采购项目预算、资金构成和合同价格；
> （三）采购方式，采用公开招标以外的采购方式的，应当载明原因；
> （四）邀请和选择供应商的条
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11172, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国产品质量法 / 第十五条；相似度：0.344029；candidate_only。
> 国家对产品质量实行以抽查为主要方式的监督检查制度，对可能危及人体健康和人身、财产安全的产品，影响国计民生的重要工业产品以及消费者、有关组织反映有质量问题的产品进行抽查。抽查的样品应当在市场上或者企业成品仓库内的待销产品中随机抽取。监督抽查工作由国务院市场监督管理部门规划和组织。县级以上地方市场监督管理部门在本行政区域内也可以组织监督抽查。法律对产品质量的监督检查另有规定的，依照有关法律的规定执行。
> 国家监督抽查的产品，地方不得另行重复抽查；上级监督抽查的产品，下级不得另行重复抽查。
> 根据监督抽查
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 571, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 7. 保密

原文偏移：[3728, 4030)，按 Python Unicode 字符计数。

> 第六条
> 保密
> 条款
> 6.1双方均对对方提供的资料承担保密义务。保密义务不因本合同履行完毕或解除而终止，无论本合同是否有效、变更、解除、终止，本条款的效力均不受影响。
> 6.2本合同约定的保密期为
> 年，自本合同签订之日起算。
> 6.3在保密期内，双方均应履行以下保密义务：
> 6.3.1以切实有效的保密措施和制度保护保密信息；
> 6.3.2不得将保密信息的全部或部分以任何方式向第三方披露；
> 6.3.3不得将所获悉的保密信息以任何方式用于与本委托事项无关的其他用途或目的；
> 6.3.4不得以损害对方利益的方式使用保密信息。
> 6.4一方未经另一方书面许可或授权同意，无论是否获益，有前款行为之一的，视为违反保密义务。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国专利法 / 第四十四条；相似度：0.164562；candidate_only。
> 有下列情形之一的，专利权在期限届满前终止：
> （一）没有按照规定缴纳年费的；
> （二）专利权人以书面声明放弃其专利权的。
> 专利权在期限届满前终止的，由国务院专利行政部门登记和公告。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 44, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国反不正当竞争法 / 第十条；相似度：0.269751；candidate_only。
> 经营者不得实施下列侵犯商业秘密的行为：
> （一）以盗窃、贿赂、欺诈、胁迫、电子侵入或者其他不正当手段获取权利人的商业秘密；
> （二）披露、使用或者允许他人使用以前项手段获取的权利人的商业秘密；
> （三）违反保密义务或者违反权利人有关保守商业秘密的要求，披露、使用或者允许他人使用其所掌握的商业秘密；
> （四）教唆、引诱、帮助他人违反保密义务或者违反权利人有关保守商业秘密的要求，获取、披露、使用或者允许他人使用权利人的商业秘密。
> 经营者以外的其他自然人、法人和非法人组织实施前款所列违法行为的，视为侵犯商业秘
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 6154, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 8. 违约责任

原文偏移：[4031, 4640)，按 Python Unicode 字符计数。

> 第七条
> 违约责任
> 7.1
> 甲乙双方均应全面履行本合同的约定，否则即为违约，除本合同另有约定外，违约方应承担违约责任并赔偿守约方的全部损失。
> 7.2乙方迟延交付货物的，每迟延一日应按合同总价款（如无合同总价款则按照最终结算价款总额）的
> 万分之
> 向甲方支付违约金；逾期交付超过
> 日或单方停止供货达
> 日的，甲方有权解除合同，
> 甲方解除合同的，
> 乙方应当按合同总
> 价款
> （如无合同总价款则按照最终结算价款总额）的
> 百分之
> 向甲方支付违约金。违约金不足以弥补甲方损失的，还应赔偿甲方损失。
> 7.3
> 乙方提供的产品质量
> 、
> 数量等不符合合同的约定，每发生一次，乙方应按照该批次货物总价的
> 百分之
> 向甲方支付违约金，同时甲方有权
> 要求退货退款、
> 解除合同，违约金不足以弥补甲方损失的，还应赔偿甲方损失。
> 7.
> 4
> 甲方逾期付款的，每逾期一天应按逾期支付金额的
> 万分之
> 向乙方支付违约金；逾期付款超过
> 日的，乙方有权
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国民法典 / 第五百八十五条；相似度：0.395678；candidate_only。
> 当事人可以约定一方违约时应当根据违约情况向对方支付一定数额的违约金，也可以约定因违约产生的损失赔偿额的计算方法。
> 约定的违约金低于造成的损失的，人民法院或者仲裁机构可以根据当事人的请求予以增加；约定的违约金过分高于造成的损失的，人民法院或者仲裁机构可以根据当事人的请求予以适当减少。
> 当事人就迟延履行约定违约金的，违约方支付违约金后，还应当履行债务。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13624, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第八百七十三条；相似度：0.31895；candidate_only。
> 被许可人未按照约定支付使用费的，应当补交使用费并按照约定支付违约金；不补交使用费或者支付违约金的，应当停止实施专利或者使用技术秘密，交还技术资料，承担违约责任；实施专利或者使用技术秘密超越约定的范围的，未经许可人同意擅自许可第三人实施该专利或者使用该技术秘密的，应当停止违约行为，承担违约责任；违反约定的保密义务的，应当承担违约责任。
> 受让人承担违约责任，参照适用前款规定。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13912, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 9. 期限终止

原文偏移：[4641, 4754)，按 Python Unicode 字符计数。

> 第八条
> 合同的解除
> 8.1经甲乙双方协商一致，可以解除本合同；
> 8.2因不可抗力导致合同目的无法实现的，可以解除本合同；
> 8.
> 3出现本合同约定的可以
> 解除
> 合同的情形的，
> 可以解除本合同。
> 8.4可以解除合同的其他情形：
> 。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国民法典 / 第五百六十二条；相似度：0.420256；candidate_only。
> 当事人协商一致，可以解除合同。
> 当事人可以约定一方解除合同的事由。解除合同的事由发生时，解除权人可以解除合同。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13601, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国保险法 / 第五十八条；相似度：0.314509；candidate_only。
> 保险标的发生部分损失的，自保险人赔偿之日起三十日内，投保人可以解除合同；除合同另有约定外，保险人也可以解除合同，但应当提前十五日通知投保人。
> 合同解除的，保险人应当将保险标的未受损失部分的保险费，按照合同约定扣除自保险责任开始之日起至合同解除之日止应收的部分后，退还投保人。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 1999, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第八百五十七条；相似度：0.285541；candidate_only。
> 作为技术开发合同标的的技术已经由他人公开，致使技术开发合同的履行没有意义的，当事人可以解除合同。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13896, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 10. 期限终止

原文偏移：[4755, 4964)，按 Python Unicode 字符计数。

> 第九条
> 不可抗力
> 9.1在本合同履行过程中，不可抗力的范围包括：地震、台风、暴雨、火灾、战争、新冠疫情，以及其他不能预见、不能避免、不能克服的客观事件。
> 9.
> 2遇有不可抗力的一方，应立即以书面形式通知另一方，并在
> 日内提供不可抗力详情以及本合同不能履行或部分不能履行或者需要延期履行的理由的有效证明文件，按该不可抗力事件对履行本合同的影响程度，由双方协商决定是否解除本合同，或者部分免除履行本合同或对本合同进行变更。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国民法典 / 第五百九十条；相似度：0.409198；candidate_only。
> 当事人一方因不可抗力不能履行合同的，根据不可抗力的影响，部分或者全部免除责任，但是法律另有规定的除外。因不可抗力不能履行合同的，应当及时通知对方，以减轻可能给对方造成的损失，并应当在合理期限内提供证明。
> 当事人迟延履行后发生不可抗力的，不免除其违约责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13629, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第一百一十五条；相似度：0.232154；candidate_only。
> 召开股东会会议，应当将会议召开的时间、地点和审议的事项于会议召开二十日前通知各股东；临时股东会会议应当于会议召开十五日前通知各股东。
> 单独或者合计持有公司百分之一以上股份的股东，可以在股东会会议召开十日前提出临时提案并书面提交董事会。临时提案应当有明确议题和具体决议事项。董事会应当在收到提案后二日内通知其他股东，并将该临时提案提交股东会审议；但临时提案违反法律、行政法规或者公司章程的规定，或者不属于股东会职权范围的除外。公司不得提高提出临时提案股东的持股比例。
> 公开发行股份的公司，应当以公告方式
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2909, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 11. 其他

原文偏移：[4965, 5149)，按 Python Unicode 字符计数。

> 第十条
> 通知与送达
> 10.1双方因履行本合同发出的通知、文件、资料，均按下列地址送达：
> 甲方：收件人
> 收件地址
> 联系电话
> 乙方：收件人
> 收件地址
> 联系电话
> 甲乙双方认同在本合同中留存的联系方式为有效联系方式，
> 一方变更地址或联系人的，应当在变更后
> 日内书面通知对方，否则以原地址或联系人为准。
> 10.2以邮寄方式送达的，寄件人应当在邮寄详情单上注明文件名称及简要内容。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国票据法 / 第六十六条；相似度：0.246974；candidate_only。
> 持票人应当自收到被拒绝承兑或者被拒绝付款的有关证明之日起三日内，将被拒绝事由书面通知其前手；其前手应当自收到通知之日起三日内书面通知其再前手。持票人也可以同时向各汇票债务人发出书面通知。
> 未按照前款规定期限通知的，持票人仍可以行使追索权。因延期通知给其前手或者出票人造成损失的，由没有按照规定期限通知的汇票当事人，承担对该损失的赔偿责任，但是所赔偿的金额以汇票金额为限。
> 在规定期限内将通知按照法定地址或者约定的地址邮寄的，视为已经发出通知。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 20832, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 12. 争议解决

原文偏移：[5150, 5246)，按 Python Unicode 字符计数。

> 第十一条
> 争议解决方式
> 本合同项下发生的争议，双方可以协商解决；双方不愿协商或者协商不成的，按照下列第
> 种方式解决：
> （
> 1
> ）
> 向
> 人民法院提起诉讼
> 。
> （
> 2
> ）
> 向
> 仲裁委员会申请仲裁。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国民法典 / 第一百八十八条；相似度：0.185664；candidate_only。
> 向人民法院请求保护民事权利的诉讼时效期间为三年。法律另有规定的，依照其规定。
> 诉讼时效期间自权利人知道或者应当知道权利受到损害以及义务人之日起计算。法律另有规定的，依照其规定。但是，自权利受到损害之日起超过二十年的，人民法院不予保护，有特殊情况的，人民法院可以根据权利人的申请决定延长。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13227, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 13. 期限终止

原文偏移：[5247, 5840)，按 Python Unicode 字符计数。

> 第十二条
> 其他事项
> 12.1本合同自双方签字并加盖公章之日起生效。本合同一式
> 份，甲方执
> 份，乙方执
> 份，具有同等法律效力。
> 12.2本合同未尽事宜，经双方协商一致签订补充协议。
> 12.3双方应当在签订
> 书面
> 合同时出示各自的营业执照副本，并将复印件交付对方备案。如果合同签约人不是法定代表人，应当提交授权委托书及委托代理人身份证复印件。
> 12.4其他
> 约定
> ：
> 。
> （以下无正文，仅为签订信息）
> 甲方（盖章）：
> 乙方（盖章）：
> 统一社会信用代码：
> 统一社会信用代码：
> 法定代表人：
> 法定代表人：
> 电话：
> 电话：
> 委托代理人：
> 委托代理人：
> 电话：
> 电话：
> 传真：
> 传真：
> 签订时间：
> 签订时间：
> 附件
> 合同编号：
> 附件编号：
> 北京市预拌混凝土矿物掺合料采购合同补充协议
> 买方（甲方）：
> 卖方（乙方）：
> 鉴于：甲乙双方于
> 年
> 月
> 日签订编号为
> ：
> 的《北京市预拌混凝土矿物掺合料采购合同》，双方本着互
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国政府采购法 / 第四十二条；相似度：0.275097；candidate_only。
> 采购人、采购代理机构对政府采购项目每项采购活动的采购文件应当妥善保存，不得伪造、变造、隐匿或者销毁。采购文件的保存期限为从采购结束之日起至少保存十五年。
> 采购文件包括采购活动记录、采购预算、招标文件、投标文件、评标标准、评估报告、定标文件、合同文本、验收证明、质疑答复、投诉处理决定及其他有关文件、资料。
> 采购活动记录至少应当包括下列内容：
> （一）采购项目类别、名称；
> （二）采购项目预算、资金构成和合同价格；
> （三）采购方式，采用公开招标以外的采购方式的，应当载明原因；
> （四）邀请和选择供应商的条
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11172, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第三十八条；相似度：0.261462；candidate_only。
> 采用竞争性谈判方式采购的，应当遵循下列程序：
> （一）成立谈判小组。谈判小组由采购人的代表和有关专家共三人以上的单数组成，其中专家的人数不得少于成员总数的三分之二。
> （二）制定谈判文件。谈判文件应当明确谈判程序、谈判内容、合同草案的条款以及评定成交的标准等事项。
> （三）确定邀请参加谈判的供应商名单。谈判小组从符合相应资格条件的供应商名单中确定不少于三家的供应商参加谈判，并向其提供谈判文件。
> （四）谈判。谈判小组所有成员集中与单一供应商分别进行谈判。在谈判中，谈判的任何一方不得透露与谈判有关的其他供
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11168, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第七十一条；相似度：0.284398；candidate_only。
> 采购人、采购代理机构有下列情形之一的，责令限期改正，给予警告，可以并处罚款，对直接负责的主管人员和其他直接责任人员，由其行政主管部门或者有关机关给予处分，并予通报：
> （一）应当采用公开招标方式而擅自采用其他方式采购的；
> （二）擅自提高采购标准的；
> （三）以不合理的条件对供应商实行差别待遇或者歧视待遇的；
> （四）在招标采购过程中与投标人进行协商谈判的；
> （五）中标、成交通知书发出后不与中标、成交供应商签订采购合同的；
> （六）拒绝有关部门依法实施监督检查的。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11201, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}


## 场景判定与审查政策

- 判定场景：未确定（本次未判定出唯一场景，按通用政策审查）
- 判定依据：同时出现采购方与销售方立场词，审查方立场不明确，拒绝硬分。
- 证据：正文立场词「甲方向乙方采购」（权重 1.5）；正文主题词「采购」（权重 1.0）；正文立场词「卖方」（权重 1.5）；正文主题词「经销」（权重 1.0）；正文立场词「双方共同」（权重 1.5）
- 审查侧重：场景未确定：需人工确认合同类型后重跑，以获得对应的审查侧重。
- 提示词侧重：场景未确定，提示词按通用合同审查给出，不做场景特化；不因未确定而省略复核。
- 政策依据：证据不足或审查方立场不明确时不做场景特化；宁可标注未确定，也不以猜测替代人工判断。
- 本场景重点检查项：R-TEMPLATE-BLANK、R-OLD-CONTRACT-LAW；本次命中其中：无
- 重点检查项说明：场景只标注复核侧重，不改变检查项本身；五条检查项对所有合同都会执行，命中与否与风险分不随场景改变。
- 场景补充检索：未触发；补充候选 0 条（不计入上方检索计数，不进入法条清单）
场景只选择审查政策（检索范围/规则侧重/提示词侧重），不替代合规判断；场景未确定时不省略规则校验与报告。
## 运行记录

阶段：supervisor → clause_extractor → compliance_checker → aggregate → report_generator → finalize

耗时明细（秒，perf_counter）：[{'stage': 'clause_extractor', 'started_at_utc': '2026-11-12T06:06:02.363264+00:00', 'elapsed_seconds': 0.004483, 'attempts': 1}, {'stage': 'compliance_checker', 'started_at_utc': '2026-11-12T06:06:02.372782+00:00', 'elapsed_seconds': 7.356127, 'attempts': 1}, {'stage': 'report_generator', 'started_at_utc': '2026-11-12T06:06:09.734332+00:00', 'elapsed_seconds': 0.001102, 'attempts': 1}]


## 服务层候选筛选

保留 27 条次商务法律主题候选；剔除 12 条次其他法律主题候选。原始 W2 结果完整保留于 rule_result；本筛选不代表已确认法律适用。

## LLM辅助复核

真实离线规则版

实际响应模型：未调用或无有效响应；本次尝试/通过证据校验的建议响应：0/0。
输入/输出/合计token：未知 / 未知 / 未知（仅供应商实际返回；未知不估算）。

LLM输出仅为建议，待人工确认；不是法律事实、违法认定或已确认适用的法条。

已选择规则模式；未读取专用key，也未发送LLM请求。
