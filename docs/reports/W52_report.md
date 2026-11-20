# W52 报告：LLM 场景分类层（学院七项核心功能之二）实测闭环

## 1. 结论

学院《题目》「学生应完成的主要任务(4)」与七项核心功能之二要求：基于 LLM 智能分类销售/采购/服务/雇佣/合作 5 大场景，并自动路由到对应 Specialist Agent。此前系统只有确定性关键词层（`src/agents/scenario.py` 文件头自述「LLM 场景分类属下一轮」），W50 真机验收把它列为「学院指定模型仍无实测闭环」。

本轮补上这一层并完成 **1 次真实调用实测**：模型把一份北京市建设工程施工专业承包合同判为「服务」（confidence 0.7，证据取合同标题原文），同一输入的确定性关键词层未命中（未确定）。**结论：功能已存在并跑通；仍不能说准确率**——只有 1 次调用，且没有人工标注基准。

## 2. 改了什么

| 文件 | 动作 | 说明 |
| --- | --- | --- |
| `src/agents/scenario_llm.py` | 新增 | 授权闸门复用 `src/services/llm.py`（W3.1 独立账本、预算 ≤2 元、次数 ≤5、只认 deepseek-flash 官方 OpenAI 口）；请求体固定 `temperature=0.0 / stream=false / response_format=json_object`；严格解析（label 必须在候选内、confidence ∈ [0,1]、evidence 必须是正文连续原文子串或空白归一后匹配、reason 不得含法律结论词）；失败一律回落确定性层，`method=deterministic_fallback` 且记 `fallback_reason` |
| `tests/test_scenario_llm.py` | 新增 | 14 个离线用例：5 类非法回答、账本写入、未授权回落、失败码回落、空白归一证据、supervisor 三种路由（开关/关/人工指定优先）；transport 注入、账本重定向到一次性目录，不联网、不占额度 |
| `scripts/w52_scenario_llm_probe.py` | 新增 | PDF 取文 → 确定性对照 → 干跑（假 transport、不占额度）→ 真跑（走真实账本）→ 收据 `docs/reports/evidence/W52/scenario_llm.json` |
| `src/agents/supervisor.py` | 修改 | **受保护文件，按 W34b 先例登记为 owner 批准例外**：`CONTRACT_REVIEW_SCENARIO_LLM=1` 且无人工指定类型时走 LLM 分类，失败自动回落；新增可观测字段 `scenario_llm`、`scenario_fallback_reason`。默认关闭，既有行为不变 |

受保护文件例外登记：

- `src/agents/supervisor.py` before sha256 `39883b5b993f55627aa6150fccb11732f9589b9f4f129b1d8265fa2c76084a8c`（提交 `8eefc9e` 中的文件字节，17044 字节）
- after sha256 `81c1d111f34e21cb8cb51f5bc681382d590d954b5fd22ad93f5c8fbd77e838c7`（17937 字节）；改动为纯增量（新增一个 if 分支与两个字段），未删除既有逻辑。

## 3. 真实调用收据（`docs/reports/evidence/W52/scenario_llm.json`）

| 项 | 值 |
| --- | --- |
| 输入 | `data/raw/chinese_contracts/beijing-official-contracts/originals/67e646e941ecec12898cad9e.pdf`，22 页，取前 6000 字，sha256 `2ee91408addfd74a259c3c815c5e0979dd3df94960237fd89537cedc6573785f` |
| 候选标签 | 销售 / 采购 / 服务 / 雇佣 / 合作（按学院《题目》五类） |
| LLM 结果 | label=服务，confidence=0.7，evidence=「北京市建设工程施工专业承包合同」（原文连续子串），reason 如实说明依据；method=`llm_classification` |
| 确定性层对照 | label=未确定，最高得分 0.0 低于阈值 3.0，未命中足够场景证据，拒绝硬分 |
| 两者是否一致 | 否。**这是预期且有意义的差异**：关键词层没命中，LLM 补上了位置 |
| 用量 | prompt_tokens 3999、completion_tokens 929（含 reasoning 876）、total 4928；延迟 6.6 秒 |
| 花费 | 按官方价（输入 2 元/百万、输出 8 元/百万）实际 0.01543 元；仓库保守预留记 0.040984 元（UTF-8 字节+1024 上界，不是扣费） |
| 账本 | `.runtime/llm-w3.1-deepseek/request-5.json`：status=success、attempted_calls=1、successful_calls=1、authorization_scope=W3.1（副本在 `docs/reports/evidence/W52/ledger_request-5.json`） |
| 外部请求 | external_requests=1、provider_response_calls=1；干跑版 `scenario_llm_dry_run.json` 为 0 次 |

W3.1 的 5 次上限至此用满（request-1 失败、request-2/3/4 成功、request-5 本次成功）。

## 4. 与 OCR 结构恢复那一半的关系

学院《题目》同一份要求里的另一项（PaddleOCR-VL 表格结构恢复）在 W51 已有实测证据：`docs/reports/evidence/system_workflow_completion_20261119.json` 的 `/ocr_browser_report` 记录源文件 `baqis-microscope.pdf` 无文字层、识别出 1 页 1 张表、表格形状 2 行 5 列、逐行与原页一致（`body_matches_checked_rows=true`）、耗时 30.888 秒；`/startup/ocr` 记录全部表格模型就绪 18.17 秒、基础 37.75 秒、完整 55.92 秒。⇒ **W52 要补的两项实测现在都有证据**：OCR 结构恢复（W51）+ LLM 场景分类（本轮）。

W46 报告里出现过的 `structure_lost` 是演练脚本 `scripts/w46_demo_rehearsal.py:128-129` 主动触发工作集保护线停掉结构进程所致，不是产品能力不足；这一点已在 W51 复验里改掉。

## 5. 仍然没有的（不许说错）

1. **场景分类的准确率**：本轮只有 1 次调用，也没有人工标注基准 ⇒ 不能报任何准确率数字，只能说「实测判定为服务，确定性层未命中」。
2. 跨日连续运行的到期调度、真实邮件投递；新机器从零装依赖（干净启动复用了本机依赖）。
3. 方向判断的准确率仍不存在；唯一站得住的人工数是 `pronoun_resolution_agreement` 4/4（四个不同题）。
4. 标签集合：学院《题目》写 5 类，产品默认 6 类（多「租赁」，`src/agents/scenario.py::DEFAULT_SCENARIO_LABELS`）。本轮探针按题目用 5 类；默认集合是否收窄待 owner 决定，改动会连带影响路由与审查政策。
5. LLM 场景分类默认关闭：需显式设 `CONTRACT_REVIEW_SCENARIO_LLM=1`，并给 `CONTRACT_REVIEW_LLM_ENABLED/APPROVED/BUDGET_CNY/MAX_REQUESTS/AUTHORIZATION_SCOPE` 与 `CONTRACT_REVIEW_LLM_API_KEY`；未授权时自动回落确定性层，不报错也不静默。

## 6. 门禁与变更清单

| 门禁 | 结果 |
| --- | --- |
| 全量回归（同命令 `python -B -m pytest -q tests docs/reports/evidence/W34/verification.py`） | 1525 passed / 268 subtests passed / 0 failed（393.18s），W51 收口后为 1511/268/0，本次 +14 为新增用例 |
| 裸 pytest（`pytest -q tests`） | 1507 passed / 268 subtests passed / 0 failed（364.35s），与同命令差 18 个参数化用例 |
| 数字门禁 number_gate | 43/41/0/2，未改动 |
| 外部请求 | 真调用 1 次（external_requests=1、provider_response_calls=1），干跑 0 次 |
| 受保护文件 | 仅 `src/agents/supervisor.py` 一处，已按上文登记 before/after sha256 与理由（owner 明确要求补这一层） |
| 新增文件 | `src/agents/scenario_llm.py`、`tests/test_scenario_llm.py`、`scripts/w52_scenario_llm_probe.py`、`docs/reports/W52_report.md`、`docs/reports/evidence/W52/{scenario_llm.json,scenario_llm_dry_run.json,ledger_request-5.json}` |

## 7. 补充

- 裸 pytest 口径与同命令差 18 个参数化用例（`docs/reports/evidence/W34/verification.py` 里的 9 个函数参数化后共 18 个用例），这是 W31 以来一直存在的口径差，本轮沿用同一命令复跑以保持可比。
- `parse_classification` 先做精确子串匹配，失败再做「去空白归一」匹配并把 `evidence_match` 记为 `normalized`；截断与改写一律拒绝（不接受「差不多的话」当证据）。这与 W47 的三档判定思路一致，但这里只留两档，因为分类证据一旦被截断就没有复核价值。
- 解析器同时接受两种 JSON 形状（顶层扁平字段、或顶层唯一键 `classification` 包着四个字段），提示词要求后者。**这是本轮修掉的一个真 bug**：第一版提示词要求嵌套形状、解析器却只读扁平字段，导致连合法回答都被判成 `scenario_invalid_label`。
