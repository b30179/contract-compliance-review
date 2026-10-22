# 01 首页／仪表板｜Gradio 6.19.0 落地说明

## 功能与操作流程

进入首页后先阅读资料就绪状态；“查看合同资料”切换至第 08 页，“查看上传入口”切换至第 02 页。四张业务卡只显示未知状态，不提供审查、分派或提醒动作。下方资料卡与合同摘录仅用于浏览来源数据。

## 真实字段与口径

- 完整合同：`M.outputs["contracts.jsonl"].records` / `F.counts["contracts.jsonl"]` = 510。
- 原标注条款：`M.outputs["clauses.jsonl"].records` / `F.counts["clauses.jsonl"]` = 9,716，不是合同数。
- 法条记录：`M.outputs["laws.jsonl"].records` / `F.counts["laws.jsonl"]` = 30,523。
- 有全文判决：`M.outputs["cases.jsonl"].records` / `F.counts["cases.jsonl"]` = 417。
- 摘录表：`F.contracts[].title`、`contract_id`、`type`、`source.dataset`。静态输入只有 6 条摘录，不能称为完整 510 条列表。
- 今日已审、待审、临期合同、高风险合同：没有对应字段，显示“—”。

## Blocks 与组件

- 外壳：`gr.Blocks()`，稳定导航可用九个 `gr.Tab`；当前页是“首页／仪表板”。
- 第一 `gr.Row()`：4 个 `gr.Column(scale=1)`，内含 `gr.Markdown` 业务卡，每张写“—”和缺失原因。
- 第二 `gr.Row()`：4 个 `gr.Column(scale=1)`，内含 `gr.Markdown` 资料覆盖卡。
- 第三 `gr.Row()`：左 `gr.Column(scale=2)` 放只读 `gr.Dataframe(interactive=False)`；右 `gr.Column(scale=1)` 放 `gr.Markdown` 空态。

## Custom CSS、空态与待绑定

- 使用 `elem_classes=["metric-card", "business-card"]` 区分业务卡与资料卡，数值采用等宽字体；长合同标题允许换行。
- 仅为导航和查看资料绑定前端切换。月度趋势等待真实审查日期与处理记录；不得填 0、假曲线或来源日期。
