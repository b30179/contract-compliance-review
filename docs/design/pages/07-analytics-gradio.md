# 07 数据可视化｜Gradio 6.19.0 落地说明

## 功能与操作流程

用户进入后浏览四张有真实依据的统计图。第五区可切换“月度审查趋势／LLM 性能”，两者都显示空态。时间筛选不可用并说明当前没有审查时间记录。

## 真实字段路径与口径

- 完整合同类别：`F.contract_type_counts`，分母 510，属于弱规则类别。
- 来源规模：`F.source_dataset_kind_counts`，分别展示合同、条款、法条、判决记录；总和 41,166 不再与分项相加。
- 上游原分：`F.upstream_clause_risk_score_counts`，分母 9,716，原分 0–4 不换算风险等级。
- 法条时效：`F.law_status_counts`，分母 26,196，仅 `china-law-mcp` SQLite 来源。
- 趋势／性能：无审查日期、模型、耗时、token 或评估记录，均为空态。

## Blocks、布局与组件

- `gr.Blocks()` 内两组 `gr.Row()`，每行两个 `gr.Column(scale=1)`；前四区各使用 `gr.Plot`。
- 简单分类柱图也可选 Gradio 6.19.0 原生 `gr.BarPlot`：输入来自真实记录或已核验聚合，类别与计数只作为临时绘图列，不新增业务字段；使用深蓝柱体与可读数值。需要完整控制横条、轴和标签时沿用 `gr.Plot`。
- 第五区用 `gr.Dropdown(choices=["月度审查趋势", "LLM 性能"])` 与同尺寸 `gr.Markdown` 空态区域。
- 时间控件使用 `gr.Dropdown(interactive=False)` 或禁用 `gr.Button`，不模拟筛选结果。

## Custom CSS、空态与待绑定

- 每张图最小高度 300px，轴／值说明至少 14px；条图需可见类别与数值标签。
- 待绑定真实审查历史、模型评估与时间字段。不得为了凑“五图”加入随机序列、饼图或性能数字。
