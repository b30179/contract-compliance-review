# W61 每日履约检查失败后的自动补检

2026-11-24 ｜ T-10 ｜ 主负责人 Codex。

## 实现

每日作业遇到数据库或通知记账失败，会提前同一个 Cron 作业的下次执行。完全不可用时等待 10 秒，部分完成时从 60 秒起指数退避，上限 600 秒。若原定执行时刻更早，则保留原计划。补检成功后按北京时间 09:00 继续每日检查。作业保持单实例，通知复用义务、修订、窗口和渠道的去重机制。关闭服务会清除待执行的补检。 [提醒服务](../../src/notify/service.py)

改动仅涉及提醒服务、履约调度回归用例、台账和本轮取证。用户手动检查继续使用自己的摘要，启动补检及邮件预留规则沿用原实现。 [调度用例](../../tests/test_reminder_startup_recovery.py)

## 实测

在独占 MySQL 9.5.0 中，应用先完成启动补检。随后保持应用运行，关闭数据库并提前触发现有每日作业。首次失败留下 1 个作业，其下次运行提前到 10 秒后。重新启动数据库后，自动补出 1 条，已有 1 条被去重，总数为 2。再次检查新增 0 条，下一次日程恢复到次日 09:00。应用和隔离库都已正常结束，端口关闭，临时目录已清理。 [实测收据](evidence/W61/mysql-daily-recovery.json) · [清理收据](evidence/W61/mysql-cleanup.json)

专项用例还覆盖部分写入后的补检、常规时点优先、长期退避上限以及关闭应用后不再执行待补检。常规时点优先另用加速的真实 Cron 作业复验。 [专项日志](evidence/W61/pytest-reminders.log) · [时点收据](evidence/W61/regular-fire-preserved.json)

全程正式库连接、真实外部请求和模型调用均为 0。调度试验提前触发每日作业，真实过夜常驻和实际 SMTP 投递仍待单独验收。

## 回归与门禁

| 核对 | 改动前 | 改动后 |
| --- | --- | --- |
| 组合 pytest | 1559 passed / 302 subtests / 0 failed，561.22 秒 | 1563 passed / 302 subtests / 0 failed，554.57 秒 |
| 履约专项 | W60 已复现失败后仅等待下一次每日检查 | 57 passed / 7 subtests / 0 failed，64.13 秒 |
| 规则准入 | `strict_admission PASS` | `strict_admission PASS`，范围内 6/6，对照误报 0/24 |
| 数字门禁 | 43 项，匹配 41，差异 0，撤回 2 | 同值 |

组合命令为 `.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py`。开工时核对 W60 的源码字节与 Git 状态，沿用其同口径回归为改动前收据。改动后的组合测试在 `382bad6` 的隔离副本叠加工作区源码运行。期间当前工作区由并行操作更新至 `1046974`，该提交已涵盖 W61 的提醒服务及测试修改。对照当前工作区与测试副本，404 份源码、脚本和测试内容一致，其中 338 份仅有换行符差异，W61 两份改动文件字节完全一致。本次执行未创建提交或推送。 [源码对照](evidence/W61/source-parity.json) · [组合日志](evidence/W61/pytest.log) · [规则收据](evidence/W61/rule.json) · [数字收据](evidence/W61/numbers.json) · [总收据](evidence/W61/verification.json)

## 差距清单

- **必须修，已复验**。运行中的每日检查遇到断库后自动补检，恢复后延续原计划，关闭应用可取消待执行补检。 [MySQL 收据](evidence/W61/mysql-daily-recovery.json) · [专项日志](evidence/W61/pytest-reminders.log)
- **建议补验**。真实过夜常驻与 SMTP 实投递分别做受控验收。 [本轮范围](evidence/W61/verification.json)
- **无需重做**。沿用既有通知唯一键、人工到期日期口径及历史通知回读。 [W60 报告](W60_report.md)
