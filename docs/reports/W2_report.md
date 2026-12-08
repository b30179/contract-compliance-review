# W2 真实 Agent 实现报告

<!-- w14-retained-ref: data/raw/_sources.md -->

日期：2026-10-21（Asia/Shanghai）。当前为规则实现，未接 LLM。

验收数据：中文完整公开商务模板58份，英文补充510份；实际法规索引23,039条；99项测试全部通过；采购、劳务服务、商业办公租赁三份完整模板均真实CLI退出0并生成报告。
界面重制已停止；未修改src/ui，未提前实现W3–W5业务接口、OCR、认证、版本或提醒。

## 1. 三个 Agent 的实现方案

ClauseExtractor采用原文结构规则：优先第X条（含真实断行条号），其次中文/阿拉伯编号，最后段落或句子。条款保留类型、完整原文、Unicode左闭右开偏移和结构confidence；不复制CUAD已有标注。分类采用9种中文关键词标签，未训练模型，也不宣称覆盖CUAD全部41类。confidence只是固定结构启发值，不是经评估概率。
对全部58份中文来源的独立覆盖核验见[extraction_final_audit.json](evidence/W2/extraction_final_audit.json)，实际962段，每个span精确切回全文、无重叠、覆盖全部非空白字符；没有补写条款。
ComplianceChecker对每条本次抽取条款执行真实ChromaDB检索，再按公开规则给人工复核优先级；ReportGenerator只在校验和汇聚之后生成Markdown，逐条给出类型、片段、偏移、风险信号、候选法条及意见。

|规则|权重/级别|含义与限制|
|---|---|---|
|R-OLD-CONTRACT-LAW|50/中|出现旧《合同法》名称，需结合签订/履行年代核对，不自动宣布合同无效|
|R-ABSOLUTE-EXEMPTION|80/高|绝对免责措辞，需核对责任范围和格式条款性质；局部否定保护不等于完整语义理解|
|R-UNILATERAL-DISCRETION|50/中|单方最终解释或随时任意解除/变更，需人工审查条件与救济|
|R-DAILY-PENALTY|50/中|明示每日违约金比例>0.1%触发工程关注；该阈值不是法定上限，保存原数值与单位换算|
|R-TEMPLATE-BLANK|20/低|明确字段后仍有横线/方框，提醒填写真实信息；模板空白本身不是已发生交易风险|

风险指数=max(命中规则权重)，无命中null；范围量尺和公式写入risk_score_scale，不读取或混用CCL上游0–4评分。未命中标未判定，不人为给低风险；无匹配法条保持空候选。

真实图：Supervisor → ClauseExtractor → ComplianceChecker → aggregate → ReportGenerator → finalize。依赖阶段顺序执行；节点各写独立结果，events/errors/timings使用列表追加reducer。抽取失败跳过合规，节点异常进入故障报告，报告节点自身失败由独立finalize兜底；CLI非零退出。W1三节点并行offline_stub仍通过兼容测试。
TXT保留原始Unicode换行，DOCX按正文段落/表格顺序读取，PDF仅读文字层；空/扫描PDF明确失败。页眉页脚、文本框、嵌套表格和PDF阅读顺序限制在input_warnings中说明，不提前做OCR。

## 2. RAG 索引详情

输入30,523条；实际入库23,039条，排除7,484条。门禁只接受china-law-mcp来源，要求raw_fields.status与law_metadata.status都为现行有效且一致，publish_date/effective_date/version_date均可解析且不晚于2026-10-21。

|排除原因|条数|
|---|---:|
|future_date:effective_date|451|
|noncurrent_status:历史版本|1,198|
|noncurrent_status:已废止|1,003|
|noncurrent_status:已被修改|505|
|unknown_validity_or_unsupported_source|4,327|

原23,490条现行有效记录中，451条所属法规尚未生效，因此只按状态过滤会出错；CCL 4,327条缺时效信息，未自动继承同文来源状态。所有原状态、日期与排除ID保留。110部法律的首次生效日期早于版本日期，不能把首次生效日期当作修订生效证明。该筛选是上游快照门禁，未联网认证审查日法律时效。
2048维HashingVectorizer字符2–4gram、L2归一化、cosine距离，显式传embeddings且embedding_function=None，不下载默认模型、不调用API。默认top-k=3，先取最多12条近邻，再要求相似度≥0.12且真实2gram交集≥3；不足不回填。候选均candidate_only，完整保存实际原文、来源、嵌套状态/日期、条号、相似度和索引指纹；不代表已确认适用。
source SHA256：`2c4dd286ceddace1c79bc3c7660f3b4e4b674cedc719ad333b92cf7e37c465bc`；指纹：`a9f5adde212803781d9e4e7b99a28aa655298c7b24d74940a2d6a520c5c03685`。
索引目录：`data\indexes\laws-chroma\snapshot-a9f5adde212803781d9e4e7b`。完整排除明细在该目录manifest.json。
CLI原始构建输出：[rag_build_recovered.stdout.txt](evidence/W2/rag_build_recovered.stdout.txt)；计时：[rag_build_recovered.run.json](evidence/W2/rag_build_recovered.run.json)。
[Chroma官方持久化客户端文档](https://docs.trychroma.com/reference/python/client)、[显式向量文档](https://docs.trychroma.com/docs/embeddings/embedding-functions)和[LangGraph状态/依赖文档](https://docs.langchain.com/oss/python/langgraph/graph-api)用于接口复核；实际安装版本固定在requirements.txt。

本机修复记录：首次全量构建返回正常count，但独立CLI重开失败：

~~~~text
InternalError: Error executing plan: Error sending backfill request to compactor: Error constructing hnsw segment reader: Error creating hnsw segment reader: Error loading hnsw index
~~~~

旧目录仅SQLite与index_metadata.pickle，未生成完整HNSW bin；8.3短路径不可用。在本机，项目cwd下ASCII相对native路径使1,205条2048维记录成功跨独立进程落盘/重开/query。据此修复storage_policy并隔离旧指纹；不改系统设置、不建项目外映射、不删除旧证据。现在构建后核验真实query与HNSW文件，回归包含超过1000同步阈值的跨进程测试。这项结论来自本机复现，不推断所有平台或Chroma版本都会出现相同故障。
旧构建和首次端到端失败见[rag_build.run.json](evidence/W2/rag_build.run.json)、[e2e_runs_initial_failure.json](evidence/W2/e2e_runs_initial_failure.json)，不能把这次失败算作成功实跑。

## 3. 三份真实合同端到端实跑

输入均是官方完整公开商务模板，不填当事人/金额/日期，不添加预设风险，不用mock。输入全文及来源哈希清单：[e2e_inputs.json](evidence/W2/e2e_inputs.json)；每份输出JSON含完整候选法条与诊断。

|合同|字数|抽取/校验条款|规则指数|候选条次|进程/链路秒|
|---|---:|---:|---:|---:|---:|
|北京市预拌混凝土矿物掺合料采购合同|5840|13|null|39|11.978885 / 3.615713|
|北京市建筑垃圾收集运输、处置服务合同（BF—2020—2724）|4195|14|null|39|9.684947 / 3.317536|
|北京市商业办公房屋租赁合同|6652|17|null|50|12.315283 / 3.850281|

### 3.1 北京市预拌混凝土矿物掺合料采购合同

命令：

~~~~powershell
D:\ZM\基于多Agent协作的合同合规审查系统\.venv\Scripts\python.exe -B -m src.agents.supervisor --input data/raw/chinese_contracts/beijing-market-contracts/texts/t20221017_2837494.txt --review-date 2026-10-21 --output-dir docs\reports\evidence\W2\e2e
~~~~

exit=0；完整stdout如下（未删减条款结果）：

~~~~text
{"mode": "rule_based", "contract_id": "beijing-market-contracts-t20221017_2837494", "status": "success", "elapsed_seconds": 3.615713, "json_path": "D:\\ZM\\基于多Agent协作的合同合规审查系统\\docs\\reports\\evidence\\W2\\e2e\\beijing-market-contracts-t20221017_2837494-20261021T104132187814Z.json", "markdown_path": "D:\\ZM\\基于多Agent协作的合同合规审查系统\\docs\\reports\\evidence\\W2\\e2e\\beijing-market-contracts-t20221017_2837494-20261021T104132187814Z.md"}
# 合同规则审查报告

当前为规则实现，未接 LLM。

- 合同：北京市预拌混凝土矿物掺合料采购合同
- 标识：beijing-market-contracts-t20221017_2837494
- 类型：采购
- 审查日期：2026-10-21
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
指数是命中规则固定优先级权重的最大值；不是违法概率，也不是 CCL 的 0–4 上游评分。

本次规则未检出风险信号，不代表合同没有风险或审查通过，仍需人工审查。

## 检索边界

候选法条仅表示词法相似，均为 candidate_only，未经适用性确认；相似度不是法律效力或风险概率。
法规状态和日期来自本地来源快照；筛选结果不等于已联网核验审查日全部现行法律。
检索配置：{'indexed_count': 23039, 'as_of': '2026-10-21', 'top_k': 3, 'queried_clause_count': 13, 'candidate_count': 39, 'unique_candidate_count': 27, 'source_sha256': '2c4dd286ceddace1c79bc3c7660f3b4e4b674cedc719ad333b92cf7e37c465bc', 'source_fingerprint': 'a9f5adde212803781d9e4e7b99a28aa655298c7b24d74940a2d6a520c5c03685', 'index_directory': 'D:\\ZM\\基于多Agent协作的合同合规审查系统\\data\\indexes\\laws-chroma\\snapshot-a9f5adde212803781d9e4e7b', 'vector_config': {'alternate_sign': False, 'analyzer': 'char', 'dtype': 'float32', 'kind': 'HashingVectorizer', 'lowercase': True, 'n_features': 2048, 'ngram_range': [2, 4], 'norm': 'l2'}, 'filter_policy': 'sqlite-current-three-dates-v1', 'storage_policy': 'project-cwd-ascii-relative-v1', 'similarity_threshold': 0.12, 'min_bigram_overlap': 3, 'validity_scope': '上游快照状态与日期筛选；未联网认证审查日法律时效。'}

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

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国专属经济区和大陆架法 / 第十二条；相似度：0.309593；candidate_only。
> 中华人民共和国在行使勘查、开发、养护和管理专属经济区的生物资源的主权权利时，为确保中华人民共和国的法律、法规得到遵守，可以采取登临、检查、逮捕、扣留和进行司法程序等必要的措施。
> 中华人民共和国对在专属经济区和大陆架违反中华人民共和国法律、法规的行为，有权采取必要措施、依法追究法律责任，并可以行使紧追权。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 94, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国生态环境法典 / 第一千二百一十一条；相似度：0.309285；candidate_only。
> 违反本法规定，违反国土空间规划，在禁止开垦的范围内从事土地开发利用活动，或者未经批准，擅自改变土地或者海域用途的，由自然资源、林业草原等部门按照职责分工，依照《中华人民共和国土地管理法》、《中华人民共和国海域使用管理法》、《中华人民共和国水法》等法律法规的规定予以处罚。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 19418, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国湿地保护法 / 第二条；相似度：0.306584；candidate_only。
> 在中华人民共和国领域及管辖的其他海域内从事湿地保护、利用、修复及相关管理活动，适用本法。
> 本法所称湿地，是指具有显著生态功能的自然或者人工的、常年或者季节性积水地带、水域，包括低潮时水深不超过六米的海域，但是水田以及用于养殖的人工的水域和滩涂除外。国家对湿地实行分级管理及名录制度。
> 江河、湖泊、海域等的湿地保护、利用及相关管理活动还应当适用《中华人民共和国水法》、《中华人民共和国防洪法》、《中华人民共和国水污染防治法》、《中华人民共和国海洋环境保护法》、《中华人民共和国长江保护法》、《中华人民共
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 17496, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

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

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国海警法 / 第十二条；相似度：0.327259；candidate_only。
> 海警机构依法履行下列职责：
> （一）在我国管辖海域开展巡航、警戒，值守重点岛礁，管护海上界线，预防、制止、排除危害国家主权、安全和海洋权益的行为；
> （二）对海上重要目标和重大活动实施安全保卫，采取必要措施保护重点岛礁以及专属经济区和大陆架的人工岛屿、设施和结构安全；
> （三）实施海上治安管理，查处海上违反治安管理、入境出境管理的行为，防范和处置海上恐怖活动，维护海上治安秩序；
> （四）对海上有走私嫌疑的运输工具或者货物、物品、人员进行检查，查处海上走私违法行为；
> （五）在职责范围内对海域使用、海岛保护
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 16934, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国种子法 / 第九十条；相似度：0.326174；candidate_only。
> 本法下列用语的含义是：
> （一）种质资源是指选育植物新品种的基础材料，包括各种植物的栽培种、野生种的繁殖材料以及利用上述繁殖材料人工创造的各种植物的遗传材料。
> （二）品种是指经过人工选育或者发现并经过改良，形态特征和生物学特性一致，遗传性状相对稳定的植物群体。
> （三）主要农作物是指稻、小麦、玉米、棉花、大豆。
> （四）主要林木由国务院林业草原主管部门确定并公布；省、自治区、直辖市人民政府林业草原主管部门可以在国务院林业草原主管部门确定的主要林木之外确定其他八种以下的主要林木。
> （五）林木良种是指通过
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 21037, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国生态环境法典 / 第一千一百一十九条；相似度：0.324098；candidate_only。
> 违反本法规定，有下列情形之一的，由生态环境主管部门没收燃用高污染燃料的设施、燃煤供热锅炉并组织拆除，处二万元以上二十万元以下的罚款：
> （一）在禁燃区内新建、扩建燃用高污染燃料的设施；
> （二）在禁燃区内未停止燃用高污染燃料；
> （三）在城市集中供热管网覆盖地区新建、扩建分散燃煤供热锅炉；
> （四）未在要求期限内拆除已建成的不能达标排放的燃煤供热锅炉。
> 违反本法规定，生产、进口、销售不符合规定标准或者要求的锅炉的，由市场监督管理部门责令改正，没收违法所得，并处二万元以上二十万元以下的罚款；使用不符合规定
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 19328, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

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

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国国旗法 / 第二十四条；相似度：0.387512；candidate_only。
> 本法自1990年10月1日起施行。
> 附：
> 国旗制法说明
> （1949年9月28日中国人民政治协商会议第一届全体会议主席团公布）
> 国旗的形状、颜色两面相同，旗上五星两面相对。为便利计，本件仅以旗杆在左之一面为说明之标准。对于旗杆在右之一面，凡本件所称左均应改右，所称右均应改左。
> （一）旗面为红色，长方形，其长与高为三与二之比，旗面左上方缀黄色五角星五颗。一星较大，其外接圆直径为旗高十分之三，居左；四星较小，其外接圆直径为旗高十分之一，环拱于大星之右。旗杆套为白色。
> （二）五星之位置与画法如下：
> 甲、
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 7825, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国种子法 / 第九十条；相似度：0.366025；candidate_only。
> 本法下列用语的含义是：
> （一）种质资源是指选育植物新品种的基础材料，包括各种植物的栽培种、野生种的繁殖材料以及利用上述繁殖材料人工创造的各种植物的遗传材料。
> （二）品种是指经过人工选育或者发现并经过改良，形态特征和生物学特性一致，遗传性状相对稳定的植物群体。
> （三）主要农作物是指稻、小麦、玉米、棉花、大豆。
> （四）主要林木由国务院林业草原主管部门确定并公布；省、自治区、直辖市人民政府林业草原主管部门可以在国务院林业草原主管部门确定的主要林木之外确定其他八种以下的主要林木。
> （五）林木良种是指通过
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 21037, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国生物安全法 / 第八十五条；相似度：0.364646；candidate_only。
> 本法下列术语的含义：
> （一）生物因子，是指动物、植物、微生物、生物毒素及其他生物活性物质。
> （二）重大新发突发传染病，是指我国境内首次出现或者已经宣布消灭再次发生，或者突然发生，造成或者可能造成公众健康和生命安全严重损害，引起社会恐慌，影响社会稳定的传染病。
> （三）重大新发突发动物疫情，是指我国境内首次发生或者已经宣布消灭的动物疫病再次发生，或者发病率、死亡率较高的潜伏动物疫病突然发生并迅速传播，给养殖业生产安全造成严重威胁、危害，以及可能对公众健康和生命安全造成危害的情形。
> （四）重大新发突发
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 19534, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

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

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国国旗法 / 第二十四条；相似度：0.350551；candidate_only。
> 本法自1990年10月1日起施行。
> 附：
> 国旗制法说明
> （1949年9月28日中国人民政治协商会议第一届全体会议主席团公布）
> 国旗的形状、颜色两面相同，旗上五星两面相对。为便利计，本件仅以旗杆在左之一面为说明之标准。对于旗杆在右之一面，凡本件所称左均应改右，所称右均应改左。
> （一）旗面为红色，长方形，其长与高为三与二之比，旗面左上方缀黄色五角星五颗。一星较大，其外接圆直径为旗高十分之三，居左；四星较小，其外接圆直径为旗高十分之一，环拱于大星之右。旗杆套为白色。
> （二）五星之位置与画法如下：
> 甲、
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 7825, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国种子法 / 第九十条；相似度：0.344251；candidate_only。
> 本法下列用语的含义是：
> （一）种质资源是指选育植物新品种的基础材料，包括各种植物的栽培种、野生种的繁殖材料以及利用上述繁殖材料人工创造的各种植物的遗传材料。
> （二）品种是指经过人工选育或者发现并经过改良，形态特征和生物学特性一致，遗传性状相对稳定的植物群体。
> （三）主要农作物是指稻、小麦、玉米、棉花、大豆。
> （四）主要林木由国务院林业草原主管部门确定并公布；省、自治区、直辖市人民政府林业草原主管部门可以在国务院林业草原主管部门确定的主要林木之外确定其他八种以下的主要林木。
> （五）林木良种是指通过
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 21037, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国海上交通安全法 / 第一百零三条；相似度：0.325993；candidate_only。
> 船舶在海上航行、停泊、作业，有下列情形之一的，由海事管理机构责令改正，对违法船舶的所有人、经营人或者管理人处二万元以上二十万元以下的罚款，对船长、责任船员处二千元以上二万元以下的罚款，暂扣船员适任证书三个月至十二个月；情节严重的，吊销船长、责任船员的船员适任证书：
> （一）船舶进出港口、锚地或者通过桥区水域、海峡、狭水道、重要渔业水域、通航船舶密集的区域、船舶定线区、交通管制区时，未加强瞭望、保持安全航速并遵守前述区域的特殊航行规则；
> （二）未按照有关规定显示信号、悬挂标志或者保持足够的富余水深；
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 15770, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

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

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国种子法 / 第九十条；相似度：0.401992；candidate_only。
> 本法下列用语的含义是：
> （一）种质资源是指选育植物新品种的基础材料，包括各种植物的栽培种、野生种的繁殖材料以及利用上述繁殖材料人工创造的各种植物的遗传材料。
> （二）品种是指经过人工选育或者发现并经过改良，形态特征和生物学特性一致，遗传性状相对稳定的植物群体。
> （三）主要农作物是指稻、小麦、玉米、棉花、大豆。
> （四）主要林木由国务院林业草原主管部门确定并公布；省、自治区、直辖市人民政府林业草原主管部门可以在国务院林业草原主管部门确定的主要林木之外确定其他八种以下的主要林木。
> （五）林木良种是指通过
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 21037, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国国旗法 / 第二十四条；相似度：0.387148；candidate_only。
> 本法自1990年10月1日起施行。
> 附：
> 国旗制法说明
> （1949年9月28日中国人民政治协商会议第一届全体会议主席团公布）
> 国旗的形状、颜色两面相同，旗上五星两面相对。为便利计，本件仅以旗杆在左之一面为说明之标准。对于旗杆在右之一面，凡本件所称左均应改右，所称右均应改左。
> （一）旗面为红色，长方形，其长与高为三与二之比，旗面左上方缀黄色五角星五颗。一星较大，其外接圆直径为旗高十分之三，居左；四星较小，其外接圆直径为旗高十分之一，环拱于大星之右。旗杆套为白色。
> （二）五星之位置与画法如下：
> 甲、
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 7825, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国海上交通安全法 / 第一百零三条；相似度：0.38686；candidate_only。
> 船舶在海上航行、停泊、作业，有下列情形之一的，由海事管理机构责令改正，对违法船舶的所有人、经营人或者管理人处二万元以上二十万元以下的罚款，对船长、责任船员处二千元以上二万元以下的罚款，暂扣船员适任证书三个月至十二个月；情节严重的，吊销船长、责任船员的船员适任证书：
> （一）船舶进出港口、锚地或者通过桥区水域、海峡、狭水道、重要渔业水域、通航船舶密集的区域、船舶定线区、交通管制区时，未加强瞭望、保持安全航速并遵守前述区域的特殊航行规则；
> （二）未按照有关规定显示信号、悬挂标志或者保持足够的富余水深；
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 15770, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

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

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国海上交通安全法 / 第一百零三条；相似度：0.434759；candidate_only。
> 船舶在海上航行、停泊、作业，有下列情形之一的，由海事管理机构责令改正，对违法船舶的所有人、经营人或者管理人处二万元以上二十万元以下的罚款，对船长、责任船员处二千元以上二万元以下的罚款，暂扣船员适任证书三个月至十二个月；情节严重的，吊销船长、责任船员的船员适任证书：
> （一）船舶进出港口、锚地或者通过桥区水域、海峡、狭水道、重要渔业水域、通航船舶密集的区域、船舶定线区、交通管制区时，未加强瞭望、保持安全航速并遵守前述区域的特殊航行规则；
> （二）未按照有关规定显示信号、悬挂标志或者保持足够的富余水深；
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 15770, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国国旗法 / 第二十四条；相似度：0.411688；candidate_only。
> 本法自1990年10月1日起施行。
> 附：
> 国旗制法说明
> （1949年9月28日中国人民政治协商会议第一届全体会议主席团公布）
> 国旗的形状、颜色两面相同，旗上五星两面相对。为便利计，本件仅以旗杆在左之一面为说明之标准。对于旗杆在右之一面，凡本件所称左均应改右，所称右均应改左。
> （一）旗面为红色，长方形，其长与高为三与二之比，旗面左上方缀黄色五角星五颗。一星较大，其外接圆直径为旗高十分之三，居左；四星较小，其外接圆直径为旗高十分之一，环拱于大星之右。旗杆套为白色。
> （二）五星之位置与画法如下：
> 甲、
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 7825, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国反食品浪费法 / 第七条；相似度：0.403613；candidate_only。
> 餐饮服务经营者应当采取下列措施，防止食品浪费：
> （一）建立健全食品采购、储存、加工管理制度，加强服务人员职业培训，将珍惜粮食、反对浪费纳入培训内容；
> （二）主动对消费者进行防止食品浪费提示提醒，在醒目位置张贴或者摆放反食品浪费标识，或者由服务人员提示说明，引导消费者按需适量点餐；
> （三）提升餐饮供给质量，按照标准规范制作食品，合理确定数量、分量，提供小份餐等不同规格选择；
> （四）提供团体用餐服务的，应当将防止食品浪费理念纳入菜单设计，按照用餐人数合理配置菜品、主食；
> （五）提供自助餐服务的，应当
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 6676, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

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

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国保守国家秘密法 / 第五十七条；相似度：0.32267；candidate_only。
> 违反本法规定，有下列情形之一，根据情节轻重，依法给予处分；有违法所得的，没收违法所得：
> （一）非法获取、持有国家秘密载体的；
> （二）买卖、转送或者私自销毁国家秘密载体的；
> （三）通过普通邮政、快递等无保密措施的渠道传递国家秘密载体的；
> （四）寄递、托运国家秘密载体出境，或者未经有关主管部门批准，携带、传递国家秘密载体出境的；
> （五）非法复制、记录、存储国家秘密的；
> （六）在私人交往和通信中涉及国家秘密的；
> （七）未按照国家保密规定和标准采取有效保密措施，在互联网及其他公共信息网络或者有线和无线通
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 1933, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国期货和衍生品法 / 第一百零六条；相似度：0.310084；candidate_only。
> 国务院期货监督管理机构依法履行职责，有权采取下列措施：
> （一）对期货经营机构、期货交易场所、期货结算机构进行现场检查，并要求其报送有关的财务会计、业务活动、内部控制等资料；
> （二）进入涉嫌违法行为发生场所调查取证；
> （三）询问当事人和与被调查事件有关的单位和个人，要求其对与被调查事件有关的事项作出说明，或者要求其按照指定的方式报送与被调查事件有关的文件和资料；
> （四）查阅、复制与被调查事件有关的财产权登记、通讯记录等文件和资料；
> （五）查阅、复制当事人和与被调查事件有关的单位和个人的期货交易记录
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11793, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国保守国家秘密法 / 第三十一条；相似度：0.305786；candidate_only。
> 机关、单位应当加强对信息系统、信息设备的保密管理，建设保密自监管设施，及时发现并处置安全保密风险隐患。任何组织和个人不得有下列行为：
> （一）未按照国家保密规定和标准采取有效保密措施，将涉密信息系统、涉密信息设备接入互联网及其他公共信息网络；
> （二）未按照国家保密规定和标准采取有效保密措施，在涉密信息系统、涉密信息设备与互联网及其他公共信息网络之间进行信息交换；
> （三）使用非涉密信息系统、非涉密信息设备存储或者处理国家秘密；
> （四）擅自卸载、修改涉密信息系统的安全技术程序、管理程序；
> （五）将未经
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 1907, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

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

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国民法典 / 第五百八十五条；相似度：0.39568；candidate_only。
> 当事人可以约定一方违约时应当根据违约情况向对方支付一定数额的违约金，也可以约定因违约产生的损失赔偿额的计算方法。
> 约定的违约金低于造成的损失的，人民法院或者仲裁机构可以根据当事人的请求予以增加；约定的违约金过分高于造成的损失的，人民法院或者仲裁机构可以根据当事人的请求予以适当减少。
> 当事人就迟延履行约定违约金的，违约方支付违约金后，还应当履行债务。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13624, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国种子法 / 第九十条；相似度：0.33703；candidate_only。
> 本法下列用语的含义是：
> （一）种质资源是指选育植物新品种的基础材料，包括各种植物的栽培种、野生种的繁殖材料以及利用上述繁殖材料人工创造的各种植物的遗传材料。
> （二）品种是指经过人工选育或者发现并经过改良，形态特征和生物学特性一致，遗传性状相对稳定的植物群体。
> （三）主要农作物是指稻、小麦、玉米、棉花、大豆。
> （四）主要林木由国务院林业草原主管部门确定并公布；省、自治区、直辖市人民政府林业草原主管部门可以在国务院林业草原主管部门确定的主要林木之外确定其他八种以下的主要林木。
> （五）林木良种是指通过
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 21037, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国药品管理法 / 第一百二十四条；相似度：0.329578；candidate_only。
> 违反本法规定，有下列行为之一的，没收违法生产、进口、销售的药品和违法所得以及专门用于违法生产的原料、辅料、包装材料和生产设备，责令停产停业整顿，并处违法生产、进口、销售的药品货值金额十五倍以上三十倍以下的罚款；货值金额不足十万元的，按十万元计算；情节严重的，吊销药品批准证明文件直至吊销药品生产许可证、药品经营许可证或者医疗机构制剂许可证，对法定代表人、主要负责人、直接负责的主管人员和其他责任人员，没收违法行为发生期间自本单位所获收入，并处所获收入百分之三十以上三倍以下的罚款，十年直至终身禁止从事
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 22765, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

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

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国民法典 / 第五百六十二条；相似度：0.420256；candidate_only。
> 当事人协商一致，可以解除合同。
> 当事人可以约定一方解除合同的事由。解除合同的事由发生时，解除权人可以解除合同。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13601, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国保险法 / 第五十八条；相似度：0.314509；candidate_only。
> 保险标的发生部分损失的，自保险人赔偿之日起三十日内，投保人可以解除合同；除合同另有约定外，保险人也可以解除合同，但应当提前十五日通知投保人。
> 合同解除的，保险人应当将保险标的未受损失部分的保险费，按照合同约定扣除自保险责任开始之日起至合同解除之日止应收的部分后，退还投保人。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 1999, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国劳动合同法 / 第三十六条；相似度：0.291572；candidate_only。
> 用人单位与劳动者协商一致，可以解除劳动合同。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 5643, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 10. 期限终止

原文偏移：[4755, 4964)，按 Python Unicode 字符计数。

> 第九条
> 不可抗力
> 9.1在本合同履行过程中，不可抗力的范围包括：地震、台风、暴雨、火灾、战争、新冠疫情，以及其他不能预见、不能避免、不能克服的客观事件。
> 9.
> 2遇有不可抗力的一方，应立即以书面形式通知另一方，并在
> 日内提供不可抗力详情以及本合同不能履行或部分不能履行或者需要延期履行的理由的有效证明文件，按该不可抗力事件对履行本合同的影响程度，由双方协商决定是否解除本合同，或者部分免除履行本合同或对本合同进行变更。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国民法典 / 第五百九十条；相似度：0.409198；candidate_only。
> 当事人一方因不可抗力不能履行合同的，根据不可抗力的影响，部分或者全部免除责任，但是法律另有规定的除外。因不可抗力不能履行合同的，应当及时通知对方，以减轻可能给对方造成的损失，并应当在合理期限内提供证明。
> 当事人迟延履行后发生不可抗力的，不免除其违约责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13629, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第一百八十条；相似度：0.373343；candidate_only。
> 因不可抗力不能履行民事义务的，不承担民事责任。法律另有规定的，依照其规定。
> 不可抗力是不能预见、不能避免且不能克服的客观情况。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13219, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国海警法 / 第十二条；相似度：0.304355；candidate_only。
> 海警机构依法履行下列职责：
> （一）在我国管辖海域开展巡航、警戒，值守重点岛礁，管护海上界线，预防、制止、排除危害国家主权、安全和海洋权益的行为；
> （二）对海上重要目标和重大活动实施安全保卫，采取必要措施保护重点岛礁以及专属经济区和大陆架的人工岛屿、设施和结构安全；
> （三）实施海上治安管理，查处海上违反治安管理、入境出境管理的行为，防范和处置海上恐怖活动，维护海上治安秩序；
> （四）对海上有走私嫌疑的运输工具或者货物、物品、人员进行检查，查处海上走私违法行为；
> （五）在职责范围内对海域使用、海岛保护
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 16934, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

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

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国食品安全法 / 第五十三条；相似度：0.264465；candidate_only。
> 食品经营者采购食品，应当查验供货者的许可证和食品出厂检验合格证或者其他合格证明（以下称合格证明文件）。
> 食品经营企业应当建立食品进货查验记录制度，如实记录食品的名称、规格、数量、生产日期或者生产批号、保质期、进货日期以及供货者名称、地址、联系方式等内容，并保存相关凭证。记录和凭证保存期限应当符合本法第五十条第二款的规定。
> 实行统一配送经营方式的食品经营企业，可以由企业总部统一查验供货者的许可证和食品合格证明文件，进行食品进货查验记录。
> 从事食品批发业务的经营企业应当建立食品销售记录制度，如实记录
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 25229, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国医师法 / 第五十六条；相似度：0.259187；candidate_only。
> 违反本法规定，医师在执业活动中有下列行为之一的，由县级以上人民政府卫生健康主管部门责令改正，给予警告，没收违法所得，并处一万元以上三万元以下的罚款；情节严重的，责令暂停六个月以上一年以下执业活动直至吊销医师执业证书：
> （一）泄露患者隐私或者个人信息；
> （二）出具虚假医学证明文件，或者未经亲自诊查、调查，签署诊断、治疗、流行病学等证明文件或者有关出生、死亡等证明文件；
> （三）隐匿、伪造、篡改或者擅自销毁病历等医学文书及有关资料；
> （四）未按照规定使用麻醉药品、医疗用毒性药品、精神药品、放射性药品等
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 5868, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国生物安全法 / 第八十五条；相似度：0.25857；candidate_only。
> 本法下列术语的含义：
> （一）生物因子，是指动物、植物、微生物、生物毒素及其他生物活性物质。
> （二）重大新发突发传染病，是指我国境内首次出现或者已经宣布消灭再次发生，或者突然发生，造成或者可能造成公众健康和生命安全严重损害，引起社会恐慌，影响社会稳定的传染病。
> （三）重大新发突发动物疫情，是指我国境内首次发生或者已经宣布消灭的动物疫病再次发生，或者发病率、死亡率较高的潜伏动物疫病突然发生并迅速传播，给养殖业生产安全造成严重威胁、危害，以及可能对公众健康和生命安全造成危害的情形。
> （四）重大新发突发
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 19534, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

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

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国劳动法 / 第七十九条；相似度：0.329883；candidate_only。
> 劳动争议发生后，当事人可以向本单位劳动争议调解委员会申请调解；调解不成，当事人一方要求仲裁的，可以向劳动争议仲裁委员会申请仲裁。当事人一方也可以直接向劳动争议仲裁委员会申请仲裁。对仲裁裁决不服的，可以向人民法院提起诉讼。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 5784, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国水法 / 第五十七条；相似度：0.310136；candidate_only。
> 单位之间、个人之间、单位与个人之间发生的水事纠纷，应当协商解决；当事人不愿协商或者协商不成的，可以申请县级以上地方人民政府或者其授权的部门调解，也可以直接向人民法院提起民事诉讼。县级以上地方人民政府或者其授权的部门调解不成的，当事人可以向人民法院提起民事诉讼。
> 在水事纠纷解决前，当事人不得单方面改变现状。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 15119, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国劳动法 / 第八十四条；相似度：0.3063；candidate_only。
> 因签订集体合同发生争议，当事人协商解决不成的，当地人民政府劳动行政部门可以组织有关各方协调处理。
> 因履行集体合同发生争议，当事人协商解决不成的，可以向劳动争议仲裁委员会申请仲裁；对仲裁裁决不服的，可以自收到仲裁裁决书之日起十五日内向人民法院提起诉讼。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 5789, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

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

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国国旗法 / 第二十四条；相似度：0.359152；candidate_only。
> 本法自1990年10月1日起施行。
> 附：
> 国旗制法说明
> （1949年9月28日中国人民政治协商会议第一届全体会议主席团公布）
> 国旗的形状、颜色两面相同，旗上五星两面相对。为便利计，本件仅以旗杆在左之一面为说明之标准。对于旗杆在右之一面，凡本件所称左均应改右，所称右均应改左。
> （一）旗面为红色，长方形，其长与高为三与二之比，旗面左上方缀黄色五角星五颗。一星较大，其外接圆直径为旗高十分之三，居左；四星较小，其外接圆直径为旗高十分之一，环拱于大星之右。旗杆套为白色。
> （二）五星之位置与画法如下：
> 甲、
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 7825, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国城市居民委员会组织法 / 第十条；相似度：0.348114；candidate_only。
> 居民委员会履行下列职责：
> （一）宣传宪法、法律、法规，宣传党和国家的政策，支持和推动居民履行法律规定的义务，维护居民的合法权益；
> （二）支持和引导居民践行社会主义核心价值观，铸牢中华民族共同体意识，倡导良好社会风俗和文明健康、绿色环保的生活方式；
> （三）办理本社区居民的公共事务和公益事业，开展便民利民的社区服务活动，关心关爱老年人、儿童、残疾人和困难居民；
> （四）调解民间纠纷，促进家庭和睦、邻里和谐、社区安宁；
> （五）协助维护社会治安，组织居民参与群防群治，协助处理信访事项和协调化解矛盾纠纷，协
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 8614, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国海关法 / 第六条；相似度：0.335947；candidate_only。
> 海关可以行使下列权力：
> （一）检查进出境运输工具，查验进出境货物、物品；对违反本法或者其他有关法律、行政法规的，可以扣留。
> （二）查阅进出境人员的证件；查问违反本法或者其他有关法律、行政法规的嫌疑人，调查其违法行为。
> （三）查阅、复制与进出境运输工具、货物、物品有关的合同、发票、帐册、单据、记录、文件、业务函电、录音录像制品和其他资料；对其中与违反本法或者其他有关法律、行政法规的进出境运输工具、货物、物品有牵连的，可以扣留。
> （四）在海关监管区和海关附近沿海沿边规定地区，检查有走私嫌疑的运输工具
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 15945, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

## 运行记录

阶段：supervisor → clause_extractor → compliance_checker → aggregate

耗时明细（秒，perf_counter）：[{'stage': 'clause_extractor', 'started_at_utc': '2026-10-21T10:41:28.826305+00:00', 'elapsed_seconds': 0.002053}, {'stage': 'compliance_checker', 'started_at_utc': '2026-10-21T10:41:28.828270+00:00', 'elapsed_seconds': 3.355011}]
~~~~

stderr：空。
完整结构化结果：[beijing-market-contracts-t20221017_2837494-20261021T104132187814Z.json](evidence/W2/e2e/beijing-market-contracts-t20221017_2837494-20261021T104132187814Z.json)。

### 3.2 北京市建筑垃圾收集运输、处置服务合同（BF—2020—2724）

命令：

~~~~powershell
D:\ZM\基于多Agent协作的合同合规审查系统\.venv\Scripts\python.exe -B -m src.agents.supervisor --input data/raw/chinese_contracts/beijing-market-contracts/texts/t20201022_2118496.txt --review-date 2026-10-21 --output-dir docs\reports\evidence\W2\e2e
~~~~

exit=0；完整stdout如下（未删减条款结果）：

~~~~text
{"mode": "rule_based", "contract_id": "beijing-market-contracts-t20201022_2118496", "status": "success", "elapsed_seconds": 3.317536, "json_path": "D:\\ZM\\基于多Agent协作的合同合规审查系统\\docs\\reports\\evidence\\W2\\e2e\\beijing-market-contracts-t20201022_2118496-20261021T104141689951Z.json", "markdown_path": "D:\\ZM\\基于多Agent协作的合同合规审查系统\\docs\\reports\\evidence\\W2\\e2e\\beijing-market-contracts-t20201022_2118496-20261021T104141689951Z.md"}
# 合同规则审查报告

当前为规则实现，未接 LLM。

- 合同：北京市建筑垃圾收集运输、处置服务合同（BF—2020—2724）
- 标识：beijing-market-contracts-t20201022_2118496
- 类型：劳务
- 审查日期：2026-10-21
- 文档性质：公开示范模板，非已签署交易合同
- 来源：https://scjgj.beijing.gov.cn/bsfw/bmfw/sfwbbm/scjyl/202010/t20201022_2118496.html

## 汇总

抽取条款：14；完成校验条款：14。

| 风险信号等级 | 条款数 |
| --- | ---: |
| 高 | 0 |
| 中 | 0 |
| 低 | 0 |
| 未判定 | 14 |

规则风险指数：未判定（null）。
指数是命中规则固定优先级权重的最大值；不是违法概率，也不是 CCL 的 0–4 上游评分。

本次规则未检出风险信号，不代表合同没有风险或审查通过，仍需人工审查。

## 检索边界

候选法条仅表示词法相似，均为 candidate_only，未经适用性确认；相似度不是法律效力或风险概率。
法规状态和日期来自本地来源快照；筛选结果不等于已联网核验审查日全部现行法律。
检索配置：{'indexed_count': 23039, 'as_of': '2026-10-21', 'top_k': 3, 'queried_clause_count': 14, 'candidate_count': 39, 'unique_candidate_count': 33, 'source_sha256': '2c4dd286ceddace1c79bc3c7660f3b4e4b674cedc719ad333b92cf7e37c465bc', 'source_fingerprint': 'a9f5adde212803781d9e4e7b99a28aa655298c7b24d74940a2d6a520c5c03685', 'index_directory': 'D:\\ZM\\基于多Agent协作的合同合规审查系统\\data\\indexes\\laws-chroma\\snapshot-a9f5adde212803781d9e4e7b', 'vector_config': {'alternate_sign': False, 'analyzer': 'char', 'dtype': 'float32', 'kind': 'HashingVectorizer', 'lowercase': True, 'n_features': 2048, 'ngram_range': [2, 4], 'norm': 'l2'}, 'filter_policy': 'sqlite-current-three-dates-v1', 'storage_policy': 'project-cwd-ascii-relative-v1', 'similarity_threshold': 0.12, 'min_bigram_overlap': 3, 'validity_scope': '上游快照状态与日期筛选；未联网认证审查日法律时效。'}

抽取 confidence 为结构/关键词规则启发值，未经概率校准；未判定不能当作低风险。

## 条款级结果

### 1. 其他

原文偏移：[0, 966)，按 Python Unicode 字符计数。

> BF
> ——
> 20
> 20
> ——
> 2724
> 北京市
> 建筑
> 垃圾收集运输
> 、处置
> 服务合同
> 建筑垃圾产生单位
> （甲方）：
> 收运服务单位（乙方）：
> 处置服务单位（丙方）
> :
> 北京市城市管理委员会
> 北京市市场监督管理局
> 二〇二〇年
> 十
> 月
> 使
> 用
> 说
> 明
> 1.
> 本合同为示范文本，由北京市城市管理委员会
> 、北京市市场监督管理局
> 制定
> ，适用于本市行政区域内
> 建筑垃圾产生单位、
> 建筑
> 垃圾
> 收集运输服务单位（简称
> “收运服务单位”）
> 、
> 建筑
> 垃圾
> 处置
> 服务单位（简称
> “处置服务单位”）
> 之间
> 的
> 建筑
> 垃圾收集运输
> 、处置
> 服务关系。
> 2.
> 本合同中的横线处均可由
> 各
> 方根据实际情况协商约定具体内容。对于未实际发生或
> 各
> 方未作约定的，应当在横线处划
> ×，以示删除
> ；
> □后为待选内容，应当以划√方式选定。
> 3.有关名词、术语解释
> （
> 1）
> 建筑垃圾产生单位
> （甲方）：
> 包括
> 新建、改建、扩建建设项目
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国生态环境法典 / 第五百一十八条；相似度：0.411545；candidate_only。
> 县级以上地方人民政府环境卫生主管部门负责建筑垃圾污染防治工作，建立健全建筑垃圾全过程管理制度，按照规定实行联单管理，规范建筑垃圾产生、 收集、贮存、运输、利用、 处置行
> 为，推进综合利用，加强建筑垃圾处置等设施、场所建设，保障处置安全，防止污染环境。建筑垃圾管理的具体办法由国务院住房城乡建设主管部门制定。
> 任何单位和个人不得擅自倾倒、堆放、丢弃、抛撒、遗撒或者焚烧建筑垃圾。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 18727, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国生态环境法典 / 第五百一十六条；相似度：0.405916；candidate_only。
> 县级以上地方人民政府应当加强建筑垃圾污染的防治，建立健全建筑垃圾分类处理制度。
> 本法所称建筑垃圾，是指建设单位、施工单位新建、改建、扩建和拆除各类建筑物、构筑物、管网等，以及居民装饰装修房屋过程中产生的弃土、弃料和其他固体废物。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 18725, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国国旗法 / 第二十四条；相似度：0.404294；candidate_only。
> 本法自1990年10月1日起施行。
> 附：
> 国旗制法说明
> （1949年9月28日中国人民政治协商会议第一届全体会议主席团公布）
> 国旗的形状、颜色两面相同，旗上五星两面相对。为便利计，本件仅以旗杆在左之一面为说明之标准。对于旗杆在右之一面，凡本件所称左均应改右，所称右均应改左。
> （一）旗面为红色，长方形，其长与高为三与二之比，旗面左上方缀黄色五角星五颗。一星较大，其外接圆直径为旗高十分之三，居左；四星较小，其外接圆直径为旗高十分之一，环拱于大星之右。旗杆套为白色。
> （二）五星之位置与画法如下：
> 甲、
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 7825, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 2. 期限终止

原文偏移：[967, 1069)，按 Python Unicode 字符计数。

> 第一条
> 垃圾收集运输
> 、处置
> 的服务内容
> 1.服务期限：
> 年
> 月
> 日起至
> 年
> 月
> 日
> 。
> 2.收集地点：
> 区
> 街（乡镇）
> 。
> 3.收集时间或频率：
> 。
> 4.处
> 置
> 地点：
> 。
> 5.处
> 置时间
> 或频率：
> 。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 未检索到满足相似度及词法重合阈值的候选法条。

依据法条：无匹配法条；未凑入无关条文。

### 3. 其他

原文偏移：[1070, 1362)，按 Python Unicode 字符计数。

> 第二条
> 三
> 方资格信息
> 1
> .
> 甲
> 方主体资格信息
> □统一社会信用
> 代
> 码：
> □组织机构
> 代
> 码：
> （如两个代码均有，请全部填写）
> 2
> .乙方主体资格信息
> □统一社会信用
> 代
> 码：
> □组织机构
> 代
> 码：
> （如两个代码均有，请全部填写）
> 乙方应
> 提供
> “从事
> 建筑垃圾
> 经营性收集运输服务
> ”行政许可决定书等资质文件复印件
> （加盖乙方公章）
> 。
> 3.丙
> 方主体资格信息
> □统一社会信用
> 代
> 码：
> □组织机构
> 代
> 码：
> （如两个代码均有，请全部填写）
> 丙方应
> 提供
> “从事
> 建筑垃圾
> 经营性
> 处置
> 服务
> ”行政许可决定书
> 或建筑垃圾临时处置点登记表
> 等资质文件复印件
> （加盖丙方公章）
> 。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国反食品浪费法 / 第七条；相似度：0.267985；candidate_only。
> 餐饮服务经营者应当采取下列措施，防止食品浪费：
> （一）建立健全食品采购、储存、加工管理制度，加强服务人员职业培训，将珍惜粮食、反对浪费纳入培训内容；
> （二）主动对消费者进行防止食品浪费提示提醒，在醒目位置张贴或者摆放反食品浪费标识，或者由服务人员提示说明，引导消费者按需适量点餐；
> （三）提升餐饮供给质量，按照标准规范制作食品，合理确定数量、分量，提供小份餐等不同规格选择；
> （四）提供团体用餐服务的，应当将防止食品浪费理念纳入菜单设计，按照用餐人数合理配置菜品、主食；
> （五）提供自助餐服务的，应当
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 6676, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国乡村振兴促进法 / 第四条；相似度：0.260769；candidate_only。
> 全面实施乡村振兴战略，应当坚持中国共产党的领导，贯彻创新、协调、绿色、开放、共享的新发展理念，走中国特色社会主义乡村振兴道路，促进共同富裕，遵循以下原则：
> （一）坚持农业农村优先发展，在干部配备上优先考虑，在要素配置上优先满足，在资金投入上优先保障，在公共服务上优先安排；
> （二）坚持农民主体地位，充分尊重农民意愿，保障农民民主权利和其他合法权益，调动农民的积极性、主动性、创造性，维护农民根本利益；
> （三）坚持人与自然和谐共生，统筹山水林田湖草沙系统治理，推动绿色发展，推进生态文明建设；
> （四）坚
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 486, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国生态环境法典 / 第一千零六十二条；相似度：0.259335；candidate_only。
> 地方各级人民政府、负有生态环境保护监督管理职责的部门、机构有下列情形之一的，对负有责任的领导人员和直接责任人员给予记过、记大过或者降级处分；造成严重后果的，给予撤职或者开除处分：
> （一）未依法作出行政许可或者办理批准文件；
> （二）对生态环境违法行为进行包庇；
> （三）依法应当作出责令停业、关闭的决定而未作出；
> （四）对未按照许可证规定排放污染物、 采用逃避监管的方式排放污染物、造成环境污染或者生态破坏事故以及不落实生态保护措施造成生态破坏等行为，发现或者接到举报未及时依法查处；
> （五）违法查封、扣
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 19271, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 4. 付款

原文偏移：[1363, 1537)，按 Python Unicode 字符计数。

> 第
> 三
> 条
> 垃圾收
> 集
> 运
> 输费、处置
> 费
> 及
> 支付
> 方式
> 1.
> 收
> 集运输费
> ：
> 人民币
> ；支付时间：
> 。
> 2.
> 处置费：人民币
> ；支付时间：
> 。
> 3.支付方式：□银行转账 □银行汇款 □转账支票□现金 □第三方平台支付（微信、支付宝）。
> 4.
> 乙方账户
> 开
> 户
> 行：
> 账户名称：
> 账
> 号：
> 5
> .
> 丙
> 方账户
> 开
> 户
> 行：
> 账户名称：
> 账
> 号：

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国海上交通安全法 / 第一百一十七条；相似度：0.258501；candidate_only。
> 本法下列用语的含义是：
> 船舶，是指各类排水或者非排水的船、艇、筏、水上飞行器、潜水器、移动式平台以及其他移动式装置。
> 海上设施，是指水上水下各种固定或者浮动建筑、装置和固定平台，但是不包括码头、防波堤等港口设施。
> 内水，是指中华人民共和国领海基线向陆地一侧至海岸线的海域。
> 施工作业，是指勘探、采掘、爆破，构筑、维修、拆除水上水下构筑物或者设施，航道建设、疏浚（航道养护疏浚除外）作业，打捞沉船沉物。
> 海上交通事故，是指船舶、海上设施在航行、停泊、作业过程中发生的，由于碰撞、搁浅、触礁、触碰、火灾、
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 15784, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国反电信网络诈骗法 / 第十八条；相似度：0.254044；candidate_only。
> 银行业金融机构、非银行支付机构应当对银行账户、支付账户及支付结算服务加强监测，建立完善符合电信网络诈骗活动特征的异常账户和可疑交易监测机制。
> 中国人民银行统筹建立跨银行业金融机构、非银行支付机构的反洗钱统一监测系统，会同国务院公安部门完善与电信网络诈骗犯罪资金流转特点相适应的反洗钱可疑交易报告制度。
> 对监测识别的异常账户和可疑交易，银行业金融机构、非银行支付机构应当根据风险情况，采取核实交易情况、重新核验身份、延迟支付结算、限制或者中止有关业务等必要的防范措施。
> 银行业金融机构、非银行支付机构依
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 6566, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国核安全法 / 第九十三条；相似度：0.251546；candidate_only。
> 本法中下列用语的含义：
> 核事故，是指核设施内的核燃料、放射性产物、放射性废物或者运入运出核设施的核材料所发生的放射性、毒害性、爆炸性或者其他危害性事故，或者一系列事故。
> 纵深防御，是指通过设定一系列递进并且独立的防护、缓解措施或者实物屏障，防止核事故发生，减轻核事故后果。
> 核设施营运单位，是指在中华人民共和国境内，申请或者持有核设施安全许可证，可以经营和运行核设施的单位。
> 核安全设备，是指在核设施中使用的执行核安全功能的设备，包括核安全机械设备和核安全电气设备。
> 乏燃料，是指在反应堆堆芯内受过辐
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 12212, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 5. 权利义务

原文偏移：[1538, 2167)，按 Python Unicode 字符计数。

> 第
> 四
> 条
> 甲方权利和义务
> 1.甲方应当按照有关
> 规定到所在区城市管理部门备案
> 建筑垃圾
> 处置情况
> ，并在
> 建筑垃圾
> 收集
> 点
> 或工地门前
> 进行公示。甲方应当将待处
> 置
> 的建筑垃圾单独堆放至本合同第一条约定的
> 收集地点
> ，
> 并通知乙方做到随产随清。确实需要贮存的应
> 做好防扬尘措施
> ，且
> 不得混入其他生活垃圾
> 。
> 其中，居住区装修垃圾根据本合同约定清运期限实施清运，按照《北京市建筑垃圾处置管理规定》第十条规定，原则上每
> 5个工作日至少清理一次。
> 2.甲方
> 应当依据
> 本市相关规定、标准，
> 根据丙方提供的建筑垃圾实际接收量和甲方、乙方向管理与服务平台报告的建筑垃圾管理台账与电子运单，
> 核算建筑垃圾
> 收集
> 运输费、处
> 置
> 费，并按约定
> 向乙方、丙方支付相关费用
> 。
> 3.甲方有权监督乙方按照合同约定提供建筑垃圾运输服务，有权要求乙方纠正不符合法律、法规及相关管理规定的行为，有权督促乙方将其产生的建筑
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国生态环境法典 / 第五百一十八条；相似度：0.514913；candidate_only。
> 县级以上地方人民政府环境卫生主管部门负责建筑垃圾污染防治工作，建立健全建筑垃圾全过程管理制度，按照规定实行联单管理，规范建筑垃圾产生、 收集、贮存、运输、利用、 处置行
> 为，推进综合利用，加强建筑垃圾处置等设施、场所建设，保障处置安全，防止污染环境。建筑垃圾管理的具体办法由国务院住房城乡建设主管部门制定。
> 任何单位和个人不得擅自倾倒、堆放、丢弃、抛撒、遗撒或者焚烧建筑垃圾。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 18727, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国种子法 / 第九十条；相似度：0.39285；candidate_only。
> 本法下列用语的含义是：
> （一）种质资源是指选育植物新品种的基础材料，包括各种植物的栽培种、野生种的繁殖材料以及利用上述繁殖材料人工创造的各种植物的遗传材料。
> （二）品种是指经过人工选育或者发现并经过改良，形态特征和生物学特性一致，遗传性状相对稳定的植物群体。
> （三）主要农作物是指稻、小麦、玉米、棉花、大豆。
> （四）主要林木由国务院林业草原主管部门确定并公布；省、自治区、直辖市人民政府林业草原主管部门可以在国务院林业草原主管部门确定的主要林木之外确定其他八种以下的主要林木。
> （五）林木良种是指通过
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 21037, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国生态环境法典 / 第一千一百一十九条；相似度：0.382563；candidate_only。
> 违反本法规定，有下列情形之一的，由生态环境主管部门没收燃用高污染燃料的设施、燃煤供热锅炉并组织拆除，处二万元以上二十万元以下的罚款：
> （一）在禁燃区内新建、扩建燃用高污染燃料的设施；
> （二）在禁燃区内未停止燃用高污染燃料；
> （三）在城市集中供热管网覆盖地区新建、扩建分散燃煤供热锅炉；
> （四）未在要求期限内拆除已建成的不能达标排放的燃煤供热锅炉。
> 违反本法规定，生产、进口、销售不符合规定标准或者要求的锅炉的，由市场监督管理部门责令改正，没收违法所得，并处二万元以上二十万元以下的罚款；使用不符合规定
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 19328, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 6. 权利义务

原文偏移：[2168, 2592)，按 Python Unicode 字符计数。

> 第
> 五
> 条
> 乙方权利和义务
> 1.乙方应当按照本市相关规定取得建筑垃圾运输企业经营许可，所属车辆应当符合本市相关标准，为建筑垃圾运输车辆依法办理《建筑垃圾运输车辆准运许可证》，并随车携带。
> 2.乙方应当
> 按照相关规定及合同约定
> 将建筑垃圾运输至
> 甲方
> 指定的处
> 置
> 场所，严禁偷倒乱卸
> ，
> 不得在运输过程中发生遗洒、泄漏。
> 严格执行《北京市建筑垃圾处置管理规定》第二十七条规定，建立建筑垃圾管理台账，如实记录建筑垃圾的种类、数量和流向等情况，并向建筑垃圾管理与服务平台报送相关信息。
> 3.如甲方将其他生活垃圾混入建筑垃圾，乙方有权拒绝运输，或在待甲方将其他生活垃圾拣出后再进行运输，甲方自行承担相应责任。
> 4
> .乙方在运输过程中应当做好安全防范工作，设置警示标志、开启警示灯
> ，
> 如因乙方原因发生安全事故的，应当负责解决并承担相应责任。
> 5
> .甲方
> 支付建筑
> 垃圾收集运输费后，乙方应当开具等额、
> 合法
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国生态环境法典 / 第五百一十八条；相似度：0.471586；candidate_only。
> 县级以上地方人民政府环境卫生主管部门负责建筑垃圾污染防治工作，建立健全建筑垃圾全过程管理制度，按照规定实行联单管理，规范建筑垃圾产生、 收集、贮存、运输、利用、 处置行
> 为，推进综合利用，加强建筑垃圾处置等设施、场所建设，保障处置安全，防止污染环境。建筑垃圾管理的具体办法由国务院住房城乡建设主管部门制定。
> 任何单位和个人不得擅自倾倒、堆放、丢弃、抛撒、遗撒或者焚烧建筑垃圾。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 18727, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国生态环境法典 / 第五百一十六条；相似度：0.375656；candidate_only。
> 县级以上地方人民政府应当加强建筑垃圾污染的防治，建立健全建筑垃圾分类处理制度。
> 本法所称建筑垃圾，是指建设单位、施工单位新建、改建、扩建和拆除各类建筑物、构筑物、管网等，以及居民装饰装修房屋过程中产生的弃土、弃料和其他固体废物。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 18725, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国食品安全法 / 第三十三条；相似度：0.352479；candidate_only。
> 食品生产经营应当符合食品安全标准，并符合下列要求：
> （一）具有与生产经营的食品品种、数量相适应的食品原料处理和食品加工、包装、贮存等场所，保持该场所环境整洁，并与有毒、有害场所以及其他污染源保持规定的距离；
> （二）具有与生产经营的食品品种、数量相适应的生产经营设备或者设施，有相应的消毒、更衣、盥洗、采光、照明、通风、防腐、防尘、防蝇、防鼠、防虫、洗涤以及处理废水、存放垃圾和废弃物的设备或者设施；
> （三）有专职或者兼职的食品安全专业技术人员、食品安全管理人员和保证食品安全的规章制度；
> （四）具有合
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 25209, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 7. 权利义务

原文偏移：[2593, 2900)，按 Python Unicode 字符计数。

> 第
> 六
> 条
> 丙方的权利和义务
> 1.丙
> 方应当
> 按照相关规定及合同约定接收并处置
> 建筑垃圾
> 。
> 严格执行《北京市建筑垃圾处置管理规定》第二十七条规定，建立建筑垃圾管理台账，如实记录建筑垃圾的种类、数量和流向等情况，并向建筑垃圾管理与服务平台报送相关信息。
> 2.乙方未按相关规定及合同约定运输、倾倒
> 建筑垃圾
> 的，丙方应及时告知甲方并向相关单位举报。
> 3.
> 如
> 乙
> 方将其他生活垃圾混入建筑垃圾，
> 丙
> 方有权拒绝
> 接收
> ，或在待
> 乙
> 方将其他生活垃圾拣出后再进行
> 处置
> ，
> 乙
> 方自行承担相应责任。
> 4.
> 甲方
> 支付建筑
> 垃圾
> 处置
> 费后，
> 丙
> 方应当开具等额、
> 合法、
> 有效的增值税【
> 】发票。
> 5.
> 其他约定：
> 。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国生态环境法典 / 第五百一十八条；相似度：0.444948；candidate_only。
> 县级以上地方人民政府环境卫生主管部门负责建筑垃圾污染防治工作，建立健全建筑垃圾全过程管理制度，按照规定实行联单管理，规范建筑垃圾产生、 收集、贮存、运输、利用、 处置行
> 为，推进综合利用，加强建筑垃圾处置等设施、场所建设，保障处置安全，防止污染环境。建筑垃圾管理的具体办法由国务院住房城乡建设主管部门制定。
> 任何单位和个人不得擅自倾倒、堆放、丢弃、抛撒、遗撒或者焚烧建筑垃圾。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 18727, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国生态环境法典 / 第五百一十六条；相似度：0.356024；candidate_only。
> 县级以上地方人民政府应当加强建筑垃圾污染的防治，建立健全建筑垃圾分类处理制度。
> 本法所称建筑垃圾，是指建设单位、施工单位新建、改建、扩建和拆除各类建筑物、构筑物、管网等，以及居民装饰装修房屋过程中产生的弃土、弃料和其他固体废物。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 18725, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国生态环境法典 / 第九百八十二条；相似度：0.338702；candidate_only。
> 国家鼓励采用先进适用技术、工艺、设备、材料和管理措施，推进建筑垃圾源头减量，建立健全建筑垃圾回收利用体系。
> 县级以上地方人民政府应当推动建筑垃圾综合利用产品应用。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 19191, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 8. 违约责任

原文偏移：[2901, 3321)，按 Python Unicode 字符计数。

> 第七条
> 违约责任
> 1.甲方未按照合同约定
> 支付
> 建筑垃圾
> 收集
> 运输费
> 和
> /
> 或
> 处
> 置
> 费的，除按照合同约定
> 支付
> 建筑垃圾
> 收集
> 运输费
> 和
> /
> 或
> 处
> 置
> 费本金外，还应当自逾期之日起按照全国银行间同业拆借中心
> 公布的同期贷款市场报价利率
> 标准支付违约金。
> 2.乙方未提供建筑垃圾运输服务，或建筑垃圾运输服务不符合合同约定，或未达到
> 相关规定
> 服务标准的，甲方有权扣除相应部分的建筑垃圾运输费；由此给甲方造成损失的，乙方应当承担赔偿责任。
> 3.丙方未按照相关规定及合同约定接收并处置
> 建筑垃圾
> ，或未达到相关规定服务标准的，甲方有权扣除相应部分的建筑垃圾
> 处置费用；由此给甲方造成损失的，丙方应承担赔偿责任。
> 4
> .任何一方违反合同约定，经守约方书面催告后
> 日内，仍未履行或履行仍不符合合同约定的，守约方有权通知违约方解除本合同，违约方应当赔偿给守约方造成的全部损失。
> 三方
> 应当按照本合同第
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国资产评估法 / 第五十二条；相似度：0.338436；candidate_only。
> 违反本法规定，委托人在法定评估中有下列情形之一的，由有关评估行政管理部门会同有关部门责令改正；拒不改正的，处十万元以上五十万元以下罚款；有违法所得的，没收违法所得；情节严重的，对直接负责的主管人员和其他直接责任人员依法给予处分；造成损失的，依法承担赔偿责任；构成犯罪的，依法追究刑事责任：
> （一）未依法选择评估机构的；
> （二）索要、收受或者变相索要、收受回扣的；
> （三）串通、唆使评估机构或者评估师出具虚假评估报告的；
> （四）不如实向评估机构提供权属证明、财务会计信息和其他资料的；
> （五）未按照法律
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 23762, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国产品质量法 / 第四十条；相似度：0.336429；candidate_only。
> 售出的产品有下列情形之一的，销售者应当负责修理、更换、退货；给购买产品的消费者造成损失的，销售者应当赔偿损失：
> （一）不具备产品应当具备的使用性能而事先未作说明的；
> （二）不符合在产品或者其包装上注明采用的产品标准的；
> （三）不符合以产品说明、实物样品等方式表明的质量状况的。
> 销售者依照前款规定负责修理、更换、退货、赔偿损失后，属于生产者的责任或者属于向销售者提供产品的其他销售者（以下简称供货者）的责任的，销售者有权向生产者、供货者追偿。
> 销售者未按照第一款规定给予修理、更换、退货或者赔偿损失的
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 596, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国海商法 / 第一百三十七条；相似度：0.336374；candidate_only。
> 出租人应当在合同约定的卸货港卸货。合同订有承租人选择卸货港条款的，在承租人未按照合同约定及时通知确定的卸货港时，船长可以从约定的选卸港中自行选定一港卸货。承租人未按照合同约定及时通知确定的卸货港，致使出租人遭受损失的，应当承担赔偿责任。出租人未按照合同约定，擅自选定港口卸货致使承租人遭受损失的，应当承担赔偿责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 16513, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 9. 权利义务

原文偏移：[3322, 3371)，按 Python Unicode 字符计数。

> 第
> 八
> 条
> 转让限制
> 各
> 方均不得将基于本合同所产生的权利及义务的全部或部分转让给
> 任何第三方
> 。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国生态环境法典 / 第一千一百三十九条；相似度：0.195034；candidate_only。
> 违反本法规定，有下列情形之一的，由生态环境主管部门责令改正，处以罚款，可以责令采取限制生产、停产整治等措施；情节严重的，报经有批准权的人民政府批准，责令停业、关闭：
> （一）未采取有效措施，致使在处理安全生产事故过程中产生的可能严重污染水体的消防废物直接排入水体；
> （二）稀释排放含有毒有害水污染物的工业废水，但不属于以逃避监管方式排放污染物；
> （三）向农田灌溉渠道排放工业废水或者医疗污水；
> （四）向农田灌溉渠道排放城镇污水以及未综合利用的水产养殖尾水、农产品加工废水，致使其下游最近的灌溉取水点的水
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 19347, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国旅游法 / 第七十条；相似度：0.187676；candidate_only。
> 旅行社不履行包价旅游合同义务或者履行合同义务不符合约定的，应当依法承担继续履行、采取补救措施或者赔偿损失等违约责任；造成旅游者人身损害、财产损失的，应当依法承担赔偿责任。旅行社具备履行条件，经旅游者要求仍拒绝履行合同，造成旅游者人身损害、滞留等严重后果的，旅游者还可以要求旅行社支付旅游费用一倍以上三倍以下的赔偿金。
> 由于旅游者自身原因导致包价旅游合同不能履行或者不能按照约定履行，或者造成旅游者人身损害、财产损失的，旅行社不承担责任。
> 在旅游者自行安排活动期间，旅行社未尽到安全提示、救助义务的，应
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 11573, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国职业病防治法 / 第七十五条；相似度：0.18625；candidate_only。
> 违反本法规定，有下列情形之一的，由卫生行政部门责令限期治理，并处五万元以上三十万元以下的罚款；情节严重的，责令停止产生职业病危害的作业，或者提请有关人民政府按照国务院规定的权限责令关闭：
> （一）隐瞒技术、工艺、设备、材料所产生的职业病危害而采用的；
> （二）隐瞒本单位职业卫生真实情况的；
> （三）可能发生急性职业损伤的有毒、有害工作场所、放射工作场所或者放射性同位素的运输、贮存不符合本法第二十五条规定的；
> （四）使用国家明令禁止使用的可能产生职业病危害的设备或者材料的；
> （五）将产生职业病危害的作业
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 22286, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 10. 期限终止

原文偏移：[3372, 3491)，按 Python Unicode 字符计数。

> 第
> 九
> 条
> 合同解除
> 任何一方依法解除本合同的，均应当提前一个月以书面形式通知对方，协商一致并签订书面解除协议。
> 合同解除后未有新收运
> 、处置
> 单位承接的，乙
> 、丙
> 方应当继续提供收运
> 、处置
> 服务，直至新收运
> 、处置
> 单位提供服务为止。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国民法典 / 第五百六十六条；相似度：0.262052；candidate_only。
> 合同解除后，尚未履行的，终止履行；已经履行的，根据履行情况和合同性质，当事人可以请求恢复原状或者采取其他补救措施，并有权请求赔偿损失。
> 合同因违约解除的，解除权人可以请求违约方承担违约责任，但是当事人另有约定的除外。
> 主合同解除后，担保人对债务人应当承担的民事责任仍应当承担担保责任，但是担保合同另有约定的除外。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13605, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国著作权法 / 第五十三条；相似度：0.229056；candidate_only。
> 有下列侵权行为的，应当根据情况，承担本法第五十二条规定的民事责任；侵权行为同时损害公共利益的，由主管著作权的部门责令停止侵权行为，予以警告，没收违法所得，没收、无害化销毁处理侵权复制品以及主要用于制作侵权复制品的材料、工具、设备等，违法经营额五万元以上的，可以并处违法经营额一倍以上五倍以下的罚款；没有违法经营额、违法经营额难以计算或者不足五万元的，可以并处二十五万元以下的罚款；构成犯罪的，依法追究刑事责任：
> （一）未经著作权人许可，复制、发行、表演、放映、广播、汇编、通过信息网络向公众传播其作品
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 22849, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第五百一十一条；相似度：0.223353；candidate_only。
> 当事人就有关合同内容约定不明确，依据前条规定仍不能确定的，适用下列规定：
> （一）质量要求不明确的，按照强制性国家标准履行；没有强制性国家标准的，按照推荐性国家标准履行；没有推荐性国家标准的，按照行业标准履行；没有国家标准、行业标准的，按照通常标准或者符合合同目的的特定标准履行。
> （二）价款或者报酬不明确的，按照订立合同时履行地的市场价格履行；依法应当执行政府定价或者政府指导价的，依照规定履行。
> （三）履行地点不明确，给付货币的，在接受货币一方所在地履行；交付不动产的，在不动产所在地履行；其他标的
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13550, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 11. 保密

原文偏移：[3492, 3577)，按 Python Unicode 字符计数。

> 第
> 十
> 条
> 保密
> 对因签订和履行
> 本
> 合同知悉的对方任何保密信息，
> 各
> 方均负有保密的义务。否则
> ，
> 违约方应当赔偿由此给对方造成的损失。本条
> 约
> 定不因合同终止而失效。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国保守国家秘密法 / 第五十七条；相似度：0.225501；candidate_only。
> 违反本法规定，有下列情形之一，根据情节轻重，依法给予处分；有违法所得的，没收违法所得：
> （一）非法获取、持有国家秘密载体的；
> （二）买卖、转送或者私自销毁国家秘密载体的；
> （三）通过普通邮政、快递等无保密措施的渠道传递国家秘密载体的；
> （四）寄递、托运国家秘密载体出境，或者未经有关主管部门批准，携带、传递国家秘密载体出境的；
> （五）非法复制、记录、存储国家秘密的；
> （六）在私人交往和通信中涉及国家秘密的；
> （七）未按照国家保密规定和标准采取有效保密措施，在互联网及其他公共信息网络或者有线和无线通
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 1933, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国保守国家秘密法 / 第三十一条；相似度：0.214498；candidate_only。
> 机关、单位应当加强对信息系统、信息设备的保密管理，建设保密自监管设施，及时发现并处置安全保密风险隐患。任何组织和个人不得有下列行为：
> （一）未按照国家保密规定和标准采取有效保密措施，将涉密信息系统、涉密信息设备接入互联网及其他公共信息网络；
> （二）未按照国家保密规定和标准采取有效保密措施，在涉密信息系统、涉密信息设备与互联网及其他公共信息网络之间进行信息交换；
> （三）使用非涉密信息系统、非涉密信息设备存储或者处理国家秘密；
> （四）擅自卸载、修改涉密信息系统的安全技术程序、管理程序；
> （五）将未经
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 1907, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国铁路法 / 第四十六条；相似度：0.211131；candidate_only。
> 在铁路线路和铁路桥梁、涵洞两侧一定距离内，修建山塘、水库、堤坝，开挖河道、干渠，采石挖砂，打井取水，影响铁路路基稳定或者危害铁路桥梁、涵洞安全的，由县级以上地方人民政府责令停止建设或者采挖、打井等活动，限期恢复原状或者责令采取必要的安全防护措施。
> 在铁路线路上架设电力、通讯线路，埋置电缆、管道设施，穿凿通过铁路路基的地下坑道，必须经铁路运输企业同意，并采取安全防护措施。
> 在铁路弯道内侧、平交道口和人行过道附近，不得修建妨碍行车瞭望的建筑物和种植妨碍行车瞭望的树木。修建妨碍行车瞭望的建筑物的，由县
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 24309, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 12. 期限终止

原文偏移：[3578, 3740)，按 Python Unicode 字符计数。

> 第十
> 一
> 条
> 不可抗力
> 由于不可抗力的因素对合同履行产生影响时，受影响的一方应当立即将事件情况通知
> 其他
> 方，并在
> 10日内提供事件详情以及本合同不能履行、或部分不能履行、或需要延期履行的理由的有效证明文件。按不可抗力事件对履行本合同的影响程度，由
> 各
> 方协商决定是否解除本合同、部分免除或变更本合同责任，或延期履行本合同。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国民法典 / 第五百九十条；相似度：0.358247；candidate_only。
> 当事人一方因不可抗力不能履行合同的，根据不可抗力的影响，部分或者全部免除责任，但是法律另有规定的除外。因不可抗力不能履行合同的，应当及时通知对方，以减轻可能给对方造成的损失，并应当在合理期限内提供证明。
> 当事人迟延履行后发生不可抗力的，不免除其违约责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13629, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国海商法 / 第一百六十七条；相似度：0.304762；candidate_only。
> 起拖前，因不可抗力或者其他不能归责于双方的原因致使合同不能履行的，双方均可以解除合同，并互相不承担赔偿责任。除合同另有约定外，拖航费已经支付的，承拖方应当退还给被拖方。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 16543, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国生态环境法典 / 第一千一百一十九条；相似度：0.265943；candidate_only。
> 违反本法规定，有下列情形之一的，由生态环境主管部门没收燃用高污染燃料的设施、燃煤供热锅炉并组织拆除，处二万元以上二十万元以下的罚款：
> （一）在禁燃区内新建、扩建燃用高污染燃料的设施；
> （二）在禁燃区内未停止燃用高污染燃料；
> （三）在城市集中供热管网覆盖地区新建、扩建分散燃煤供热锅炉；
> （四）未在要求期限内拆除已建成的不能达标排放的燃煤供热锅炉。
> 违反本法规定，生产、进口、销售不符合规定标准或者要求的锅炉的，由市场监督管理部门责令改正，没收违法所得，并处二万元以上二十万元以下的罚款；使用不符合规定
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 19328, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 13. 争议解决

原文偏移：[3741, 3808)，按 Python Unicode 字符计数。

> 第十
> 二
> 条
> 争议解决方式
> 本合同项下发生的一切争议，
> 各
> 方均应当协商解决；协商不成的，任何一方均可向
> 有管辖权的人民法院提起诉讼。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国海域使用管理法 / 第三十一条；相似度：0.332627；candidate_only。
> 因海域使用权发生争议，当事人协商解决不成的，由县级以上人民政府海洋行政主管部门调解；当事人也可以直接向人民法院提起诉讼。
> 在海域使用权争议解决前，任何一方不得改变海域使用现状。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 16717, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国行政诉讼法 / 第二十一条；相似度：0.317544；candidate_only。
> 两个以上人民法院都有管辖权的案件，原告可以选择其中一个人民法院提起诉讼。原告向两个以上有管辖权的人民法院提起诉讼的，由最先立案的人民法院管辖。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 23214, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民事诉讼法 / 第三十八条；相似度：0.315343；candidate_only。
> 有管辖权的人民法院由于特殊原因，不能行使管辖权的，由上级人民法院指定管辖。
> 人民法院之间因管辖权发生争议，由争议双方协商解决；协商解决不了的，报请它们的共同上级人民法院指定管辖。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 12565, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 14. 期限终止

原文偏移：[3809, 4195)，按 Python Unicode 字符计数。

> 第
> 十三
> 条
> 其他
> 1.本合同自
> 各
> 方签字盖章之日起生效。
> 2.本合同到期后如
> 各
> 方同意继续合作的，应当重新签订合同。
> 3.本合同签订后如出现法律、法规和政策等变化的，按照新法律、法规和政策规定执行。
> 4.本合同未尽事宜，由
> 各
> 方协商解决并签订补充协议。
> 5.本合同一式
> 份，甲方执
> 份，乙方执
> 份，
> 丙
> 方执
> 份，各份合同具有同等法律效力。
> 6.其他:
> 。
> （以下无正文）
> （本页为合同签章页）
> 甲方
> (盖章)
> ：
> 法定代表人
> 或
> 委托代理人
> （签字）
> ：
> 通讯地址：
> 联系人：
> 联系电话：
> 电子邮箱：
> 签约日期：
> 年
> 月
> 日
> 乙方
> (盖章)
> ：
> 法定代表人
> 或
> 委托代理人
> （签字）：
> 联系人：
> 联系电话：
> 电子邮箱：
> 签约日期：
> 年
> 月
> 日
> 丙
> 方
> (盖章)
> ：
> 法定代表人
> 或
> 委托代理人
> （签字）：
> 联系人：
> 联系电话：
> 电子邮箱：
> 签约日期：
> 年
> 月
> 日

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国海上交通安全法 / 第一百零三条；相似度：0.337118；candidate_only。
> 船舶在海上航行、停泊、作业，有下列情形之一的，由海事管理机构责令改正，对违法船舶的所有人、经营人或者管理人处二万元以上二十万元以下的罚款，对船长、责任船员处二千元以上二万元以下的罚款，暂扣船员适任证书三个月至十二个月；情节严重的，吊销船长、责任船员的船员适任证书：
> （一）船舶进出港口、锚地或者通过桥区水域、海峡、狭水道、重要渔业水域、通航船舶密集的区域、船舶定线区、交通管制区时，未加强瞭望、保持安全航速并遵守前述区域的特殊航行规则；
> （二）未按照有关规定显示信号、悬挂标志或者保持足够的富余水深；
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 15770, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国药品管理法 / 第一百二十四条；相似度：0.33412；candidate_only。
> 违反本法规定，有下列行为之一的，没收违法生产、进口、销售的药品和违法所得以及专门用于违法生产的原料、辅料、包装材料和生产设备，责令停产停业整顿，并处违法生产、进口、销售的药品货值金额十五倍以上三十倍以下的罚款；货值金额不足十万元的，按十万元计算；情节严重的，吊销药品批准证明文件直至吊销药品生产许可证、药品经营许可证或者医疗机构制剂许可证，对法定代表人、主要负责人、直接负责的主管人员和其他责任人员，没收违法行为发生期间自本单位所获收入，并处所获收入百分之三十以上三倍以下的罚款，十年直至终身禁止从事
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 22765, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国传染病防治法 / 第一百零四条；相似度：0.325834；candidate_only。
> 违反本法规定，医疗机构有下列情形之一的，由县级以上人民政府疾病预防控制部门责令改正，给予警告或者通报批评，可以并处十万元以下罚款；情节严重的，可以由原发证部门或者原备案部门依法吊销医疗机构执业许可证或者责令停止执业活动，对直接负责的主管人员和其他直接责任人员依法给予处分，并可以由原发证部门责令有关责任人员暂停六个月以上一年以下执业活动直至依法吊销执业证书：
> （一）未按照规定承担本机构的传染病预防、控制工作，医疗机构感染控制任务或者责任区域内的传染病预防工作；
> （二）未按照规定报告传染病疫情，隐瞒
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 1691, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

## 运行记录

阶段：supervisor → clause_extractor → compliance_checker → aggregate

耗时明细（秒，perf_counter）：[{'stage': 'clause_extractor', 'started_at_utc': '2026-10-21T10:41:38.520444+00:00', 'elapsed_seconds': 0.002845}, {'stage': 'compliance_checker', 'started_at_utc': '2026-10-21T10:41:38.523443+00:00', 'elapsed_seconds': 3.161862}]
~~~~

stderr：空。
完整结构化结果：[beijing-market-contracts-t20201022_2118496-20261021T104141689951Z.json](evidence/W2/e2e/beijing-market-contracts-t20201022_2118496-20261021T104141689951Z.json)。

### 3.3 北京市商业办公房屋租赁合同

命令：

~~~~powershell
D:\ZM\基于多Agent协作的合同合规审查系统\.venv\Scripts\python.exe -B -m src.agents.supervisor --input data/raw/chinese_contracts/beijing-market-contracts/texts/t20220614_2739954.txt --review-date 2026-10-21 --output-dir docs\reports\evidence\W2\e2e
~~~~

exit=0；完整stdout如下（未删减条款结果）：

~~~~text
{"mode": "rule_based", "contract_id": "beijing-market-contracts-t20220614_2739954", "status": "success", "elapsed_seconds": 3.850281, "json_path": "D:\\ZM\\基于多Agent协作的合同合规审查系统\\docs\\reports\\evidence\\W2\\e2e\\beijing-market-contracts-t20220614_2739954-20261021T104153934471Z.json", "markdown_path": "D:\\ZM\\基于多Agent协作的合同合规审查系统\\docs\\reports\\evidence\\W2\\e2e\\beijing-market-contracts-t20220614_2739954-20261021T104153934471Z.md"}
# 合同规则审查报告

当前为规则实现，未接 LLM。

- 合同：北京市商业办公房屋租赁合同
- 标识：beijing-market-contracts-t20220614_2739954
- 类型：租赁
- 审查日期：2026-10-21
- 文档性质：公开示范模板，非已签署交易合同
- 来源：https://scjgj.beijing.gov.cn/bsfw/bmfw/sfwbbm/scjyl/202206/t20220614_2739954.html

## 汇总

抽取条款：17；完成校验条款：17。

| 风险信号等级 | 条款数 |
| --- | ---: |
| 高 | 0 |
| 中 | 0 |
| 低 | 0 |
| 未判定 | 17 |

规则风险指数：未判定（null）。
指数是命中规则固定优先级权重的最大值；不是违法概率，也不是 CCL 的 0–4 上游评分。

本次规则未检出风险信号，不代表合同没有风险或审查通过，仍需人工审查。

## 检索边界

候选法条仅表示词法相似，均为 candidate_only，未经适用性确认；相似度不是法律效力或风险概率。
法规状态和日期来自本地来源快照；筛选结果不等于已联网核验审查日全部现行法律。
检索配置：{'indexed_count': 23039, 'as_of': '2026-10-21', 'top_k': 3, 'queried_clause_count': 17, 'candidate_count': 50, 'unique_candidate_count': 30, 'source_sha256': '2c4dd286ceddace1c79bc3c7660f3b4e4b674cedc719ad333b92cf7e37c465bc', 'source_fingerprint': 'a9f5adde212803781d9e4e7b99a28aa655298c7b24d74940a2d6a520c5c03685', 'index_directory': 'D:\\ZM\\基于多Agent协作的合同合规审查系统\\data\\indexes\\laws-chroma\\snapshot-a9f5adde212803781d9e4e7b', 'vector_config': {'alternate_sign': False, 'analyzer': 'char', 'dtype': 'float32', 'kind': 'HashingVectorizer', 'lowercase': True, 'n_features': 2048, 'ngram_range': [2, 4], 'norm': 'l2'}, 'filter_policy': 'sqlite-current-three-dates-v1', 'storage_policy': 'project-cwd-ascii-relative-v1', 'similarity_threshold': 0.12, 'min_bigram_overlap': 3, 'validity_scope': '上游快照状态与日期筛选；未联网认证审查日法律时效。'}

抽取 confidence 为结构/关键词规则启发值，未经概率校准；未判定不能当作低风险。

## 条款级结果

### 1. 其他

原文偏移：[0, 970)，按 Python Unicode 字符计数。

> BF-2022-0611                                              合同编号：
> 北京市商业办公房屋租赁合同
> （示范文本）
> 出租人：
> 承租人：
> 北京市住房和城乡建设委员会
> 北京市市场监督管理局
> 2022年6月
> 说明
> 1．本合同文本为示范文本，由北京市住房和城乡建设委员会、北京市市场监督管理局共同制定。
> 2．本合同文本所称商业办公房屋，是指规划用途或不动产登记证书上登记用途为商业或办公的房屋。
> 3．商业办公房屋出租应当符合国家和本市关于建筑、消防、治安、卫生等方面的规定和标准。
> 4．签订本合同前，双方当事人应当出示有效身份证件。出租人应当向承租人出示房屋权属证书或其他房屋合法来源证明。
> 5．本合同文本【】中选择内容、空格部位填写及其他需要删除或添加的内容，双方当事人应当协商确定。【】中选择内容，以划√方式选定；对于实际情况未发生或双方当事人不作约
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国国旗法 / 第二十四条；相似度：0.394527；candidate_only。
> 本法自1990年10月1日起施行。
> 附：
> 国旗制法说明
> （1949年9月28日中国人民政治协商会议第一届全体会议主席团公布）
> 国旗的形状、颜色两面相同，旗上五星两面相对。为便利计，本件仅以旗杆在左之一面为说明之标准。对于旗杆在右之一面，凡本件所称左均应改右，所称右均应改左。
> （一）旗面为红色，长方形，其长与高为三与二之比，旗面左上方缀黄色五角星五颗。一星较大，其外接圆直径为旗高十分之三，居左；四星较小，其外接圆直径为旗高十分之一，环拱于大星之右。旗杆套为白色。
> （二）五星之位置与画法如下：
> 甲、
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 7825, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国行政许可法 / 第十五条；相似度：0.360073；candidate_only。
> 本法第十二条所列事项，尚未制定法律、行政法规的，地方性法规可以设定行政许可；尚未制定法律、行政法规和地方性法规的，因行政管理的需要，确需立即实施行政许可的，省、自治区、直辖市人民政府规章可以设定临时性的行政许可。临时性的行政许可实施满一年需要继续实施的，应当提请本级人民代表大会及其常务委员会制定地方性法规。
> 地方性法规和省、自治区、直辖市人民政府规章，不得设定应当由国家统一确定的公民、法人或者其他组织的资格、资质的行政许可；不得设定企业或者其他组织的设立登记及其前置性行政许可。其设定的行政许可，
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 23125, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国海上交通安全法 / 第一百零三条；相似度：0.357879；candidate_only。
> 船舶在海上航行、停泊、作业，有下列情形之一的，由海事管理机构责令改正，对违法船舶的所有人、经营人或者管理人处二万元以上二十万元以下的罚款，对船长、责任船员处二千元以上二万元以下的罚款，暂扣船员适任证书三个月至十二个月；情节严重的，吊销船长、责任船员的船员适任证书：
> （一）船舶进出港口、锚地或者通过桥区水域、海峡、狭水道、重要渔业水域、通航船舶密集的区域、船舶定线区、交通管制区时，未加强瞭望、保持安全航速并遵守前述区域的特殊航行规则；
> （二）未按照有关规定显示信号、悬挂标志或者保持足够的富余水深；
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 15770, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 2. 付款

原文偏移：[971, 1370)，按 Python Unicode 字符计数。

> 第一条
> 房屋基本情况
> （一）房屋坐落于北京市
> 区
> ，房屋建筑（大厦）的常用名称为
> ，房屋权属证书或其
> 他房屋合法来源证明
> 记载的坐落为：
> 。
> （二）房屋建筑面积为
> ㎡，房屋的租金、物业管理费及其他根据房屋面积计算的款项均以本款约定的面积为计算基数；房屋所在建筑物的建筑总层数为
> 层，其中地上
> 层，地下
> 层，房屋在第
> 层。房屋的现有状态为【毛坯】【简装】【精装】【
> 】。该房屋平面图见附件
> 1
> 。
> （三）房屋权属证明或合法来源证明为【房屋所有权证】【不动产权证书】【房屋买卖合同】【房屋租赁合同】【
> 】（权属证书或来源证明复印件见附件
> 2
> ）房屋权属证明编号为
> ；房屋【所有权人】【购房人】【
> 】的【姓名】【名称】：
> ；房屋【已】【未】设定抵押。出租人属于转租房屋的，应取得相关权利人的同意。
> （四）租赁房屋用途仅作为【办公】【商业】【
> 】使用。未经出租人书面同意，承租人不得将租赁房屋用于其他用途。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国生态环境法典 / 第一千一百一十九条；相似度：0.325398；candidate_only。
> 违反本法规定，有下列情形之一的，由生态环境主管部门没收燃用高污染燃料的设施、燃煤供热锅炉并组织拆除，处二万元以上二十万元以下的罚款：
> （一）在禁燃区内新建、扩建燃用高污染燃料的设施；
> （二）在禁燃区内未停止燃用高污染燃料；
> （三）在城市集中供热管网覆盖地区新建、扩建分散燃煤供热锅炉；
> （四）未在要求期限内拆除已建成的不能达标排放的燃煤供热锅炉。
> 违反本法规定，生产、进口、销售不符合规定标准或者要求的锅炉的，由市场监督管理部门责令改正，没收违法所得，并处二万元以上二十万元以下的罚款；使用不符合规定
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 19328, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国海上交通安全法 / 第一百零三条；相似度：0.324394；candidate_only。
> 船舶在海上航行、停泊、作业，有下列情形之一的，由海事管理机构责令改正，对违法船舶的所有人、经营人或者管理人处二万元以上二十万元以下的罚款，对船长、责任船员处二千元以上二万元以下的罚款，暂扣船员适任证书三个月至十二个月；情节严重的，吊销船长、责任船员的船员适任证书：
> （一）船舶进出港口、锚地或者通过桥区水域、海峡、狭水道、重要渔业水域、通航船舶密集的区域、船舶定线区、交通管制区时，未加强瞭望、保持安全航速并遵守前述区域的特殊航行规则；
> （二）未按照有关规定显示信号、悬挂标志或者保持足够的富余水深；
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 15770, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国生物安全法 / 第八十五条；相似度：0.318781；candidate_only。
> 本法下列术语的含义：
> （一）生物因子，是指动物、植物、微生物、生物毒素及其他生物活性物质。
> （二）重大新发突发传染病，是指我国境内首次出现或者已经宣布消灭再次发生，或者突然发生，造成或者可能造成公众健康和生命安全严重损害，引起社会恐慌，影响社会稳定的传染病。
> （三）重大新发突发动物疫情，是指我国境内首次发生或者已经宣布消灭的动物疫病再次发生，或者发病率、死亡率较高的潜伏动物疫病突然发生并迅速传播，给养殖业生产安全造成严重威胁、危害，以及可能对公众健康和生命安全造成危害的情形。
> （四）重大新发突发
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 19534, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 3. 其他

原文偏移：[1371, 1484)，按 Python Unicode 字符计数。

> 第二条
> 房屋租赁成交方式
> 该房屋
> 租赁通过下列
> 第【
> 】
> 种
> 方式成交：
> 1.
> 双方
> 当事人
> 自行成交。
> 2.通过房地产经纪机构服务成交，机构名称：
> ，房地产经纪机构备案证明编号：
> ；房地产经纪从业人员信息卡号：
> 。
> 3.
> 。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国城市房地产管理法 / 第五十七条；相似度：0.329006；candidate_only。
> 房地产中介服务机构包括房地产咨询机构、房地产价格评估机构、房地产经纪机构等。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 8711, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国城市房地产管理法 / 第二条；相似度：0.273807；candidate_only。
> 在中华人民共和国城市规划区国有土地（以下简称国有土地）范围内取得房地产开发用地的土地使用权，从事房地产开发、房地产交易，实施房地产管理，应当遵守本法。
> 本法所称房屋，是指土地上的房屋等建筑物及构筑物。
> 本法所称房地产开发，是指在依据本法取得国有土地使用权的土地上进行基础设施、房屋建设的行为。
> 本法所称房地产交易，包括房地产转让、房地产抵押和房屋租赁。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 8656, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国城市房地产管理法 / 第三十条；相似度：0.245639；candidate_only。
> 房地产开发企业是以营利为目的，从事房地产开发和经营的企业。设立房地产开发企业，应当具备下列条件：
> （一）有自己的名称和组织机构；
> （二）有固定的经营场所；
> （三）有符合国务院规定的注册资本；
> （四）有足够的专业技术人员；
> （五）法律、行政法规规定的其他条件。
> 设立房地产开发企业，应当向工商行政管理部门申请设立登记。工商行政管理部门对符合本法规定条件的，应当予以登记，发给营业执照；对不符合本法规定条件的，不予登记。
> 设立有限责任公司、股份有限公司，从事房地产开发经营的，还应当执行公司法的有关规定。
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 8684, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 4. 期限终止

原文偏移：[1485, 1925)，按 Python Unicode 字符计数。

> 第三条
> 租赁期限及交付
> （一）租赁期自
> 年
> 月
> 日至
> 年
> 月
> 日，共计
> 个月
> 天（最长不得超过
> 2
> 0
> 年），免租期自
> 年
> 月
> 日至
> 年
> 月
> 日，共计
> 个月
> 天。出租人应于
> 年
> 月
> 日前将房屋其附属设施设备、
> 等按约定条件交付承租人，同时双方当事人签订《房屋交接验收确认单》（见附件
> 3
> ）。除本合同另有约定的，自房屋交付完成时起，房屋的使用管理责任及发生的电费、
> 等费用即均由承租人承担。
> （二）租赁期满或合同解除后，出租人有权收回房屋，承租人应当交还房屋及
> 其附属设施设备、
> 等
> ，双方当事人应当对房屋和附属设施设备、
> 等进行交验。承租人应当结清应承担的费用，双方当事人应当在《房屋交接验收确认单》中签字或盖章。
> （三）租赁期满，出租人不再继续出租房屋的，应当至少提前【
> 90
> 】
> 【
> 】
> 日书面通知承租人；出租人继续出租房屋的，应当至少提前【
> 90
> 】
> 【
> 】
> 日书面征询承租人续租意见，同等条
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国海商法 / 第一百四十条；相似度：0.409629；candidate_only。
> 出租人应当按照合同约定的时间交付船舶。
> 出租人违反前款规定的，承租人有权解除合同。出租人将船舶延误情况和船舶预期抵达交船港的日期通知承租人的，承租人应当自接到通知时起四十八小时内，将解除合同或者继续租用船舶的决定通知出租人。
> 因出租人的过错延误提供船舶致使承租人遭受损失的，出租人应当承担赔偿责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 16516, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第七百五十八条；相似度：0.397911；candidate_only。
> 当事人约定租赁期限届满租赁物归承租人所有，承租人已经支付大部分租金，但是无力支付剩余租金，出租人因此解除合同收回租赁物，收回的租赁物的价值超过承租人欠付的租金以及其他费用的，承租人可以请求相应返还。
> 当事人约定租赁期限届满租赁物归出租人所有，因租赁物毁损、灭失或者附合、混合于他物致使承租人不能返还的，出租人有权请求承租人给予合理补偿。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13797, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第七百一十六条；相似度：0.394118；candidate_only。
> 承租人经出租人同意，可以将租赁物转租给第三人。承租人转租的，承租人与出租人之间的租赁合同继续有效；第三人造成租赁物损失的，承租人应当赔偿损失。
> 承租人未经出租人同意转租的，出租人可以解除合同。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13755, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 5. 付款

原文偏移：[1926, 2643)，按 Python Unicode 字符计数。

> 第四条
> 租金和押金
> （一）租金按照下列第
> 种方式计价：
> 1.按日计价，
> 日租金单价为人民币（小写）
> 元
> /㎡·
> 日，（大写）
> 元整
> ，合同期内租金总额为人民币（小写）
> 元，（大写）
> 元整。
> 2.按月计价，月租金
> 单价
> 为人民币
> （小写）
> 元
> /㎡·
> 月
> ，（大写）
> 元整
> ，合同期内租金总额为人民币（小写）
> 元，（大写）
> 元整。
> 3.按年计价，年租金
> 单价
> 为人民币
> （小写）
> 元
> /㎡·
> 年
> ，（大写）
> 元整
> ，合同期内租金总额为人民币（小写）
> 元，（大写）
> 元整。
> （二）租金按【月】【季】【半年】【年】【
> 】支付，租金支付日期为：
> 第一期：
> 年
> 月
> 日，（大写）
> 元整
> (￥
> 元
> )；
> 第二期：
> 年
> 月
> 日，（大写）
> 元整
> (￥
> 元
> )；
> 第三期：
> 年
> 月
> 日，（大写）
> 元整
> (￥
> 元
> )；
> 。
> （三）双方当事人选择第【
> 】种付款方式。
> 1．银行汇款
> 出租人账户名称：
> 银行账号：
> 开户行：
> 
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国传染病防治法 / 第一百一十三条；相似度：0.3837；candidate_only。
> 本法中下列用语的含义：
> （一）重大传染病疫情，是指造成或者可能造成公众生命安全和身体健康严重损害的传染病疫情。
> （二）传染病患者、疑似患者，是指根据国务院卫生健康主管部门、疾病预防控制部门发布的传染病诊断标准，符合传染病患者、疑似患者诊断标准的人。
> （三）病原携带者，是指感染传染病病原体无临床症状但能排出病原体的人。
> （四）流行病学调查，是指对人群中疾病或者健康状况的分布及其决定因素进行调查研究，提出疾病预防、控制措施及保健对策。
> （五）人畜共患传染病，是指人与脊椎动物共同罹患的传染病，如鼠疫、
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 1700, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国海上交通安全法 / 第一百零三条；相似度：0.336987；candidate_only。
> 船舶在海上航行、停泊、作业，有下列情形之一的，由海事管理机构责令改正，对违法船舶的所有人、经营人或者管理人处二万元以上二十万元以下的罚款，对船长、责任船员处二千元以上二万元以下的罚款，暂扣船员适任证书三个月至十二个月；情节严重的，吊销船长、责任船员的船员适任证书：
> （一）船舶进出港口、锚地或者通过桥区水域、海峡、狭水道、重要渔业水域、通航船舶密集的区域、船舶定线区、交通管制区时，未加强瞭望、保持安全航速并遵守前述区域的特殊航行规则；
> （二）未按照有关规定显示信号、悬挂标志或者保持足够的富余水深；
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 15770, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国生物安全法 / 第八十五条；相似度：0.336883；candidate_only。
> 本法下列术语的含义：
> （一）生物因子，是指动物、植物、微生物、生物毒素及其他生物活性物质。
> （二）重大新发突发传染病，是指我国境内首次出现或者已经宣布消灭再次发生，或者突然发生，造成或者可能造成公众健康和生命安全严重损害，引起社会恐慌，影响社会稳定的传染病。
> （三）重大新发突发动物疫情，是指我国境内首次发生或者已经宣布消灭的动物疫病再次发生，或者发病率、死亡率较高的潜伏动物疫病突然发生并迅速传播，给养殖业生产安全造成严重威胁、危害，以及可能对公众健康和生命安全造成危害的情形。
> （四）重大新发突发
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 19534, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 6. 付款

原文偏移：[2644, 2910)，按 Python Unicode 字符计数。

> 第五条
> 其他相关费用标准及承担方式
> 租赁期内（包括免租期），下列费用中
> 由承租人承担，其他费用由出租人承担。
> （
> 1）电费，单价为
> 元
> /度；（2）水费，单价为
> 元
> /吨；（3）停车管理费，收费标准为
> ；（
> 4）物业费，收费标准为
> 元
> /月；（5）
> 。
> 除上述费用外，如有其他费用，双方根据有关规定各自承担。如承租人垫付了应由出租人支付的费用，出租人应根据承租人出示的相关缴费凭据向承租人支付相应费用。如出租人垫付了应由承租人支付的费用，承租人应根据出租人出示的相关缴费凭据向出租人支付相应费用；出租人也可以从押金中直接扣除该费用。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国民法典 / 第七百四十三条；相似度：0.383587；candidate_only。
> 出租人有下列情形之一，致使承租人对出卖人行使索赔权利失败的，承租人有权请求出租人承担相应的责任：
> （一）明知租赁物有质量瑕疵而不告知承租人；
> （二）承租人行使索赔权利时，未及时提供必要协助。
> 出租人怠于行使只能由其对出卖人行使的索赔权利，造成承租人损失的，承租人有权请求出租人承担赔偿责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13782, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国海商法 / 第一百四十条；相似度：0.37732；candidate_only。
> 出租人应当按照合同约定的时间交付船舶。
> 出租人违反前款规定的，承租人有权解除合同。出租人将船舶延误情况和船舶预期抵达交船港的日期通知承租人的，承租人应当自接到通知时起四十八小时内，将解除合同或者继续租用船舶的决定通知出租人。
> 因出租人的过错延误提供船舶致使承租人遭受损失的，出租人应当承担赔偿责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 16516, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第七百二十八条；相似度：0.362142；candidate_only。
> 出租人未通知承租人或者有其他妨害承租人行使优先购买权情形的，承租人可以请求出租人承担赔偿责任。但是，出租人与第三人订立的房屋买卖合同的效力不受影响。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13767, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 7. 标的交付

原文偏移：[2911, 3098)，按 Python Unicode 字符计数。

> 第六条
> 市场主体登记
> 租赁房屋【能够】【不能】作为注册登记企业法人等市场主体或非法人组织的住所
> /地址。承租人有住所/地址登记需求的，出租人应在【合同签订】【房屋交付完成】【    】后
> 日内配合承租人办理登记手续，提供登记所需的应由出租人出具的材料。承租人使用租赁房屋作为市场主体或非法人组织住所
> /地址的，应在【退租签订《房屋交接验收确认单》】【
> 】前办理登记迁出手续。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国民法典 / 第七百五十八条；相似度：0.295992；candidate_only。
> 当事人约定租赁期限届满租赁物归承租人所有，承租人已经支付大部分租金，但是无力支付剩余租金，出租人因此解除合同收回租赁物，收回的租赁物的价值超过承租人欠付的租金以及其他费用的，承租人可以请求相应返还。
> 当事人约定租赁期限届满租赁物归出租人所有，因租赁物毁损、灭失或者附合、混合于他物致使承租人不能返还的，出租人有权请求承租人给予合理补偿。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13797, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第七百六十条；相似度：0.289787；candidate_only。
> 融资租赁合同无效，当事人就该情形下租赁物的归属有约定的，按照其约定；没有约定或者约定不明确的，租赁物应当返还出租人。但是，因承租人原因致使合同无效，出租人不请求返还或者返还后会显著降低租赁物效用的，租赁物的所有权归承租人，由承租人给予出租人合理补偿。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13799, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第七百二十六条；相似度：0.284075；candidate_only。
> 出租人出卖租赁房屋的，应当在出卖之前的合理期限内通知承租人，承租人享有以同等条件优先购买的权利；但是，房屋按份共有人行使优先购买权或者出租人将房屋出卖给近亲属的除外。
> 出租人履行通知义务后，承租人在十五日内未明确表示购买的，视为承租人放弃优先购买权。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13765, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 8. 付款

原文偏移：[3099, 3216)，按 Python Unicode 字符计数。

> 第七条
> 免租期及装修
> （一）双方约定免租期的
> ，
> 免租期
> 内承租人不需支付租金。
> （二）承租人对房屋进行装修的，应征得出租人同意
> ，并符合国家和本市的相关规定及物业管理方的要求。
> （三）出租人应配合提供承租人办理装修许可所需要的材料。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国民法典 / 第七百一十六条；相似度：0.348911；candidate_only。
> 承租人经出租人同意，可以将租赁物转租给第三人。承租人转租的，承租人与出租人之间的租赁合同继续有效；第三人造成租赁物损失的，承租人应当赔偿损失。
> 承租人未经出租人同意转租的，出租人可以解除合同。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13755, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第七百四十三条；相似度：0.337606；candidate_only。
> 出租人有下列情形之一，致使承租人对出卖人行使索赔权利失败的，承租人有权请求出租人承担相应的责任：
> （一）明知租赁物有质量瑕疵而不告知承租人；
> （二）承租人行使索赔权利时，未及时提供必要协助。
> 出租人怠于行使只能由其对出卖人行使的索赔权利，造成承租人损失的，承租人有权请求出租人承担赔偿责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13782, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国海商法 / 第一百三十二条；相似度：0.327326；candidate_only。
> 出租人应当提供约定的船舶；经承租人同意，可以更换船舶。出租人提供或者更换的船舶不符合合同约定的，承租人有权拒绝或者解除合同。
> 因出租人的过错未提供约定的船舶致使承租人遭受损失的，出租人应当承担赔偿责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 16508, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 9. 违约责任

原文偏移：[3217, 3784)，按 Python Unicode 字符计数。

> 第
> 八
> 条
> 房屋使用及维护
> （一）出租人保证房屋的建筑结构和设施设备符合建筑、消防、治安、卫生等方面的安全条件，室内装修符合国家有关标准，不危及人身安全；承租人保证遵守国家和本市的相关法律法规以及房屋所在楼宇的物业管理规约，合理使用房屋，不擅自变动房屋建筑主体及承重结构和擅自拆改室内设施设备。
> （二）出租人同意承租人【装饰装修】【增设附属设施】【增设设备】【
> 】的，租赁期满或合同终止后，上述约定事项按【由承租人拆除并恢复原状】【折价归出租人所有】【无偿归出租人所有】【
> 】方式处置。
> （三）租赁期内，双方当事人应共同保障房屋及其附属物品、附属设施设备处于正常使用和安全的状态：
> 1.对于房屋及其附属物品、附属设施设备因自然属性或合理使用等原因损毁的，承租人应当及时通知出租人修复。出租人应当在接到承租人通知后______日内进行维修。
> 逾期不维修的，承租人可代为维修，费用由出租人承担。因维修、更
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国海商法 / 第一百四十条；相似度：0.461012；candidate_only。
> 出租人应当按照合同约定的时间交付船舶。
> 出租人违反前款规定的，承租人有权解除合同。出租人将船舶延误情况和船舶预期抵达交船港的日期通知承租人的，承租人应当自接到通知时起四十八小时内，将解除合同或者继续租用船舶的决定通知出租人。
> 因出租人的过错延误提供船舶致使承租人遭受损失的，出租人应当承担赔偿责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 16516, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第七百一十三条；相似度：0.446817；candidate_only。
> 承租人在租赁物需要维修时可以请求出租人在合理期限内维修。出租人未履行维修义务的，承租人可以自行维修，维修费用由出租人负担。因维修租赁物影响承租人使用的，应当相应减少租金或者延长租期。
> 因承租人的过错致使租赁物需要维修的，出租人不承担前款规定的维修义务。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13752, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第七百五十八条；相似度：0.438407；candidate_only。
> 当事人约定租赁期限届满租赁物归承租人所有，承租人已经支付大部分租金，但是无力支付剩余租金，出租人因此解除合同收回租赁物，收回的租赁物的价值超过承租人欠付的租金以及其他费用的，承租人可以请求相应返还。
> 当事人约定租赁期限届满租赁物归出租人所有，因租赁物毁损、灭失或者附合、混合于他物致使承租人不能返还的，出租人有权请求承租人给予合理补偿。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13797, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 10. 其他

原文偏移：[3785, 3815)，按 Python Unicode 字符计数。

> 第九条
> 转租
> 出租人【同意】【不同意】承租人
> 转租
> 房屋
> 。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国民法典 / 第七百一十六条；相似度：0.216811；candidate_only。
> 承租人经出租人同意，可以将租赁物转租给第三人。承租人转租的，承租人与出租人之间的租赁合同继续有效；第三人造成租赁物损失的，承租人应当赔偿损失。
> 承租人未经出租人同意转租的，出租人可以解除合同。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13755, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第七百二十六条；相似度：0.211497；candidate_only。
> 出租人出卖租赁房屋的，应当在出卖之前的合理期限内通知承租人，承租人享有以同等条件优先购买的权利；但是，房屋按份共有人行使优先购买权或者出租人将房屋出卖给近亲属的除外。
> 出租人履行通知义务后，承租人在十五日内未明确表示购买的，视为承租人放弃优先购买权。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13765, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第七百一十七条；相似度：0.200546；candidate_only。
> 承租人经出租人同意将租赁物转租给第三人，转租期限超过承租人剩余租赁期限的，超过部分的约定对出租人不具有法律约束力，但是出租人与承租人另有约定的除外。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13756, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 11. 权利义务

原文偏移：[3816, 4040)，按 Python Unicode 字符计数。

> 第十条
> 其他情况
> （一）租赁期内出租人出卖房屋的，应当至少在出卖前
> 天通知承租人，
> 承租人享有以同等条件优先购买的权利
> ，且不得影响承租人正常使用该房屋。承租人应当在收到出租人书面通知后
> 15日内书面回复是否行使优先购买权，逾期未回复或
> 未明确表示购买的，视为承租人放弃优先购买权
> 。
> （二）由【出租人】【承租人】【
> 】向房屋所在地租赁管理部门办理租赁合同登记备案。
> （三）租赁期
> 内
> 该房屋被征收、拆迁或者
> 的，双方当事人依照法律法规、政策执行。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国民法典 / 第七百二十六条；相似度：0.570761；candidate_only。
> 出租人出卖租赁房屋的，应当在出卖之前的合理期限内通知承租人，承租人享有以同等条件优先购买的权利；但是，房屋按份共有人行使优先购买权或者出租人将房屋出卖给近亲属的除外。
> 出租人履行通知义务后，承租人在十五日内未明确表示购买的，视为承租人放弃优先购买权。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13765, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第七百一十六条；相似度：0.398817；candidate_only。
> 承租人经出租人同意，可以将租赁物转租给第三人。承租人转租的，承租人与出租人之间的租赁合同继续有效；第三人造成租赁物损失的，承租人应当赔偿损失。
> 承租人未经出租人同意转租的，出租人可以解除合同。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13755, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第七百二十八条；相似度：0.393077；candidate_only。
> 出租人未通知承租人或者有其他妨害承租人行使优先购买权情形的，承租人可以请求出租人承担赔偿责任。但是，出租人与第三人订立的房屋买卖合同的效力不受影响。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13767, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 12. 期限终止

原文偏移：[4041, 4568)，按 Python Unicode 字符计数。

> 第十一条
> 合同解除
> （一）经双方当事人协商一致，可以解除本合同。
> （二）因不可抗力致使合同无法继续履行的，应当通知对方当事人，本合同自通知到达对方当事人时解除。
> （三）因一方当事人
> 故意隐瞒与订立合同有关的重要事实或者提供虚假情况的
> ，另一方当事人有权解除合同
> 。
> （四）出租人有下列情形之一的，非因承租人原因致使承租人无法使用房屋的，承租人有权单方解除合同：
> 1．迟延交付房屋达
> 日的。
> 2．无权出租房屋的。
> 3．租赁房屋违反国家和本市相关法律法规规章等强制性规定的。
> 4．不承担约定的维修义务或不缴纳应当由出租人承担的费用，致使承租人无法正常使用房屋的。
> 5．
> 。
> （五）承租人有下列情形之一的，出租人有权单方解除本合同，收回房屋：
> 1．不按照约定支付租金达
> 日的。
> 2．欠缴各类费用达
> 元的。
> 3．擅自将房屋转租的。
> 4．擅自改变房屋用途的。
> 5
> ．拆改变动、损坏房屋建筑主体、承重结构或擅自改
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国海商法 / 第一百四十条；相似度：0.419409；candidate_only。
> 出租人应当按照合同约定的时间交付船舶。
> 出租人违反前款规定的，承租人有权解除合同。出租人将船舶延误情况和船舶预期抵达交船港的日期通知承租人的，承租人应当自接到通知时起四十八小时内，将解除合同或者继续租用船舶的决定通知出租人。
> 因出租人的过错延误提供船舶致使承租人遭受损失的，出租人应当承担赔偿责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 16516, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国海商法 / 第一百三十三条；相似度：0.402473；candidate_only。
> 出租人在约定的受载期限内未能提供船舶的，承租人有权解除合同。但是，出租人将船舶延误情况和船舶预期抵达装货港的日期通知承租人的，承租人应当自收到通知时起四十八小时内，将是否解除合同的决定通知出租人。
> 因出租人的过错延误提供船舶致使承租人遭受损失的，出租人应当承担赔偿责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 16509, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国种子法 / 第九十条；相似度：0.387845；candidate_only。
> 本法下列用语的含义是：
> （一）种质资源是指选育植物新品种的基础材料，包括各种植物的栽培种、野生种的繁殖材料以及利用上述繁殖材料人工创造的各种植物的遗传材料。
> （二）品种是指经过人工选育或者发现并经过改良，形态特征和生物学特性一致，遗传性状相对稳定的植物群体。
> （三）主要农作物是指稻、小麦、玉米、棉花、大豆。
> （四）主要林木由国务院林业草原主管部门确定并公布；省、自治区、直辖市人民政府林业草原主管部门可以在国务院林业草原主管部门确定的主要林木之外确定其他八种以下的主要林木。
> （五）林木良种是指通过
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 21037, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 13. 违约责任

原文偏移：[4569, 5074)，按 Python Unicode 字符计数。

> 第十二条
> 违约责任
> （一）出租人违反第六条约定或者有第十一条第（四）项约定情形的，应按月租金的
> %向承租人支付违约金。
> 承租人有第十一条第（五）项约定情形的，应按月租金的
> %向出租人支付违约金，出租人可要求承租人将房屋恢复原状或赔偿相应损失。
> （二）除本合同第十一条约定情形外，租赁期内出租人需提前收回房屋的，或承租人需提前退租的，应至少提前
> 日书面通知对方，按月租金的         %向对方支付违约金，并赔偿由此给另一方造成的损失。出租人应退还承租人已交纳且未发生的租金及费用。
> （三）出租人未按约定及时维修，保证房屋及其附属设备设施处于正常可使用和安全状态，造成承租人人身、财产损失的，出租人先行承担赔偿责任，出租人有权向设备供应方等第三方追偿；承租人损害公共利益和相邻关系人合法权益，或因不当使用行为导致房屋及其附属设备设施受损（自然损耗除外）的，应承担相应责任。
> （四）出租人未按约定时间
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国海商法 / 第一百四十条；相似度：0.481683；candidate_only。
> 出租人应当按照合同约定的时间交付船舶。
> 出租人违反前款规定的，承租人有权解除合同。出租人将船舶延误情况和船舶预期抵达交船港的日期通知承租人的，承租人应当自接到通知时起四十八小时内，将解除合同或者继续租用船舶的决定通知出租人。
> 因出租人的过错延误提供船舶致使承租人遭受损失的，出租人应当承担赔偿责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 16516, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国海商法 / 第一百三十三条；相似度：0.449053；candidate_only。
> 出租人在约定的受载期限内未能提供船舶的，承租人有权解除合同。但是，出租人将船舶延误情况和船舶预期抵达装货港的日期通知承租人的，承租人应当自收到通知时起四十八小时内，将是否解除合同的决定通知出租人。
> 因出租人的过错延误提供船舶致使承租人遭受损失的，出租人应当承担赔偿责任。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 16509, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第七百五十八条；相似度：0.438616；candidate_only。
> 当事人约定租赁期限届满租赁物归承租人所有，承租人已经支付大部分租金，但是无力支付剩余租金，出租人因此解除合同收回租赁物，收回的租赁物的价值超过承租人欠付的租金以及其他费用的，承租人可以请求相应返还。
> 当事人约定租赁期限届满租赁物归出租人所有，因租赁物毁损、灭失或者附合、混合于他物致使承租人不能返还的，出租人有权请求承租人给予合理补偿。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13797, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 14. 权利义务

原文偏移：[5075, 5252)，按 Python Unicode 字符计数。

> 第十三条
> 送达
> 双方当事人保证在本合同中记载的通讯地址、联系电话均真实有效。任何根据本合同发出的文件，均应当采用书面形式，以【邮政快递】【邮寄挂号信】【
> 】方式送达对方。任何一方变更通讯地址、联系电话的，应当自变更之日起________日内书面通知其他当事人。变更的一方未履行通知义务导致送达不能的，对方当事人按照约定的通讯地址进行送达的，视为有效送达。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国企业破产法 / 第十八条；相似度：0.308136；candidate_only。
> 人民法院受理破产申请后，管理人对破产申请受理前成立而债务人和对方当事人均未履行完毕的合同有权决定解除或者继续履行，并通知对方当事人。管理人自破产申请受理之日起二个月内未通知对方当事人，或者自收到对方当事人催告之日起三十日内未答复的，视为解除合同。
> 管理人决定继续履行合同的，对方当事人应当履行；但是，对方当事人有权要求管理人提供担保。管理人不提供担保的，视为解除合同。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 1418, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国民法典 / 第七百零七条；相似度：0.273919；candidate_only。
> 租赁期限六个月以上的，应当采用书面形式。当事人未采用书面形式，无法确定租赁期限的，视为不定期租赁。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 13746, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国律师法 / 第四十九条；相似度：0.264685；candidate_only。
> 律师有下列行为之一的，由设区的市级或者直辖市的区人民政府司法行政部门给予停止执业六个月以上一年以下的处罚，可以处五万元以下的罚款；有违法所得的，没收违法所得；情节严重的，由省、自治区、直辖市人民政府司法行政部门吊销其律师执业证书；构成犯罪的，依法追究刑事责任：
> （一）违反规定会见法官、检察官、仲裁员以及其他有关工作人员，或者以其他不正当方式影响依法办理案件的；
> （二）向法官、检察官、仲裁员以及其他有关工作人员行贿，介绍贿赂或者指使、诱导当事人行贿的；
> （三）向司法行政部门提供虚假材料或者有其他弄
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 10655, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 15. 争议解决

原文偏移：[5253, 5371)，按 Python Unicode 字符计数。

> 第十四条
> 争议解决方式
> 本合同在履行过程中发生的争议，由双方当事人协商解决，也可以通过有关行业组织、社会组织调解；协商或调解不成的，按照下列第【
> 】种方式解决：
> （一）依法向房屋所在地的人民法院提起诉讼。
> （二）向
> 仲裁委员会申请仲裁。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国劳动法 / 第八十四条；相似度：0.352966；candidate_only。
> 因签订集体合同发生争议，当事人协商解决不成的，当地人民政府劳动行政部门可以组织有关各方协调处理。
> 因履行集体合同发生争议，当事人协商解决不成的，可以向劳动争议仲裁委员会申请仲裁；对仲裁裁决不服的，可以自收到仲裁裁决书之日起十五日内向人民法院提起诉讼。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 5789, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国生态环境法典 / 第一千零七十七条；相似度：0.34823；candidate_only。
> 污染环境、 破坏生态等侵害他人合法权益的，可以由当事人协商解决，也可以向负有生态环境保护监督管理职责的部门、机构申请调解处理；调解不成的，可以向人民法院提起诉讼。当事人也可以直接向人民法院提起诉讼。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 19286, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国劳动法 / 第七十九条；相似度：0.344408；candidate_only。
> 劳动争议发生后，当事人可以向本单位劳动争议调解委员会申请调解；调解不成，当事人一方要求仲裁的，可以向劳动争议仲裁委员会申请仲裁。当事人一方也可以直接向劳动争议仲裁委员会申请仲裁。对仲裁裁决不服的，可以向人民法院提起诉讼。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 5784, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 16. 其他

原文偏移：[5372, 5385)，按 Python Unicode 字符计数。

> 第十五条
> 其他约定事项
> 。

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国行政许可法 / 第十七条；相似度：0.186871；candidate_only。
> 除本法第十四条、第十五条规定的外，其他规范性文件一律不得设定行政许可。
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 23127, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国保险法 / 第十八条；相似度：0.175146；candidate_only。
> 保险合同应当包括下列事项：
> （一）保险人的名称和住所；
> （二）投保人、被保险人的姓名或者名称、住所，以及人身保险的受益人的姓名或者名称、住所；
> （三）保险标的；
> （四）保险责任和责任免除；
> （五）保险期间和保险责任开始时间；
> （六）保险金额；
> （七）保险费以及支付办法；
> （八）保险金赔偿或者给付办法；
> （九）违约责任和争议处理；
> （十）订立合同的年、月、日。
> 投保人和保险人可以约定与保险有关的其他事项。
> 受益人是指人身保险合同中由被保险人或者投保人指定的享有保险金请求权的人。投保人、被保险人可以
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 1959, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

### 17. 期限终止

原文偏移：[5386, 6652)，按 Python Unicode 字符计数。

> 第十六条
> 合同生效及特别约定
> （一）本合同自甲乙双方签字（盖章）之日起生效。
> （二）本合同一式
> 份，其中出租人执
> 份，承租人执
> 份，租赁登记备案部门执一份，房地产经纪机构执一份（通过房地产经纪机构成交的），具有同等法律效力。合同附件是合同不可分割的部分，与本合同具有同等法律效力。
> （三）
> 本合同生效后，甲乙双方对本合同中未约定或约定不明的内容签订书面协议进行补充，补充协议与本合同具有同等法律效力。对本合同的解除，应当采用书面形式。
> （四）
> 。
> 出租人（签字或盖章）：               承租人（签字或盖章）：
> 【法定代表人】（签字或盖章）：          【法定代表人】（签字或盖章）：
> 【委托代理人】（签字或盖章）：          【委托代理人】（签字或盖章）：
> 签订时间：年月日                    签订时间：年月日
> 附件
> 1
> 房屋平面图
> 附件
> 2
> 房屋合
> （仅显示片段；完整原文可按偏移回溯。）

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 检索结果仅为候选依据，未确认适用。

依据法条：以下均为检索候选，需核对适用性。

- 中华人民共和国种子法 / 第九十条；相似度：0.389268；candidate_only。
> 本法下列用语的含义是：
> （一）种质资源是指选育植物新品种的基础材料，包括各种植物的栽培种、野生种的繁殖材料以及利用上述繁殖材料人工创造的各种植物的遗传材料。
> （二）品种是指经过人工选育或者发现并经过改良，形态特征和生物学特性一致，遗传性状相对稳定的植物群体。
> （三）主要农作物是指稻、小麦、玉米、棉花、大豆。
> （四）主要林木由国务院林业草原主管部门确定并公布；省、自治区、直辖市人民政府林业草原主管部门可以在国务院林业草原主管部门确定的主要林木之外确定其他八种以下的主要林木。
> （五）林木良种是指通过
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 21037, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国海上交通安全法 / 第一百零三条；相似度：0.38813；candidate_only。
> 船舶在海上航行、停泊、作业，有下列情形之一的，由海事管理机构责令改正，对违法船舶的所有人、经营人或者管理人处二万元以上二十万元以下的罚款，对船长、责任船员处二千元以上二万元以下的罚款，暂扣船员适任证书三个月至十二个月；情节严重的，吊销船长、责任船员的船员适任证书：
> （一）船舶进出港口、锚地或者通过桥区水域、海峡、狭水道、重要渔业水域、通航船舶密集的区域、船舶定线区、交通管制区时，未加强瞭望、保持安全航速并遵守前述区域的特殊航行规则；
> （二）未按照有关规定显示信号、悬挂标志或者保持足够的富余水深；
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 15770, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}
- 中华人民共和国证券法 / 第八十条；相似度：0.381597；candidate_only。
> 发生可能对上市公司、股票在国务院批准的其他全国性证券交易场所交易的公司的股票交易价格产生较大影响的重大事件，投资者尚未得知时，公司应当立即将有关该重大事件的情况向国务院证券监督管理机构和证券交易场所报送临时报告，并予公告，说明事件的起因、目前的状态和可能产生的法律后果。
> 前款所称重大事件包括：
> （一）公司的经营方针和经营范围的重大变化；
> （二）公司的重大投资行为，公司在一年内购买、出售重大资产超过公司资产总额百分之三十，或者公司营业用主要资产的抵押、质押、出售或者报废一次超过该资产的百分之三十；
> （仅显示片段；完整原文可按偏移回溯。）
  来源：{'dataset': 'china-law-mcp', 'license': 'MIT', 'license_url': 'https://opensource.org/license/mit', 'path': 'data/raw/chinese_contracts/china-law-mcp/china-law-mcp-main/data/laws.db', 'record_id': 23564, 'split': None, 'upstream_url': 'https://github.com/thu-lawyer/china-law-mcp'}

## 运行记录

阶段：supervisor → clause_extractor → compliance_checker → aggregate

耗时明细（秒，perf_counter）：[{'stage': 'clause_extractor', 'started_at_utc': '2026-10-21T10:41:50.252465+00:00', 'elapsed_seconds': 0.002513}, {'stage': 'compliance_checker', 'started_at_utc': '2026-10-21T10:41:50.255748+00:00', 'elapsed_seconds': 3.669334}]
~~~~

stderr：空。
完整结构化结果：[beijing-market-contracts-t20220614_2739954-20261021T104153934471Z.json](evidence/W2/e2e/beijing-market-contracts-t20220614_2739954-20261021T104153934471Z.json)。

## 4. 测试结果


~~~~powershell
D:\ZM\基于多Agent协作的合同合规审查系统\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
~~~~

退出码0；99项全部ok，无失败、无跳过。测试包括原CUAD510份全文/全部span、CCL标签和split保留、中文P0门禁/来源防篡改/去重、真实DOCX/PDF读取、精确偏移、真实Chroma持久化与跨进程、时效门禁、无匹配、规则否定与量尺、依赖顺序、状态合并和三节点故障注入。故障注入夹具仅用于单元测试，不充当业务结果。
完整逐项原输出：

~~~~text
test_ascii_and_edges_describe_the_actual_graph (test_agents.AgentGraphTests.test_ascii_and_edges_describe_the_actual_graph) ... ok
test_real_record_runs_all_stubs_without_mutation (test_agents.AgentGraphTests.test_real_record_runs_all_stubs_without_mutation) ... ok
test_three_specialists_reach_a_barrier_concurrently (test_agents.AgentGraphTests.test_three_specialists_reach_a_barrier_concurrently) ... ok
test_actual_dapeach_content_review_changes_only_derived_classification (test_chinese_pipeline.ChinesePipelineTests.test_actual_dapeach_content_review_changes_only_derived_classification) ... ok
test_approved_dataset_cannot_read_the_other_dataset_original (test_chinese_pipeline.ChinesePipelineTests.test_approved_dataset_cannot_read_the_other_dataset_original) ... ok
test_attachment_hashes_and_dataset_scoping_are_checked (test_chinese_pipeline.ChinesePipelineTests.test_attachment_hashes_and_dataset_scoping_are_checked) ... ok
test_changed_original_hash_is_rejected (test_chinese_pipeline.ChinesePipelineTests.test_changed_original_hash_is_rejected) ... ok
test_content_review_is_scoped_to_the_real_id_and_rejects_source_drift (test_chinese_pipeline.ChinesePipelineTests.test_content_review_is_scoped_to_the_real_id_and_rejects_source_drift) ... ok
test_count_of_fifty_does_not_replace_five_category_gate (test_chinese_pipeline.ChinesePipelineTests.test_count_of_fifty_does_not_replace_five_category_gate) ... ok
test_cross_source_duplicate_fulltext_keeps_market_with_alias_provenance (test_chinese_pipeline.ChinesePipelineTests.test_cross_source_duplicate_fulltext_keeps_market_with_alias_provenance) ... ok
test_default_p0_gate_preserves_existing_outputs (test_chinese_pipeline.ChinesePipelineTests.test_default_p0_gate_preserves_existing_outputs) ... ok
test_duplicate_fulltext_is_not_counted_as_another_contract (test_chinese_pipeline.ChinesePipelineTests.test_duplicate_fulltext_is_not_counted_as_another_contract) ... ok
test_exact_text_views_respect_test_then_dev_without_mutating_source (test_chinese_pipeline.ChinesePipelineTests.test_exact_text_views_respect_test_then_dev_without_mutating_source) ... ok
test_generated_or_edited_text_fails_even_with_a_matching_text_sidecar (test_chinese_pipeline.ChinesePipelineTests.test_generated_or_edited_text_fails_even_with_a_matching_text_sidecar) ... ok
test_html_extraction_ignores_navigation_scripts_and_preserves_entities (test_chinese_pipeline.ChinesePipelineTests.test_html_extraction_ignores_navigation_scripts_and_preserves_entities) ... ok
test_literal_unicode_line_separator_does_not_split_jsonl_records (test_chinese_pipeline.ChinesePipelineTests.test_literal_unicode_line_separator_does_not_split_jsonl_records) ... ok
test_market_selector_and_license_are_checked_independently (test_chinese_pipeline.ChinesePipelineTests.test_market_selector_and_license_are_checked_independently) ... ok
test_missing_original_is_rejected (test_chinese_pipeline.ChinesePipelineTests.test_missing_original_is_rejected) ... ok
test_p0_gate_cannot_be_disabled (test_chinese_pipeline.ChinesePipelineTests.test_p0_gate_cannot_be_disabled) ... ok
test_p0_gate_fails_before_opening_any_outputs (test_chinese_pipeline.ChinesePipelineTests.test_p0_gate_fails_before_opening_any_outputs) ... ok
test_same_title_and_explicit_template_number_deduplicate_different_formatting (test_chinese_pipeline.ChinesePipelineTests.test_same_title_and_explicit_template_number_deduplicate_different_formatting) ... ok
test_same_title_different_template_number_is_not_silently_discarded (test_chinese_pipeline.ChinesePipelineTests.test_same_title_different_template_number_is_not_silently_discarded) ... ok
test_same_title_with_missing_template_number_is_conservatively_counted_once (test_chinese_pipeline.ChinesePipelineTests.test_same_title_with_missing_template_number_is_conservatively_counted_once) ... ok
test_same_title_without_either_number_is_conservatively_counted_once (test_chinese_pipeline.ChinesePipelineTests.test_same_title_without_either_number_is_conservatively_counted_once) ... ok
test_unreviewed_government_license_url_is_rejected (test_chinese_pipeline.ChinesePipelineTests.test_unreviewed_government_license_url_is_rejected) ... ok
test_unsupported_license_external_url_and_path_traversal_are_rejected (test_chinese_pipeline.ChinesePipelineTests.test_unsupported_license_external_url_and_path_traversal_are_rejected) ... ok
test_valid_record_keeps_every_source_field_and_original_text (test_chinese_pipeline.ChinesePipelineTests.test_valid_record_keeps_every_source_field_and_original_text) ... ok
test_daily_penalty_percent_permille_and_nonpenalty (test_compliance.ComplianceTests.test_daily_penalty_percent_permille_and_nonpenalty) ... ok
test_fixed_priorities_exact_evidence_and_max_not_sum (test_compliance.ComplianceTests.test_fixed_priorities_exact_evidence_and_max_not_sum) ... ok
test_invalid_original_offsets_raise_for_supervisor (test_compliance.ComplianceTests.test_invalid_original_offsets_raise_for_supervisor) ... ok
test_labor_contract_law_is_not_old_contract_law (test_compliance.ComplianceTests.test_labor_contract_law_is_not_old_contract_law) ... ok
test_missing_and_empty_extraction_do_not_get_success (test_compliance.ComplianceTests.test_missing_and_empty_extraction_do_not_get_success) ... ok
test_negative_phrases_do_not_raise_absolute_exemption_signal (test_compliance.ComplianceTests.test_negative_phrases_do_not_raise_absolute_exemption_signal) ... ok
test_no_rule_is_unknown_and_retrieval_is_candidate_only (test_compliance.ComplianceTests.test_no_rule_is_unknown_and_retrieval_is_candidate_only) ... ok
test_offline_stub_compatibility (test_compliance.ComplianceTests.test_offline_stub_compatibility) ... ok
test_unilateral_discretion_and_negation (test_compliance.ComplianceTests.test_unilateral_discretion_and_negation) ... ok
test_cases_include_only_real_fulltext (test_data_integrity.DataIntegrityTests.test_cases_include_only_real_fulltext) ... ok
test_ccl_derived_views_have_disjoint_exact_text_groups (test_data_integrity.DataIntegrityTests.test_ccl_derived_views_have_disjoint_exact_text_groups) ... ok
test_ccl_preserves_source_labels_and_splits (test_data_integrity.DataIntegrityTests.test_ccl_preserves_source_labels_and_splits) ... ok
test_chinese_contracts_preserve_source_text_provenance_and_priority (test_data_integrity.DataIntegrityTests.test_chinese_contracts_preserve_source_text_provenance_and_priority) ... ok
test_cuad_text_annotations_and_splits (test_data_integrity.DataIntegrityTests.test_cuad_text_annotations_and_splits) ... ok
test_dapeach_classification_override_has_actual_source_evidence_and_manifest_counts (test_data_integrity.DataIntegrityTests.test_dapeach_classification_override_has_actual_source_evidence_and_manifest_counts) ... ok
test_laws_keep_all_versions_without_importing_database_copy (test_data_integrity.DataIntegrityTests.test_laws_keep_all_versions_without_importing_database_copy) ... ok
test_original_raw_files_unchanged (test_data_integrity.DataIntegrityTests.test_original_raw_files_unchanged) ... ok
test_schema_and_corpus_union (test_data_integrity.DataIntegrityTests.test_schema_and_corpus_union) ... ok
test_archived_single_json_preserves_source_and_removes_runtime_state (test_documents.DocumentLoaderTests.test_archived_single_json_preserves_source_and_removes_runtime_state) ... ok
test_blank_or_scanned_pdf_cannot_succeed_with_empty_text (test_documents.DocumentLoaderTests.test_blank_or_scanned_pdf_cannot_succeed_with_empty_text) ... ok
test_changed_text_at_a_known_source_path_does_not_inherit_false_provenance (test_documents.DocumentLoaderTests.test_changed_text_at_a_known_source_path_does_not_inherit_false_provenance) ... ok
test_docx_body_and_table_order_is_real_document_order (test_documents.DocumentLoaderTests.test_docx_body_and_table_order_is_real_document_order) ... ok
test_docx_nested_table_limitation_is_reported (test_documents.DocumentLoaderTests.test_docx_nested_table_limitation_is_reported) ... ok
test_encrypted_pdf_fails_without_attempting_passwords (test_documents.DocumentLoaderTests.test_encrypted_pdf_fails_without_attempting_passwords) ... ok
test_forged_override_or_source_evidence_cannot_bypass_raw_validation (test_documents.DocumentLoaderTests.test_forged_override_or_source_evidence_cannot_bypass_raw_validation) ... ok
test_invalid_encoding_and_empty_text_are_explicit_errors (test_documents.DocumentLoaderTests.test_invalid_encoding_and_empty_text_are_explicit_errors) ... ok
test_json_array_jsonl_and_clause_record_are_rejected (test_documents.DocumentLoaderTests.test_json_array_jsonl_and_clause_record_are_rejected) ... ok
test_json_single_contract_clears_untrusted_previous_labels (test_documents.DocumentLoaderTests.test_json_single_contract_clears_untrusted_previous_labels) ... ok
test_missing_input_fails_before_any_loader_or_output (test_documents.DocumentLoaderTests.test_missing_input_fails_before_any_loader_or_output) ... ok
test_reviewed_classification_can_use_retained_individual_raw_record (test_documents.DocumentLoaderTests.test_reviewed_classification_can_use_retained_individual_raw_record) ... ok
test_reviewed_classification_validates_real_raw_record_before_preserving_derivative (test_documents.DocumentLoaderTests.test_reviewed_classification_validates_real_raw_record_before_preserving_derivative) ... ok
test_reviewed_classification_without_retained_raw_record_is_not_trusted (test_documents.DocumentLoaderTests.test_reviewed_classification_without_retained_raw_record_is_not_trusted) ... ok
test_same_text_with_corrupt_archive_evidence_stays_local_input (test_documents.DocumentLoaderTests.test_same_text_with_corrupt_archive_evidence_stays_local_input) ... ok
test_same_text_with_verified_archive_recovers_real_template_metadata (test_documents.DocumentLoaderTests.test_same_text_with_verified_archive_recovers_real_template_metadata) ... ok
test_text_pdf_is_actually_extracted_and_blank_pages_reported (test_documents.DocumentLoaderTests.test_text_pdf_is_actually_extracted_and_blank_pages_reported) ... ok
test_utf8_bom_and_crlf_are_preserved_as_loaded_text (test_documents.DocumentLoaderTests.test_utf8_bom_and_crlf_are_preserved_as_loaded_text) ... ok
test_arabic_numbering_does_not_treat_a_decimal_as_a_heading (test_extraction.RuleExtractionTests.test_arabic_numbering_does_not_treat_a_decimal_as_a_heading) ... ok
test_article_boundaries_include_separate_line_titles_and_preamble (test_extraction.RuleExtractionTests.test_article_boundaries_include_separate_line_titles_and_preamble) ... ok
test_blank_paragraph_fallback_does_not_invent_missing_article_titles (test_extraction.RuleExtractionTests.test_blank_paragraph_fallback_does_not_invent_missing_article_titles) ... ok
test_chinese_numbering_fallback_uses_original_sections (test_extraction.RuleExtractionTests.test_chinese_numbering_fallback_uses_original_sections) ... ok
test_empty_input_is_empty_instead_of_success (test_extraction.RuleExtractionTests.test_empty_input_is_empty_instead_of_success) ... ok
test_existing_source_labels_and_risk_scores_are_never_used (test_extraction.RuleExtractionTests.test_existing_source_labels_and_risk_scores_are_never_used) ... ok
test_invalid_mode_or_non_text_input_does_not_silently_succeed (test_extraction.RuleExtractionTests.test_invalid_mode_or_non_text_input_does_not_silently_succeed) ... ok
test_legal_applicability_and_other_classification_remain_explicit (test_extraction.RuleExtractionTests.test_legal_applicability_and_other_classification_remain_explicit) ... ok
test_line_broken_article_number_has_its_own_exact_span_and_heading (test_extraction.RuleExtractionTests.test_line_broken_article_number_has_its_own_exact_span_and_heading) ... ok
test_numbered_subitems_do_not_split_major_articles (test_extraction.RuleExtractionTests.test_numbered_subitems_do_not_split_major_articles) ... ok
test_offline_stub_keeps_the_w1_result_contract (test_extraction.RuleExtractionTests.test_offline_stub_keeps_the_w1_result_contract) ... ok
test_single_line_sentence_fallback_keeps_punctuation (test_extraction.RuleExtractionTests.test_single_line_sentence_fallback_keeps_punctuation) ... ok
test_unicode_crlf_and_repeated_text_keep_exact_original_offsets (test_extraction.RuleExtractionTests.test_unicode_crlf_and_repeated_text_keep_exact_original_offsets) ... ok
test_actual_persistent_count_and_exclusion_reasons (test_rag.RagTests.test_actual_persistent_count_and_exclusion_reasons) ... ok
test_build_does_not_mutate_source_rows (test_rag.RagTests.test_build_does_not_mutate_source_rows) ... ok
test_explicit_vectors_do_not_call_default_model (test_rag.RagTests.test_explicit_vectors_do_not_call_default_model) ... ok
test_native_hnsw_persists_and_queries_in_fresh_process (test_rag.RagTests.test_native_hnsw_persists_and_queries_in_fresh_process) ... ok
test_nested_status_not_top_level_and_three_date_gate (test_rag.RagTests.test_nested_status_not_top_level_and_three_date_gate) ... ok
test_no_match_is_empty_even_if_hash_dimensions_collide (test_rag.RagTests.test_no_match_is_empty_even_if_hash_dimensions_collide) ... ok
test_raw_root_and_children_are_rejected_before_any_write (test_rag.RagTests.test_raw_root_and_children_are_rejected_before_any_write) ... ok
test_reopen_keeps_actual_nearest_and_provenance (test_rag.RagTests.test_reopen_keeps_actual_nearest_and_provenance) ... ok
test_retriever_and_cli_defaults_use_current_utc_plus_eight_date (test_rag.RagTests.test_retriever_and_cli_defaults_use_current_utc_plus_eight_date) ... ok
test_snapshot_date_change_rebuilds_distinct_index (test_rag.RagTests.test_snapshot_date_change_rebuilds_distinct_index) ... ok
test_top_k_validates_and_limits (test_rag.RagTests.test_top_k_validates_and_limits) ... ok
test_checker_failure_is_contained_in_a_readable_report (test_review_graph.ReviewGraphTests.test_checker_failure_is_contained_in_a_readable_report) ... ok
test_cli_input_failure_writes_error_artifacts_and_exits_nonzero (test_review_graph.ReviewGraphTests.test_cli_input_failure_writes_error_artifacts_and_exits_nonzero) ... ok
test_empty_result_does_not_claim_no_risk (test_review_graph.ReviewGraphTests.test_empty_result_does_not_claim_no_risk) ... ok
test_extractor_failure_skips_checker_and_is_visible_in_report (test_review_graph.ReviewGraphTests.test_extractor_failure_skips_checker_and_is_visible_in_report) ... ok
test_invalid_offsets_fail_before_any_legal_review (test_review_graph.ReviewGraphTests.test_invalid_offsets_fail_before_any_legal_review) ... ok
test_no_rule_hit_and_no_law_match_are_honestly_labelled (test_review_graph.ReviewGraphTests.test_no_rule_hit_and_no_law_match_are_honestly_labelled) ... ok
test_partial_coverage_is_not_promoted_to_a_completed_review (test_review_graph.ReviewGraphTests.test_partial_coverage_is_not_promoted_to_a_completed_review) ... ok
test_report_failure_has_independent_finalizer_fallback (test_review_graph.ReviewGraphTests.test_report_failure_has_independent_finalizer_fallback) ... ok
test_report_waits_for_extraction_checker_and_aggregation (test_review_graph.ReviewGraphTests.test_report_waits_for_extraction_checker_and_aggregation) ... ok
test_source_annotations_and_scores_are_not_reused_as_review_results (test_review_graph.ReviewGraphTests.test_source_annotations_and_scores_are_not_reused_as_review_results) ... ok
test_unsupported_mode_is_rejected (test_review_graph.ReviewGraphTests.test_unsupported_mode_is_rejected) ... ok
test_untrusted_html_is_escaped_in_report_excerpts (test_review_graph.ReviewGraphTests.test_untrusted_html_is_escaped_in_report_excerpts) ... ok

----------------------------------------------------------------------
Ran 99 tests in 68.616s

OK
~~~~

命令、每项状态和进程计时：[tests_final.run.json](evidence/W2/tests_final.run.json)。最终复核还修正了覆盖失败时摘要状态未同步的问题；对受影响图/报告另补跑12项全通过，原输出：[review_graph_final.stderr.txt](evidence/W2/review_graph_final.stderr.txt)，进程计时9.25818秒。

## 5. W2 真实用时

首次可靠时钟2026-10-21T03:39:08+00:00至报告采样2026-10-21T10:44:53.316188+00:00，墙钟间隔25545.316秒。包含额度中断、续作等待和工具等待，不能当成持续编码工时；有效编码工时无法可靠分离，不编估计。

|实际命令/阶段|perf_counter实测秒|
|---|---:|
|首次预处理|20.535978|
|分类修正后必要重建预处理|7.210044|
|首次索引构建（后续重开失败，保留）|497.530525|
|路径修复后正式索引重建|608.523739|
|最终全套测试（进程含导入）|75.648583|
|端到端1（进程含导入）|11.978885|
|端到端2（进程含导入）|9.684947|
|端到端3（进程含导入）|12.315283|

分节点耗时和完整开始时刻在e2e_runs.json/timings中，CLI摘要elapsed不含Python启动导入，进程计时包含；二者口径分开，未宣称生产性能。官方请求日志保留真实下载时刻，但不从请求跨度臆算持续人工工时。

## 6. 对 Yuki 六个问题的回答

1. **先确定状态与汇聚依赖，再填节点。** W1三个独立stub能并行，但真实校验依赖条款、报告依赖校验；因此真实图顺序抽取→校验→汇聚→报告，用列表reducer保留事件、错误、计时，避免报告抢跑。
2. **先做中文合同P0。** 已先下载、逐字核验、去重入库58份中文完整商务模板并放在前面，保留英文510份作补充，不把上游合成条款拼装充数。公开模板可支撑中文文本链路验证，但不是实际签署交易样本。
3. **当前为规则实现，未接LLM。** 没有请求key或使用环境旧key。真实LangGraph节点、状态依赖、检索和报告可以验证架构，论文不能把它描述成已完成多LLM语义协商/推理实验或模型效果评估。任务书明确允许规则版完成W2。
4. **现在处理精确泄漏，评估留W5。** 原条款、split和标签保持不变；发现18组跨split精确同文，派生视图按test>dev>train优先，排除18条训练记录；train/dev/test为6776/976/1946行。分组依据是原文SHA256，近似模板家族仍待评估；没有在W2编造准确率。
5. **status没丢，是检查层级不对。** SQLite来源26,196条保留raw_fields.status、law_metadata.status、law_ref[0].status，顶层无status。原23,490/505/1,198/1,003分别为现行有效/已修改/历史/废止；CCL4,327条确实未知。不重标未知为现行；再过滤451未来生效条目，实际活动索引23,039条，仍明确快照时效局限。
6. **关键前置还包括输入证据、离线嵌入、持久化和失败语义。** TXT/DOCX/文字PDF边界明确，精确偏移，候选不等于适用依据，旧标注清空，坏索引不能只验count，需跨独立进程重开/query；本次正是此项验收发现并修复Windows路径问题。来源SHA、日期、向量及storage policy绑定指纹；失败可读且非零退出。

## 7. 中文合同数据扩充结果

两源60条规范化记录，跨源同版alias排除2份，最终58份，完整中文优先，英文510份补充；主源原59条record另排除同BF别名1、明确生活消费维修1，原文件均保留。机器长度/条款/签章门禁之外，五类各做全文阅读，食品批发、农产品收购、企业服务、经营设备/场地租赁均有来源。

|类型|扩充前全部510份|扩充后中文主集|扩充后含英文总集|
|---|---:|---:|---:|
|采购|0|15|15|
|销售|5|8|13|
|劳务|44|9|53|
|租赁|1|3|4|
|其他|460|23|483|

大桃购销按正文收购方/供货方/收购款证据派生纠正为采购，raw不改；原中文类型计数与修正清单分别保留。其他含1份完整15条租赁保证金附属协议，不冒称租赁主合同；若后续论文严格限定主合同，可另设派生视图。

主源：[北京市市场监管局目录](https://scjgj.beijing.gov.cn/bsfw/bmfw/sfwbbm/)，[该局法律声明二（三）](https://scjgj.beijing.gov.cn/sy/dbtz/202003/t20200324_1731834.html)允许局原创内容按资料性公共免费目的善意合理署名转载；补充源[首都之窗](https://www.beijing.gov.cn/fwcj/htsfwb/index.html)依其[声明](https://www.beijing.gov.cn/shouye/zdxx/202512/t20251226_4365275.html)附条件非商业署名使用。不是MIT/CC0或一般商业再分发授权，不搭建政府站点镜像，保持原制定机关、来源、原意和权利信息。
[原始来源台账](../../data/raw/_sources.md)；逐份URL/许可/下载日期/SHA在各源manifest和normalized_contracts.jsonl。真实下载请求与原件均位于规定`data/raw/chinese_contracts/<英文小写连字符名>/`内；旧raw729文件哈希全部未变。
主源请求171次，168个200、robots404一次（记录为无规则文件，不冒称规则存在）、连接重置2次各重试一次成功；最短记录间隔2.085162秒。补充源探目录POST403后停用，没有绕过；独立审计发现早期探目录一次间隔1.587534秒，如实记录为建议2秒的例外，没有篡改日志或声称所有请求都满足2秒。
完整目录命令与真实输出见[chinese_download_dir.txt](evidence/W2/chinese_download_dir.txt)；以下为实际浅层dir：

~~~~text
COMMAND: Get-ChildItem -LiteralPath 'data/raw/chinese_contracts/beijing-market-contracts' | Select-Object Mode,Length,Name | Format-Table -AutoSize | Out-String -Width 180
EXIT_CODE: 0



Mode   Length Name                      

----   ------ ----                      

d-----        evidence                  

d-----        logs                      

d-----        originals                 

d-----        pages                     

d-----        records                   

d-----        texts                     

-a---- 178200 manifest.json             

-a---- 885915 normalized_contracts.jsonl

-a---- 2154   README.md                 

-a---- 7981   _missing.md
~~~~

未采纳：明确LLM生成的ZhiFa-Bench、生成问答、拼装条款/裁判数据；版权不清的第三方目录不入库；台湾法域资料不补大陆主集。少量MIT静态模板虽可候选，本轮官方来源已足量，未继续下载。正文仅附件、含未转文字图片、消费用途或重复格式均未计入。详见[dataset_candidates.md](evidence/W2/dataset_candidates.md)、各新源_missing.md和[chinese_acquisition_review.md](evidence/W2/chinese_acquisition_review.md)。

## 8. 已知问题

### 待 W3 及后续阶段

- W3再实现业务API、Gradio实际交互和OCR；本次页面不改。扫描件、PDF表格顺序、DOCX文本框/修订/嵌套内容仍需相应输入能力。
- 词法向量和五项规则覆盖有限，不能替代法律适用判断；可能误报/漏报。原模板含旧引用、空白填写项和个别网页重复表单，保持原貌并人工复核，不宣称有已验证准确率。
- 法规来源是快照，修订生效日期及后续法律变更需官方核验；旧版本、未知时效与未来生效条目已保守排除。
- W5需按近似模板家族划分、制定真实标注与评价；当前只解决精确同文跨split泄漏，不报告模型指标。
- 本机Windows持久化需从项目根运行，native索引路径必须项目内ASCII相对路径；旧失败索引仅留作诊断，不被新指纹使用。

### 后续需主人决策

- 若论文要验证多LLM协商，需要另定模型/供应商/预算和新key授权；规则版不能代称该实验。本次不需要key。
- 若转商业用途或对外再分发材料，需要按来源实际许可另行处理；本次仅非商业学术资料性使用。
- 当前.venv沿用既有共享依赖环境，本次未安装全局包或修复系统依赖；直接依赖固定实际测试版本，不宣称已验证全新干净环境的安装可复现。
