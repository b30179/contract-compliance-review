# 项目概览

[项目首页](../../README.md) · [技术架构](architecture.md) · [截图导览](README.md) · [开发案例](engineering-challenges.md)

## 系统功能

**基于多 Agent 协作的合同合规审查系统｜本科毕业设计**

- 用 LangGraph 编排合同条款抽取、场景路由、规则校验和报告生成。通过 FastAPI 与 Gradio 提供文件上传、原文定位、人工复核和 Word 导出。
- 用 ChromaDB 构建本地法规候选索引，按审查日期筛选可入库条文。将命中规则、来源条文和人工意见分别留存，支持离线审查、版本对比与履约跟进。
- 在隔离环境验证跨账户访问、审查报告留存、索引热切换和履约调度恢复。法规更新期间，审查接口明确等待新索引就绪。 [界面验收](../reports/W105_report.md) · [索引切换验收](../reports/W103_report.md) · [调度恢复验收](../reports/W57_report.md)

## 可复核的示例

从合成设备采购合同出发，可以依次核对规则报告、人工复核、修订版本和履约台账。沿技术架构和开发证据回查各个节点的输入、输出和验收边界。 [观看完整演示](https://b30179.github.io/contract-compliance-review/) · [四步案例](sample-contract-review.md) · [冻结评测](evaluation-evidence.md) · [开发与 AI 协作](development-with-agents.md)
