# W1 数据预处理格式

运行 `python -m src.data_loader.preprocess` 或 `python scripts/preprocess_data.py`。
仅使用 Python 标准库，原始文件只读；CUAD 使用 `zipfile.open()` 读 ZIP 成员，不解压。
SQLite 使用 `mode=ro`，不运行数据源仓库中的代码。

## 输出与统计口径

| 文件 | 一行的含义 | 当前记录数 |
| --- | --- | ---: |
| `data/processed/contracts.jsonl` | CUAD 完整英文合同 | 510 |
| `data/processed/clauses.jsonl` | CCL-DRR 合成合同条款及原始双角色标注 | 9,716 |
| `data/processed/laws.jsonl` | 法条，保留来源、版本和状态 | 30,523 |
| `data/processed/cases.jsonl` | 有全文的行政诉讼裁判文书 | 417 |
| `data/processed/corpus.jsonl` | 上述四种记录的并集，以 `record_kind` 区分 | 41,166 |

统一语料的 41,166 行不等于合同数。完整合同仅有 510 份。其他三个源不能伪装成完整合同。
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
| `type_method` | 合同/条款为 `weak_rule_v1`，其他为 `not_applicable` |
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
  W2 做训练评估前需防止数据泄漏。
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
