# 04 Multi-Agent 协作审查｜Gradio 6.19.0 落地说明

## 功能与操作流程

展示选中合同的输入摘要、三个 Specialist 的真实返回状态、可展开的原始结果对象与 events 文本。没有运行按钮、Trace 图、时间线、进度百分比、Token 条或耗时动画。

## 真实字段路径

- 输入摘要：未来直接读取 `S.contract_id`、`S.text`、`S.type`、`S.source` 中实际存在项；当前静态稿只用 `F.contracts[0]` 说明来源摘录。
- Specialist：`S.extraction_result`、`S.compliance_result`、`S.report_result`，状态与 `message` 原样显示。
- 模式：`S.mode` = `offline_stub`。
- 事件：`S.events[]`，当前为 `supervisor`、`clause_extractor`、`compliance_checker`、`report_generator`。
- 当前无 token、时间戳、duration、开始／结束时间或百分比字段，页面不展示这些数字。

## Blocks、布局与组件

- 顶部 `gr.Markdown` 输出输入摘要。
- 主体 `gr.Row()` 包 3 个 `gr.Column(scale=1)`；每列使用 `gr.Markdown` 状态与 `gr.JSON` 显示对应对象。
- 底部 `gr.Accordion` 内放只读 `gr.Textbox(lines=8, interactive=False)`，每行一个真实 event。

## Custom CSS、空态与待绑定

- 三张状态卡等高，JSON 区使用固定最大高度与纵向滚动；状态写作“stub／待实现”。
- `src/ui/app.py:check_connectivity()` 只返回简化连接状态，不能作为本页完整数据回调。待绑定完整 AgentState 后才可更新。
- 禁止节点连线图、黑盒状态图、Trace 时间线、Token 消耗条及“100% 完成”。
