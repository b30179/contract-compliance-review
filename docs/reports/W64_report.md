# W64 完整法规库首启与公开合同验收

<!-- w14-retained-ref: data/raw/chinese_contracts/beijing-market-contracts/records/t20221017_2837494.json -->

2026-11-25 ｜ T-09 主负责人 Codex。验收范围为独占 MySQL 从空库准备、认证迁移、完整法规索引从零构建，以及公开合同从浏览器上传到报告导出。本轮允许改动为验收脚本、报告、收据和台账。

## 用户开机实读

用户双击快捷入口后，工作台在 14:00:42 完成启动补检，新增提醒 0 条。14:03:57 实读到法规索引 `ready`，复用 23,160 条，业务库和调度器已就绪。随后认证接口返回 `ready`、版本 2。该工作台由用户启动，本轮只读健康与认证状态。 [工作台状态](evidence/W64/live-observation.json) · [认证状态](evidence/W64/live-auth.json)

## 隔离验证

完整法规源复制到空项目副本。先运行项目已有的数据库准备命令，再通过 `一键启动.cmd` 启动工作台。复用本机装好的 Python 依赖。数据库与索引写入限于独立临时目录和端口。 [复验程序](evidence/W64/full_startup_probe.py)

公开输入为《北京市预拌混凝土矿物掺合料采购合同》的本地提取文本。提交的是本机样本，其 SHA256 与来源台账记录相符。 [样本来源台账](../../data/raw/chinese_contracts/beijing-market-contracts/records/t20221017_2837494.json)

1. 独占 MySQL 9.5.0 空库初始化用时 47.70 秒。独立执行 `scripts/prepare_database.py` 用时 12.80 秒，迁移版本为 1、2、4，认证状态 `ready`。随后一键启动重复检查通过。隔离实例的启动参数记录在收据里。 [建库日志](evidence/W64/database.log) · [隔离启动收据](evidence/W64/startup.json)
2. 副本起初没有索引目录。以完整法规文件从空目录构建，到索引验证完成和工作台返回 `ready` 共 1017.84 秒。索引收入 23,160 条，模式为 `fresh`。运行中只使用 1 个逻辑 CPU 的后台工作进程。 [运行阶段与索引指纹](evidence/W64/startup.json)
3. Chrome 完成公开合同文本上传和报告页展示，匿名记录确实入库。报告包含 13 项条款检查、39 次候选依据出现；Markdown 和 HTML 导出均返回 200。候选次数是该合同的运行记录。 [上传及导出收据](evidence/W64/startup.json)

隔离应用端口和 MySQL 端口均已关闭，临时目录已清理。正式库写操作、隔离测试的真实外部请求和模型调用各为 0。完整法规首次构建在本机实测通过，W63 认证迁移失败的底层原因与不同电脑从零安装还需单独复核。

## 回归与门禁

组合 pytest 在独立冻结副本中运行，得到 **1565 passed / 302 subtests / 0 failed**，用时 621.69 秒。两份副本中 83 个 Python 源文件的 SHA256 全部一致。规则准入为 `strict_admission PASS`，数字门禁为 43 项、匹配 41、差异 0、撤回 2。 [门禁命令与源码指纹](evidence/W64/gates.json) · [回归日志](evidence/W64/pytest.log) · [规则收据](evidence/W64/rule.json) · [数字收据](evidence/W64/numbers.json)
