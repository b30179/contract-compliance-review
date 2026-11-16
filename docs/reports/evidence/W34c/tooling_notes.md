# 辅助命令记录

准备复制报告辅助脚本时，一次PowerShell内嵌Python命令的引号转义失败，报 `SyntaxError: '(' was never closed`。该命令尚未写文件。随后改用本目录的prepare_helpers.py生成四个新辅助脚本；W34b原件始终只读。

此错误属于辅助命令构造，不属于pytest、检索评测或门禁通过。正式后台命令、退出码、完整输出均由各job的command.json、stdout.log、supervisor.log保留，不把执行完成冒充质量验收通过。

原矩阵在第一个扩库 prior/test 任务发布进度时出现 WinError 5：临时文件替换 progress.json 被拒绝。原 command.json、stderr、失败状态均原样保留；已完成的10组不重跑。共享读取探针也失败，原探针和当时源文件另存 failed_sources/；没有改权限或系统设置。

最终只把本轮新脚本的进度发布改为追加 progress_events.jsonl。journal_probe.json 证实：持有读句柄可复现替换失败，追加仍可成功，未完成的末行会被读取函数忽略。resume_plan.json 校验原脚本到新脚本只发生这两处遥测改动，查询、评分、阈值、排序及其它冻结源文件均不变。失败任务在 runs-retry1/ 与 jobs-retry1/ 新目录重跑，其余成功收据复用；完成结果以 completion_status.json 为准，原 batch_status.json 的失败不覆盖。

进度发布修正后，另起 after/pytest-io/ 后台全量回归，最终报告以该次收据为准。早先1324项及1326项通过的收据保留，不冒充修正后的测试。

一次交互监视命令在新任务刚启动、第一条进度尚未写出时直接读取 progress_events.jsonl，得到 FileNotFoundError；评测进程未失败。随后用 status.py 在文件尚不存在或没有完整行时显示 initializing，不更改评测任务。

工具会话重置后，交互边界预查的exec session消失，未产生收据；后台续跑进度也停住。逐个检查原running.json的PID，5个进程均OpenProcess=87（不存在），没有command.json，详见interruption.json。不能独立证明终止原因，退出码记null。resume2.py复用11组完整结果，3个中断测量改在retry2新目录重跑；全量pytest另在after/pytest-io-retry1重新执行。原pytest-io约78%的日志仅作为中断证据保留。评分源码与参数全程不变，没有杀进程、改系统配置或把中断当作通过。

CCL全部完成后，一条只读交互取表命令因PowerShell嵌套引号得到 SyntaxError: unterminated string literal (detected at line 1)，未执行Python循环、未写文件。改用ccl_table_preview.py读取同一批完整收据，不重新检索，不改任何测量值。
