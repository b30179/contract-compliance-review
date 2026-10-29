# W5 中文合同模板金标准方案与未标注候选

本批已生成 240 条真实公开模板的条款候选，**没有形成人工金标准，没有完成家族冻结或测试集划分**。条款类型、风险、法条、证据意见、难度、A/B 双人标注、一致标记、仲裁与最终标签全部留空。模板正文中的空白当事人、金额、日期保持原样，不补造交易事实。

## 1. 依据与冲突处理

依据为官方定版题目、原始 `TASKS_Codex.md`、Yuki 的 `毕设-W5-金标准口径与抽样方案-2026-10-29.md`，并采用本轮用户明确批准的最新来源分布及 240 条最大余数配额。原方案的“其他25/采购14/劳务9/销售8/租赁4”和每类48条已被更正；不得继续沿用。原方案把模板产生的真实审查记录称作真实业务样本也不成立：真实审查发生不意味着原文是已签署业务合同。

现有 [schema](../data_schema.md) 和 [状态定义](../../src/agents/state.py) 的 `type` 五类只用于抽样分层；它们不是官方销售/采购/服务/雇佣/合作五场景的人工标签，也不是已完成的 LLM 分类。条款金标准需人工标九类条款类型，不能由 `type` 或规则分类自动回填。

|数据边界|用途|
|---|---|
|两个原始中文来源57＋3＝60份|原始公开模板，保留跨源重复；仅重新生成此前缺失的机器边界证据|
|processed中文58份|跨源去重后的真实抽样框，全部为 `language=zh/document_status=public_template`|
|CCL-DRR|上游生成条款，只能另作明确标识的预实验/一致性研究，不替代本批人工金标|
|CUAD英文合同|英文补充材料，其原41类标注与本项目九类不等同，不混入本次中文模板候选|

中文来源许可保留 `BeijingSAMR-NC-Attribution/BeijingGov-NC-Attribution` 及来源 URL；它们是附条件非商业署名资料性使用，不改称 MIT/CC0，不据此发布全站镜像。每条候选的 `notes` 保存真实来源与许可。业务代表性、正式发布范围和论文引用方式须据实际材料另行确认。

### 1.1 完整来源抽样框与生产计数边界

|来源及现有文件|来源记录量|与本批金标的关系|
|---|---:|---|
|`data/processed/clauses.jsonl` / CCL-DRR|9716条上游生成条款|不是完整合同，也不是本项目人工业务金标|
|CCL-DRR法规候选|4327条|来源候选，须核验相关性及适用性|
|`data/processed/contracts.jsonl`|568份：中文58＋英文CUAD 510|中文为本批公开模板候选框；北京市场局57＋北京政府1|
|CUAD上游类别|41类|英文参考标注，不能替代本项目九类人工条款标签|
|china-law-mcp|26196条|含历史/废止版本，审查日及效力需核对|
|`data/processed/laws.jsonl`|30523条＝26196＋4327|法规记录量，不是合同或审查量|
|行政诉讼案例|417篇有全文|不是合同样本，不拿来补足240条金标|

上述来源量沿用已验收W2来源台账，源文件仍受哈希基线保护。任务书所称“真库1条真实业务样本”不能理解为1份已签署合同：所列 `46fc2fb4-365d-44cd-820f-2577c2198139` 对应公开采购模板的实际运行归档；本轮操作前的 [MySQL只读快照](evidence/W5/production_before.json) 实测为7条合同归档、22条审查行，包含历史验收记录，不能据此推出已签署交易数量。当前未获已签署业务合同的代表样本及人工标签，撑不起业务有效性评价的200—300条。

## 2. 统一标注刻度

|层次|取值|本批处理|
|---|---|---|
|人工风险目标/运行等级|高、中、低、未判定|人工按指南判断；本批全部空白，未判定不等于低风险|
|CCL上游参考|0–4，两角色评分之和|只保留来源参考；中文模板无该分数，`risk_score_ref` 空白|
|规则优先级权重|高80/中50/低20，无命中null|工程规则输出，既非人工标签，也不由CCL分数换算|

0–4 对风险等级的映射**尚未人工校准，不采用自动映射**：

|CCL参考值|旧稿映射初案|启用条件|
|---|---|---|
|0|低|待双人独立标注及裁决验证|
|1|低|待双人独立标注及裁决验证|
|2|中|待双人独立标注及裁决验证|
|3|高|待双人独立标注及裁决验证|
|4|高|待双人独立标注及裁决验证|

旧草案的0/1→低、2→中、3/4→高仅为未验证建议，本批不启用，不输出相应伪金标。

人工标注单元是精确原文条款，Unicode偏移为左闭右开。九类固定为法律适用、争议解决、违约责任、保密、付款、期限终止、标的交付、权利义务、其他；主类型单选，次类型需人工说明，不能为了填满类别硬凑。无足够事实时保留未判定及原因；未开始标注时保持空白，二者不同。

人工 `evidence` 必须是该条已提供原文的连续子串。`law_record_ids` 仅填写核验过的真实法规记录ID，条号与审查日/时效需复核；未标注的空白不能等同于人工确认无须法条。人工确认没有直接依据时明确记录需人工检索，不编造法规。`opinion` 以建议、请人工或待人工开头，不宣告违法/无效/合法/安全；本次没有生成意见。

## 3. 边界重测与候选抽样实测

此前缺失的 [clause_boundaries.json](evidence/W5/clause_boundaries.json) 由 [工具](../../scripts/w5_gold_tools.py) 调用 `clause_extractor({text, mode="rule_based"})` 生成；没有调用图、模型、数据库或索引。只调用抽取器，避免默认 `offline_stub` 返回空条款。证据明确 `boundary_human_confirmed=false/is_gold_standard=false`，**机器切段并未逐条人工确认**。

|两源原始60份的实测|结果|
|---|---:|
|机器候选边界|989|
|与历史989的差值|0|
|空抽取模板|0|
|article_heading模板数/边界数|48 / 752|
|chinese_numbered_heading模板数/边界数|11 / 201|
|arabic_numbered_heading模板数/边界数|1 / 36|

规则分类计数仅供机器输出描述：其他256、期限终止188、付款149、标的交付139、违约责任92、争议解决85、权利义务59、保密15、法律适用6；没有写入候选的人工类型列。边界证据保留60份原始记录身份、原文指纹、逐段原文、偏移、结构方法、机器类型及抽取器SHA256，并记录两源读取前后文件SHA256一致。

去重后的58份 processed 中文模板产生962个机器候选段，精确原文SHA256共有804种。原始60份的989与去重后58份的962分母不同，不能混写。抽样从后者进行，按原文精确SHA256全局去重后选240条，未跨合同复制同文条款充数。

|来源 `type` 分层|模板份数|候选池条款|批准配额/实际选中|
|---|---:|---:|---:|
|其他|23|386|95 / 95|
|采购|15|233|62 / 62|
|劳务|9|186|37 / 37|
|销售|8|109|33 / 33|
|租赁|3|48|13 / 13|
|合计|58|962|240 / 240|

配额用58份来源分布按最大余数法分配总数240，完全符合最新用户批准。种子 `20261029`；固定分层顺序其他→采购→劳务→销售→租赁，每层按 `SHA256(seed|stratum|record_id|clause_index)` 升序选择并跳过已经选中的精确同文；不足配额时直接失败，不补造或跨类凑数。规则类型、风险、难度没有参与筛选。

最终240条覆盖55份模板；未覆盖的3份不补造，不声称58份全部被选中。难度简单/中等/复杂须由人结合上下文判断，本批空白，不声称五类×三难度分层已达成。精确同文去重不能保证近似家族独立；`split` 全空，`notes.family_split_status=pending_family_freeze`。后续须按 [实验协议](W5_experiment_protocol.md) 冻结模板/近似家族，同一模板及相关家族不得拆进不同 split。

## 4. 30列表头、真实格式样例与证据

[W5_gold_standard_template.csv](W5_gold_standard_template.csv) 含1行表头＋3条真实原文格式样例，每条严格30列；CSV采用UTF-8 BOM并用标准CSV引号保存原文换行，没有额外说明行破坏格式。[W5_gold_standard_candidates.csv](W5_gold_standard_candidates.csv) 为完整240条未标注候选。

```csv
gold_version,record_id,contract_id,source_dataset,split,clause_index,clause_text,clause_type,clause_type_alt,risk_level,risk_score_ref,law_record_ids,law_citation,evidence,opinion,annotator_a_type,annotator_a_risk,annotator_a_laws,annotator_b_type,annotator_b_risk,annotator_b_laws,agree_type,agree_risk,agree_laws,adjudicated,final_type,final_risk,final_laws,difficulty,notes
```

三条格式样例的真实身份分别为 `beijing-market-contracts-t20191129_747448` 第14段、`beijing-market-contracts-t20191129_742155` 第11段、`beijing-market-contracts-t20191129_741178` 第27段（索引从0开始）；全文、偏移和来源均在CSV中可核验。

说明：以上CSV是公开模板的真实原文格式样例及待人工确认候选，所有人工/金标/split字段空白，不得当作已标注金标准或模型评价结果。

只有 `record_id/contract_id/source_dataset/clause_index/clause_text/notes` 六列含机器导出信息。`notes` 是来源与偏移JSON，包含源文件/原文/片段SHA256、源行号、实际来源类别、标题、URL、许可、结构方法和未确认状态；预处理类别只放来源分层信息，绝不写入人工 `clause_type/final_type`。`gold_version/agree_*/adjudicated` 也为空，不预填版本或“已一致/无需仲裁”。

[gold_sampling_manifest.json](evidence/W5/gold_sampling_manifest.json) 保存源文件与边界证据SHA256、种子、算法、池大小、实际配额、产物SHA256和自验结果。校验工具保证每行原文和Unicode偏移精确对应真实源记录、身份/精确条文不重复、人工字段为空；它只验候选导出，不表示人工标签已验收。

## 5. 人工标注与冻结前的质量门槛

1. 先由人工确认机器条款边界，必要时修订派生边界并保留原机器版本、原文偏移和修订人；不能修改raw/processed正文。长条款、前言、签章、空白填写项不能凭机器类别直接当作已可判样本。
2. 两名标注者对同一条款**独立**标注，分发独立副本并隐藏对方标签与系统建议，不能一人标完另一人复核冒称双人独立。标注者真实身份、日期和适用指南版本由负责人保存在独立标注台账；不得伪填。
3. 类型、风险、法条分歧分别统计，分母仅为对应任务两人均完成且可比较的条款数；缺标/不可判数量另列。法条比较前冻结ID集合顺序无关、同法不同条与未引用/未标注的处理。
4. 类型采用nominal Krippendorff's α，风险采用 Cohen's κ；是否使用等级权重及权重表须在计算前冻结。每类支持量、不可判比例及完全一致（类型＋等级＋法条）的分母一并报告。当前没有人工标签，分歧率、κ、α全部未知，不运行或编造数值。
5. 真实第三人仲裁分歧，保存 `adjudication_*.json` 的原A/B标签、分歧类型、理由、真实法规依据和裁决人/时间；只有真的经过仲裁才能填 `adjudicated=1`。一致标签与裁决标签分别说明来源，最终评测只使用冻结的 `final_*`。
6. 冻结金标版本与快照SHA256，记录真实完成量与未完成量，再完成家族split并检查泄漏。不能按系统结果事后改标签，不能删除难例后只报易例，不能用240候选总量代表240条已完成人工标注。

人工人数、时间安排、业务合同补充及发布范围仍须由负责人落实。本批不替人分配难度、不生成法律结论，不开展四路模型效果实验。

## 6. 命令与定向校验

全部在项目根使用现有虚拟环境，未安装依赖。工具写输出时使用独占创建；任何目标已存在即拒绝覆盖。下列边界和抽样命令已运行，复现应保留既有文件并给新候选/证据版本路径；不得删除旧证据后伪装首次生成。

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_w5_gold_tools.py -v
.\.venv\Scripts\python.exe -B scripts/w5_gold_tools.py boundaries --sources data/raw/chinese_contracts/beijing-market-contracts/normalized_contracts.jsonl data/raw/chinese_contracts/beijing-official-contracts/normalized_contracts.jsonl --output docs/reports/evidence/W5/clause_boundaries.json
.\.venv\Scripts\python.exe -B scripts/w5_gold_tools.py sample --boundaries docs/reports/evidence/W5/clause_boundaries.json --output docs/reports/W5_gold_standard_candidates.csv --template docs/reports/W5_gold_standard_template.csv --manifest docs/reports/evidence/W5/gold_sampling_manifest.json --seed 20261029
.\.venv\Scripts\python.exe -B scripts/w5_gold_tools.py validate --csv docs/reports/W5_gold_standard_candidates.csv
.\.venv\Scripts\python.exe -B scripts/w5_gold_tools.py validate --csv docs/reports/W5_gold_standard_template.csv
```

[10项定向测试](../../tests/test_w5_gold_tools.py) 全部通过，覆盖Unicode/CRLF/emoji偏移、JSON字符串内Unicode分隔符、最大余数配额、可复现唯一抽样、30列多行CSV、重复/篡改身份或偏移、所有人工字段禁止预填、类别不足时失败和拒绝覆盖。240条及3条CSV自验均通过：30列、原文偏移精确、重复身份/精确文本均0、人工字段及split全空。未运行完整回归，未访问DB/索引或调用模型。
