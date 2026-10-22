# 05 合规报告｜Gradio 6.19.0 落地说明

## 功能与操作流程

默认停留“正式报告”，只显示报告未生成。用户可切换到“上游条款标注”并选择两个真实 `F.clause_samples` 之一；这两个视图不能共用“本合同审查总分”标题。PDF、Word 与应用修改建议均禁用。

## 真实字段路径

- 正式报告：`S.report_result.markdown`，当前 `null`；正式分数：`S.compliance_result.risk_score`，当前 `null`。
- 上游条款：`K.text`、`K.annotation.label`、`K.annotation.summary`、`K.annotation.analysis["甲方"|"乙方"].risk_level/reason`、`K.risk_score`、`K.risk_score_scale`、`K.law_ref[]`、`K.source`。
- 当前两个上游角色实际标签均为“中”，因此才使用“中风险”徽标；上游原分 0–4 不换算百分制。

## Blocks、布局与组件

- 页首 `gr.Row()`：报告状态 `gr.Markdown` 与两个 `gr.Button(interactive=False)` 导出控件。
- 用 `gr.Tabs` 或同页切换承载“正式报告／上游条款标注”。正式页用 `gr.Markdown` 空态。
- 上游页 `gr.Row()`：左 `gr.Column(scale=7)` 放条款与角色卡；右 `gr.Column(scale=5)` 放法律依据和 `gr.Accordion` 来源区；样本选择使用 `gr.Dropdown`。

## Custom CSS、空态与待绑定

- 风险色只作用于 K 的真实角色标签，原分与角色标签分别标识；法条依据采用浅底细边框并可复制。
- 待绑定正式合规、报告生成、导出和人工修改落地回调。无已核实对应 URL／本地法条时不提供假链接或命中状态。
