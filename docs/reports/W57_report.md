# W57 履约调度启动恢复

2026-11-24 ｜ T-10 ｜ 主负责人 Codex ｜ 基线 `a42696c` 加开工时的 W56 工作区改动。

## 实现

数据库已配置但启动检查失败时，应用仍可提供服务。运行中的应用每隔 10 秒重试数据库检查。数据库就绪后先补检履约事项，补检成功才启动北京时间 09:00 的日常调度。健康检查通过后补检遇到故障同样进入重试。未配置数据库时跳过后台探测。关闭应用会结束等待中的重试，并等待已经发起的探测或补检收尾。 [应用生命周期](../../src/api/workspace.py#L38) · [补检与调度](../../src/notify/service.py#L183)

补检按运行当天所在的提醒窗口处理，继续使用义务、修订、窗口和渠道组成的数据库唯一键。补检后重复运行，同一窗口的站内通知只留一条。 [唯一键](../../src/persistence/models.py#L114) · [回归用例](../../tests/test_reminder_startup_recovery.py)

## 实测

Antigravity 在仓库外用合成场景独立提出了正常启动、故障恢复、停机清理和去重四种场景，CLI 退出码为 0。Codex 根据实际实现追加了「健康检查通过但首次补检失败」的回归。该协作只提交了合成提示，产品验证未调用模型或 SMTP。

独占 MySQL 9.5.0 的数据目录内预置一条临期事项，随后关闭数据库再进入实际 FastAPI 生命周期。`/api/health` 起初返回数据库 `unavailable`、调度未运行。应用进程保持运行，重新启动隔离 MySQL 后 8.28 秒观测到补检成功、调度已启动。通知数 0→1，重复扫描新增 0 条，总数仍为 1。应用退出后调度停止，隔离 MySQL 端口和目录均已清理。初始化的第一次尝试超时，第二次初始化成功后按 Windows 实际监听子进程核验数据目录与端口，完成正式验收。 [MySQL 收据](evidence/W57/mysql-recovery.json)

## 回归和门禁

| 核对 | 结果 |
| --- | --- |
| 修复前新增用例 | 1 passed / 0 subtests / 3 failed，42.13 秒。正常启动和重启去重已通过，恢复、补检失败重试、停机清理复现预期缺口。 [日志](evidence/W57/pytest-recovery-before.log) |
| 修复后履约专项 | 33 passed / 7 subtests / 0 failed，44.59 秒。 [日志](evidence/W57/pytest-recovery-after.log) |
| 组合回归前 | 1535 passed / 302 subtests / 1 failed，787.68 秒。 [日志](evidence/W57/pytest-before.log) |
| 组合回归后 | 1539 passed / 302 subtests / 1 failed，651.68 秒。 [日志](evidence/W57/pytest-after.log) |
| 组合回归同一失败项 | Windows 的隔离副本读临时 Python `.pth` 遇到 GBK 解码错误。仅修复副本的加载夹具后，原失败项在改前与改后各单独通过。组合数字保留原始结果。 [前侧日志](evidence/W57/pytest-cli-fixture-before.log) · [后侧日志](evidence/W57/pytest-cli-fixture-after.log) |
| W27 规则准入 | `strict_admission PASS`，范围内命中 6/6，对照误报 0/24。 [收据](evidence/W57/rule-gate.json) |
| 数字门禁 | 43 项，匹配 41，差异 0，撤回 2。 [收据](evidence/W57/number-gate.json) |

组合命令为 `.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py`。两侧在同一 HEAD 的独立副本运行，保留 W56 开工态的改动。正式库连接数为 0，隔离 MySQL 收据保存了实例归属、清理结果和调用边界。 [总收据](evidence/W57/verification.json)

## 验收边界

- **必须修，已验证**。启动阶段数据库暂不可用，或首次补检报错后，数据库恢复可以触发同一进程内的补检。
- **建议补验**。跨日常驻、已经启动的日常任务遇到后续停库、真实 SMTP 投递、复杂扫描件从上传到离线报告。
- **无需重做**。同一窗口的通知去重已有持久化约束，本轮测试覆盖正常启动、恢复和重启后重复扫描。
