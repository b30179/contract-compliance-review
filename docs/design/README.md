# 合同合规审查系统｜九页桌面 HTML 设计交付

## 打开方式

- 从根 `index.html` 打开，入口会进入 `pages/01-dashboard.html`。
- 所有文件使用原生 HTML、CSS、JavaScript，离线可打开；不依赖 CDN、外部图片或网络请求。
- 本地字体位于 `components/fonts/`：Inter 变量字体与思源黑体 400/700，附两份 OFL-1.1 许可及锁定来源的 manifest；不安装系统字体。数字保留等宽字体栈并启用 `tnum`。
- `components/data.js` 是从 `data/real-data.json` 生成的本地数据脚本，供双击 HTML 时进行筛选、选择、标签切换和安全文本渲染。

## 实际交付路径

静态原型为 V1 交付快照（九份 HTML 原样保留）；产品九页曾按《视觉重制说明_V2》落地浅侧栏、分组导航、SVG 与双栏布局。共享字体接线适用于二者，产品数据来自 API 与数据库，静态 `data.js` 仅用于设计快照。现行十页布局和操作入口见[产品工作台改版说明](产品工作台改版说明.md)。

| 页面 | HTML | Gradio 6.19.0 说明 |
| --- | --- | --- |
| 01 首页／仪表板 | [pages/01-dashboard.html](pages/01-dashboard.html) | [pages/01-dashboard-gradio.md](pages/01-dashboard-gradio.md) |
| 02 合同上传与审阅 | [pages/02-upload.html](pages/02-upload.html) | [pages/02-upload-gradio.md](pages/02-upload-gradio.md) |
| 03 实时审查 | [pages/03-review.html](pages/03-review.html) | [pages/03-review-gradio.md](pages/03-review-gradio.md) |
| 04 Multi-Agent 协作审查 | [pages/04-collaboration.html](pages/04-collaboration.html) | [pages/04-collaboration-gradio.md](pages/04-collaboration-gradio.md) |
| 05 合规报告 | [pages/05-report.html](pages/05-report.html) | [pages/05-report-gradio.md](pages/05-report-gradio.md) |
| 06 合同版本对比 | [pages/06-version-diff.html](pages/06-version-diff.html) | [pages/06-version-diff-gradio.md](pages/06-version-diff-gradio.md) |
| 07 数据可视化 | [pages/07-analytics.html](pages/07-analytics.html) | [pages/07-analytics-gradio.md](pages/07-analytics-gradio.md) |
| 08 注册登录与合同资料库 | [pages/08-auth-library.html](pages/08-auth-library.html) | [pages/08-auth-library-gradio.md](pages/08-auth-library-gradio.md) |
| 09 合同履约提醒 | [pages/09-obligation.html](pages/09-obligation.html) | [pages/09-obligation-gradio.md](pages/09-obligation-gradio.md) |

共享文件：

- [design-tokens.json](design-tokens.json)：颜色、字体、字号、间距、圆角、阴影、边框与布局令牌。
- [components/styles.css](components/styles.css)：共享离线样式。
- [components/data.js](components/data.js)：本地真实快照脚本。
- [components/app.js](components/app.js)：导航当前态、真实资料选择、资料库筛选、详情、条款选择和页内标签切换。
- [components/index.html](components/index.html)：组件预览。
- [components/components.md](components/components.md)：组件库及 Gradio 对照。
- [data/real-data.json](data/real-data.json)：输入快照的逐字复制设计资产。

## 设计系统摘要

| 范围 | 令牌／规则 |
| --- | --- |
| 主色 | `#1E3A8A`，用于主导航、明确主操作、焦点与来源标注 |
| 辅色／低风险 | `#0F766E`，用于已就绪资料状态与真实低风险标签 |
| 高／中风险 | `#B91C1C`／`#C2410C`；始终与“高／中／低”文字配对 |
| 中性界面 | 背景 `#F8FAFC`、卡片 `#FFFFFF`、边框 `#CBD5E1`、标题 `#0F172A`、正文 `#475569` |
| 字体 | 中文优先思源黑体／苹方，英文 Inter，数值 `Roboto Mono` 等宽 |
| 尺寸 | 页面标题 28px、区块标题 18px、正文 16px、说明至少 14px |
| 几何 | 左栏 224px、主区 32px 内边距、4/8/12/16/24/32px 节奏、按钮 8px、卡片 12px |
| 可访问性 | WCAG AA 对比、键盘可遍历、可见焦点、禁用原因文字化、风险不只靠颜色 |

## 组件 ↔ Gradio 6.19.0 对照

| 设计组件 | 建议 Gradio 组件／布局 | 关键限制 |
| --- | --- | --- |
| 页面外壳 | `gr.Blocks()` + `gr.Row` / `gr.Column` | 主题、CSS、JS 通过 Gradio 6.19 的 `launch()` 配置 |
| 九项导航 | `gr.Tabs` + 九个 `gr.Tab` | 保留稳定外壳切换；不伪造业务路由 |
| 业务／资料指标卡 | `gr.Row` + `gr.Column(scale=1)` + `gr.Markdown` | 业务未知显示“—”，资料数量不等于已审量 |
| 真实资料表与筛选 | `gr.Textbox`、`gr.Dropdown`、只读 `gr.Dataframe` | 只使用 `F.contracts` 摘录；不写库 |
| 原文与来源标注 | 只读 `gr.Textbox`、`gr.HighlightedText`、`gr.Accordion` | 标注为上游来源答案，不是本次抽取 |
| Specialist 状态 | `gr.Markdown` + `gr.JSON` | 仅显示 `stub`、message、空数组和 `null` |
| 上游条款资料视图 | `gr.Dropdown` + `gr.Markdown` / `gr.JSON` | 角色风险只绑定 `K.annotation.analysis` |
| 统计图 | `gr.Plot`，简单分类柱图也可用 `gr.BarPlot` | 只绘制有分母和真实聚合的分布；图表临时计数列不是业务 schema 新字段 |
| 空态／禁用操作 | `gr.Markdown`、`gr.Accordion`、`gr.Button(interactive=False)` | 无 API 时不模拟成功、进度或通知 |

## 数据出处与口径

- 设计输入为 `data/real-data.json`：含 6 条合同摘录、2 条上游条款样本、2 条法条样本、聚合计数和离线 `stub` 状态。
- 完整合同 510、原标注条款 9,716、法条记录 30,523、有全文判决 417、合并语料 41,166。合并语料已包含各来源分项，不能重复累加。
- 合同类别是弱规则归类；CCL-DRR 的 0–4 为上游条款原分，不能当成整份合同的正式风险预测。
- 所有正文由 JavaScript 的 `textContent` 或转义字符串渲染，不将数据文本拼接成可执行 HTML。

## 明确未实现项

- 三个 Specialist 都是 `status="stub"`；条款抽取为空、合规风险未知、正式报告未生成。
- 没有账号、验证码、个人合同归档、上传解析、OCR、版本链、版本差异、到期日、客户、提醒、发送、审查日期、模型性能或审查历史字段。
- 当前可用交互仅为静态原型层的页面导航、真实资料选择、资料库标题／类型筛选、详情展开和页内标签切换；这些交互不调用后端，也不制造结果。

## 输入追溯

- [UI需求说明书.md](UI需求说明书.md)
- [data/real-data.json](data/real-data.json)
- [reference/data_schema.md](reference/data_schema.md)
