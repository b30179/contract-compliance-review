# 合同合规审查系统 UI 需求说明书

> V2 优先级：视觉、文案、首屏顺序及布局以 [视觉重制说明_V2.md](视觉重制说明_V2.md) 为准，覆盖本文旧版的四大空卡、技术说明外露、固定蓝色侧栏等呈现要求。真实字段、数值、功能及未知/禁用边界仍按本文执行；V1 已完整归档。

本次交付为九页桌面 Web 设计及 Gradio 6.19.0 实现说明，不扩展业务代码或数据 schema。设计与原型全部写入 `docs/design/`。页面用于企业法务、初审律师和合同管理员；以原文、证据及明确的结果状态为中心。

## 1. 依据、范围和数据边界

原任务书已迁至 `D:/Yuki/毕设工作区/脚手架归档/任务书/TASKS_OD.md`，补充要求位于同归档的 `话术/04_OD桌面版开场白.md`。旧文档标题写七页，但正文 4.1—4.9 为九页。真实数据格式文件是项目内 `docs/data_schema.md`，不是 `data/data_schema.md`，不要恢复旧位置副本。

以当前用户要求、真实 schema 及 `src/agents/state.py` 为准：最终交付 HTML、设计 tokens、组件及逐页 Gradio 说明；不以 `.fig` 代替交付。保留九页信息结构，取消黑盒 Trace 图、节点流程图、伪进度、现场改数字和给评委看的演示功能。原任务书中没有数据依据的业务指标保持空状态，不为了填满画面补数字。

当前三个 Specialist 均返回 `status="stub"`。抽取结果为空，合规风险未知，正式报告未生成；上游数据标签不能当作系统预测结果。无 API 的按钮禁用并说明原因；不编造 REST 路由、账号、审核记录或处理历史。HTML 可以完成导航、真实数据筛选、折叠和选择，不能通过定时器模拟审查完成。

### 1.1 数据路径约定

下列缩写仅用于本说明书字段映射，不是新增字段。

| 缩写 | 真实来源 |
| --- | --- |
| M | `data/processed/manifest.json` |
| C | `data/processed/contracts.jsonl` 中选中的完整合同 |
| K | `data/processed/clauses.jsonl` 中选中的 CCL 原标注条款 |
| L | `data/processed/laws.jsonl` 中选中的法条记录 |
| S | `src/agents/state.py` 定义的 AgentState，运行图后的真实返回状态 |
| F | `docs/design/真实数据快照.json`，供静态 HTML 使用的真实记录及聚合快照 |

F 是设计输入快照，不是业务库的新 schema。`F.contracts`、`F.clause_samples`、`F.law_samples` 保存真实摘录；`F.agent_stub_state` 保存现有 stub 结构；`F.counts` 及各分布均对应原始数据聚合，不能任意编辑数值。

| 展示内容 | 数据字段与口径 |
| --- | --- |
| 完整合同数 | `M.outputs["contracts.jsonl"].records`，当前 510 |
| 原标注条款数 | `M.outputs["clauses.jsonl"].records`，当前 9,716；不是 9,716 份合同 |
| 法条记录数 | `M.outputs["laws.jsonl"].records`，当前 30,523；跨来源可能重叠 |
| 有全文判决数 | `M.outputs["cases.jsonl"].records`，当前 417 |
| 合并语料数 | `M.outputs["corpus.jsonl"].records`，当前 41,166；包含前四项，不再次累加 |
| 合同标题、标识、正文 | `C.title`、`C.contract_id`、`C.text` |
| 类型与出处 | `C.type`、`C.original_type`、`C.type_method`、`C.source.dataset`、`C.source.split` |
| 来源答案标注 | `C.clauses[].text/clause_type/start/end`；不是新抽取结果 |
| 原标注风险 | `K.risk_score` 为原 0—4 分；`K.annotation.analysis["甲方"/"乙方"].risk_level/reason` 为原角色标签与说明 |
| 条款及法条依据 | `K.text`、`K.law_ref[]`、`K.annotation.summary` |
| 来源追溯 | `C/K/L.source.path`、`source.record_id`、`source.upstream_url`、`source.license`；正文按来源实际字段读取 |

未知值显示“— / 尚未评估 / 暂无数据”，不显示 0。已有数组为空可准确说明“本次未抽取条款”“本次未执行合规校验”，不能解释为零风险。采购/销售/劳务/租赁/其他是弱规则归类，不能宣传为模型自动识别。

## 2. 视觉和共用交互

本节按 V2 更新。桌面优先，核验 1280px 和 1440px 宽度；侧栏 208px，白色或极浅灰底，采用有实际语义的统一线性 SVG 图标。九个入口分为“工作台／审查与证据／分析与履约”三组，取消编号目录和整面深蓝背景；选中态用主蓝、字重及侧线共同标识。九页导航与原有真实功能保持可访问。

主区在 1280px 使用 24px、1440px 使用 32px 左右内边距，区块间距 24px。阅读页始终为主文档与约 300px 右侧证据栏双栏布局，间距 24px，主栏允许收缩，正文内部滚动；禁止在 1280px 将双栏堆成上下长页。用阅读器、表格、证据区与紧凑状态行建立页面差异，减少重复卡片。

| Token 用途 | 值 |
| --- | --- |
| 主色 | `#1E3A8A` |
| 辅色／低风险 | `#0F766E` |
| 高风险 | `#B91C1C` |
| 中风险 | `#C2410C` |
| 正文／标题／辅助文字 | `#1F2937` / `#0F172A` / `#475569` |
| 背景／卡片／边框 | `#F8FAFC` / `#FFFFFF` / `#CBD5E1` |
| 字体 | 中文 `"Noto Sans SC","Source Han Sans SC","PingFang SC","Microsoft YaHei",sans-serif`；英文 Inter；数字 `"Roboto Mono",Consolas,monospace` |
| 字号 | 页面标题 28px，区块标题 18px，正文 16px，说明文字不小于 14px |
| 间距／圆角 | 4/8/12/16/24/32px；按钮 8px，风险标签 4px，卡片 12px |
| 控件／卡片 | 按钮高至少 40px；圆角 8px；局部卡片圆角 10—12px，细边框及克制阴影；连续阅读区不逐段套卡 |

每页仅保留一处简短页面状态；三个工序状态与有依据的角色风险标签按需保留。`stub/null/W2`、字段路径、口径长解释及 JSON/events 统一进入默认折叠的“资料与能力说明”，不作为标题和反复出现的正文。部分摘录、来源标注、未知结果以及禁用原因仍以短标签或一句就近说明清晰呈现。首页真实资料指标与列表优先，四项未知业务指标缩为一行；身份区默认折叠，提醒页以一个主空态为中心。

正文对比度至少 4.5:1，大字和可见控件边界按 WCAG AA 核验；风险必须同时写“高／中／低”，不只靠颜色。键盘可遍历，焦点边框清晰，输入均有标签。禁止渐变、玻璃拟态、粒子、营销 hero、评委演示、伪进度、伪风险或准确率。阅读排版/原始排版切换只规范呈现层空白，原始文本及标注偏移不变。

Tokens 的名称、CSS class、HTML DOM 属性、临时筛选条件都是呈现或交互设置，不称为后端数据字段。合同正文及来源内容必须转义后展示；不把数据文本直接拼入可执行 HTML。

## 3. 九页需求

### 01 首页／仪表板

**核心信息**：现有资料覆盖情况与尚未产生的审查业务指标分开呈现。

**功能与流程**：进入首页→看资料状态→选择“查看合同资料”进入第 08 页，或进入上传页。四张业务卡分别为“今日已审、待审、临期合同、高风险合同”，数值全部“—”，注明尚无对应业务记录。下方另设“资料覆盖”四个数值：510 完整合同、9,716 原标注条款、30,523 法条记录、417 有全文判决；不能标成已审数。底部列“合同资料摘录”，按源文件顺序展示前五条，不叫最近审查或最近上传。

**字段映射**：资料覆盖读取 M 的四个 `outputs[文件名].records`；列表使用 `C.title/type/contract_id/source.dataset`。月度审查趋势、待审状态及临期状态没有字段，显示空面板。合并语料数如展示须单独解释并集关系。

**Gradio 6.19 实现**：`gr.Blocks` 内 `gr.Row` 放四个 `gr.Column(scale=1)` 业务卡，使用 `gr.Markdown` 呈现“—”；下一 Row 放资料覆盖卡；底部 `Column(scale=2)` 为只读 `gr.Dataframe`，`Column(scale=1)` 为趋势空状态。导航用实际九个 `gr.Tab` 或稳定外壳切换，不能只做七个入口。

**Custom CSS**：资料卡与业务卡用不同区块标题及边框，不靠相似大数字混淆口径；统一数值等宽字体，长合同名换行。首先看见真实资料就绪状态，最易做错的是把 510 当作已审数量。

### 02 合同上传与审阅

**核心信息**：文件尚未接入解析和 OCR，不展示已经识别出的合同结果。

**功能与流程**：进入上传页→看支持 PDF／Word／扫描件的目标范围→选择真实已有合同资料可查看原文；上传入口展示未接入说明。“解析并开始审查”禁用。静态 HTML 不真正保存文件；不得选择一份文件后立刻填入无关的样本合同。

**字段映射**：真实资料预览使用 `C.title/text/type/original_type/source.dataset`，并注明“来源资料／弱规则类别”。源数据没有上传文件字节数、解析状态、OCR 进度及五类风险数；各项显示未接入，不使用 M 中 JSONL 文件总大小充当某份上传文件大小。选文件控件的信息属于浏览器临时元数据，不能冒充已有合同库字段。

**Gradio 6.19 实现**：左列 `gr.Column(scale=3)` 放 `gr.File(file_types=[".pdf",".docx",".png",".jpg",".jpeg"],type="filepath",interactive=False)` 与禁用 `gr.Button`；右列 `gr.Column(scale=2)` 放格式说明及样本选择 `gr.Dropdown`，下接只读 `gr.Textbox` 原文。仅选择已提供的真实资料可改变预览，OCR 区用 `gr.Markdown` 空状态，不画进度百分比。

**Custom CSS**：拖拽区虚线边框、适度留白；禁用控件保留可读标签及原因；原文框高度约 440px，可滚动。先看入口及支持范围，不能给人“上传业务已完成”的错觉。

### 03 实时审查

**核心信息**：来源文本和来源答案标注可浏览，正式抽取、合规校验和报告尚未生成。

**功能与流程**：选择真实合同→阅读原文→可切换查看来源条款标注→查看三个结果区的真实状态。未运行显示“尚未运行”；有真实 S 或快照时显示 `stub／待实现` 和实际 message。正式风险分数显示“尚未评估”，不显示动态分数或风险热力图。

**字段映射**：原文为 `C.text`；来源高亮使用 `C.clauses[].start/end/text/clause_type`，显式标注“CUAD 来源答案标注”。结果读取 `S.extraction_result.status/message/clauses`、`S.compliance_result.status/message/risk_score/findings`、`S.report_result.status/message`。不把顶层 `C.clauses` 复制为新抽取结果，也不把 CCL 的风险分挪到此合同。

**Gradio 6.19 实现**：`Row` 中正文 `Column(scale=7)`，结果 `Column(scale=5)`；正文用只读 `gr.Textbox`，切换来源标注可使用 `gr.HighlightedText`。标注可能重叠，先按实际字符偏移切段、保留所有类别，不能用任意高亮代替来源 span；实现不支持重叠时保留原文加标注列表。右列用三组 `gr.Markdown`，详细内容放 `gr.Accordion`。本阶段不启用虚假的审查按钮。

**Custom CSS**：正文滚动区约 560px，字号 16px、行高 1.8；来源标注用中性/主色，避免染成法律风险红绿。最易做错的是把标注高亮解释为本系统发现风险。

### 04 Multi-Agent 协作审查

**核心信息**：三个独立结果状态及实际输入输出边界，不做黑盒 Trace。

**功能与流程**：查看选中合同标识→查看三张 Specialist 状态卡→展开结果详情→可查看已有 `events` 文本。未运行无 events 时显示“暂无运行事件”。只展示实际数组内容，不配时间戳、调用耗时或顺序动画。

**字段映射**：输入摘要为 `S.contract_id/text/type/source` 中实际存在项；三个结果分别是 `S.extraction_result`、`S.compliance_result`、`S.report_result`；状态和 message 直接读原值。`S.mode` 可解释为离线骨架模式；`S.events[]` 只作文本事件列表，不是带时间戳的 Trace。当前没有 token、进度百分比、开始/结束时间或 duration 字段，整块不显示数字。

**Gradio 6.19 实现**：顶行 `gr.Markdown` 输入摘要；主体一个 `Row` 内三个等宽 `Column`，各放状态、说明和 `gr.JSON` 详情；底部 `gr.Accordion` 包只读 `gr.Textbox`，逐行展示真实 events。现有 `src/ui/app.py:check_connectivity()` 仅返回简化状态，不包含完整 events 或三个结果对象；接入本页需要另行绑定完整 AgentState，不能声称现有回调已提供这些字段。静态稿可用 F 中真实 stub 快照，但须写“当前骨架返回结构”，不假装现场执行。

**Custom CSS**：状态卡同高、清晰分隔，采用文字徽标“待实现”；JSON 区限高可滚动。禁止节点连接图、黑盒状态图、Trace 时间线、Token 消耗条及“100% 完成”。报告分支当前不读取兄弟分支尚未完成的结果；未来真实报告必须在汇聚后生成。

### 05 合规报告

**核心信息**：正式报告尚未生成；上游条款风险标签可作为独立资料视图查阅。

**功能与流程**：默认正式报告区显示“报告未生成”→选择“上游条款标注”视图→选择真实 K→看原条款、甲乙双方标签及法律依据。PDF／Word 导出及“应用修改建议”禁用。两种视图不可共用“本合同审查总分”的标题。

**字段映射**：正式报告为 `S.report_result.markdown`，当前 `None`；正式分数为 `S.compliance_result.risk_score`，当前 `None`。上游视图读取 `K.text`、`K.annotation.label/summary`、`K.annotation.analysis["甲方"].risk_level/reason`、乙方同路径、`K.risk_score`、`K.risk_score_scale`、`K.law_ref[]` 和 `K.source`。写明“CCL-DRR 上游合成条款标注，非整份合同生成报告”；0—4 原分不换算百分制。依据字符串可展示；没有已核实对应 URL 或本地法条匹配时，不给假链接或命中标记。

**Gradio 6.19 实现**：页首 `Row` 放报告状态与两个禁用导出按钮；正式报告 `gr.Markdown` 显示空态；原标注视图 `Row` 内左 `Column(scale=7)` 放条款和两个角色卡，右 `Column(scale=5)` 放只读法律依据与来源折叠区。K 可用 `gr.Dropdown` 选择真实样本。未实现的修改操作用禁用 `gr.Button`，不提供看似成功的勾选应用。

**Custom CSS**：风险色仅用于 K 的真实“高／中／低”标签；原分与角色标签分别标清。法规引用用浅底细边框，正文保持可复制。第一眼必须分清“正式报告未生成”和“有上游标注资料”。

### 06 合同版本对比

**核心信息**：待提供两份可解析文本，当前没有版本历史或风险变化记录。

**功能与流程**：进入空双栏→看左右文件槽与差异图例→等待解析/对比接入。两个文件槽不填造合同名称；比较、保存版本、导出均禁用。不能用同一合同改几句话构造版本样本。

**字段映射**：现有记录仅有 `C.contract_id/title/text/source`，没有 `version_id`、版本链、历史时间及前后风险分。来源文件内容未解析前不绑定到 C。左右槽只是界面输入位置，不新增业务字段。图例可说明删除红色加删除线、新增绿色、修改橙色，但正文不画伪差异。

**Gradio 6.19 实现**：`Row` 中两个 `Column(scale=1)`，各放 `gr.File(interactive=False)` 和空的只读 `gr.Textbox`；下接禁用 `gr.Button("比较版本")`，右侧或底部 `gr.Markdown` 显示“风险变化：暂无评估”。未来接入双文本后才可选 `gr.HighlightedText`，本次仅给组件映射。

**Custom CSS**：左右面板同宽同高，空态垂直居中；差异图例同时配文字/删除线，不仅靠颜色。最易做错的是把无版本历史画成已有 v1、v2 记录。

### 07 数据可视化

**核心信息**：资料统计与上游标签分布，不宣传审查业绩、准确率或预测表现。

**字段映射**：五个图表区采用“有真实依据才绘图”：

| 图区 | 数据路径与口径 | 当前呈现 |
| --- | --- | --- |
| 1 完整合同类型 | `M.outputs["contracts.jsonl"].type_counts`／`F.contract_type_counts` | 类型条图；仅 510 份完整合同的弱规则类别 |
| 2 分来源语料规模 | 按各 JSONL 的 `source.dataset` 计数；静态聚合由 F 或实际数据读取 | 合同／条款／法条／判决标明记录单位；来源内部有不同类型时分组，不能全叫合同 |
| 3 上游风险原分 | 对全部 `clauses.jsonl` 的 `K.risk_score` 按 0—4 计数；快照 `F.upstream_clause_risk_score_counts` | 柱图，标题明确“CCL 上游条款原标注”，分母 9,716；不擅自换算高／中／低 |
| 4 法条时效状态 | `M.diagnostics["china-law-mcp"].status_counts`／`F.law_status_counts` | 柱图；分母 26,196，仅 SQLite 来源，不冒充全部 30,523 条 |
| 5 趋势／模型性能 | 可切换“月度审查趋势／LLM 性能”；没有审查日期、模型、耗时、token 或评估记录 | 两种均为空面板，不画坐标点、零值曲线或样本柱子 |

**功能与流程**：进入查看资料统计→查看真实图及口径→可切换图区 5 的空态标签。时间筛选禁用并注明暂无审查时间记录；不提供法规命中率 Top10，因为尚无检索命中和分母数据。总语料数不能与分项再累加。

**Gradio 6.19 实现**：`Row` 两列布局，前四个图区使用 `gr.Plot`；第 5 区用 `gr.Dropdown` 选择两种空态和同尺寸 `gr.Markdown` 提示。绘图输入直接由原记录或 F 聚合获得；不依赖设计稿中的随机序列。柱图取代无法可靠读数的装饰饼图，图下附数值说明。

**Custom CSS**：每图至少 300px 高，轴文字不少于 14px；图例和单位明确，空图区也保持同样边界。不要为了旧任务书的“五图”硬造五份非空数据。

### 08 注册登录与合同资料库

**核心信息**：身份能力尚未接入；现有可浏览的是公开来源资料，不是某用户已归档的私有合同。

**功能与流程**：进入页面→看到身份区未接入说明→在公开合同资料表按真实标题或五类弱规则类型筛选→选择一行查看正文和来源。登录、注册、验证码、上传归档及删除等账号操作禁用；不显示虚构头像、用户名或“我的合同”。

**字段映射**：列表列为合同名 `C.title`、标识 `C.contract_id`、类型 `C.type`、风险 `C.risk_score`、出处 `C.source.dataset`；风险为 null 时“尚未评估”。详情可显示 `C.original_type/text/source.path/source.split/source.license`。没有账户 email/password、验证码、所属用户、业务状态或上传日期；这些输入仅作禁用布局占位，不能宣称已有字段、接口或有效账户。静态 F 只含摘录时注明“显示真实资料摘录”，不能声称六条就是全库或已加载完整 510 条。

**Gradio 6.19 实现**：顶部 `gr.Accordion` 放禁用的 `gr.Textbox(type="email")`、`gr.Textbox(type="password")`、验证码文本框及按钮；说明不收集凭据。下方 `Row` 放搜索 `gr.Textbox` 和类型 `gr.Dropdown`，接只读 `gr.Dataframe(interactive=False)`；选中真实行的详情放右侧 `Column` 或下方折叠区。表内操作采用查看，不设计无后端的删除成功反馈。

**Custom CSS**：表格行高至少 48px、标题可换行、ID 等宽；身份区域视觉降级但文字清晰。第一眼区分公开资料和个人账户能力，最易做错的是称其为已经实现的个人合同库。

### 09 合同履约提醒

**核心信息**：现有 schema 没有到期日及客户，无法计算提醒列表。

**功能与流程**：进入页面→四张卡显示“30 天内／60 天内／90 天内／已过期：—”→列表空态解释缺少履约期限记录；查看规则为纯说明。排序、发送提醒、订阅及邮件设置禁用，不生成已发送提示。

**字段映射**：C 只有合同标识、标题及文本等，不能把 `source`、数据集日期或法条 `law_metadata.effective_date` 当作合同到期日。没有客户、合同有效期、通知渠道、提醒状态；不从正文猜日期后称为已有字段，也不填“0 份临期”。空态保留“合同／到期天数／客户”作为目标列标题，说明当前无记录可展示。

**Gradio 6.19 实现**：上方 `Row` 四个等宽 `Column` 卡；下方 `gr.Markdown` 空态和禁用 `gr.Button`；目标表可用零行只读 `gr.Dataframe`，不塞入占位样本。规则说明用 `gr.Accordion`，不挂发送 API。

**Custom CSS**：空态图标用简洁线条及文字，居中占足主要内容区；卡片数值用“—”，不以绿色暗示一切正常。保留规划入口，但不可把缺字段画成可用提醒服务。

## 4. Gradio 落地约定

已核验本地 Gradio 6.19.0 的上述组件及布局签名。`gr.Blocks()` 建容器，`Row/Column(scale=...)` 定比例；`elem_classes/elem_id` 只用于稳定 CSS 选择器。主题、CSS、head、JS 在 `launch()` 配置，不照搬旧 Gradio 4 传给 Blocks 的写法。资料卡、法条引用和风险徽标用少量 `gr.Markdown/gr.HTML` 与类名定制；不依赖内部自动生成 class。正文以安全文本显示。

HTML 用九个相互可导航的页面；Gradio 实现说明可统一采用 `gr.Tabs` 容器及九个 `gr.Tab`，不混淆类名。左侧导航如需额外状态切换，在逐页说明中写清仅为呈现状态，不新增后端路由。复杂模态框优先用 `gr.Accordion` 或页内详情区落地，不假定原生已有业务弹窗和 API。

本次只交设计。当前已有真实回调是 `src/ui/app.py:check_connectivity()`，不是完整九页业务接口；需要后续回调的功能在 README 标为“待绑定”，不能声称已经开发。正式结果数据依赖和上游标签始终分开。

官方依据：[Gradio 6 迁移说明](https://github.com/gradio-app/gradio/blob/main/guides/11_other-tutorials/gradio-6-migration-guide.md)、[布局说明](https://github.com/gradio-app/gradio/blob/main/guides/03_building-with-blocks/02_controlling-layout.md)。

## 5. 交付清单与验收

交付全部位于 `docs/design/`，不要更改 `src/`、`data/` 或恢复归档任务书。文件建议如下；README 中必须列出最终实际路径。

```text
docs/design/
  UI需求说明书.md
  README.md
  design-tokens.json
  真实数据快照.json
  pages/
    01-dashboard.html            01-dashboard-gradio.md
    02-upload.html               02-upload-gradio.md
    03-review.html               03-review-gradio.md
    04-collaboration.html        04-collaboration-gradio.md
    05-report.html               05-report-gradio.md
    06-version-diff.html         06-version-diff-gradio.md
    07-analytics.html            07-analytics-gradio.md
    08-auth-library.html         08-auth-library-gradio.md
    09-obligation.html           09-obligation-gradio.md
  components/
    index.html
    components.md
```

组件库至少包含主次按钮、真实风险徽标、状态/资料卡、上传框、表格/筛选、图表容器、空状态、页内详情/事件文本。未接入的进度/提醒仅用状态说明替代，不制作假 Trace。设计 tokens 覆盖颜色、字体、字号、间距、圆角、边框及阴影；共享 CSS/脚本/图标如有均留在该目录，可离线打开，不要求登录外部服务。

每页独立 Gradio Markdown 必须写：功能与操作流程、真实字段路径、Blocks/Row/Column 结构、组件名和关键参数、custom CSS 范围、空态/禁用状态、待绑定回调与限制。README 提供九页索引、组件到 Gradio 的对照、tokens 表、数据出处和未实现项。不得只有截图、只有 `.fig` 或只有泛泛文字。

验收逐项核对：九页导航及真实筛选可用；数据与 F/M 一致；每个非空数字可追溯；今日/待审/临期/高风险均无虚数；报告确为未生成；上游标签有明确标识；无 Trace/假进度/假版本/假用户/假提醒；键盘焦点及对比度合格；桌面两种尺寸无挡住操作的溢出；HTML、逐页说明、组件和 tokens 全部齐全。
