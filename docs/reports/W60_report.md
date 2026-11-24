# W60 履约通知追溯与跨日检查

2026-11-24 ｜ T-10 ｜ 主负责人 Codex ｜ 基线 `382bad6` 和开工时已有的 W58、W59 工作区改动。

## 实现

- 通知的 `due_date` 按生成时的义务修订号回读，历史版本使用已有履约审计快照。日期缺失或格式无效时 API 返回 `null`，页面显示「日期待核」。通知消息和历史状态继续按原有口径展示，数据结构和数据库迁移保持原状。 [通知查询](../../src/persistence/repository.py)
- 履约页分开显示最近自动检查与当前身份最近一次手动检查。刷新后可回看手动摘要，进程重启后摘要失效。摘要内存按最近完成保留最多 128 个身份。公开健康接口继续提供自动检查摘要，省略义务标识符。手动调用仍返回当前用户本次检查结果。 [工作台服务](../../src/services/workspace.py) · [页面](../../src/ui/workspace.py)
- 按测试日期依次跨过 90、60、30 天和逾期边界，验证每个窗口新增一条，同窗口重复扫描新增零条。测试覆盖的是日历窗口与持久化去重，真实跨日常驻另待验证。 [回归用例](../../tests/test_workflow_completion.py)

变更范围包括履约通知查询、提醒摘要、工作台 API 和 Gradio 页面，以及对应测试、台账和验收报告。履约窗口、邮件发送及去重策略沿用原实现。

## 实机与调度

独占 MySQL 9.5.0 中，启动补检生成 1 条通知。测试义务改期后，手动检查再生成 1 条。浏览器显示旧通知的原日期与新通知的改期日期，刷新仍可回看当前身份的手动摘要。再点一次新增 0 条，另一身份读到 0 条通知。独立的 SQLite 运行也验证了实际按钮、刷新与身份隔离。 [MySQL 和浏览器收据](evidence/W60/mysql-browser-confirmed.json) · [页面按钮收据](evidence/W60/browser-button.json)

使用实际 APScheduler 作业与加速触发时间运行 9 次，义务日期按夹具推进。90 天、60 天、30 天及逾期分别生成一条，最终共 4 条。作业的正式表达式仍为北京时间 09:00。 [定时作业收据](evidence/W60/cron-simulated-clock.json)

另复现一个待补缺口。服务已启动后，某次每日检查遇到数据库故障会留下 `unavailable` 状态。恢复连接后仅余下一次每日作业，手动检查可以补出 1 条提醒。该观察使用实际调度器和注入的数据库故障，正式库、真实外部请求和邮件投递均未参与。 [故障探针](evidence/W60/daily-outage-gap.json)

过程记录保留了初次隔离建表失败、另一轮浏览器定位超时以及组合回归发现的旧回调输出顺序问题。最终复验仅在隔离建表连接内延长超时，使用页面实际按钮定位，保留旧列表区的回调输出顺序，并改用审计快照标量子查询。最终实机运行将 SQLAlchemy 笛卡尔积提示视为失败，未出现该提示。 [早期组合日志](evidence/W60/pytest.log) · [旧实机日志](evidence/W60/mysql-browser-retry.log) · [清理收据](evidence/W60/cleanup-browser.json)

## 回归与门禁

| 核对 | 改动前 | 最终复跑 |
| --- | --- | --- |
| 组合 pytest | 1556 passed / 302 subtests / 0 failed，479.49 秒 | 1559 passed / 302 subtests / 0 failed，561.22 秒 |
| 履约、工作台回调和通知专项 | — | 62 passed / 28 subtests / 0 failed，57.32 秒 |
| 规则准入 | `strict_admission PASS` | `strict_admission PASS`，范围内 6/6、对照误报 0/24 |
| 数字门禁 | 43 项，匹配 41、差异 0、撤回 2 | 同值 |

组合命令为 `.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py`。改动前沿用 W59 的同口径实跑，改动后在仓库外的隔离副本复跑。正式 MySQL 3306 全程未连接。 [总收据](evidence/W60/verification.json) · [组合日志](evidence/W60/pytest-final.log) · [专项日志](evidence/W60/pytest-reminders-final.log) · [规则收据](evidence/W60/rule-final.json) · [数字收据](evidence/W60/numbers-final.json)

## 差距清单

- **必须修，已验收**。历史通知日期按修订读取，手动检查摘要按身份隔离，跨窗口通知保持去重。 [实机证据](evidence/W60/mysql-browser-confirmed.json) · [日历窗口证据](evidence/W60/cron-simulated-clock.json)
- **建议修与补验**。补上运行中每日作业失败后的恢复补检，再实测常驻跨日。真实 SMTP 投递仍待受控验证。 [恢复缺口](evidence/W60/daily-outage-gap.json)
- **无需重做**。已有通知行与履约审计快照可直接回读，沿用现有表结构。 [通知查询](../../src/persistence/repository.py)
