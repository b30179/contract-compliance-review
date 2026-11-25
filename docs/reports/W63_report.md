# W63 干净副本交付与备份恢复验收

2026-11-25 ｜ T-09 主负责人 Codex ｜ 工作区基线 `1046974` 加 W62 已验证源码。

## 验收范围

在同一台 Windows 的新项目副本中复用本机已安装的 Python 依赖。用两个独立 MySQL 数据目录和回环端口验证业务，启动入口为 `一键启动.cmd`。测试账户与合同均为隔离夹具。SQL 和审查文件备份留在本轮临时目录，收据只保存计数和摘要。正式库连接、产品真实外部请求和产品模型调用各为 0。 [复验程序](evidence/W63/restore_probe.py)

## 部署观测

1. 初次 `mysqld --initialize-insecure` 超过 150 秒，两个预留端口关闭，临时目录清理通过。 [首次收据](evidence/W63/initial-business.json)
2. 采用空模板和独立数据目录复试，MySQL 建库、业务结构和审查工作流迁移完成。认证迁移日志出现 `auth_migration_failed`，快照在 520 秒首启观测窗口内保持构建中。工作台可访问，整套部署验收停在就绪检查，临时目录与端口已清理。 [完整法规收据](evidence/W63/full-cold/business.json) · [启动日志](evidence/W63/full-cold/initial.log)
3. 从本机完整法规源中按当日准入规则选出前 512 条民法典记录，保留原始行，仅在临时副本内建索引。复验首次快捷启动 73.33 秒，应用和源库重启后 48.23 秒，恢复副本 39.70 秒，三次均显示索引就绪、已应用迁移版本 1、2、4。本次隔离 MySQL 采用收据所列 I/O 选项。 [业务收据](evidence/W63/business.json)

## 业务回读与恢复

| 阶段 | 所见结果 |
| --- | --- |
| 初次启动 | 真实 Chrome 完成游客审查、注册和显式认领。合同留存 2 次审查，版本对比可保存再读。确认 1 个履约事项后新增 1 条站内提醒，重复检查新增 0 条。第二账户直接访问报告返回 404。 |
| 源库和应用重启 | 两个账户可以重新登录。归属、两版审查、对比、履约事项和通知均可回读。HTML 与 Markdown 导出字节保持一致，第二账户仍返回 404。 |
| SQL 恢复到另一独占 MySQL | 目标端口、目录与服务器 UUID 均独立，导入前不存在业务库。SQL 转储大小 319,958 字节。启动应用前逐张核对 13 张表的行数和完整记录摘要，全部一致。 |
| 从恢复副本回读 | 按原账户打开资料库与报告，版本对比、履约及通知可回查，第二账户仍返回 404。只恢复 SQL 时 HTML 仍为 200 且字节一致，Markdown 返回 404。还原审查目录中的 6 份文件后，Markdown 返回 200，SHA256 与备份前一致。 |

完整恢复范围包含 MySQL 的 `contract_review` 库和项目的 `data/reviews/`。本轮停止源应用后用 `mysqldump --single-transaction --no-tablespaces --databases contract_review --result-file=…` 转储，通过 `mysql --binary-mode=1` 的标准输入导入独占目标库，再核对和还原审查文件。三个应用端口和两个 MySQL 回环端口均已关闭，临时目录已清理。 [命令、摘要与端口收据](evidence/W63/business.json)

## 回归与门禁

在仓库外的隔离副本用工作区 venv 执行组合 pytest。现行源码与 W62 收据中的 5 份改动文件逐字节相同。组合结果 **1565 passed / 302 subtests / 0 failed**，耗时 552.24 秒。规则准入 `strict_admission PASS`。数字门禁 43 项，匹配 41、差异 0、撤回 2。 [门禁与命令](evidence/W63/gates.json) · [组合日志](evidence/W63/pytest.log) · [规则收据](evidence/W63/rule.json) · [数字收据](evidence/W63/numbers.json)

收尾时发现并行的 T-11 检索改动。组合回归使用冻结于该改动前的副本。业务复验记录的是浏览器中的部署和恢复操作。并行检索改动的验收由其自身收据记录。

## 相关待验

完整法规冷启动与该次认证迁移故障仍待复核。不同电脑安装及首次真人操作继续保留待验。按用户的日常关机习惯，已停止 09:00 自然触发探针，隔离 MySQL 端口与数据目录已清理。模拟 20:00 停机、次日 13:00 启动，实际启动补检按当日窗口新增 2 条，13:05 再次启动新增 0 条。 [完整法规收据](evidence/W63/full-cold/business.json) · [探针停止收据](evidence/W62/overnight.json) · [启动补检回放](evidence/W63/startup-after-offline.json)
