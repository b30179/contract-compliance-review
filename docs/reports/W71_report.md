# W71 PDF 原页与审查文本对照

2026-11-26，T-09 主负责人 Codex。开工 HEAD `6f59653`，承接 W68–W70 工作区。验收要求为保存的页码与审查正文逐字对应，能从优先复核卡进入原页并翻页，旧报告仍可阅读，归档预览受账户隔离约束。

## 产品参考与本地实现

- Adobe Acrobat 的引用可回到同一文档的来源并查看高亮。Luminance 把风险条款导航放进合同审查流程。本系统让报告上的优先复核卡直接打开条款关联的原页。 [Adobe Acrobat 引用说明](https://helpx.adobe.com/knowledge-base/web/user-guide-getting-started/ai-assistant-and-insights/chat-citations.html) [Luminance 合同审查](https://www.luminance.com/blogs/auto-mark-up-redraft-any-contract-in-a-click)
- Google Document AI 使用正文字符范围表示来源位置。本系统把每页的起止偏移写入已有的 `input_ocr_pages`，从审查所用正文切片。页面左侧显示原页，右侧高亮可核对的本页抽取文本，支持跨页条款。 [Google Document AI 的文本锚点](https://docs.cloud.google.com/document-ai/docs/handle-response)
- 原页以保存的 `input_sha256` 校验。预览按当前身份与归档状态授权，在本机渲染单页 PNG 并禁止浏览器缓存。PDF 旧档缺少有效偏移时显示「页码待核」，保留可核验的完整文本定位。原页加载失败时仍可核对抽取文本。

## 验证范围

实现路径为 `src/data_loader/documents.py`、`src/services/review.py`、`src/services/workspace.py`、`src/api/workspace.py`、`src/ui/advisory.py`、`src/ui/pdf_evidence.py`、`src/ui/workspace.py` 和 `src/ui/workbench.css`。

界面截图采用合成合同。真实扫描件测试输入采用本机既存的福田街道购买服务合同，收据只保存来源、指纹和验证结果。 [界面截图](evidence/W71/preview-synthetic.png) [原发布页](https://www.szft.gov.cn/bmxx/qftjdbsc/tzgg/content/post_9039847.html)

范围为页级定位与文本高亮。原件图上逐字框选、OCR 字符正确率与法律判断另外评估。旧档需要重新审查才能补齐分页记录，历史快照保留原样。

## 回归与门禁

- 专项 47 passed / 3 subtests / 0 failed，30.56 秒。覆盖文字层与 OCR 混合 PDF、跨页条款、旧档回退、原件指纹变化和不同会话、归档的预览访问控制。
- 组合回归同口径从 W70 的 1581 passed / 305 subtests / 0 failed（423.93 秒）到 **1585 passed / 305 subtests / 0 failed**（512.23 秒）。
- 规则准入 `strict_admission PASS`，退出码 0。数字门禁匹配 41、差异 0、撤回 2，退出码 0。
- Edge 合成夹具验证了报告直达第 2 页、文字高亮、暗色偏好下的文字颜色、常用桌面宽度两栏、窄窗口单栏、键盘翻页、放大原页、原件缺失回退和归档翻页。首个截图探针的产品断言通过，退出阶段出现 Windows 文件占用，留下一个系统临时目录。复跑加入索引进程收尾，临时副本清理通过。

## 真实扫描件复验

使用 Edge、独占 MySQL 和本机 PP-StructureV3 Mobile，保存了真实图片 PDF 的 5 个页范围。第 2 页条款按已保存的原文偏移高亮，切换至第 3 页后预览指纹也变为第 3 页，面板文本与该页切片一致。放大页在新标签打开；暂移隔离副本的原件时，预览请求返回 404 并显式提示，抽取文本继续可读。

归档后从资料库打开原文证据，翻页保留在归档标签。档内预览与归档前的同页字节一致。普通读取路径与另一账户均返回 404。独占数据库、OCR 工作者、服务、端口和真实扫描复验副本均已清理。

首次真实探针读取新标签 URL 过早；第二次在同一标签重载后，未在 5 秒内观察到缺原件提示。最终复跑等待目标 URL 提交，用同身份的新浏览器上下文等到 HTTP 404，再核对回退提示，退出码为 0。

命令、测试输出、页预览指纹、失败过程和清理结果见 [验收收据](evidence/W71/verification.json)。线上产品资料仅用于查阅公开设计模式，合同验证在本机隔离环境运行。
