# 合同包审查报告

件数：4；成功：3；失败：1；已核页数：4；未核页数文件：0；规则总命中条次：2。
主合同：主合同\.pdf。
角色推断仅供确认。附件仅解析原文，不按主合同判断风险；包内没有整体法律结论。空值表示未判定。

|文件|角色|来源|状态|风险指数|命中条次|
|---|---|---|---|---|---|
|主合同\.pdf|primary|inferred|ok|80|1|
|附件清单\.pdf|attachment|inferred|ok|—|0|
|补充协议\.pdf|supplement|inferred|ok|50|1|
|扫描附件\.pdf|attachment|inferred|failed|—|0|

## 1. 主合同\.pdf

审查标识：7a0b1207-c006-4869-988c-239d3d1a4624

# 合同规则审查报告

当前为规则实现，未接 LLM。

- 合同：主合同
- 标识：local:3669bd029e3fb044241489bf
- 类型：其他
- 场景：未确定（本次未判定出唯一场景，按通用政策审查）
- 审查日期：2026-11-08
- 文档性质：未提供签署状态
- 来源：.runtime/w18/browser-b-3a1c6f711f4f4b9198a9e031fb690d49/app/data/reviews/7a0b1207-c006-4869-988c-239d3d1a4624/input.pdf

## 汇总

抽取条款：4；完成校验条款：4。

| 风险信号等级 | 条款数 |
| --- | ---: |
| 高 | 1 |
| 中 | 0 |
| 低 | 0 |
| 未判定 | 3 |

规则风险指数：80/100。
指数是命中规则固定优先级权重的最大值；不是违法概率，也不是 CCL 的 0–4 上游评分。

本次在 1 条条款中检出待复核信号；应结合交易背景、完整原件和法律适用范围人工核对。

## 检索边界

候选法条仅表示词法相似，均为 candidate_only，未经适用性确认；相似度不是法律效力或风险概率。
法规状态和日期来自本地来源快照；筛选结果不等于已联网核验审查日全部现行法律。
检索配置：{'indexed_count': 1, 'as_of': '2026-11-08', 'top_k': 3, 'queried_clause_count': 4, 'candidate_count': 0, 'unique_candidate_count': 0, 'source_sha256': '282c6fe723838c48894a0ed93c4bda8a9491988b221ef352f6643979a872eabc', 'source_fingerprint': '3725460c4ca3242253b43fdd630d4cc6d619c61ea48b7b7f53862efd643023ba', 'index_directory': 'D:\\ZM\\基于多Agent协作的合同合规审查系统\\.runtime\\w18\\browser-b-3a1c6f711f4f4b9198a9e031fb690d49\\app\\data\\indexes\\laws-chroma\\snapshot-3725460c4ca3242253b43fdd', 'vector_config': {'kind': 'HashingVectorizer', 'analyzer': 'char', 'ngram_range': [2, 4], 'n_features': 2048, 'alternate_sign': False, 'norm': 'l2', 'lowercase': True, 'dtype': 'float32'}, 'filter_policy': 'sqlite-current-three-dates-v1', 'storage_policy': 'project-cwd-ascii-relative-v1', 'similarity_threshold': 0.12, 'min_bigram_overlap': 3, 'validity_scope': '上游快照状态与日期筛选；未联网认证审查日法律时效。', 'candidate_filter': {'policy': 'business-law-title-allowlist-v1', 'kept_candidate_count': 0, 'removed_candidate_count': 0, 'meaning': '仅保守过滤法律名称主题，不是法律适用性验证；允许无候选。'}}

抽取 confidence 为结构/关键词规则启发值，未经概率校准；未判定不能当作低风险。
输入边界：PDF仅读取现有文字层；本份未调用OCR，阅读顺序和文字层正确性需人工核对。未启用OCR兜底。

## 条款级结果

### 1. 付款

原文偏移：[0, 20)，按 Python Unicode 字符计数。

> 合成合同测试，不是业务事实。第一条 付款

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后无可展示候选法条，不能据此判断没有法律风险。

依据法条：无匹配法条；未凑入无关条文。

### 2. 付款

原文偏移：[21, 43)，按 Python Unicode 字符计数。

> 甲方于2026年12月1日付款。第二条 责任

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后无可展示候选法条，不能据此判断没有法律风险。

依据法条：无匹配法条；未凑入无关条文。

### 3. 其他

原文偏移：[44, 54)，按 Python Unicode 字符计数。

> 甲方不承担任何责任。

风险等级：高（规则信号）。

审查意见：人工核查免责范围、过错程度及是否为格式条款；不自动宣告违法或无效。 商务法律主题筛选后无可展示候选法条，不能据此判断没有法律风险。

- 命中规则：R-ABSOLUTE-EXEMPTION；原文证据：不承担任何责任
依据法条：无匹配法条；未凑入无关条文。

### 4. 其他

原文偏移：[55, 60)，按 Python Unicode 字符计数。

> 合成页码1

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后无可展示候选法条，不能据此判断没有法律风险。

依据法条：无匹配法条；未凑入无关条文。


## 场景判定与审查政策

- 判定场景：未确定（本次未判定出唯一场景，按通用政策审查）
- 判定依据：最高得分 0.0 低于阈值 3.0，未命中足够场景证据，拒绝硬分。
- 证据：未记录场景证据
- 审查侧重：场景未确定：需人工确认合同类型后重跑，以获得对应的审查侧重。
- 提示词侧重：场景未确定，提示词按通用合同审查给出，不做场景特化；不因未确定而省略复核。
- 政策依据：证据不足或审查方立场不明确时不做场景特化；宁可标注未确定，也不以猜测替代人工判断。
- 场景补充检索：未触发；补充候选 0 条（不计入上方检索计数，不进入法条清单）
场景只选择审查政策（检索范围/规则侧重/提示词侧重），不替代合规判断；场景未确定时不省略规则校验与报告。
## 运行记录

阶段：supervisor → clause_extractor → compliance_checker → aggregate → report_generator → finalize

耗时明细（秒，perf_counter）：[{'stage': 'clause_extractor', 'started_at_utc': '2026-11-08T12:49:22.528627+00:00', 'elapsed_seconds': 0.000209, 'attempts': 1}, {'stage': 'compliance_checker', 'started_at_utc': '2026-11-08T12:49:22.529627+00:00', 'elapsed_seconds': 0.248584, 'attempts': 1}, {'stage': 'report_generator', 'started_at_utc': '2026-11-08T12:49:22.779349+00:00', 'elapsed_seconds': 0.000114, 'attempts': 1}]


## 服务层候选筛选

保留 0 条次商务法律主题候选；剔除 0 条次其他法律主题候选。原始 W2 结果完整保留于 rule_result；本筛选不代表已确认法律适用。

## LLM辅助复核

真实离线规则版

实际响应模型：未调用或无有效响应；本次尝试/通过证据校验的建议响应：0/0。
输入/输出/合计token：未知 / 未知 / 未知（仅供应商实际返回；未知不估算）。

LLM输出仅为建议，待人工确认；不是法律事实、违法认定或已确认适用的法条。

已选择规则模式；未读取专用key，也未发送LLM请求。


## 2. 附件清单\.pdf

审查标识：20e4efd7-7547-41b4-9b8c-507ccd205d18

# 附件原文

附件仅解析原文，不按主合同进行风险判断；请结合主合同人工核对。

> 合成合同测试，不是业务事实。第一条 付款
> 甲方于2026年12月1日付款。第二条 责任
> 甲方不承担任何责任。附件内容。
> 合成页码1
## LLM辅助复核

附件仅解析原文

实际响应模型：未调用或无有效响应；本次尝试/通过证据校验的建议响应：0/0。
输入/输出/合计token：未知 / 未知 / 未知（仅供应商实际返回；未知不估算）。

LLM输出仅为建议，待人工确认；不是法律事实、违法认定或已确认适用的法条。

附件不作主合同风险判断，未发起LLM请求。


## 3. 补充协议\.pdf

审查标识：3fd4ce0d-9a5c-439d-8fe4-54556e0cd943

# 合同规则审查报告

当前为规则实现，未接 LLM。

- 合同：补充协议
- 标识：local:7c721db33fdc229f1d297e8d
- 类型：其他
- 场景：未确定（本次未判定出唯一场景，按通用政策审查）
- 审查日期：2026-11-08
- 文档性质：未提供签署状态
- 来源：.runtime/w18/browser-b-3a1c6f711f4f4b9198a9e031fb690d49/app/data/reviews/3fd4ce0d-9a5c-439d-8fe4-54556e0cd943/input.pdf

## 汇总

抽取条款：2；完成校验条款：2。

| 风险信号等级 | 条款数 |
| --- | ---: |
| 高 | 0 |
| 中 | 1 |
| 低 | 0 |
| 未判定 | 1 |

规则风险指数：50/100。
指数是命中规则固定优先级权重的最大值；不是违法概率，也不是 CCL 的 0–4 上游评分。

本次在 1 条条款中检出待复核信号；应结合交易背景、完整原件和法律适用范围人工核对。

## 检索边界

候选法条仅表示词法相似，均为 candidate_only，未经适用性确认；相似度不是法律效力或风险概率。
法规状态和日期来自本地来源快照；筛选结果不等于已联网核验审查日全部现行法律。
检索配置：{'indexed_count': 1, 'as_of': '2026-11-08', 'top_k': 3, 'queried_clause_count': 2, 'candidate_count': 0, 'unique_candidate_count': 0, 'source_sha256': '282c6fe723838c48894a0ed93c4bda8a9491988b221ef352f6643979a872eabc', 'source_fingerprint': '3725460c4ca3242253b43fdd630d4cc6d619c61ea48b7b7f53862efd643023ba', 'index_directory': 'D:\\ZM\\基于多Agent协作的合同合规审查系统\\.runtime\\w18\\browser-b-3a1c6f711f4f4b9198a9e031fb690d49\\app\\data\\indexes\\laws-chroma\\snapshot-3725460c4ca3242253b43fdd', 'vector_config': {'kind': 'HashingVectorizer', 'analyzer': 'char', 'ngram_range': [2, 4], 'n_features': 2048, 'alternate_sign': False, 'norm': 'l2', 'lowercase': True, 'dtype': 'float32'}, 'filter_policy': 'sqlite-current-three-dates-v1', 'storage_policy': 'project-cwd-ascii-relative-v1', 'similarity_threshold': 0.12, 'min_bigram_overlap': 3, 'validity_scope': '上游快照状态与日期筛选；未联网认证审查日法律时效。', 'candidate_filter': {'policy': 'business-law-title-allowlist-v1', 'kept_candidate_count': 0, 'removed_candidate_count': 0, 'meaning': '仅保守过滤法律名称主题，不是法律适用性验证；允许无候选。'}}

抽取 confidence 为结构/关键词规则启发值，未经概率校准；未判定不能当作低风险。
输入边界：PDF仅读取现有文字层；本份未调用OCR，阅读顺序和文字层正确性需人工核对。未启用OCR兜底。

## 条款级结果

### 1. 其他

原文偏移：[0, 20)，按 Python Unicode 字符计数。

> 合成补充协议，不是业务事实。适用合同法。

风险等级：中（规则信号）。

审查意见：核对合同签订和履行时间，人工确认是否应调整引用；单凭名称不判断合同无效。 商务法律主题筛选后无可展示候选法条，不能据此判断没有法律风险。

- 命中规则：R-OLD-CONTRACT-LAW；原文证据：合同法
依据法条：无匹配法条；未凑入无关条文。

### 2. 其他

原文偏移：[21, 26)，按 Python Unicode 字符计数。

> 合成页码1

风险等级：未判定（规则信号）。

审查意见：本次规则未检出风险信号；规则覆盖有限，待人工复核。 商务法律主题筛选后无可展示候选法条，不能据此判断没有法律风险。

依据法条：无匹配法条；未凑入无关条文。


## 场景判定与审查政策

- 判定场景：未确定（本次未判定出唯一场景，按通用政策审查）
- 判定依据：正文有效字符仅 25 个且标题未标明场景，证据不足，拒绝硬分。
- 证据：未记录场景证据
- 审查侧重：场景未确定：需人工确认合同类型后重跑，以获得对应的审查侧重。
- 提示词侧重：场景未确定，提示词按通用合同审查给出，不做场景特化；不因未确定而省略复核。
- 政策依据：证据不足或审查方立场不明确时不做场景特化；宁可标注未确定，也不以猜测替代人工判断。
- 场景补充检索：未触发；补充候选 0 条（不计入上方检索计数，不进入法条清单）
场景只选择审查政策（检索范围/规则侧重/提示词侧重），不替代合规判断；场景未确定时不省略规则校验与报告。
## 运行记录

阶段：supervisor → clause_extractor → compliance_checker → aggregate → report_generator → finalize

耗时明细（秒，perf_counter）：[{'stage': 'clause_extractor', 'started_at_utc': '2026-11-08T12:49:23.819663+00:00', 'elapsed_seconds': 0.000122, 'attempts': 1}, {'stage': 'compliance_checker', 'started_at_utc': '2026-11-08T12:49:23.820699+00:00', 'elapsed_seconds': 0.181844, 'attempts': 1}, {'stage': 'report_generator', 'started_at_utc': '2026-11-08T12:49:24.003882+00:00', 'elapsed_seconds': 9.2e-05, 'attempts': 1}]


## 服务层候选筛选

保留 0 条次商务法律主题候选；剔除 0 条次其他法律主题候选。原始 W2 结果完整保留于 rule_result；本筛选不代表已确认法律适用。

## LLM辅助复核

真实离线规则版

实际响应模型：未调用或无有效响应；本次尝试/通过证据校验的建议响应：0/0。
输入/输出/合计token：未知 / 未知 / 未知（仅供应商实际返回；未知不估算）。

LLM输出仅为建议，待人工确认；不是法律事实、违法认定或已确认适用的法条。

已选择规则模式；未读取专用key，也未发送LLM请求。


## 4. 扫描附件\.pdf

失败编号（非完成审查记录）：69633a63-fb99-401b-ab29-a50d412ea5fe

未完成：需单独开启 OCR 审查；本批未调用OCR。
