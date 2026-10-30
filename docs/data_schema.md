# W2 数据预处理与审查格式

运行 `python -m src.data_loader.preprocess` 或 `python scripts/preprocess_data.py`。
仅使用 Python 标准库，原始文件只读；CUAD 使用 `zipfile.open()` 读 ZIP 成员，不解压。
SQLite 使用 `mode=ro`，不运行数据源仓库中的代码。

## 输出与统计口径

| 文件 | 一行的含义 | 当前记录数 |
| --- | --- | ---: |
| `data/processed/contracts.jsonl` | 58份完整中文公开模板在前，510份CUAD英文补充 | 568 |
| `data/processed/clauses.jsonl` | CCL-DRR 合成合同条款及原始双角色标注 | 9,716 |
| `data/processed/laws.jsonl` | 法条，保留来源、版本和状态 | 30,523 |
| `data/processed/cases.jsonl` | 有全文的行政诉讼裁判文书 | 417 |
| `data/processed/corpus.jsonl` | 上述四种记录的并集，以 `record_kind` 区分 | 41,224 |

统一语料的 41,224 行不等于合同数。完整合同为568份，其中中文58份是公开示范模板，非已签署交易。其他三个源不能伪装成完整合同。
`corpus.jsonl` 与分类型输出包含同一批记录，不应再次拼接。CCL 的生成条款来自上游数据集，
预处理不会新增合同或构造风险标签。计数、文件哈希、排除明细以同目录 `manifest.json` 实测结果为准。

## 公共字段

| 字段 | 语义 |
| --- | --- |
| `record_id` | 全局唯一的来源标识；CUAD 和判决基于原始名称 SHA256，CCL 保留 split/id/variation |
| `record_kind` | `contract` / `contract_clause` / `law` / `case` |
| `contract_id` | 仅完整合同有值；条款、法条、判决均为 `null` |
| `type` | `采购` / `销售` / `劳务` / `租赁` / `其他` |
| `original_type` | CUAD 原始 Document Name 答案（缺失则标题），CCL 原 `contract_type` |
| `type_method` | 旧合同/条款为 `weak_rule_v1`；新中文为 `source_title_review_v1`，单条有证据的正文复核修正为 `source_content_review_v1`；其余为 `not_applicable` |
| `text` | 原始全文或原始条款/法条文本，不补写、不裁剪 |
| `clauses` | CUAD 原标注的答案 span，或 CCL 原条款单元素；法条/判决为空数组 |
| `risk_score` | 仅 CCL 保留上游 `overall_score`（0–4）；无标注时为 `null` |
| `risk_score_scale` | CCL 标明上游两个角色评分之和，范围 0–4；其他为 `null` |
| `law_ref` | CCL 为原 `law_reference` 字符串数组；法条为原名称/条号/状态元数据；无证据为空数组 |
| `source` | 来源数据集、项目相对路径、上游记录 ID、split、原仓库 URL、许可及许可 URL |

五类映射只是保守预处理规则：明确 purchase/procurement→采购，sale/sales→销售，lease/rental→租赁，
service/consulting→劳务。买卖双方或采购/销售方向不明时归其他；劳动/用工与劳务不同，保留原类别并归其他。
法条、裁判文书的 type 统一为其他。没有实现或声称已实现 LLM 分类或法律风险预测。

## 来源附加字段

- CUAD：`title` 保留原标题；多段原文以两个换行拼接为 `text`；`paragraphs` 保存每段的
  `text_start`、`text_end` 与完整原 `qas`。用 `text[start:end]` 可以还原该段 context。
  `clauses[]` 保存答案 text、clause_type、qa_id、paragraph_index、原段内 answer_start、全文 start/end。
  偏移按 Python Unicode 字符下标计数，左闭右开；全部答案必须与原 context 和全文精确匹配。
  `is_impossible`、空答案和原 question 均保留在 `paragraphs[].qas`，不会变成虚构条款。
- CCL：`annotation` 保留原 id、variation_id、analysis、label、summary；`source.text_origin`
  标明 `upstream_generated_clause`。train/dev/test 分别保留；`test_query.json` 与 test 的查询投影完全
  相同，验证后不重复导入。多个 ID 的同文条款保留各自标签，并在 manifest 披露跨 split 重复，
  W2已派生精确同文无泄漏视图，原始split/标签不改；按test>dev>train优先级排除18条训练记录，不声称处理了近似模板家族泄漏。
- 法条：`raw_fields` 保留 SQLite articles 行或 CCL candidate_law 行的全部字段；SQLite 另含
  `law_metadata`。SQLite 的两份同哈希数据库只导入 `data/laws.db` 一份。保留已废止、历史版本和
  已被修改状态，后续检索必须显式过滤/展示。不同来源内容可能重复，保留出处，不声称是去重法条数。
- 判决：`metadata` 保留原始字段（除已放入 text 的 fulltext）；source 含原 URL 和原 JSONL 行号。
  635 条索引中仅 417 条有全文；218 条无全文的案名、行号和原因逐条存于 manifest。
  Markdown 的索引占位和重复全文不再次导入。

## 已核实的原始差异与许可

- CCL 的 6,794 仅为 train 数；加 dev 976、test 1,946 后共 9,716 条。候选法条为 4,327 条。
- SQLite 实际有 378 个法律元数据记录、26,196 条法条；其中现行有效 23,490、已被修改 505、
  历史版本 1,198、已废止 1,003。原文档的 23,995 恰等于前两项之和，不能当成本地原始总条数。
- 行政案例目录实际有 635 个 Markdown，不是话术中的 645；其中有标题匹配 425 条，不代表都有全文。
- FLK 重取官方检索得到 120 条唯一法规目录元数据（`recovery/07_contract_search_all.json`），
  不是合同或有正文的法条；manifest 单独记录这 120 条、导入数 0。详情目录树没有法条正文，
  不混入任何上述 JSONL；重取日志和缺失影响见 `data/raw/_missing.md`。
- CUAD 原文档写 MIT，但[官方发布者许可页](https://www.atticusprojectai.org/legal/)标明数据集为
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。源记录带验证 URL。
- [CCL-DRR](https://github.com/im1129/CCL-DRR)、[china-law-mcp](https://github.com/thu-lawyer/china-law-mcp)
  保留原仓库 MIT 许可出处；china-law-mcp README 提醒公开条文来源仍有各自条款。
- 行政案例整理成果依上游 CC BY-NC 4.0，纯索引/结构化元数据另 CC0；全文来自北大法宝，
  上游提示其服务条款可能限制再分发。保留 source 中的许可说明，不把全文标成 CC0。

## 验证

`python -m unittest discover -s tests -p test_data_integrity.py -v` 直接对照原 ZIP、JSON、只读 SQLite
和判决 JSONL，检查全文、答案偏移、标注、split、法条、语料并集及原始文件哈希。执行日志在
`docs/reports/evidence/preprocess.log` 和 `docs/reports/evidence/data_validation.log`。

## W2 中文完整合同与来源门禁

只接入显式审核的 `beijing-market-contracts` 和 `beijing-official-contracts`。原规范化记录60份，市场源优先，跨源同正文/同标题同BF编号或缺编号保守去重后58份。源HTML由独立标准库HTMLParser逐字对照全文；原件、UTF-8 sidecar与附件均核验SHA256。先检查中文≥50且五类齐全，再打开任何processed输出。原raw不重写。

新增真实来源字段：`language="zh"`、`document_status="public_template"`、`title`、`type_reason`、`fulltext_quality`；`source`包含具体`upstream_url`/`original_url`/`license_url`、`downloaded_at_utc`、`publisher`、`raw_sha256`/`text_sha256`、`extracted_text_path`、`attachments`。

主源的附条件许可为 `BeijingSAMR-NC-Attribution`，补充源为 `BeijingGov-NC-Attribution`，均不等于MIT/CC0或商业授权；实际声明链接和署名见 `data/raw/_sources.md`。使用说明、空白填写项和旧法引用均保留，不补造交易事实。

大桃购销合同在派生输出按正文收购关系改为采购，`classification_override`保留原类别/方法、实际原文证据及修正理由。`manifest.derived_outputs.chinese_classification`分开保存源类型分布与派生类型分布15/8/9/3/23；`diagnostics.approved-chinese-contracts`仍保留原始分类和alias证据，不混淆。

## W2 运行态与生成结果

`src/agents/state.py`中的运行态与processed上游标签区分。`mode`为`offline_stub`或`rule_based`；真实图启动时清空旧`clauses`、`risk_score`、`risk_score_scale`、`law_ref`，只消费本次全文抽取。

|运行结果字段|含义|
|---|---|
|`extraction_result.clauses[]`|`clause_type/text/start_offset/end_offset/confidence/segmentation_method/confidence_basis`；Unicode左闭右开，每条精确切回输入全文；confidence为结构启发值，非校准概率|
|`compliance_result.findings[]`|逐条的原文/span/类型、`risk_level`、`matched_rules`、`candidates`、`opinion`|
|`matched_rules[]`|规则编号、固定权重、级别、意见、精确命中原文及全文偏移；日违约金规则另保存比例与工程阈值，不称法定上限|
|`candidates[]`及运行态`law_ref`|真实Chroma检索候选，`candidate_only=true`；保留原法条正文、嵌套状态/日期、来源、条号、相似度、真实bigram交集与索引指纹；不是已确认适用依据|
|运行态`risk_score`|命中规则权重最大值，固定高80/中50/低20；无命中null。`risk_score_scale`显式对象保存0–100规则优先级公式，绝不读取CCL的0–4标签|
|`report_result`|`status/markdown/message`；空抽取、无匹配、未检出信号和失败分别表述，不输出审查通过|
|`events/errors/timings`|列表追加reducer；独占节点结果按依赖顺序汇聚，真实异常阶段/类型/消息和perf_counter用时保存；报告节点失败有独立故障兜底|
|`review_date/laws_path/rag_index_path/top_k`|显式审查日期与本地检索配置；默认top-k=3|
|`input_path/input_format/input_sha256/input_warnings/input_attribution_method`|输入文件与文字抽取边界；TXT不改换行，DOCX/PDF偏移基于声明的读取结果；扫描件无文字明确失败，不做OCR|

活动法规索引仅收`china-law-mcp`且`raw_fields.status==law_metadata.status==现行有效`，publish/effective/version日期都可解析且不晚于审查日。未知时效的CCL法规不自动继承状态。索引按源SHA、日期、向量参数和过滤策略分目录；向量是2048维char2–4 HashingVectorizer词法向量，不调用模型或API。相似度≥0.12且真实2-gram重合≥3才接受候选；不足top-k不回填。法律状态仅是来源快照，未认证为联网最新时效。

W2验证的完整输出及进程计时在 `docs/reports/evidence/W2/`，对应报告为 `docs/reports/W2_report.md`。

## W7 可选OCR运行态（不改既有processed或金标准）

`load_contract`为PDF逐页生成以下字段，已追加到 `AgentState(total=False)`；本次派生来源不沿用JSON里自报的OCR属性。文字层偏移仍基于未改写的pypdf结果，OCR页偏移基于明确声明的模型派生正文。

|字段|真实含义|
|---|---|
|`input_text_source`|`text_layer` / `mixed_ocr` / `ocr_only`；TXT/DOCX/JSON固定text_layer|
|`input_ocr_pages`|页号、text_layer/ocr/not_reviewed、有效字符数或实际引擎、structure_lost、渲染器/DPI/图像SHA；缺失值保持null|
|`input_ocr_tables`|结构主路原HTML、行单元格、rowspan/colspan、页号及引擎；verified=false，非人工金标准|
|`input_unreviewed_pages`|关闭OCR时未读图像的页号；开启后任一扫描页识别失败则拒绝整次读取|
|`structure_lost`|实际Rapid降级时为true；不因只打开配置就标OCR成功|

新字段由已有JSON审查结果保存，不增SQL列；历史审查不重算。详见 [OCR运行说明](ocr_runtime.md)。


### W8补充诊断字段

`input_ocr_pages[].layout_audit`保存真实查漏诊断：status=complete/partial/unavailable，accepted含原OCR索引、text、bbox、score及插入位置；decisions含拒绝原因；unresolved_count为未自动补入的可疑框数。缺失或未完成不填假成功。状态接口区分基础与表格就绪，字段为运行诊断，不是新增数据库业务列、法律置信度或人工真值。
