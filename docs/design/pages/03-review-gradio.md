# 03 实时审查｜Gradio 6.19.0 落地说明

## 功能与操作流程

选择一条真实合同资料后，左侧阅读原文或切换“CUAD 来源答案标注”；右侧始终展示三个真实 `stub` 结果状态。此页不提供“开始审查”按钮，也不通过计时或动效模拟完成。

## 真实字段路径

- 原文：`F.contracts[].text`；标题、标识和来源来自 `title`、`contract_id`、`source`。
- 上游标注：`F.contracts[].clauses[].text`、`clause_type`、`start`、`end`；明确标记为 CUAD 来源答案标注。
- 抽取：`F.agent_stub_state.extraction_result.status/message/clauses`。
- 合规：`F.agent_stub_state.compliance_result.status/message/risk_score/findings/law_ref`。
- 报告：`F.agent_stub_state.report_result.status/message/markdown`。
- `risk_score` 为 `null` 时显示“尚未评估”；不能挪用 CCL 条款原分。

## Blocks、布局与组件

- 顶部用 `gr.Dropdown` 选择真实合同摘录。
- 主 `gr.Row()`：左 `gr.Column(scale=7)` 放只读 `gr.Textbox(lines=26, interactive=False)`；右 `gr.Column(scale=5)` 放三组 `gr.Markdown` 状态卡和 `gr.Accordion` 详情。
- 如后续采用 `gr.HighlightedText`，先按真实 `start/end` 切段并保留重叠标注；无法安全表达重叠时保留原文与标注列表。

## Custom CSS、空态与待绑定

- 原文区约 560px、16px 字号、1.8 行高、可纵向滚动；来源标注只用中性／主蓝，不映射成风险色。
- 待绑定完整 AgentState 输入、实际执行回调及结果持久化。当前数组为空应写“本次未抽取条款／未执行合规校验”，不是零风险。
