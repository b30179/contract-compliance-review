# 项目介绍稿

[项目首页](../../README.md) · [技术架构](architecture.md) · [截图导览](README.md)

## 简历摘要

**基于多 Agent 协作的合同合规审查系统｜本科毕业设计**

- 基于 Python、FastAPI、LangGraph、Gradio、MySQL 和 ChromaDB，实现合同输入、条款抽取、规则审查、法规候选检索、报告导出和人工复核。
- 以本地规则和法规检索支撑离线审查，保留原文证据和节点状态。支持合同归档、修订版对比及履约提醒。
- 使用示例合同走通审查和版本对比，并用隔离环境验证账户归属、索引切换与回归测试。[界面验收](../reports/W105_report.md) · [索引切换验收](../reports/W103_report.md)

## 一分钟口述

这是我的本科毕业设计，想解决合同审查时发现、原文和依据分散，后续还要手动跟踪修订的问题。系统读取合同后，用 LangGraph 编排条款抽取、场景路由与规则核验，从本地法规快照取回候选条文，再把可疑条款、原文位置和复核入口放到同一份报告里。默认可以离线审查。需要模型建议时再显式开启，这样模型异常时仍能使用已有的规则结果。报告出来后，可以登记复核意见、上传修订版对比，或者把已确认的日期作为履约事项跟进。介绍时可以用一份示例采购合同，把这条流程走一遍。

## 界面讲解顺序

1. 从[合规报告](report.png)开始，指出规则标记、定位原文和人工复核入口。
2. 打开[协作审查](collaboration.png)，解释条款抽取与场景路由如何汇合到合规校验。
3. 对照[版本结果](comparison.png)，展示修订前后的变化，再从[合同资料库](library.png)说明历史记录如何保存。

## English summary

Contract Compliance Review is an undergraduate capstone project. It uses LangGraph to coordinate clause extraction, scenario routing, and rule checks. The system retrieves candidate legal references from a local ChromaDB index and presents findings with source text for human review. The workspace supports report export, version comparison, and obligation tracking.

## GitHub 仓库简介

基于 LangGraph 的合同审查工作台，支持本地法规检索、原文追溯、人工复核、报告导出、版本对比与履约提醒。

主题标签可用 `langgraph`、`fastapi`、`gradio`、`contract-review`、`rag` 和 `ocr`。
