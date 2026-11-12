# 合同规则审查报告

当前为规则实现，未接 LLM。

- 合同：北京市道路货物运输合同
- 标识：beijing-market-contracts-t20191129_722937
- 类型：劳务
- 场景：未确定（本次未判定出唯一场景，按通用政策审查）
- 审查日期：2026-11-01
- 文档性质：公开示范模板，非已签署交易合同
- 来源：https://scjgj.beijing.gov.cn/bsfw/bmfw/sfwbbm/scjyl/201911/t20191129_722937.html

## 汇总

抽取条款：7；完成校验条款：7。

| 风险信号等级 | 条款数 |
| --- | ---: |
| 高 | 0 |
| 中 | 2 |
| 低 | 0 |
| 未判定 | 5 |

规则风险指数：50/100。
本次状态：已命中规则信号。
规则风险指数取命中规则中的最高权重，命中仍需人工复核。
指数是命中规则固定优先级权重的最大值；不是违法概率，也不是 CCL 的 0–4 上游评分。

本次在 2 条条款中检出待复核信号。应结合交易背景、完整原件和法律适用范围人工核对。

## 检索边界

候选法条仅表示词法相似，均为 candidate_only，未经适用性确认；相似度不是法律效力或风险概率。
法规状态和日期来自本地来源快照；筛选结果不等于已联网核验审查日全部现行法律。
所引条文的现行有效性未经核验：可能已被修订、废止或被新规替代，引用前请人工确认。
检索配置：{'indexed_count': 23784, 'as_of': '2026-11-01', 'top_k': 3, 'queried_clause_count': 7, 'candidate_count': 8, 'unique_candidate_count': 8, 'source_sha256': '648b74321051b37a48a621bee6afbcc6dacde64c3c377d7ad1d9eb6a4cc7a151', 'source_fingerprint': '32fea387ecdd37e0b4a3c1bb1175d5ea3aa0c2382b1b8123c2f06d520ddab762', 'index_directory': 'D:\\ZM\\基于多Agent协作的合同合规审查系统\\.runtime\\w28\\retrieve-8nrevgzq\\snapshot-32fea387ecdd37e0b4a3c1bb', 'vector_config': {'kind': 'HashingVectorizer', 'analyzer': 'char', 'ngram_range': [2, 4], 'n_features': 2048, 'alternate_sign': False, 'norm': 'l2', 'lowercase': True, 'dtype': 'float32'}, 'filter_policy': 'sqlite-current-three-dates-v1', 'storage_policy': 'project-cwd-ascii-relative-v1', 'similarity_threshold': 0.12, 'min_bigram_overlap': 3, 'validity_scope': '上游快照状态与日期筛选；未联网认证审查日法律时效。', 'candidate_filter': {'policy': 'business-law-title-allowlist-v1', 'kept_candidate_count': 8, 'removed_candidate_count': 13, 'meaning': '仅保守过滤法律名称主题，不是法律适用性验证；允许无候选。'}}

抽取 confidence 为结构/关键词规则启发值，未经概率校准；未判定不能当作低风险。

## 条款级结果

### 1. 标的交付

原文偏移：[0, 731)，按 Python Unicode 字符计数。

> 北京市道路货物运单
> 承运日期：
> 年
> 月
> 日
> 运到期限：
> 年
> 月
> 日
> 装货地点
> 装货时间
> 卸货地点
> 领取货物期限
> 道路运输证号
> 车型
> 车牌号
> 挂车牌号
> 货物名称及规格
> 包装方式
> 体积
> 长×宽×高（米）
> 件
> 数
> 价值（元）
> 实际重量（千克）
> 计费重量（千克）
> 计费里程（公里）
> 货运周转量（吨公里）
> 合计
> 计费单位
> □重量（千克）  □体积（立方米）  □包装（件）  □周转量（吨公里）  □里程    □
> 计费单价
> 元
> ∕
> 每单位
> 运费金额
> 元
> 其他杂费
> 货物名称及规格
> 金 额（元）
> 保  价  费（元）
> 保险费（元）
> 备注
> 费目
> 金额（元）
> 装卸费
> 过路费
> 过桥费
> 结算方式
> □现金  □支票  □电汇   □转账   □对方付款   □月结   □
> 运杂费合计       万    千    百    拾    元    角    分
> ￥
> ：
> 违约责任：
> 1、托运人
> 未按约定的时间和要求提供
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国保险法 / 第一百一十六条；相似度：0.316746；candidate_only。
> 保险公司及其工作人员在保险业务活动中不得有下列行为：
> （一）欺骗投保人、被保险人或者受益人；
> （二）对投保人隐瞒与保险合同有关的重要情况；
> （三）阻碍投保人履行本法规定的如实告知义务，或者诱导其不履行本法规定的如实告知义务；
> （四）给予或者承诺给予投保人、被保险人、受益人保险合同约定以外的保险费回扣或者其他利益；
> （五）拒不依法履行保险合同约定的赔偿或者给付保险金义务；
> （六）故意编造未曾发生的保险事故、虚构保险合同或者故意夸大已经发生的保险事故的损失程度进行虚假理赔，骗取保险金或者牟取其他不正
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2057, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国保险法 / 第一百三十八条；相似度：0.264605；candidate_only。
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

### 2. 期限终止

原文偏移：[732, 1163)，按 Python Unicode 字符计数。

> 一、托运
> 1、托运人应在约定期限内向承运人提供托运货物及装卸条件。托运人未按约定备好货物和提供装卸条件，以及货物运达后无人收货或拒绝收货，造成承运人车辆放空、延滞及其他损失的，托运人应负赔偿责任。
> 2、托运人不如实填写运单，错报、误填、遗漏货物名称、装卸地点等重要情况，造成承运人错送、装货落空以及由此引起的其他损失，托运人应负赔偿责任。
> 3、承运人应根据承运货物的需要，按货物的不同特性，提供技术状况良好、经济适用的车辆，并能满足所运货物重量的要求。
> 4、托运人有权决定货物是否保险或保价。货物保险由托运人向保险公司投保或委托承运人代办。选择保价运输时，申报的货物价值不得超过货物本身的实际价值；保价为全程保价，保价费按不超过货物保价金额的0.7%收取。一张运单托运的全部货物只能选择保价或不保价。
> 5、货物运输需要办理审批、检验手续的，托运人应将办理完有关手续的文件提交承运人并随货同行。托运人委
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国保险法 / 第一百五十四条；相似度：0.278864；candidate_only。
> 保险监督管理机构依法履行职责，可以采取下列措施：
> （一）对保险公司、保险代理人、保险经纪人、保险资产管理公司、外国保险机构的代表机构进行现场检查；
> （二）进入涉嫌违法行为发生场所调查取证；
> （三）询问当事人及与被调查事件有关的单位和个人，要求其对与被调查事件有关的事项作出说明；
> （四）查阅、复制与被调查事件有关的财产权登记等资料；
> （五）查阅、复制保险公司、保险代理人、保险经纪人、保险资产管理公司、外国保险机构的代表机构以及与被调查事件有关的单位和个人的财务会计资料及其他相关文件和资料；对可能被
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2095, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第八百二十五条；相似度：0.478512；candidate_only。
> 托运人办理货物运输，应当向承运人准确表明收货人的姓名、名称或者凭指示的收货人，货物的名称、性质、重量、数量，收货地点等有关货物运输的必要情况。
> 因托运人申报不实或者遗漏重要情况，造成承运人损失的，托运人应当承担赔偿责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13864, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 3. 标的交付

原文偏移：[1164, 1339)，按 Python Unicode 字符计数。

> 二、包装
> 1、托运人应按约定包装货物。托运人未按约定包装货物，不能保证货物运输安全的，承运方有权拒绝承运。约定由承运人对货物再加外包装时，包装费用由托运人支付。
> 2、由于托运人的包装缺陷产生破损，致使其他货物或运输工具、机械设备被污染腐蚀、损坏或造成人身伤亡的，托运人应负赔偿责任。由承运人按约定对货物再加外包装的，发生上述问题，承运人应负赔偿责任。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国民法典 / 第四十三条；相似度：0.214694；candidate_only。
> 财产代管人应当妥善管理失踪人的财产，维护其财产权益。
> 失踪人所欠税款、债务和应付的其他费用，由财产代管人从失踪人的财产中支付。
> 财产代管人因故意或者重大过失造成失踪人财产损失的，应当承担赔偿责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13082, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 4. 期限终止

原文偏移：[1340, 1770)，按 Python Unicode 字符计数。

> 三、运送
> 1、承运人应在约定期限内将货物运到指定的地点，并在２４小时内以合理方式向收货人发出到货通知或按托运人的指示及时将货物交给收货人。承运人如将货物错运到货地点或收货人，应再次无偿运至约定的到货地点或收货人。
> 2、承运人应对货物的安全负责，保证货物无短缺，无人为损坏，无人为因素导致的变质。
> 3、起运前运输路线发生变化承运人应通知托运人，并按最后确定的路线运输。承运人未按约定路线运输而增加的运输费用自行承担。
> 4、承运人有权向托运人、收货人收取约定的运杂费用。托运人或者收货人未按约定支付运杂费、保管费以及其他运输费用的，承运人对相应货物享有留置权。
> 5、承运人未遵守约定的运输条件或其他约定事项，应赔偿托运人由此受到的损失。
> 6、承运人未经托运人同意，擅自将货物委托其他公司运输的，应赔偿托运人因此受到的损失。
> 7、在承运人将货物交付收货人之前，托运人可以要求承运人中止运输、返还货物、变更到
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国民法典 / 第八百二十九条；相似度：0.6296；candidate_only。
> 在承运人将货物交付收货人之前，托运人可以要求承运人中止运输、返还货物、变更到达地或者将货物交给其他收货人，但是应当赔偿承运人因此受到的损失。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13868, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 5. 付款

原文偏移：[1771, 1964)，按 Python Unicode 字符计数。

> 四、交货
> 1、货物交接时，一方对货物的重量和内容有质疑，可提出查验与复磅，查验和复磅的费用由责任方负担。
> 2、收货人不明或收货人拒绝受领货物的，承运人应及时与托运人联系，在规定期限内负责保管并有权收取保管费用，对于超过规定期限仍无法交付的货物，承运人有权按《中华人民共和国合同法》的规定，提存货物。
> 3、
> 货物有包装的，到达运输地点后，外包装完好而内部货物有货损、货差的，由托运人负责。

风险等级：中（规则信号）。

审查意见：核对合同签订和履行时间，人工确认是否应调整引用；单凭名称不判断合同无效。 商务法律主题筛选后无可展示候选法条，不能据此判断没有法律风险。

- 命中规则：R-OLD-CONTRACT-LAW；原文证据：《中华人民共和国合同法》
判定口径依据：旧《合同法》名称引用（src/agents/compliance_checker.py::R-OLD-CONTRACT-LAW，验证样本 OL-P01）
依据法条：无匹配法条。候选法条缺失不代表合同没有风险。

### 6. 标的交付

原文偏移：[1965, 2246)，按 Python Unicode 字符计数。

> 五、事故处理
> 1、货运事故是指货物运输过程中发生货物毁损或灭失。货运事故发生后，承、托双方应编制货运事故记录。
> 2、货物运输途中，因第三方责任造成货物毁损或灭失的，承运人应先行向托运人赔偿，再由其向第三方追偿。货物已投保的，承运人应不迟延的通知托运人，并采取一切方便协助托运人获得赔付。若承运人怠于履行通知义务和协助义务，应赔偿托运人因此受到的损失。
> 3、承运人能够证明是由于《合同法》第311条规定的原因造成货物毁损、灭失的，不承担损害赔偿责任。
> 4、货运事故处理过程中，收货人不得扣留车辆，承运人不得扣留货物。由于扣留车、货而造成的损失，由扣留方负赔偿责任。

风险等级：中（规则信号）。

审查意见：核对合同签订和履行时间，人工确认是否应调整引用；单凭名称不判断合同无效。 商务法律主题筛选后无可展示候选法条，不能据此判断没有法律风险。

- 命中规则：R-OLD-CONTRACT-LAW；原文证据：《合同法》
判定口径依据：旧《合同法》名称引用（src/agents/compliance_checker.py::R-OLD-CONTRACT-LAW，验证样本 OL-P01）
依据法条：无匹配法条。候选法条缺失不代表合同没有风险。

### 7. 争议解决

原文偏移：[2247, 2316)，按 Python Unicode 字符计数。

> 六、争议解决
> 本合同项下发生的争议，双方应协商或申请调解解决，协商、调解解决不成的，可向有管辖权的人民法院起诉或向双方选定的仲裁机构仲裁。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国民事诉讼法 / 第三十八条；相似度：0.309043；candidate_only。
> 有管辖权的人民法院由于特殊原因，不能行使管辖权的，由上级人民法院指定管辖。
> 人民法院之间因管辖权发生争议，由争议双方协商解决；协商解决不了的，报请它们的共同上级人民法院指定管辖。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 12565, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民事诉讼法 / 第三十六条；相似度：0.290711；candidate_only。
> 两个以上人民法院都有管辖权的诉讼，原告可以向其中一个人民法院起诉；原告向两个以上有管辖权的人民法院起诉的，由最先立案的人民法院管辖。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 12563, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}


## 场景判定与审查政策

- 判定场景：未确定（本次未判定出唯一场景，按通用政策审查）
- 判定依据：最高得分 0.0 低于阈值 3.0，未命中足够场景证据，拒绝硬分。
- 证据：未记录场景证据
- 审查侧重：场景未确定：需人工确认合同类型后重跑，以获得对应的审查侧重。
- 提示词侧重：场景未确定，提示词按通用合同审查给出，不做场景特化；不因未确定而省略复核。
- 政策依据：证据不足或审查方立场不明确时不做场景特化；宁可标注未确定，也不以猜测替代人工判断。
- 本场景重点检查项：R-TEMPLATE-BLANK、R-OLD-CONTRACT-LAW；本次命中其中：无
- 重点检查项说明：场景只标注复核侧重，不改变检查项本身；五条检查项对所有合同都会执行，命中与否与风险分不随场景改变。
- 场景补充检索：未触发；补充候选 0 条（不计入上方检索计数，不进入法条清单）
场景只选择审查政策（检索范围/规则侧重/提示词侧重），不替代合规判断；场景未确定时不省略规则校验与报告。
## 运行记录

阶段：supervisor → clause_extractor → compliance_checker → aggregate → report_generator → finalize

耗时明细（秒，perf_counter）：[{'stage': 'clause_extractor', 'started_at_utc': '2026-11-12T06:15:55.139334+00:00', 'elapsed_seconds': 0.001664, 'attempts': 1}, {'stage': 'compliance_checker', 'started_at_utc': '2026-11-12T06:15:55.141331+00:00', 'elapsed_seconds': 5.757854, 'attempts': 1}, {'stage': 'report_generator', 'started_at_utc': '2026-11-12T06:16:00.901341+00:00', 'elapsed_seconds': 0.000503, 'attempts': 1}]


## 服务层候选筛选

保留 8 条次商务法律主题候选；剔除 13 条次其他法律主题候选。原始 W2 结果完整保留于 rule_result；本筛选不代表已确认法律适用。

## LLM辅助复核

真实离线规则版

实际响应模型：未调用或无有效响应；本次尝试/通过证据校验的建议响应：0/0。
输入/输出/合计token：未知 / 未知 / 未知（仅供应商实际返回；未知不估算）。

LLM输出仅为建议，待人工确认；不是法律事实、违法认定或已确认适用的法条。

已选择规则模式；未读取专用key，也未发送LLM请求。
