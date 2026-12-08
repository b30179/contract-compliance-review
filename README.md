# 基于多 Agent 协作的合同合规审查系统

[![合同初审与履约管理。右侧是合规报告实拍](docs/showcase/portfolio-cover.png)](docs/showcase/report.png)

**Contract Compliance Review** · 黄垚钧 · 广州华商学院计算机科学与技术本科毕业设计

把合同初审、人工复核和后续跟进放在同一个工作台。审查发现可以回查合同原文和候选法条，修订后可以比较版本，确认义务日期后可以登记履约提醒。

[真实界面](docs/showcase/README.md) · [技术架构](docs/showcase/architecture.md) · [项目介绍](docs/showcase/project-brief.md) · [快速启动](#启动与使用) · [开发验证](#开发验证)

## 用一份合同走完流程

1. **提交合同**。上传 TXT、DOCX 或 PDF，也可粘贴正文。图像型扫描件可按本机配置使用 OCR。选定场景和立场后，系统提取条款并运行审查规则。 [上传审查](docs/showcase/upload.png)
2. **复核与导出**。在报告里查看优先复核条款，定位原文、核对候选法条并记录意见，确认后导出。 [合规报告](docs/showcase/report.png)
3. **跟进修订**。从资料库打开原合同，上传修订版查看条款差异。已确认的义务日期可登记到履约提醒。 [版本对比](docs/showcase/comparison.png)

截图使用示例采购合同及其修订版。完整导览还包含工作台、多 Agent 协作和合同资料库。 [查看全部截图](docs/showcase/README.md)

## 工程亮点

| 设计 | 实现 |
|---|---|
| **可追踪的多 Agent 流程** | LangGraph 编排条款抽取、场景路由、合规校验与报告生成。协作页展示本次节点执行和结果。 [协作流程图](docs/showcase/collaboration.png) |
| **可追溯的法规检索（RAG）** | 每次审查可回看原文、规则信号和候选法条。ChromaDB 用于本地法规候选检索，审查日期参与快照准入。 [检索实现](src/rag/index.py) |
| **离线可用的主流程** | 默认执行离线规则审查。配置并确认后可使用云端辅助建议，辅助服务失败时仍可保留规则结果。 [运行说明](docs/runtime.md) |
| **从报告到合同管理** | FastAPI 与 Gradio 承载审查工作台，MySQL 保存账户与业务记录，支持登录后认领、版本对比与履约事项。 [业务 API](src/api/workspace.py) |

核心技术栈为 **Python · FastAPI · LangGraph · Gradio · ChromaDB · MySQL**。 [架构与源码入口](docs/showcase/architecture.md)

## 启动与使用

- **先看效果**。无须安装即可查看示例合同的界面与操作流程。 [截图导览](docs/showcase/README.md)
- **运行软件包**。准备 Windows、Python 3.11 和本机 MySQL，按说明配置后双击 `一键启动.cmd`。 [软件包使用说明](docs/软件交付说明.md)
- **从源码运行**。按部署文档准备依赖、数据库和授权法规数据。源码 ZIP 不含运行用法规库和索引。 [源码部署](docs/deployment.md)

## 开发验证

最近一次本机完整组合回归为 **1745 项通过、305 个子测试通过、0 失败**。截图来自运行中的隔离实例，法规快照切换和账户流程另有验收收据。 [回归与截图验收](docs/reports/W105_report.md) · [法规更新闭环](docs/reports/W103_report.md) · [账户流程验收](docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/checks.json)

规则信号和候选法条供人工核对。方向判断的人工准确率仍待评测。 [研究指标与复现命令](docs/research-reproduction.md) · [数据来源](data/README.md)
