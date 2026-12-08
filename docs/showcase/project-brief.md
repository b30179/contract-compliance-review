# 项目介绍稿

[项目首页](../../README.md) · [技术架构](architecture.md) · [截图导览](README.md)

## 简历摘要

**基于多 Agent 协作的合同合规审查系统｜本科毕业设计**

- 用 LangGraph 编排合同条款抽取、场景路由、规则校验和报告生成。通过 FastAPI 与 Gradio 提供文件上传、原文定位、人工复核和 Word 导出。
- 用 ChromaDB 构建本地法规候选索引，按审查日期筛选可入库条文。将命中规则、来源条文和人工意见分别留存，支持离线审查、版本对比与履约跟进。
- 在隔离环境验证跨账户访问、审查报告留存、索引热切换和履约调度恢复。法规更新期间，审查接口明确等待新索引就绪。 [界面验收](../reports/W105_report.md) · [索引切换验收](../reports/W103_report.md) · [调度恢复验收](../reports/W57_report.md)

## 一分钟口述

这是我的本科毕业设计。我想解决的是合同审查中发现了问题却难以回查原文、依据和后续修订的麻烦。比如这份采购合同里，乙方约定有单方解释权，系统会在报告里标出对应规则，点击就能回到具体条款。我用 LangGraph 管理条款抽取、场景路由、规则校验和报告生成，也用 ChromaDB 检索本地法规候选。审查有离线模式，云端建议失败时依然保留规则结果。复核人员可以留下意见，再上传修订版核对变更，并把经确认的交付日期登记成履约事项。

## 界面讲解顺序

| 演示画面 | 可以讲什么 |
|---|---|
| 打开一份合规报告并定位条款 | 用采购示例说明系统如何把某条风险信号定位回原文，人工可以据此确认意见。 [合规报告](report.png) |
| 查看多 Agent 执行结果 | 指出条款抽取与场景路由的汇合点，以及顺序校验和可选的模型建议所处的位置。 [协作审查](collaboration.png) |
| 比较原版与修订版 | 展示原合同的单方解释权与修订版的双方书面确认，说明为什么要保留两次审查记录。 [版本对比](comparison-detail.png) |
| 从资料库继续跟进 | 解释账户归属、游客记录认领和版本如何进入同一份合同，再打开已经核对来源的交付事项。 [合同资料库](library.png) · [履约提醒](obligations.png) |

## 面试追问

### 你怎样用 AI Agent 推进这个项目

我负责确定开题功能、任务优先级和验收标准，决定哪些改动进入主线。Codex 主线推进实现、测试和集成。需要独立验证时，我把基线、文件范围和要证明的行为写成任务，由 Codex 通过 MCP 委派 DSH 做只读复核，或把合成场景交给 Antigravity CLI 设计用例。拿到结论后再复现、测试和验收。履约调度就是一个例子，Agent 提出的关停边界经实际阻塞写入验证，最后修复了应用提前退出的问题。 [开发与 AI 协作实录](development-with-agents.md)

### 多 Agent 各自负责什么

Supervisor 决定本次编排。在并行模式中，条款抽取和场景路由先准备好各自的状态，再进入合规校验。多专家模式还增加完备性和立场检查。报告生成读取汇总后的状态，协作页能核对节点执行结果。 [图编排实现](../../src/agents/supervisor.py)

### 为什么本地法规检索要做两层过滤

建库时检查来源、有效状态和法条日期，把准入记录及其来源写入快照。请求时先用字符 n-gram 的哈希向量取候选，再检查相似度与真实字符重合，减少哈希碰撞带来的无关结果。候选携带审查日期和快照指纹，方便追查一次检索究竟用了什么数据。 [索引和检索实现](../../src/rag/index.py)

### 法规库更新时有人提交审查怎么办

发布前校验候选文件的来源、完整性与缺条情况。发布后审查服务切换成准备状态，由真实索引子进程建库。隔离验收曾暂停子进程，观察同一份合同先收到 503，放行后随着索引就绪返回 200。这个用例可以用来讲为什么要把文件替换和新索引就绪分开处理。 [隔离验收](../reports/W103_report.md)

### 履约提醒怎样避免重复

业务侧记录负责人核对过的日期和来源。调度按义务、修订、窗口和渠道去重。隔离 MySQL 验收中，应用启动时数据库不可用，恢复后补检产生一条通知，重复扫描没有新增通知。 [调度恢复验收](../reports/W57_report.md)

### 怎样描述评测结果

组合回归可以说明哪些工程行为通过了自动化测试。评估法规检索时需要给出冻结语料、评测样本、指标和分母。方向判断准确率仍待人工评测，简历里可以引用已验证的流程和实测案例。 [研究评测与复现](../research-reproduction.md)

## English summary

Contract Compliance Review is an undergraduate capstone project. It uses LangGraph to coordinate clause extraction, scenario routing, and rule checks. The system retrieves candidate legal references from a local ChromaDB index and presents findings with source text for human review. The workspace supports report export, version comparison, and obligation tracking.

## GitHub 仓库简介

基于 LangGraph 的合同审查工作台，支持本地法规检索、原文追溯、人工复核、报告导出、版本对比与履约提醒。

主题标签可用 `langgraph`、`fastapi`、`gradio`、`contract-review`、`rag` 和 `ocr`。
