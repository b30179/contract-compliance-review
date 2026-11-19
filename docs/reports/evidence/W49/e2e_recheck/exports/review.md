# 合同规则审查报告

当前为规则实现，未接 LLM。

- 合同：99e00c3082280c1a
- 标识：local:473c2acbce2b16a55ad1aaa4
- 类型：其他
- 场景：采购（判定方法：text_evidence_v1，置信度：0.42）
- 审查日期：2026-11-01
- 文档性质：未提供签署状态
- 来源：.runtime/w31/worker-evidence/data/reviews/8c50925a-bda1-48b3-8888-757ee5889aa3/input.pdf

## 汇总

抽取条款：17；完成校验条款：17。

| 风险信号等级 | 条款数 |
| --- | ---: |
| 高 | 0 |
| 中 | 0 |
| 低 | 0 |
| 未判定 | 17 |

规则风险指数：未判定（null）。
本次状态：已检查，未命中规则信号。
本次已逐条校验可校验条款，未命中任何固定规则信号；规则覆盖有限，未命中不等于合同没有风险。
指数是命中规则固定优先级权重的最大值；不是违法概率，也不是 CCL 的 0–4 上游评分。


## 检索边界

候选法条仅表示词法相似，均为 candidate_only，未经适用性确认；相似度不是法律效力或风险概率。
法规状态和日期来自本地来源快照；筛选结果不等于已联网核验审查日全部现行法律。
所引条文的现行有效性未经核验：可能已被修订、废止或被新规替代，引用前请人工确认。
检索配置：{'indexed_count': 23784, 'as_of': '2026-11-01', 'top_k': 3, 'queried_clause_count': 17, 'candidate_count': 45, 'unique_candidate_count': 29, 'source_sha256': '648b74321051b37a48a621bee6afbcc6dacde64c3c377d7ad1d9eb6a4cc7a151', 'source_fingerprint': '32fea387ecdd37e0b4a3c1bb1175d5ea3aa0c2382b1b8123c2f06d520ddab762', 'index_directory': 'D:\\ZM\\codex-w49-kff9ddmc\\w49-e2e-gzk_semb\\project\\.runtime\\w28\\retrieve-kn4b4aec\\snapshot-32fea387ecdd37e0b4a3c1bb', 'vector_config': {'kind': 'HashingVectorizer', 'analyzer': 'char', 'ngram_range': [2, 4], 'n_features': 2048, 'alternate_sign': False, 'norm': 'l2', 'lowercase': True, 'dtype': 'float32'}, 'filter_policy': 'sqlite-current-three-dates-v1', 'storage_policy': 'project-cwd-ascii-relative-v1', 'similarity_threshold': 0.12, 'min_bigram_overlap': 3, 'validity_scope': '上游快照状态与日期筛选；未联网认证审查日法律时效。', 'candidate_filter': {'policy': 'business-law-title-allowlist-v1', 'kept_candidate_count': 45, 'removed_candidate_count': 3, 'meaning': '仅保守过滤法律名称主题，不是法律适用性验证；允许无候选。'}}

抽取 confidence 为结构/关键词规则启发值，未经概率校准；未判定不能当作低风险。
输入边界：PDF仅读取现有文字层；本份未调用OCR，阅读顺序和文字层正确性需人工核对。未启用OCR兜底。

## 条款级结果

### 1. 其他

原文偏移：[0, 659)，按 Python Unicode 字符计数。

> 1 
> 证券代码：600509       证券简称：天富能源        公告编号：2024-临 079 
> 新疆天富能源股份有限公司 
> 关于公司控股子公司与关联方签署《采购合同》 
> 暨关联交易的公告 
> 特别提示 
> 本公司董事会及全体董事保证本公告内容不存在任何虚假记载、 误导性陈
> 述或者重大遗漏， 并对其内容的真实性、 准确性和完整性承担个别及连带责任。 
> 重要内容提示： 
>  新疆天富能源股份有限公司（以下简称 “公司”或 “天富能源”）
> 控股子公司新疆天富伟业工程有限责任公司 （以下简称 “天富伟业” ）
> 拟与中标关联方新疆天富远大建筑产业化有限公司 （以下简称 “天富
> 远大” ） 、 新疆天航新能源科技有限公司 （以下简称 “天航新能源” ）
> 和新疆天富天耀新能源科技有限公司（以下简称“天耀新能源”）分
> 别签署《采购合同》，采购光伏设备相关材料，预计采购总额不超过
> 10.24 亿元
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国政府采购法 / 第五十四条；相似度：0.231085；candidate_only。
> 采购人委托采购代理机构采购的，供应商可以向采购代理机构提出询问或者质疑，采购代理机构应当依照本法第五十一条、第五十三条的规定就采购人委托授权范围内的事项作出答复。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11184, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第一百六十二条；相似度：0.368149；candidate_only。
> 公司不得收购本公司股份。但是，有下列情形之一的除外：
> （一）减少公司注册资本；
> （二）与持有本公司股份的其他公司合并；
> （三）将股份用于员工持股计划或者股权激励；
> （四）股东因对股东会作出的公司合并、分立决议持异议，要求公司收购其股份；
> （五）将股份用于转换公司发行的可转换为股票的公司债券；
> （六）上市公司为维护公司价值及股东权益所必需。
> 公司因前款第一项、第二项规定的情形收购本公司股份的，应当经股东会决议；公司因前款第三项、第五项、第六项规定的情形收购本公司股份的，可以按照公司章程或者股东会的
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2956, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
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

### 2. 其他

原文偏移：[661, 1247)，按 Python Unicode 字符计数。

> 一、关联交易概述 
> 公司与控股股东中新建电力集团有限责任公司 （以下简称 “中新
> 建电力集团”）共同投资设立5 家新公司，负责光伏项目的建设，其
> 中： 天富能源持股55%， 中新建电力集团持股45%， 详见公司2024 年
> 2 月28 日披露的《关于投资设立新公司暨关联交易的公告》（2024-
> 临029）。公司通过委托招标代理机构对光伏项目EPC 总承包建设进
> 行公开招标，天富伟业中标公司多项光伏项目工程；为保证光伏项目
> 建设顺利推进， 天富伟业通过邀标和竞争性谈判相结合的方式进行采
> 购光伏设备材料。 根据评审结果， 天富伟业拟就采购光伏设备材料事
> 项与中标关联方天富远大、 天航新能源、 天耀新能源签署 《采购合同》 ，
> 预计采购总额不超过10.24 亿元。 
> 上述关联交易已经公司 2024 年 6 月 5 日第八届董事会第二次会
> 议、第八届监事会第二次会议和 2024 年第五次独立董事专
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国公司法 / 第一百六十二条；相似度：0.361688；candidate_only。
> 公司不得收购本公司股份。但是，有下列情形之一的除外：
> （一）减少公司注册资本；
> （二）与持有本公司股份的其他公司合并；
> （三）将股份用于员工持股计划或者股权激励；
> （四）股东因对股东会作出的公司合并、分立决议持异议，要求公司收购其股份；
> （五）将股份用于转换公司发行的可转换为股票的公司债券；
> （六）上市公司为维护公司价值及股东权益所必需。
> 公司因前款第一项、第二项规定的情形收购本公司股份的，应当经股东会决议；公司因前款第三项、第五项、第六项规定的情形收购本公司股份的，可以按照公司章程或者股东会的
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2956, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第八十九条；相似度：0.358265；candidate_only。
> 有下列情形之一的，对股东会该项决议投反对票的股东可以请求公司按照合理的价格收购其股权：
> （一）公司连续五年不向股东分配利润，而公司该五年连续盈利，并且符合本法规定的分配利润条件；
> （二）公司合并、分立、转让主要财产；
> （三）公司章程规定的营业期限届满或者章程规定的其他解散事由出现，股东会通过决议修改章程使公司存续。
> 自股东会决议作出之日起六十日内，股东与公司不能达成股权收购协议的，股东可以自股东会决议作出之日起九十日内向人民法院提起诉讼。
> 公司的控股股东滥用股东权利，严重损害公司或者其他股东利益
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2883, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第五十七条；相似度：0.353815；candidate_only。
> 股东有权查阅、复制公司章程、股东名册、股东会会议记录、董事会会议决议、监事会会议决议和财务会计报告。
> 股东可以要求查阅公司会计账簿、会计凭证。股东要求查阅公司会计账簿、会计凭证的，应当向公司提出书面请求，说明目的。公司有合理根据认为股东查阅会计账簿、会计凭证有不正当目的，可能损害公司合法利益的，可以拒绝提供查阅，并应当自股东提出书面请求之日起十五日内书面答复股东并说明理由。公司拒绝提供查阅的，股东可以向人民法院提起诉讼。
> 股东查阅前款规定的材料，可以委托会计师事务所、律师事务所等中介机构进行。
> 
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2851, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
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

### 3. 其他

原文偏移：[1249, 1256)，按 Python Unicode 字符计数。

> 二、关联人介绍

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后无可展示候选法条，不能据此判断没有法律风险。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：无匹配法条。候选法条缺失不代表合同没有风险。

### 4. 其他

原文偏移：[1258, 1394)，按 Python Unicode 字符计数。

> （一）关联人关系介绍 
> 天富远大、 天航新能源为公司间接控股股东新疆天富集团有限责
> 任公司（以下简称“天富集团”）参股公司，天耀新能源为公司间接
> 控股股东天富集团控股子公司， 构成 《上海证券交易所股票上市规则》
> 
> 3 
> 第 6.3.3 条第二款第（二）项规定的关联法人。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国公司法 / 第八十九条；相似度：0.301506；candidate_only。
> 有下列情形之一的，对股东会该项决议投反对票的股东可以请求公司按照合理的价格收购其股权：
> （一）公司连续五年不向股东分配利润，而公司该五年连续盈利，并且符合本法规定的分配利润条件；
> （二）公司合并、分立、转让主要财产；
> （三）公司章程规定的营业期限届满或者章程规定的其他解散事由出现，股东会通过决议修改章程使公司存续。
> 自股东会决议作出之日起六十日内，股东与公司不能达成股权收购协议的，股东可以自股东会决议作出之日起九十日内向人民法院提起诉讼。
> 公司的控股股东滥用股东权利，严重损害公司或者其他股东利益
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2883, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第一百六十二条；相似度：0.274746；candidate_only。
> 公司不得收购本公司股份。但是，有下列情形之一的除外：
> （一）减少公司注册资本；
> （二）与持有本公司股份的其他公司合并；
> （三）将股份用于员工持股计划或者股权激励；
> （四）股东因对股东会作出的公司合并、分立决议持异议，要求公司收购其股份；
> （五）将股份用于转换公司发行的可转换为股票的公司债券；
> （六）上市公司为维护公司价值及股东权益所必需。
> 公司因前款第一项、第二项规定的情形收购本公司股份的，应当经股东会决议；公司因前款第三项、第五项、第六项规定的情形收购本公司股份的，可以按照公司章程或者股东会的
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2956, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第一百六十一条；相似度：0.273244；candidate_only。
> 有下列情形之一的，对股东会该项决议投反对票的股东可以请求公司按照合理的价格收购其股份，公开发行股份的公司除外：
> （一）公司连续五年不向股东分配利润，而公司该五年连续盈利，并且符合本法规定的分配利润条件；
> （二）公司转让主要财产；
> （三）公司章程规定的营业期限届满或者章程规定的其他解散事由出现，股东会通过决议修改章程使公司存续。
> 自股东会决议作出之日起六十日内，股东与公司不能达成股份收购协议的，股东可以自股东会决议作出之日起九十日内向人民法院提起诉讼。
> 公司因本条第一款规定的情形收购的本公司股份，
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2955, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 5. 标的交付

原文偏移：[1396, 3104)，按 Python Unicode 字符计数。

> （二）关联人基本情况 
> 关联方介绍1： 
> 公司名称：新疆天富远大建筑产业化有限公司 
> 企业类型：有限责任公司（自然人投资或控股） 
> 注册地址：新疆石河子开发区东幸福路98-17 号 
> 法定代表人：王文林 
> 注册资本：10,000 万元人民币 
> 成立日期：2017 年2 月23 日 
> 经营范围： 建筑产业化技术开发、 推广服务； 混凝土制品的生产、
> 销售；混凝土结构设计及工程施工；建材的销售；钢结构，预制构件
> 工程安装服务。 （依法须经批准的项目， 经相关部门批准后方可开展
> 经营活动） 
> 股权结构：新疆越隆达再生资源科技有限公司持股52%，天富集
> 团持股45%，姚渝林持股3%。 
> 天富远大主要财务数据 
> 单位： 万元 
> 项目 2023 年 12 月 31 日 2024 年 3 月 31 日 
> 资产总额 7,952.79 10,115.69 
> 负债总额 2,070.72 4,420.83 
> 所
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国公司法 / 第五十七条；相似度：0.348588；candidate_only。
> 股东有权查阅、复制公司章程、股东名册、股东会会议记录、董事会会议决议、监事会会议决议和财务会计报告。
> 股东可以要求查阅公司会计账簿、会计凭证。股东要求查阅公司会计账簿、会计凭证的，应当向公司提出书面请求，说明目的。公司有合理根据认为股东查阅会计账簿、会计凭证有不正当目的，可能损害公司合法利益的，可以拒绝提供查阅，并应当自股东提出书面请求之日起十五日内书面答复股东并说明理由。公司拒绝提供查阅的，股东可以向人民法院提起诉讼。
> 股东查阅前款规定的材料，可以委托会计师事务所、律师事务所等中介机构进行。
> 
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2851, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第五十二条；相似度：0.349464；candidate_only。
> 股东未按照公司章程规定的出资日期缴纳出资，公司依照前条第一款规定发出书面催缴书催缴出资的，可以载明缴纳出资的宽限期；宽限期自公司发出催缴书之日起，不得少于六十日。宽限期届满，股东仍未履行出资义务的，公司经董事会决议可以向该股东发出失权通知，通知应当以书面形式发出。自通知发出之日起，该股东丧失其未缴纳出资的股权。
> 依照前款规定丧失的股权应当依法转让，或者相应减少注册资本并注销该股权；六个月内未转让或者注销的，由公司其他股东按照其出资比例足额缴纳相应出资。
> 股东对失权有异议的，应当自接到失权通知之日
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2846, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第一百八十九条；相似度：0.33771；candidate_only。
> 董事、高级管理人员有前条规定的情形的，有限责任公司的股东、股份有限公司连续一百八十日以上单独或者合计持有公司百分之一以上股份的股东，可以书面请求监事会向人民法院提起诉讼；监事有前条规定的情形的，前述股东可以书面请求董事会向人民法院提起诉讼。
> 监事会或者董事会收到前款规定的股东书面请求后拒绝提起诉讼，或者自收到请求之日起三十日内未提起诉讼，或者情况紧急、不立即提起诉讼将会使公司利益受到难以弥补的损害的，前款规定的股东有权为公司利益以自己的名义直接向人民法院提起诉讼。
> 他人侵犯公司合法权益，给公司造
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2983, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 6. 付款

原文偏移：[3106, 3320)，按 Python Unicode 字符计数。

> 三、关联交易的定价依据  
> 公司通过邀标和竞争性谈判相结合的方式采购光伏设备相关材
> 料，通过与各方多轮多次谈判和技术条件、 价格形成机制的比选， 在
> 合同定价及合同条款设置方面，公司遵循公开、公平、公正的原则，
> 并根据自愿、平等、互惠互利的原则，以市场价格为参照，与关联方
> 
> 6 
> 就采购价款达成一致，采购合同条款符合一般商业惯例。 同时， 经多
> 轮询价和比对，上述三家关联方的技术、 商务条件、 售后服务和承诺
> 等也更具保障。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国公司法 / 第一百零四条；相似度：0.211327；candidate_only。
> 公司成立大会行使下列职权：
> （一）审议发起人关于公司筹办情况的报告；
> （二）通过公司章程；
> （三）选举董事、监事；
> （四）对公司的设立费用进行审核；
> （五）对发起人非货币财产出资的作价进行审核；
> （六）发生不可抗力或者经营条件发生重大变化直接影响公司设立的，可以作出不设立公司的决议。
> 成立大会对前款所列事项作出决议，应当经出席会议的认股人所持表决权过半数通过。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2898, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第三十八条；相似度：0.251064；candidate_only。
> 采用竞争性谈判方式采购的，应当遵循下列程序：
> （一）成立谈判小组。谈判小组由采购人的代表和有关专家共三人以上的单数组成，其中专家的人数不得少于成员总数的三分之二。
> （二）制定谈判文件。谈判文件应当明确谈判程序、谈判内容、合同草案的条款以及评定成交的标准等事项。
> （三）确定邀请参加谈判的供应商名单。谈判小组从符合相应资格条件的供应商名单中确定不少于三家的供应商参加谈判，并向其提供谈判文件。
> （四）谈判。谈判小组所有成员集中与单一供应商分别进行谈判。在谈判中，谈判的任何一方不得透露与谈判有关的其他供
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11168, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国政府采购法 / 第四十条；相似度：0.216913；candidate_only。
> 采取询价方式采购的，应当遵循下列程序：
> （一）成立询价小组。询价小组由采购人的代表和有关专家共三人以上的单数组成，其中专家的人数不得少于成员总数的三分之二。询价小组应当对采购项目的价格构成和评定成交的标准等事项作出规定。
> （二）确定被询价的供应商名单。询价小组根据采购需求，从符合相应资格条件的供应商名单中确定不少于三家的供应商，并向其发出询价通知书让其报价。
> （三）询价。询价小组要求被询价的供应商一次报出不得更改的价格。
> （四）确定成交供应商。采购人根据符合采购需求、质量和服务相等且报价最低的原
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11170, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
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

### 7. 其他

原文偏移：[3322, 3335)，按 Python Unicode 字符计数。

> 四、关联交易合同的主要内容

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国著作权法 / 第二十六条；相似度：0.147715；candidate_only。
> 使用他人作品应当同著作权人订立许可使用合同，本法规定可以不经许可的除外。
> 许可使用合同包括下列主要内容：
> （一）许可使用的权利种类；
> （二）许可使用的权利是专有使用权或者非专有使用权；
> （三）许可使用的地域范围、期间；
> （四）付酬标准和办法；
> （五）违约责任；
> （六）双方认为需要约定的其他内容。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 22822, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第七百六十二条；相似度：0.143857；candidate_only。
> 保理合同的内容一般包括业务类型、服务范围、服务期限、基础交易合同情况、应收账款信息、保理融资款或者服务报酬及其支付方式等条款。
> 保理合同应当采用书面形式。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13801, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 8. 争议解决

原文偏移：[3337, 3814)，按 Python Unicode 字符计数。

> （一）预制管桩采购合同主要内容 
> 1、合同主体 
> 买方：新疆天富伟业工程有限责任公司（甲方） 
> 卖方：新疆天富远大建筑产业化有限公司（乙方） 
> 2、合同金额：预计合计8,510.99 万元 
> 3、材料名称：PHC 预制管桩 
> 4、 付款方式： 合同签订后甲方支付总合同价款的10%为预付款，
> 设备材料到现场经项目建设方、 项目施工方、 项目监理方三方验收合
> 格后，到货量达到设备总量的 30%支付至合同价款的 30%，到货量达
> 到设备总量的50%支付至合同价款的50%， 剩余价款按进度进行审批，
> 项目竣工验收完成支付至合同价款的70%；项目竣工结算完成后支付
> 至合同价款的95%； 剩余5%质保金， 质保期为两年无质量问题到期支
> 付（若货款、质保金逾期支付，均不计利息和损失）。 
> 5、索赔：在运行过程中，发生问题包括但不限于产品质量、乙
> 方指导安装错误、 指导说明有误等乙方原因， 给甲方造成损失
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国民法典 / 第五百八十条；相似度：0.276122；candidate_only。
> 当事人一方不履行非金钱债务或者履行非金钱债务不符合约定的，对方可以请求履行，但是有下列情形之一的除外：
> （一）法律上或者事实上不能履行；
> （二）债务的标的不适于强制履行或者履行费用过高；
> （三）债权人在合理期限内未请求履行。
> 有前款规定的除外情形之一，致使不能实现合同目的的，人民法院或者仲裁机构可以根据当事人的请求终止合同权利义务关系，但是不影响违约责任的承担。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13619, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第八百零六条；相似度：0.288213；candidate_only。
> 承包人将建设工程转包、违法分包的，发包人可以解除合同。
> 发包人提供的主要建筑材料、建筑构配件和设备不符合强制性标准或者不履行协助义务，致使承包人无法施工，经催告后在合理期限内仍未履行相应义务的，承包人可以解除合同。
> 合同解除后，已经完成的建设工程质量合格的，发包人应当按照约定支付相应的工程价款；已经完成的建设工程质量不合格的，参照本法第七百九十三条的规定处理。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13845, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第五百八十五条；相似度：0.229469；candidate_only。
> 当事人可以约定一方违约时应当根据违约情况向对方支付一定数额的违约金，也可以约定因违约产生的损失赔偿额的计算方法。
> 约定的违约金低于造成的损失的，人民法院或者仲裁机构可以根据当事人的请求予以增加；约定的违约金过分高于造成的损失的，人民法院或者仲裁机构可以根据当事人的请求予以适当减少。
> 当事人就迟延履行约定违约金的，违约方支付违约金后，还应当履行债务。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13624, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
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

### 9. 争议解决

原文偏移：[3816, 4295)，按 Python Unicode 字符计数。

> （二）光伏支架材料采购合同主要内容 
> 1、合同主体 
> 
> 7 
> 买方：新疆天富伟业工程有限责任公司（甲方） 
> 卖方：新疆天航新能源科技有限公司（乙方） 
> 2、合同金额：预计合计17,193.41 万元 
> 3、材料名称：光伏区支架 
> 4、 付款方式： 合同签订后甲方支付总合同价款的10%为预付款，
> 设备材料到现场经项目建设方、 项目施工方、 项目监理方三方验收合
> 格后，到货量达到设备总量的 30%支付至合同价款的 30%，到货量达
> 到设备总量的50%支付至合同价款的50%， 剩余价款按进度进行审批，
> 项目竣工验收完成支付至合同价款的70%；项目竣工结算完成后支付
> 至合同价款的95%； 剩余5%质保金， 质保期为两年无质量问题到期支
> 付（若货款、质保金逾期支付，均不计利息和损失）。 
> 5、索赔：在运行过程中，发生问题包括但不限于产品质量、乙
> 方指导安装错误、 指导说明有误等乙方原因， 给甲方造成
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国民法典 / 第五百八十条；相似度：0.268166；candidate_only。
> 当事人一方不履行非金钱债务或者履行非金钱债务不符合约定的，对方可以请求履行，但是有下列情形之一的除外：
> （一）法律上或者事实上不能履行；
> （二）债务的标的不适于强制履行或者履行费用过高；
> （三）债权人在合理期限内未请求履行。
> 有前款规定的除外情形之一，致使不能实现合同目的的，人民法院或者仲裁机构可以根据当事人的请求终止合同权利义务关系，但是不影响违约责任的承担。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13619, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第八百零六条；相似度：0.280647；candidate_only。
> 承包人将建设工程转包、违法分包的，发包人可以解除合同。
> 发包人提供的主要建筑材料、建筑构配件和设备不符合强制性标准或者不履行协助义务，致使承包人无法施工，经催告后在合理期限内仍未履行相应义务的，承包人可以解除合同。
> 合同解除后，已经完成的建设工程质量合格的，发包人应当按照约定支付相应的工程价款；已经完成的建设工程质量不合格的，参照本法第七百九十三条的规定处理。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13845, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第五百一十一条；相似度：0.306236；candidate_only。
> 当事人就有关合同内容约定不明确，依据前条规定仍不能确定的，适用下列规定：
> （一）质量要求不明确的，按照强制性国家标准履行；没有强制性国家标准的，按照推荐性国家标准履行；没有推荐性国家标准的，按照行业标准履行；没有国家标准、行业标准的，按照通常标准或者符合合同目的的特定标准履行。
> （二）价款或者报酬不明确的，按照订立合同时履行地的市场价格履行；依法应当执行政府定价或者政府指导价的，依照规定履行。
> （三）履行地点不明确，给付货币的，在接受货币一方所在地履行；交付不动产的，在不动产所在地履行；其他标的
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13550, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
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

### 10. 争议解决

原文偏移：[4297, 4784)，按 Python Unicode 字符计数。

> （三）光伏组件材料采购合同主要内容 
> 1、合同主体 
> 买方：新疆天富伟业工程有限责任公司（甲方） 
> 卖方：新疆天富天耀新能源科技有限公司（乙方） 
> 2、合同金额：预计合计76,651.11 万元 
> 3、材料名称：单晶硅双面双玻光伏组件 
> 4、 付款方式： 合同签订后甲方支付总合同价款的10%为预付款，
> 设备材料到现场经项目建设方、 项目施工方、 项目监理方三方验收合
> 
> 8 
> 格后，到货量达到设备总量的 30%支付至合同价款的 30%，到货量达
> 到设备总量的50%支付至合同价款的50%， 剩余价款按进度进行审批，
> 项目竣工验收完成支付至合同价款的70%；项目竣工结算完成后支付
> 至合同价款的95%； 剩余5%质保金， 质保期为两年无质量问题到期支
> 付（若货款、质保金逾期支付，均不计利息和损失）。 
> 5、索赔：在运行过程中，发生问题包括但不限于产品质量、乙
> 方指导安装错误、 指导说明有误等乙方原
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国民法典 / 第八百零六条；相似度：0.293789；candidate_only。
> 承包人将建设工程转包、违法分包的，发包人可以解除合同。
> 发包人提供的主要建筑材料、建筑构配件和设备不符合强制性标准或者不履行协助义务，致使承包人无法施工，经催告后在合理期限内仍未履行相应义务的，承包人可以解除合同。
> 合同解除后，已经完成的建设工程质量合格的，发包人应当按照约定支付相应的工程价款；已经完成的建设工程质量不合格的，参照本法第七百九十三条的规定处理。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13845, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第五百八十条；相似度：0.27352；candidate_only。
> 当事人一方不履行非金钱债务或者履行非金钱债务不符合约定的，对方可以请求履行，但是有下列情形之一的除外：
> （一）法律上或者事实上不能履行；
> （二）债务的标的不适于强制履行或者履行费用过高；
> （三）债权人在合理期限内未请求履行。
> 有前款规定的除外情形之一，致使不能实现合同目的的，人民法院或者仲裁机构可以根据当事人的请求终止合同权利义务关系，但是不影响违约责任的承担。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13619, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第五百一十一条；相似度：0.30875；candidate_only。
> 当事人就有关合同内容约定不明确，依据前条规定仍不能确定的，适用下列规定：
> （一）质量要求不明确的，按照强制性国家标准履行；没有强制性国家标准的，按照推荐性国家标准履行；没有推荐性国家标准的，按照行业标准履行；没有国家标准、行业标准的，按照通常标准或者符合合同目的的特定标准履行。
> （二）价款或者报酬不明确的，按照订立合同时履行地的市场价格履行；依法应当执行政府定价或者政府指导价的，依照规定履行。
> （三）履行地点不明确，给付货币的，在接受货币一方所在地履行；交付不动产的，在不动产所在地履行；其他标的
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13550, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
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

### 11. 其他

原文偏移：[4786, 4933)，按 Python Unicode 字符计数。

> 五、本次交易的目的和对公司的影响 
> 本次关联交易是对光伏设备相关材料进行采购， 三家供应商材料
> 均为本地生产，运距短，损耗率低，服务售后有保障，交易价格公平
> 合理， 不存在损害公司利益的情形， 未来光伏项目建成有助于优化公
> 司能源结构， 实现能源结构的绿色转型，为公司可持续发展带来积极
> 影响。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国公司法 / 第一百六十二条；相似度：0.242091；candidate_only。
> 公司不得收购本公司股份。但是，有下列情形之一的除外：
> （一）减少公司注册资本；
> （二）与持有本公司股份的其他公司合并；
> （三）将股份用于员工持股计划或者股权激励；
> （四）股东因对股东会作出的公司合并、分立决议持异议，要求公司收购其股份；
> （五）将股份用于转换公司发行的可转换为股票的公司债券；
> （六）上市公司为维护公司价值及股东权益所必需。
> 公司因前款第一项、第二项规定的情形收购本公司股份的，应当经股东会决议；公司因前款第三项、第五项、第六项规定的情形收购本公司股份的，可以按照公司章程或者股东会的
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2956, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第一百八十九条；相似度：0.240056；candidate_only。
> 董事、高级管理人员有前条规定的情形的，有限责任公司的股东、股份有限公司连续一百八十日以上单独或者合计持有公司百分之一以上股份的股东，可以书面请求监事会向人民法院提起诉讼；监事有前条规定的情形的，前述股东可以书面请求董事会向人民法院提起诉讼。
> 监事会或者董事会收到前款规定的股东书面请求后拒绝提起诉讼，或者自收到请求之日起三十日内未提起诉讼，或者情况紧急、不立即提起诉讼将会使公司利益受到难以弥补的损害的，前款规定的股东有权为公司利益以自己的名义直接向人民法院提起诉讼。
> 他人侵犯公司合法权益，给公司造
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2983, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第一百八十条；相似度：0.23981；candidate_only。
> 董事、监事、高级管理人员对公司负有忠实义务，应当采取措施避免自身利益与公司利益冲突，不得利用职权牟取不正当利益。
> 董事、监事、高级管理人员对公司负有勤勉义务，执行职务应当为公司的最大利益尽到管理者通常应有的合理注意。
> 公司的控股股东、实际控制人不担任公司董事但实际执行公司事务的，适用前两款规定。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2974, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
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

### 12. 其他

原文偏移：[4935, 4950)，按 Python Unicode 字符计数。

> 六、关联交易应当履行的审议程序

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国民法典 / 第一百三十一条；相似度：0.173683；candidate_only。
> 民事主体行使权利时，应当履行法律规定的和当事人约定的义务。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13170, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国企业破产法 / 第二十五条；相似度：0.166905；candidate_only。
> 管理人履行下列职责：
> （一）接管债务人的财产、印章和账簿、文书等资料；
> （二）调查债务人财产状况，制作财产状况报告；
> （三）决定债务人的内部管理事务；
> （四）决定债务人的日常开支和其他必要开支；
> （五）在第一次债权人会议召开之前，决定继续或者停止债务人的营业；
> （六）管理和处分债务人的财产；
> （七）代表债务人参加诉讼、仲裁或者其他法律程序；
> （八）提议召开债权人会议；
> （九）人民法院认为管理人应当履行的其他职责。
> 本法对管理人的职责另有规定的，适用其规定。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 1425, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 13. 其他

原文偏移：[4952, 5183)，按 Python Unicode 字符计数。

> （一）独立董事专门会议审议情况 
> 本次关联交易事项已经公司 2024 年第五次独立董事专门会议以
> 3 票同意、0 票反对、0 票弃权审议通过。独立董事专门会议成员认
> 为： 本次公司控股子公司新疆天富伟业工程有限责任公司向中标关联
> 方采购光伏设备相关材料，预计采购总额不超过 10.24 亿元。关联交
> 易价格通过邀标和竞争性谈判相结合的方式确定， 遵循了公平、 公开、
> 公正的原则， 没有损害股东及广大投资者利益的情况。 我们同意将此
> 
> 9 
> 议案提交董事会审议。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国公司法 / 第一百六十三条；相似度：0.288152；candidate_only。
> 公司不得为他人取得本公司或者其母公司的股份提供赠与、借款、担保以及其他财务资助，公司实施员工持股计划的除外。
> 为公司利益，经股东会决议，或者董事会按照公司章程或者股东会的授权作出决议，公司可以为他人取得本公司或者其母公司的股份提供财务资助，但财务资助的累计总额不得超过已发行股本总额的百分之十。董事会作出决议应当经全体董事的三分之二以上通过。
> 违反前两款规定，给公司造成损失的，负有责任的董事、监事、高级管理人员应当承担赔偿责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2957, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第一百六十二条；相似度：0.287219；candidate_only。
> 公司不得收购本公司股份。但是，有下列情形之一的除外：
> （一）减少公司注册资本；
> （二）与持有本公司股份的其他公司合并；
> （三）将股份用于员工持股计划或者股权激励；
> （四）股东因对股东会作出的公司合并、分立决议持异议，要求公司收购其股份；
> （五）将股份用于转换公司发行的可转换为股票的公司债券；
> （六）上市公司为维护公司价值及股东权益所必需。
> 公司因前款第一项、第二项规定的情形收购本公司股份的，应当经股东会决议；公司因前款第三项、第五项、第六项规定的情形收购本公司股份的，可以按照公司章程或者股东会的
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2956, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第一百一十条；相似度：0.286081；candidate_only。
> 股东有权查阅、复制公司章程、股东名册、股东会会议记录、董事会会议决议、监事会会议决议、财务会计报告，对公司的经营提出建议或者质询。
> 连续一百八十日以上单独或者合计持有公司百分之三以上股份的股东要求查阅公司的会计账簿、会计凭证的，适用本法第五十七条第二款、第三款、第四款的规定。公司章程对持股比例有较低规定的，从其规定。
> 股东要求查阅、复制公司全资子公司相关材料的，适用前两款的规定。
> 上市公司股东查阅、复制相关材料的，应当遵守《中华人民共和国证券法》等法律、行政法规的规定。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2904, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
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

### 14. 付款

原文偏移：[5185, 5650)，按 Python Unicode 字符计数。

> （二）董事会审议情况 
> 本次关联交易已经公司第八届董事会第二次会议以 7 票同意、0
> 票反对、0 票弃权通过， 关联董事刘伟先生、 张高峰先生均回避表决。
> 此项议案尚需提交公司股东大会审议通过后方可实施。 
> 1、董事会意见 
> 同意公司控股子公司新疆天富伟业工程有限责任公司分别与三
> 家中标关联方新疆天富远大建筑产业化有限公司、 新疆天航新能源科
> 技有限公司和新疆天富天耀新能源科技有限公司签署《采购合同》，
> 采购光伏预制管桩、 光伏支架材料和光伏组件材料等， 预计总额不超
> 过 10.24 亿元。 
> 2、独立董事意见 
> 公司独立董事认为： 本次公司控股子公司新疆天富伟业工程有限
> 责任公司与中标关联方分别签署 《采购合同》 ， 是公司项目建设正常
> 生产经营所需， 符合交易双方业务发展需求， 不会影响公司的独立性；
> 交易定价结算办法是以邀标和竞争性谈判相结合的方式， 体现 “公平、
> 公正、公开”的原
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国公司法 / 第五十九条；相似度：0.295514；candidate_only。
> 股东会行使下列职权：
> （一）选举和更换董事、监事，决定有关董事、监事的报酬事项；
> （二）审议批准董事会的报告；
> （三）审议批准监事会的报告；
> （四）审议批准公司的利润分配方案和弥补亏损方案；
> （五）对公司增加或者减少注册资本作出决议；
> （六）对发行公司债券作出决议；
> （七）对公司合并、分立、解散、清算或者变更公司形式作出决议；
> （八）修改公司章程；
> （九）公司章程规定的其他职权。
> 股东会可以授权董事会对发行公司债券作出决议。
> 对本条第一款所列事项股东以书面形式一致表示同意的，可以不召开股东会会议
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2853, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第二百三十六条；相似度：0.354523；candidate_only。
> 清算组在清理公司财产、编制资产负债表和财产清单后，应当制订清算方案，并报股东会或者人民法院确认。
> 公司财产在分别支付清算费用、职工的工资、社会保险费用和法定补偿金，缴纳所欠税款，清偿公司债务后的剩余财产，有限责任公司按照股东的出资比例分配，股份有限公司按照股东持有的股份比例分配。
> 清算期间，公司存续，但不得开展与清算无关的经营活动。公司财产在未依照前款规定清偿前，不得分配给股东。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 3030, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第十七条；相似度：0.316078；candidate_only。
> 公司职工依照《中华人民共和国工会法》组织工会，开展工会活动，维护职工合法权益。公司应当为本公司工会提供必要的活动条件。公司工会代表职工就职工的劳动报酬、工作时间、休息休假、劳动安全卫生和保险福利等事项依法与公司签订集体合同。
> 公司依照宪法和有关法律的规定，建立健全以职工代表大会为基本形式的民主管理制度，通过职工代表大会或者其他形式，实行民主管理。
> 公司研究决定改制、解散、申请破产以及经营方面的重大问题、制定重要的规章制度时，应当听取公司工会的意见，并通过职工代表大会或者其他形式听取职工的意见和建
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2811, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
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

### 15. 其他

原文偏移：[5652, 5884)，按 Python Unicode 字符计数。

> （三）监事会审议情况 
> 本次关联交易已经公司第八届监事会第二次会议以 3 票同意、0
> 票反对、0 票弃权通过。此项议案尚需提交公司股东大会审议通过后
> 方可实施。 
> 公司监事会意见如下： 同意公司控股子公司新疆天富伟业工程有
> 限责任公司分别与三家 中标关联方新疆天富远大建筑产业化有限公
> 
> 10 
> 司、 新疆天航新能源科技有限公司和新疆天富天耀新能源科技有限公
> 司签署《采购合同》，采购光伏预制管桩、光伏支架材料和光伏组件
> 材料等，预计总额不超过 10.24 亿元。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国公司法 / 第一百三十条；相似度：0.312003；candidate_only。
> 股份有限公司设监事会，本法第一百二十一条第一款、第一百三十三条另有规定的除外。
> 监事会成员为三人以上。监事会成员应当包括股东代表和适当比例的公司职工代表，其中职工代表的比例不得低于三分之一，具体比例由公司章程规定。监事会中的职工代表由公司职工通过职工代表大会、职工大会或者其他形式民主选举产生。
> 监事会设主席一人，可以设副主席。监事会主席和副主席由全体监事过半数选举产生。监事会主席召集和主持监事会会议；监事会主席不能履行职务或者不履行职务的，由监事会副主席召集和主持监事会会议；监事会副主席不能履行
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2924, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第一百八十九条；相似度：0.296818；candidate_only。
> 董事、高级管理人员有前条规定的情形的，有限责任公司的股东、股份有限公司连续一百八十日以上单独或者合计持有公司百分之一以上股份的股东，可以书面请求监事会向人民法院提起诉讼；监事有前条规定的情形的，前述股东可以书面请求董事会向人民法院提起诉讼。
> 监事会或者董事会收到前款规定的股东书面请求后拒绝提起诉讼，或者自收到请求之日起三十日内未提起诉讼，或者情况紧急、不立即提起诉讼将会使公司利益受到难以弥补的损害的，前款规定的股东有权为公司利益以自己的名义直接向人民法院提起诉讼。
> 他人侵犯公司合法权益，给公司造
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2983, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第七十六条；相似度：0.292739；candidate_only。
> 有限责任公司设监事会，本法第六十九条、第八十三条另有规定的除外。
> 监事会成员为三人以上。监事会成员应当包括股东代表和适当比例的公司职工代表，其中职工代表的比例不得低于三分之一，具体比例由公司章程规定。监事会中的职工代表由公司职工通过职工代表大会、职工大会或者其他形式民主选举产生。
> 监事会设主席一人，由全体监事过半数选举产生。监事会主席召集和主持监事会会议；监事会主席不能履行职务或者不履行职务的，由过半数的监事共同推举一名监事召集和主持监事会会议。
> 董事、高级管理人员不得兼任监事。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2870, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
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

### 16. 付款

原文偏移：[5886, 6324)，按 Python Unicode 字符计数。

> 七、保荐机构核查意见 
> 经核查， 保荐机构认为： 天富能源控股子公司天富伟业与关联方
> 天富远大、 天航新能源和天耀新能源签署 《采购合同》 暨关联交易事
> 项已经公司第八届董事会第二会议、 第八届监事会第二次会议审议通
> 过， 并经独立董事专门会议审议通过且独立董事发表了同意的独立意
> 见。 上述关联交易事项履行了必要的内部审批程序， 关联董事回避了
> 表决，尚需提交公司股东大会审议，符合有关法律、法规的规定。本
> 次关联交易定价系公司通过邀标和竞争性谈判确定， 以市场价格为参
> 照， 与关联方就采购价款达成一致， 采购合同条款符合一般商业惯例。
> 同时，经多轮询价和比对，上述三家关联方的技术、商务条件、售后
> 服务和承诺等也更具保障。相关决议程序符合《公司法》 《上海证券
> 交易所股票上市规则》《上海证券交易所上市公司自律监管指引第1
> 号——规范运作》 《上海证券交易所上市公司自律监管指引第5 号—
> —交
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国公司法 / 第一百零四条；相似度：0.252435；candidate_only。
> 公司成立大会行使下列职权：
> （一）审议发起人关于公司筹办情况的报告；
> （二）通过公司章程；
> （三）选举董事、监事；
> （四）对公司的设立费用进行审核；
> （五）对发起人非货币财产出资的作价进行审核；
> （六）发生不可抗力或者经营条件发生重大变化直接影响公司设立的，可以作出不设立公司的决议。
> 成立大会对前款所列事项作出决议，应当经出席会议的认股人所持表决权过半数通过。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2898, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第五十九条；相似度：0.289407；candidate_only。
> 股东会行使下列职权：
> （一）选举和更换董事、监事，决定有关董事、监事的报酬事项；
> （二）审议批准董事会的报告；
> （三）审议批准监事会的报告；
> （四）审议批准公司的利润分配方案和弥补亏损方案；
> （五）对公司增加或者减少注册资本作出决议；
> （六）对发行公司债券作出决议；
> （七）对公司合并、分立、解散、清算或者变更公司形式作出决议；
> （八）修改公司章程；
> （九）公司章程规定的其他职权。
> 股东会可以授权董事会对发行公司债券作出决议。
> 对本条第一款所列事项股东以书面形式一致表示同意的，可以不召开股东会会议
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2853, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第十七条；相似度：0.304943；candidate_only。
> 公司职工依照《中华人民共和国工会法》组织工会，开展工会活动，维护职工合法权益。公司应当为本公司工会提供必要的活动条件。公司工会代表职工就职工的劳动报酬、工作时间、休息休假、劳动安全卫生和保险福利等事项依法与公司签订集体合同。
> 公司依照宪法和有关法律的规定，建立健全以职工代表大会为基本形式的民主管理制度，通过职工代表大会或者其他形式，实行民主管理。
> 公司研究决定改制、解散、申请破产以及经营方面的重大问题、制定重要的规章制度时，应当听取公司工会的意见，并通过职工代表大会或者其他形式听取职工的意见和建
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2811, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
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

### 17. 其他

原文偏移：[6326, 6516)，按 Python Unicode 字符计数。

> 八、备查文件目录 
> 1、公司第八届董事会第二次会议决议及独立董事意见； 
> 2、公司第八届监事会第二次会议决议； 
> 3、保荐机构出具的《恒泰长财证券有限责任公司关于新疆天富
> 能源股份有限公司关联交易的核查意见》； 
> 4、中标通知书。 
> 特此公告。 
> 
> 11 
>  
>  
> 新疆天富能源股份有限公司董事会 
>                           2024 年 6 月 5 日

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后仍仅为候选依据，未确认适用。

判定口径依据：已检查，未命中规则信号（src/agents/compliance_checker.py::evaluate_rules）
依据法条：以下均为检索候选，需核对适用性；时效性同样未经核验（见「检索边界」）。

- 中华人民共和国公司法 / 第一百二十三条；相似度：0.25026；candidate_only。
> 董事会每年度至少召开两次会议，每次会议应当于会议召开十日前通知全体董事和监事。
> 代表十分之一以上表决权的股东、三分之一以上董事或者监事会，可以提议召开临时董事会会议。董事长应当自接到提议后十日内，召集和主持董事会会议。
> 董事会召开临时会议，可以另定召集董事会的通知方式和通知时限。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 2917, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第二百二十四条；相似度：0.215636；candidate_only。
> 公司减少注册资本，应当编制资产负债表及财产清单。
> 公司应当自股东会作出减少注册资本决议之日起十日内通知债权人，并于三十日内在报纸上或者国家企业信用信息公示系统公告。债权人自接到通知之日起三十日内，未接到通知的自公告之日起四十五日内，有权要求公司清偿债务或者提供相应的担保。
> 公司减少注册资本，应当按照股东出资或者持有股份的比例相应减少出资额或者股份，法律另有规定、有限责任公司全体股东另有约定或者股份有限公司章程另有规定的除外。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 3018, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国公司法 / 第二百一十一条；相似度：0.157203；candidate_only。
> 公司违反本法规定向股东分配利润的，股东应当将违反规定分配的利润退还公司；给公司造成损失的，股东及负有责任的董事、监事、高级管理人员应当承担赔偿责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 3005, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}


## 场景判定与审查政策

- 判定场景：采购（判定方法：text_evidence_v1，置信度：0.42）
- 判定依据：正文证据支持「采购」场景（得分 4.0，区分度 0.38）。
- 证据：正文主题词「采购」（权重 1.0）；正文主题词「招标」（权重 1.0）；正文主题词「询价」（权重 1.0）；正文主题词「比选」（权重 1.0）
- 审查侧重：重点核对交付验收、结算与发票、供货质量异议期、逾期交付违约金比例与上限。
- 提示词侧重：复核视角为采购人：交付与验收标准、结算与发票、供应商违约责任是否对采购人过轻。
- 政策依据：《民法典》合同编买卖合同章与《招标投标法》；采购场景的核心风险在验收结算与供货违约。
- 本场景重点检查项：R-OLD-CONTRACT-LAW、R-DAILY-PENALTY、R-TEMPLATE-BLANK、R-ABSOLUTE-EXEMPTION；本次命中其中：无
- 重点检查项说明：场景只标注复核侧重，不改变检查项本身；五条检查项对所有合同都会执行，命中与否与风险分不随场景改变。
- 场景补充检索：招标投标、采购合同；补充候选 44 条（不计入上方检索计数，不进入法条清单）
场景只选择审查政策（检索范围/规则侧重/提示词侧重），不替代合规判断；场景未确定时不省略规则校验与报告。
## 运行记录

阶段：supervisor → clause_extractor → compliance_checker → aggregate → report_generator → finalize

耗时明细（秒，perf_counter）：[{'stage': 'clause_extractor', 'started_at_utc': '2026-11-19T12:43:05.523886+00:00', 'elapsed_seconds': 0.00562, 'attempts': 1}, {'stage': 'compliance_checker', 'started_at_utc': '2026-11-19T12:43:05.530920+00:00', 'elapsed_seconds': 8.321757, 'attempts': 1}, {'stage': 'report_generator', 'started_at_utc': '2026-11-19T12:43:13.863050+00:00', 'elapsed_seconds': 0.001472, 'attempts': 1}]


## 服务层候选筛选

保留 45 条次商务法律主题候选；剔除 3 条次其他法律主题候选。原始 W2 结果完整保留于 rule_result；本筛选不代表已确认法律适用。

## LLM辅助复核

真实离线规则版

实际响应模型：未调用或无有效响应；本次尝试/通过证据校验的建议响应：0/0。
输入/输出/合计token：未知 / 未知 / 未知（仅供应商实际返回；未知不估算）。

LLM输出仅为建议，待人工确认；不是法律事实、违法认定或已确认适用的法条。

已选择规则模式；未读取专用key，也未发送LLM请求。
