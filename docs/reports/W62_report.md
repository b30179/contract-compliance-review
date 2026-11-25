# W62 履约停机与扫描件异常验收

2026-11-24 ｜ T-09、T-10 主负责人 Codex ｜ T-03 主负责人 Yuki ｜ 开工 HEAD `1046974`。

## 履约

- **停机时等待正在记账的每日作业。** DSH 在只读复核中发现待执行补检与在途作业的覆盖不同。用真实 APScheduler 和隔离 SQLite 阻塞通知写入后，旧代码先结束应用生命周期。修复后，应用先断开调度器归属，再等在途通知写入完成，最后停止调度。等待在工作线程发生。已有 1 条通知的场景最终得到 2 条，通知写完后才返回关停。 [DSH 回传](evidence/W62/dsh.json) · [调度实现](../../src/notify/service.py) · [应用关停](../../src/api/workspace.py) · [回归用例](../../tests/test_reminder_startup_recovery.py)
- **反复部分失败维持退避。** 首轮新增 1 条、随后写入失败时，下次等待 60 秒。第二轮先去重 2 条、后续仍失败时，旧代码把它归为完全不可用。修复后继续按部分失败处理，等待 120 秒。库恢复后新增余下 1 条。并行验收材料提出的“手动检查重置后台计数”只在直接调用同一个对象时成立，正常接口为手动检查单独构造服务实例。 [专项用例](../../tests/test_reminder_startup_recovery.py) · [手动检查调用点](../../src/services/workspace.py)
- **自然跨日观测。** 在最终工作区源码的隔离副本上，独占 MySQL 启动常驻观测。计划在本机北京时间 2026-11-25 09:00 自然触发，核对断库、恢复、跨窗去重与恢复每日计划。过程和终态写入同一收据。预备实例的关闭和初始化失败都保留原收据；当前最新结果以观测文件中的状态为准。 [观测命令与源码指纹](evidence/W62/overnight-execution.json) · [实时收据](evidence/W62/overnight.json) · [替换前实例清理](evidence/W62/overnight-before-fixes.json) · [初始化失败记录](evidence/W62/overnight-setup-failed.json)

## 扫描件与启动

- **真实输入和真实降级引擎。** 使用公开采购合同的第 22、23 页，在第 2 页结构引擎调用处注入故障。第 1 页实际运行 PP-StructureV3 Mobile，第 2 页实际运行 RapidOCR，标记结构丢失。提交返回 200，回读的 5 个 OCR 字段与提交相同。真实 Chrome 在在线和断网 HTML 中读到同一张表与 6 条提示。 [浏览器收据](evidence/W62/ocr-fallback.json) · [探针与命令](evidence/W62/ocr-execution.json)
- **失败后恢复。** 模拟两路 OCR 均无法完成时返回 422，资料库记录不变。解除故障后重审返回 200，两页使用结构 OCR，并生成独立报告，原降级报告的 HTML 字节相同。第一轮客户端错误地序列化 multipart，服务返回缺少文件。修正测试探针后复跑通过。 [复验](evidence/W62/ocr-fallback.json) · [首次探针收据](evidence/W62/initial-ocr-fallback.json)
- **原生扫描续表样本仍待复验。** 从本机 420 份按大小预筛的公开缓存检查 2135 页，检测到 3 页疑似表格，没有找到满足邻页版面条件的搭配。另从带文字层的公开档案找到续表，图像化原页的复验单独记录。 [扫描件筛查收据](evidence/W62/scan-screening.json)
- **公开续表原页图像化复验。** 原文件第 2、3 页表格序号从 1–3 接到 4–5 并含合计行。将这两页转成无文字层 PDF，上传后两页均使用实际结构 OCR。存档和浏览器报告各有两张按页标注的 4×4 表，第 2 页识别出 1 个带跨度的单元格，断网 HTML 与在线逐格一致。跨页连续性由原件校对，当前按页保留。 [续表复验](evidence/W62/ocr-continuation.json) · [运行命令](evidence/W62/ocr-continuation-execution.json)
- **快捷启动遇到无效 HTTP 响应继续等待。** 干净副本曾收到非 HTTP 状态行，启动器抛出 `BadStatusLine` 并退出。回环夹具复现相同异常，修复后按未就绪处理，继续等待或按现有端口占用规则提示。隔离 MySQL 的快捷启动试验分别遇到探针的 `.pth` 编码错误和新实例初始化超时，独占实例及端口均已清理。 [启动器](../../scripts/launch_project.py) · [回归用例](../../tests/test_project_launcher.py) · [实际异常日志](evidence/W62/clean-launch-final.log) · [MySQL 首次试验](evidence/W62/clean-launch.json) · [MySQL 复试](evidence/W62/clean-launch-retry.json)
- **干净副本的离线游客入口已复验。** 无 `.env`，复用本机已安装的 Python 依赖和 3 条测试法规启动。真实快捷启动命令设置了工作台 URL，Chrome 打开工作台，重复启动复用原进程。游客上传和 HTML 下载均返回 200，数据库显示未配置。临时端口与目录已清理。新电脑安装与当前修订的 MySQL 快捷启动仍待实测。 [启动收据](evidence/W62/clean-launch-verified.json)

## 委派与标注

- DSH 发起 3 次只读任务，收到 2 份有效回传。首次 W61 审查超时，收窄为关停单项后返回，由 Codex 实际复现。T-03 只向已有桥接发送样本编号、分组与标签枚举，交回差异清单。此次 Antigravity CLI 合成 OCR 三场景请求超时。工作区中已有并行协作留下的合成异常测试和 T-04 的 58 条盲标材料，保持原样。 [DSH 收据](evidence/W62/dsh.json) · [Antigravity 收据](evidence/W62/antigravity.json) · [T-04 覆盖诊断](evidence/T04/t04_coverage_diagnostic.json)
- T-03 按样本 ID 本地逐项复算。20 行中三字段都相同 14 行，去重后为 10/15。独立文本的方向字段一致 12/15，DSH 原回传的该项为 13/15，采用程序复算并保留原意见。6 个冲突样本 ID 已列明。保留两路预标，待仲裁。方向 `accuracy` 仍为 `null`。 [可复核差异](evidence/W62/direction-disagreement.json)

## 门禁与范围

产品源码改动包括调度服务、工作区关闭调用与快捷启动探针，另有对应回归用例、台账、报告和收据。产品验收在专用回环资源上运行，真实外部请求、产品模型调用和正式库连接均为 0。协作调用单独记账。

| 核对 | 改动前 | 最终工作区的隔离副本 |
| --- | --- | --- |
| 组合 pytest | 1563 passed / 302 subtests / 0 failed（W61 同口径，554.57 秒） | 1565 passed / 302 subtests / 0 failed，570.51 秒 |
| 调度与启动专项 | 三处独立复现 | 25 passed / 0 subtests / 0 failed，35.67 秒 |
| 规则准入 | `strict_admission PASS` | `strict_admission PASS`，范围内 6/6、对照误报 0/24 |
| 数字门禁 | 43 项中匹配 41、差异 0、撤回 2 | 同值 |

组合命令为 `.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py`。第一份隔离副本缺本地资源，补齐原始清单和隔离副本的子进程解释器后复跑。最终测试使用的五个改动文件与本仓库工作区逐字节一致，跨日观测使用的两份调度相关源码也与最终版本一致。 [总收据](evidence/W62/verification.json) · [组合日志](evidence/W62/pytest.log) · [专项日志](evidence/W62/pytest-targeted.log) · [规则门禁](evidence/W62/rule-final.json) · [数字门禁](evidence/W62/numbers-final.json)

仍待后续确认的事项包括自然 09:00 观测终态、真实跨页续表样本、全新电脑安装与 SMTP 实投递。已有人工作业的字段只记录差异和待仲裁状态。
