# W103 · 共享法规同步修复与复验

2026-12-02，Codex 主负责，接续 T-09。开工 Git 基点为 `dd8a0a2`。验收范围为共享法规权限、候选快照完整性及发布后的索引切换。

## 实现与验收

| 缺口 | 修复 | 隔离验收 |
|---|---|---|
| 普通登录账号能写共享法规 | 以部署进程授权的用户 ID 判断维护权限，两种入口共用服务校验。无维护权限时按钮不可用。每次发布仍需确认 | 游客及普通账号返回 403。进程内临时授权的维护账号可发布，缺少确认返回 422 |
| 缺条快照覆盖旧库 | 下载绑定经验证的完整提交 SHA，检查 SQLite 完整性，候选缺少现有同源条目即拒绝 | 有效 SQLite 缺旧记录时拒绝。原文件逐字节一致，未生成发布状态或备份。无效提交 SHA 同样未改动数据 |
| 报告已刷新但旧索引仍就绪 | 备份后原子替换源文件，由审查服务切到准备状态并启动真实索引子进程。准备或审查任务占用时返回 409。HTTP 同步接口在工作线程执行 | 先核对忙时原文件一致，再发布并观测 `preparing → ready`。子进程完成后索引指纹已变化，索引条目数等于实际合格条目数 |

实现位于 `src/services/law_sync.py`、`src/services/review.py`、`src/services/workspace.py`、`src/api/workspace.py`、`src/ui/workspace.py`。运行配置见 [共享法规库维护](../runtime.md#共享法规库维护)。回归覆盖位于 [W101/W103 隔离测试](../../tests/test_w101_law_sync_and_deepseek_flash.py)。

单独在隔离 SQLite 与实际索引子进程上暂停索引准备，提交合同审查收到 503。放行准备进程后，索引指纹变化、合格记录为 2 条，同一份合同完成离线审查并返回 200。隔离目录已清理。[审查闭环收据](evidence/W103/isolated_review.json)

## 核验命令

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests/test_w101_law_sync_and_deepseek_flash.py tests/test_w90_matrix_amendment_statutes_backup.py tests/test_w40_index_guard.py
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests docs/reports/evidence/W34/verification.py
.\.venv\Scripts\python.exe -B scripts/w22_rule_gate.py --out '<规则收据新路径>'
.\.venv\Scripts\python.exe -B scripts/w13_verify_numbers.py --format json
```

| 核验 | 结果 | 收据 |
|---|---|---|
| 定向基线 | 31 passed / 0 failed，79.82 秒 | [pytest](evidence/W103/pytest_before.txt) |
| 定向修复后 | 32 passed / 0 failed，76.41 秒 | [pytest](evidence/W103/pytest_focused.txt) |
| 全量组合回归 | 1744 passed / 305 subtests / 0 failed，835.76 秒，退出 0 | [pytest](evidence/W103/pytest_full.txt) |
| 规则准入 | `strict_admission PASS`，退出 0 | [规则门禁](evidence/W103/rule.json) |
| 数字守门 | 41 一致、0 不一致、2 撤回，退出 0 | [数字收据](evidence/W103/numbers.json) |

## 验收边界

上游响应由 MockTransport 提供，真实 GitHub 发布链路本轮未验。测试用户只在进程内授权，正式库连接与外部请求均为 0。正式法规源和已封存 W100 软件 ZIP 的 SHA-256 复核一致。[文件核验收据](evidence/W103/artifact_integrity.json)

`git diff --check` 通过。已有的方向标注与采集资料保留，Git HEAD 为 `dd8a0a2`，本轮改动留在工作区供复核。
