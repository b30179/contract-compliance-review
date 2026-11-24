# W56 系统业务主链路复验

2026-11-24 ｜ T-09 ｜ 主负责人 Codex ｜ 基线 `a42696c`，同一源码基线叠加本轮工作区变更。

真实 Chrome 与独占 MySQL 跑通了本轮 7 条验收路径。标准快捷入口两次从 `preparing` 到 `ready`，复用了物理副本中的法规索引。正常测试采用显式测试合同，扫描测试使用公开原件第 22 页。 [浏览器收据](evidence/W56/browser-after-fix.json)

## 修复

引用映射文件缺失时，含候选的 HTML 报告此前在渲染阶段报运行错误，浏览器一直等不到下载。本轮让生产默认导出在缺少映射文件时仍生成离线 HTML，保留审查存档中的候选条文、来源、审查时点和指纹，并把相应行标为「引用映射文件缺失，未重新解析」。正常映射仍按原逻辑解析。 [实现](../../scripts/w28_html_report.py#L67) · [修复前浏览器收据](evidence/W56/browser-before-fix.json) · [HTTP 对照](evidence/W56/html-http-before-after.json) · [离线报告样例](evidence/W56/exports/review.html)

## 七项开题功能核对

| 功能 | 本轮实测 |
| --- | --- |
| OCR 与结构化 | 真机确认关闭 OCR 时上传图像型 PDF 返回明确提示。真实扫描页在 OCR 组件中首跑预热超时并回退到 RapidOCR，再跑由 PP-StructureV3 Mobile 恢复 2 行 5 列，10 个单元格逐格与原图一致，核对时只忽略空白。真实复杂表格的浏览器整链复验仍待补。 [首跑](evidence/W56/ocr-component.json) · [结构复验](evidence/W56/ocr-structure-recheck.json) |
| 场景识别与路由 | 浏览器自动识别采购测试合同；正常 HTTP 接口另验短文本保留「未确定」以及人工指定「服务」后按相应策略运行。 [路由收据](evidence/W56/scenario-and-citation.json) |
| 多 Agent 审查 | 浏览器完成游客上传、查阅报告、下载 Markdown 和 HTML，HTML 在 `navigator.onLine=false` 的浏览器中打开且控制台无错误。同日法规副本回放实际存档，比较一致。 [页面与离线下载](evidence/W56/browser-after-fix.json) · [存档回放](evidence/W56/actual-replay.json) |
| 版本对比 | 同一合同的 2 个版本返回 1 处修改，重开对比历史可回看，账号隔离读取得到 404。 [对比重开截图](evidence/W56/screenshots/04-diff-reopened.png) |
| 数据可视化 | 2 次审查对应 1 份合同。90 天内到期为 1 份合同、5 个事项，库内实际提醒为 5 条。 [工作台截图](evidence/W56/screenshots/07-metrics.png) · [API 核对](evidence/W56/api-followup.json) |
| 注册、个人库与人工复核 | 注册本身不认领，用户明确确认后转入个人库，退出再登录后仍可回看。第二账号直接读取对方审查、合同与人工复核均被拒绝。提交的条款意见在刷新后可查，复核表新增 1 条。 [认领截图](evidence/W56/screenshots/02-claim.png) · [复核截图](evidence/W56/screenshots/05-finding.png) |
| 履约与通知 | 30／31／60／61／90／91 天夹具生成 5 条站内提醒，重复检查新增 0 条。重复保存保留同一事项，改期、完成、取消及过时修订的处理通过。应用重启后原报告和版本对比仍可读，同日补检新增 0 条。跨日规则另通过注入日期验证，实际后台跨日常驻与 SMTP 投递待验。 [提醒截图](evidence/W56/screenshots/06-reminders.png) · [日期推进夹具](evidence/W56/reminder-clock-fixture.json) |

## 回归与边界

| 核对 | 修复前 | 修复后 |
| --- | --- | --- |
| 组合 pytest | 1535 passed / 302 subtests / 0 failed，566.13 秒 | 1536 passed / 302 subtests / 0 failed，471.93 秒 |
| 导出专项 | 浏览器缺映射时无法下载 HTML | 16 passed / 0 failed，19.74 秒 |
| W27 规则准入 | `strict_admission PASS` | `strict_admission PASS`，范围内 6/6、对照误报 0/24 |
| 数字门禁 | 43 项，匹配 41、差异 0、撤回 2 | 同值 |

使用仓库 venv，组合命令为 `.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py`。在仓库外的同口径副本复跑。早期归档缺少本机夹具、隔离 MySQL 启动等待与浏览器定位的失败均起于验收准备，所见产品导出问题单独复验。正式库监听 PID 前后均为 8512，正式法规文件、索引与缓存指纹前后相同，验收写入全部发生在独占 MySQL。验收应用、MySQL 端口和运行副本已清理，外部请求和真实模型调用均为 0。方向准确率仍为 `null`。 [组合回归前](evidence/W56/pytest-combined.log) · [组合回归后](evidence/W56/pytest-combined-after.log) · [规则门禁](evidence/W56/rule-gate-after.json) · [数字门禁](evidence/W56/number-gate-after.json) · [命令与边界收据](evidence/W56/verification.json)

## 差距清单

- **必须修，已复验**。默认映射文件缺失时 HTML 导出可用，并明确未重新解析。 [证据](evidence/W56/browser-after-fix.json)
- **建议补验**。启用结构 OCR 后从工作台上传真实复杂扫描件，并走完报告导出；真实后台跨日常驻及邮件投递按各自条件验收。 [OCR 收据](evidence/W56/ocr-structure-recheck.json) · [日期推进夹具](evidence/W56/reminder-clock-fixture.json)
- **无需修**。归档、认领、同合同版本回看、人工复核、站内提醒幂等和应用重启读取已在本轮隔离环境复验。 [验收收据](evidence/W56/browser-after-fix.json)
