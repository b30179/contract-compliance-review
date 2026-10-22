# 组件库与 Gradio 6.19.0 对照

共享组件由 `components/styles.css`、`components/data.js` 与 `components/app.js` 提供；均可离线打开，未使用 CDN、外部图片或启动时 `fetch`。

| 原型组件 | 静态职责 | Gradio 6.19.0 落地 | 状态限制 |
| --- | --- | --- | --- |
| 左侧九项导航 | 九页互相访问、当前项文字加粗与侧线 | `gr.Tabs` + 九个 `gr.Tab` 或稳定外壳 | 仅呈现状态，不新增后端路由 |
| 主/次按钮 | 一页一个明确主操作，次操作保持中性 | `gr.Button(variant="primary")` / `gr.Button` | 无回调或业务结果时禁用并显示原因 |
| 风险徽标 | `高／中／低` 文字与颜色成对出现 | `gr.HTML` 或 `gr.Markdown` + `elem_classes` | 只绑定 `K.annotation.analysis.*.risk_level` |
| 资料/业务卡 | 分开呈现资料覆盖与未知业务指标 | `gr.Markdown` 放在 `gr.Column(scale=1)` | 未知必须为“—”，不是 0 |
| 上传框 | 展示接入范围与不可用说明 | `gr.File(..., interactive=False)` | 不伪造 OCR、解析或上传成功 |
| 表格与筛选 | 真实资料摘录的标题、ID、类型筛选 | `gr.Textbox`、`gr.Dropdown`、只读 `gr.Dataframe` | 静态输入不写入业务库 |
| 原文与详情 | 安全展示合同、条款、来源和事件文本 | 只读 `gr.Textbox`、`gr.Markdown`、`gr.Accordion` | 文本按普通文本渲染，不拼接可执行 HTML |
| 图表容器 | 真实分布的可读条图 | `gr.Plot`；简单分类柱图可用 `gr.BarPlot` | 临时绘图计数由真实记录聚合；无数据图必须是同尺寸空态 |
| 空状态 | 说明字段缺失与下一步 | `gr.Markdown` / `gr.HTML` | 不补造用户、期限、趋势或处理记录 |

## 共享交互

- 合同预览选择、资料库搜索与类型筛选、上游条款选择、页内标签切换由本地 `app.js` 处理。
- `data.js` 由 `data/real-data.json` 的真实快照生成，供双击 HTML 的本地交互使用；不向外部发送请求。
- 所有共享类为呈现层名称，不代表新建后端字段。
