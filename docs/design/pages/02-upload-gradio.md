# 02 合同上传与审阅｜Gradio 6.19.0 落地说明

## 功能与操作流程

用户先看到 PDF／Word／扫描件的目标范围与未接入提示；上传与“解析并开始审查”保持禁用。右侧可从 `F.contracts` 的真实摘录中选择一条，仅改变来源资料预览，不把浏览器临时文件元数据写成合同字段。

## 真实字段路径

- 预览：`F.contracts[].title`、`text`、`type`、`original_type`、`source.dataset`。
- 明确显示“来源资料／弱规则类别”。`type` 为弱规则归类，不能表述为自动识别。
- 当前没有上传文件字节数、解析状态、OCR 进度、五类风险计数；不读取 JSONL 文件体积替代。

## Blocks、布局与组件

- `gr.Blocks()` 内第一层 `gr.Row()`：左 `gr.Column(scale=3)` 放 `gr.File(file_types=[".pdf", ".docx", ".png", ".jpg", ".jpeg"], type="filepath", interactive=False)` 与禁用 `gr.Button("解析并开始审查", interactive=False)`；右 `gr.Column(scale=2)` 放 `gr.Markdown` 格式／OCR 空态。
- 下一层 `gr.Row()`：`gr.Dropdown` 选择真实 `F.contracts` 摘录；下接只读 `gr.Textbox(lines=20, interactive=False)` 放原文。

## Custom CSS、空态与待绑定

- 上传区使用虚线边框、`min-height` 约 210px；原文框高度约 440px，16px 字号并允许纵向滚动。
- 禁用控件用文字保留原因。待绑定：文件接收、存储、OCR、解析、合同创建和审查回调。
- 禁止在选中文件后自动填入无关样本合同，也不显示伪进度。
