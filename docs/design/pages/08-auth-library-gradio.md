# 08 注册登录与合同资料库｜Gradio 6.19.0 落地说明

## 功能与操作流程

顶部身份区完整保留为禁用布局，并写明不会收集凭据。用户在公开合同资料表按真实标题或弱规则类别筛选，再选择一行查看原文和来源；不提供删除、上传归档、登录成功或个人资料反馈。

## 真实字段路径

- 表格：`C.title`、`C.contract_id`、`C.type`、`C.risk_score`、`C.source.dataset`。`risk_score=null` 显示“尚未评估”。
- 详情：`C.original_type`、`C.text`、`C.source.path`、`source.split`、`source.license`。
- 输入快照仅有 6 条真实摘录，必须写明不是完整 510 条。
- 没有账户邮箱、密码、验证码、所属用户、上传日期或业务状态字段。

## Blocks、布局与组件

- 顶部 `gr.Accordion` 放禁用 `gr.Textbox(type="email", interactive=False)`、密码框、验证码框与三个禁用 `gr.Button`。
- 下方 `gr.Row()`：搜索 `gr.Textbox` 和类型 `gr.Dropdown`；只读 `gr.Dataframe(interactive=False)` 显示筛选结果。
- 行选择后在右列或下方 `gr.Accordion` 渲染只读详情；仅绑定真实 `F.contracts` 抽录。

## Custom CSS、空态与待绑定

- 表格行高至少 48px，标题可换行，ID 用等宽字体；身份区视觉降级但文字清晰。
- 待绑定账户、身份校验、私有归档、上传、删除与权限回调。当前页面是公开来源资料浏览器，不得称为用户合同库。
