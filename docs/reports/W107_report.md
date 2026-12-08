# W107 GitHub 图文演示与面试介绍

2026-12-08 · T-16 · 主负责人 Codex · 基线 `6078b66`

## 首页参考

- Dify 把产品介绍、快速启动和主要能力放在首页。本项目沿用这一阅读顺序，把运行说明和功能实拍放在一屏导航之下。 [Dify README](https://github.com/langgenius/dify)
- RAGFlow 在主要能力中强调可追溯引用，也给系统架构独立的阅读入口。本项目用报告、PDF 原页和人工复核清单说明证据流转。 [RAGFlow README](https://github.com/infiniflow/ragflow)
- Open WebUI 清楚说明离线运行方式和安装入口。本项目把本地规则审查、可选云建议与部署前置条件写在相应段落。 [Open WebUI README](https://github.com/open-webui/open-webui)

## 交付

首页增加示例采购合同的四步演示、六图预览和工程验证。完整导览从 7 张实拍增至 13 张，新增账户、PDF 原页、人工复核、版本差异详情、履约和统计。架构页补充证据保存与工程取舍。面试稿新增五个可用源码或验收记录回答的追问。 [首页](../../README.md) · [截图](../showcase/README.md) · [架构](../showcase/architecture.md) · [介绍稿](../showcase/project-brief.md)

新截图使用隔离 SQLite、合成采购合同和示例账户，在本机 Edge 取景。验证了中文 PDF 文字层、下载的复核清单、修订差异和带来源的交付事项。临时服务已关闭。外部模型调用和正式数据库写入均为 0。

## 验证

| 核对 | 结果 |
|---|---|
| 展示预览 | 核对 103 个本地引用。首页加载 7 张图片，导览加载 13 张图片。1024 像素桌面、390 像素窄屏及桌面深色预览均通过 |
| 定向 pytest | 33 passed / 0 subtests / 0 failed，35.79 秒。覆盖文档核验、人工复核、审查版本与提醒恢复 |
| 规则和数字门禁 | `strict_admission PASS`，matches=41 / mismatches=0 / withdrawn=2 |

首次 PDF 样例的字体映射造成中文抽取乱码，重新生成带 Unicode 映射的样例后复拍。复核清单由真实下载结果渲染，截图展开了已保存的意见与原文。首次定向回归的默认临时路径超出隔离项目，5 项夹具初始化报错，显式指定隔离项目内的测试目录后复跑全部通过。 [核查收据](evidence/W107/checks.json) · [定向回归日志](evidence/W107/pytest.txt)
