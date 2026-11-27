# W72 从原页核对到人工复核

2026-11-27，T-09 主负责人 Codex。开工 HEAD `6f59653`，以 W71 验收时的工作区为基线。验收从报告进入同一审查的同一条款，在原页旁填写并确认意见，保存后刷新报告进度，随后进入下一条待复核项。退出再登录可回查，隔离账户无法访问。

## 产品参考与实现

- Luminance 用条款清单展示处理进度。报告首屏显示可复核项的已复核和待复核数量，高、中级风险卡片在能唯一对应到本次保存的规则项时显示状态和处理入口。 [Luminance 条款清单](https://www.luminance.com/blogs/product-feature-spotlight-accelerate-negotiations-with-luminance%E2%80%99s-ai-powered-checklists)
- Relativity 在证据旁提供保存和保存后继续。本系统同页显示 PDF 原页、审查使用的抽取文字与意见表单，提供「保存意见」和「保存并继续」。继续顺序为当前项之后的首个待复核项，末尾回到列表前部查找尚未处理的项目。打开其他 PDF 页使用独立标签页，保留当前意见草稿。 [Relativity 文档复核](https://help.relativity.com/RelativityaiR/Content/Solutions/Reviewing_documents_in_Relativity.htm)
- Adobe Acrobat 在文档批注中跟踪处理状态。本系统同时在复核区和风险卡片展示「待复核／已复核」。复用原有人工意见保存路径，报告快照与人工意见分别存储。证据位置需与保存的原文逐字核验，位置待核时显示已保存的片段。 [Adobe Acrobat 批注状态](https://helpx.adobe.com/acrobat/desktop/share-and-review-documents/manage-reviews/unread-resolve-comments.html)

## 使用边界

用户登录并持有该合同后，可以编辑意见。已归档合同沿用 W71 的历史回看。队列按保存的复核项计数，同一条款的规则信号和模型建议如均存在，会分别计入。填写意见并确认核对后才写台账。「已复核」表示人工意见已保存，规则等级仍按原审查记录展示。

实现位置为 `src/ui/workspace.py`、`src/ui/finding_review.py`、`src/ui/pdf_evidence.py` 和 `src/ui/workbench.css`。 [合成示例截图](evidence/W72/finding-review-synthetic.png)

## 浏览器验收

| 验收输入 | 实测操作与结果 |
| --- | --- |
| 合成两页合同，Edge 和隔离 SQLite | 从报告风险卡直接进入第 2 页并高亮该条款。打开相邻原页后返回原表单，草稿仍在。保存后首屏进度从 0/2 变为 1/2，继续操作载入第 1 页待复核项并清空输入和勾选。单独保存保留当前条款，全部处理后为 2/2，从首屏重新进入可回看第一条保存的意见。 |
| 福田街道公开 5 页合同，Edge、独占 MySQL、本机 PP-StructureV3 Mobile | 本次有 21 个可复核项。使用已保存的条款链接打开第 2 页，核对原页和逐字高亮。未确认请求返回 422，确认后进度变为 1/21 并加载下一条。退出后游客读取返回 401，重新登录可读到原意见。另一账户读写返回 404。临时实例、端口、OCR 工作者和副本均清理。 |

真实扫描样本使用已保存条款链接复验，风险卡直达由合成合同覆盖。写入的意见是验收输入，真实样本的报告快照在复核前后相等。扫描件原文保留在既有本机语料目录，证据只记录来源、文件指纹和验收事实。 [扫描件原发布页](https://www.szft.gov.cn/bmxx/qftjdbsc/tzgg/content/post_9039847.html)

## 回归与门禁

- 专项 52 passed / 21 subtests / 0 failed，71.97 秒。新增用例覆盖证据位置待核、深链接选中当前项、错配提交拒绝，以及保存成功后才切换下一条。
- 组合回归从 W71 的 1585 passed / 305 subtests / 0 failed（512.23 秒）到 1587 passed / 305 subtests / 0 failed（682.96 秒）。
- `strict_admission PASS`。数字门禁匹配 41、差异 0、撤回 2。两项退出码均为 0。
- 合同验收使用本机 OCR、规则模式和隔离数据库。正式库访问与写入、验证路径外部请求与实际模型调用次数均为 0。

完整命令、浏览器验收事实、回归记录及资源清理结果见 [验收收据](evidence/W72/verification.json)。
