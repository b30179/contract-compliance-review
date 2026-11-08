# W15 八项交付回报（收尾 2026-11-08）

任务书：仓库W15 2026-11-07版，按§1—§8推进。本轮跨日完成，目录标签沿用任务书日期，实际时间以各回执为准。

**主库未升级。** 当前contract_review仍保留旧常量标记。新代码的迁移/认证检查会明确提示需要升级；启用个人库前须完成备份并取得主库升级授权。本轮仅预览主库，所有DDL/DML都在新建独占隔离库或SQLite夹具内。

## 1. 文件、分支与提交

开工HEAD为3604fc5eb01808bef01c793b111c70c66d492a77，工作区干净，无W14遗留重复提交。当前分支`main`，HEAD为`2f0e605b284c65f9eba8d6d2b018233d1e953f49`。本轮Codex未执行commit/push，改动保留在工作区供独立复验（全局规则要求明确授权提交）。

期间Yuki独立新增3098ebc（LLM链实测报告）和2f0e605（W16指令），均为文档新增，没有改变已测源码。它们不计入本轮Codex工作；W16未开始。

本轮主要文件共28份，逐个说明：

| 文件 | 说明 |
| --- | --- |
| `.gitignore` | 忽略旧位置CSV锁文件。 |
| `docs/交付运行手册.md` | 新增第7节结构升级/验证/恢复流程及实跑示例，区分新库初始化与旧库升级。 |
| `src/agents/compliance_checker.py` | 场景检索失败留痕、脱敏原因与可见提示，RULES不变。 |
| `src/agents/report_generator.py` | 将检索失败提示写入实际Markdown报告。 |
| `src/api/workspace.py` | 响应头返回X-Persisted，审查JSON保持不可变。 |
| `src/auth/security.py` | 认证检查与独立认证迁移先验证业务版本兼容性。 |
| `src/notify/service.py` | 真实仓储使用SQL窗口，保留原checked/outside计数语义与旧轻量接口兼容。 |
| `src/persistence/database.py` | 动态模型摘要、旧标记识别、显式升级及严格独占MySQL隔离库生命周期。 |
| `src/persistence/repository.py` | 归档记录的所属身份导出；SQL到期窗口与累计统计。 |
| `src/persistence/schema.py` | 稳定模型元数据JSON/SHA256与实库结构反射检查。 |
| `src/services/human_review.py` | 坏行诊断、导出原因、保留原件和运行时锁。 |
| `src/services/workspace.py` | pending失败恢复、匿名状态说明、文件白名单、归档导出确认和SQL统计接线。 |
| `src/ui/human_review.py` | 页面显示坏行数量、行号和原因。 |
| `scripts/migrate_w15_schema.py` | 只读预览、显式授权升级及内存旧库示例。 |
| `scripts/w15_mysql_e2e.py` | 真实MySQL独占隔离库端到端、审计守卫、逐表行数、导出摘要与finally清理。 |
| `scripts/w15_schema_change_example.py` | 真实SQLite列/索引/表DDL与一致备份恢复演练。 |
| `tests/test_w15_defects.py` | 18项六缺陷与边界回归。 |
| `tests/test_w15_schema.py` | 17项模型/实库漂移、旧版拒绝及升级幂等验证。 |
| `tests/test_w15_schema_example.py` | 2项手册示例与原记录恢复验证。 |
| `tests/test_w15_mysql_scope.py` | 10项隔离库/清理/网络索引守卫与归档导出权限验证。 |
| `tests/test_w15_due_queries.py` | 4项SQL物化范围、计数边界、幂等及页面统计验证。 |
| `docs/reports/W15_plan.md` | 执行顺序、用户确认口径与限制。 |
| `docs/reports/W15_六项缺陷修复_20261108.md` | 六条修法、完整测试名、兼容边界和失败记录。 |
| `docs/reports/W15_迁移校验改造_20261107.md` | 摘要算法、业务/认证版本分工及旧库升级指引。 |
| `docs/reports/W15_MySQL端到端写入回归_20261107.md` | 实际行数、404、导出、失败轮与清理证据。 |
| `docs/reports/W15_可选补强_20261108.md` | SQL补强与三处索引/通知字段未实施原因。 |
| `docs/reports/W15_completion_20261108.md` | 按任务书§9的八条逐项回报。 |
| `docs/reports/W15_artifact_manifest_20261108.csv` | 逐个列出证据文件、用途及SHA256。 |

证据文件逐个路径、用途和SHA256另列为同目录的W15_artifact_manifest_20261108.csv；未把目录中的原始输出笼统当成一个文件。

## 2. 六条缺陷：修法、测试和结果

| 缺陷 | 实际修法 | 对应测试名 |
| --- | --- | --- |
| 1 pending补写 | 捕获StoreError/SQLAlchemyError，返回失败原因；保留pending与匿名归属，认领失败不转移内存owner；恢复可幂等重试 | test_pending_write_failure_does_not_abort_claim_or_transfer_memory_owner；test_pending_recovery_is_retryable_and_successful_claim_is_not_duplicated；test_direct_database_exception_is_returned_without_leaking_driver_details；test_claim_transaction_failure_keeps_anonymous_ownership |
| 2 匿名降级文案 | 明确会话内存和重启失效；刷新重试失败仍保留提示；响应头X-Persisted=false，状态接口latest_persistence.persisted=false | test_anonymous_memory_message_and_http_payload_explicitly_deny_persistence |
| 3 文件比较范围 | 只允许data/uploads、受控Gradio上传缓存、ReviewService实际审查归档目录；先resolve和检查范围，再读取；拒绝配置、脚本及路径穿越 | test_comparison_denies_repository_configuration_and_code_without_reading（3个路径）；test_comparison_accepts_real_uploaded_archive_files_and_rejects_traversal |
| 4 CSV坏行 | 当前台账的个别坏行跳过，summary和导出JSON给出skipped_rows、行号和原因，页面显示告警；含坏行的保存拒绝覆盖，原始字节保留 | test_one_damaged_row_keeps_page_and_export_usable_with_line_reason（判定、JSON、列数、摘要4类）；test_unusable_csv_header_and_encoding_are_file_level_errors；test_damaged_row_warning_reaches_page_callback |
| 5 锁文件 | 按规范目标路径摘要命名到.runtime/locks/human-review；只在显式保存建锁；.gitignore补旧位置模式 | test_annotation_lock_is_runtime_only_and_reading_creates_no_lock |
| 6 检索失败 | 场景补充检索返回retrieval_errors，包含脱敏原因及warnings；摘要和报告提示；基础规则、候选计数与分数不变 | test_scenario_retrieval_failure_is_visible_without_changing_base_rule_results；test_scenario_retrieval_error_redacts_configured_secrets |


六条新增18项，A最终全量741 passed / 261 subtests / 0 failed。用户已明确确认“保留整份文件来源校验，其余坏行降级”。坏行的行号/原因随JSON导出，CSV仍保留原标注列；有坏行时保存拒绝覆盖原文件。

匿名布尔状态通过POST /api/review的X-Persisted:false及GET /api/workspace/status的latest_persistence.persisted=false返回；未把可变状态塞进不可变审查JSON。A前两轮分别发现响应快照兼容、刷新覆盖内存有效期提示的问题，原失败日志保留，最终修复后才进入B。

## 3. 迁移校验算法与旧库

八张业务表按表名/列名排序，类型（通用/MySQL/SQLite）、NULL、服务端默认值、自增、主键/唯一/外键/检查约束及声明索引规范JSON后SHA256。当前值为`ad2943428d5fbf26844dbae814018afa4b7ae2984bac07fd7d337002d57616d0`。同时反射核对实际列、类型和约束，标记匹配不能掩盖物理结构错误。

旧version1常量被明确识别，migrate/health给出legacy_schema_upgrade_required及scripts/migrate_w15_schema.py指引；先验证结构，显式升级只追加version3，保留原version1及认证version2。未知来源、物理漂移和已有version3不匹配均拒绝重盖；新库version1直接记本版模型摘要。完整算法和限定见[迁移报告](W15_迁移校验改造_20261107.md)。

[主库只读预览](evidence/W15/b_primary_plan_20261107/checks.json)为requires_apply=true、apply_authorized=false、DDL为空。SQLite示例与MySQL隔离库均实测旧版拒绝→显式升级→第二次幂等→认证兼容，主库未执行apply。

## 4. 手册与实跑示例

新增《修改数据库结构的正确流程》位于`docs/交付运行手册.md:199`。包含新增字段/索引/表、scripts内版本脚本、隔离验证、升级后核验、备份恢复、MySQL DDL隐式提交和何时可重建的限制。

真实可重复运行的例子：

```powershell
.venv/Scripts/python.exe -B scripts/w15_schema_change_example.py
.venv/Scripts/python.exe -B scripts/migrate_w15_schema.py --fixture-demo
```

[结构示例回执](evidence/W15/c_schema_example_20261108/checks.json)为PASS：二次create_all没有补列，显式增加列/索引/表后反射差异为空，原记录1行不丢，从一致备份恢复原表和原记录。该例在内存SQLite，MySQL兼容由D补测；不宣称演练过主库恢复。

## 5. MySQL端到端写入证据

最终隔离库`contract_review_e2e_207f4314949f4460bd8e1de13d7d5421`，实际MySQL 9.5，ASGI HTTP路由＋真实业务持久化；RAG无索引夹具、LLM本地禁网夹具、SMTP禁发、手动触发提醒，后台调度未作为验收成果。最终[run.json](evidence/W15/mysql_e2e_final_20261108/run.json)、[checks.json](evidence/W15/mysql_e2e_final_20261108/checks.json)、[逐阶段行数](evidence/W15/mysql_e2e_final_20261108/row_counts.csv)。

| 表 | 业务写入前 | 清理前最终行数 |
| --- | ---: | ---: |
| auth_sessions | 0 | 2 |
| auth_tokens | 0 | 2 |
| auth_user_state | 0 | 2 |
| contracts | 0 | 1 |
| notifications | 0 | 1 |
| obligation_audits | 0 | 1 |
| obligations | 0 | 1 |
| review_findings | 0 | 4 |
| reviews | 0 | 1 |
| schema_migrations | 3 | 3 |
| users | 0 | 2 |

迁移表的3行分别为旧业务v1、升级元数据v3、独立认证v2。四条finding来自实际规则图；两条既有规则命中，不是注入固定报告。履约日期写在合成原文中，1条义务/1条审计/1条提醒，第二次提醒新增0。

实际跨身份请求共8次（其他注册用户、匿名身份各请求合同/审查/报告/导出），均404；完整响应体在run.json。自动复核只写1行合成夹具，真实台账不变，真人组数新增0。

归档后所属身份导出HTTP200，**51007字节**，SHA256 **`9f133546553fbb181f46f8acf7e2a1c78d94cbc9805e47192c52b573bf63c81d`**。最终库清理dropped=true、verified_absent=true；主库前后schema_migrations=2，其余10表=0。两次成功运行的正式索引/外部socket审计尝试均0，LLM API与SMTP发送0。

首轮发现归档后导出404，失败库已自动清理；为满足任务书链路，D仅为确认后的所属身份导出放行归档记录，常规详情和审查仍404。失败轮、修正后成功轮、E后最终成功轮分别用新标签保留，见[MySQL报告](W15_MySQL端到端写入回归_20261107.md)。

## 6. 全量回归与数字核对

| 阶段 | passed | subtests | failed | pytest秒 | 原始日志 |
| --- | ---: | ---: | ---: | ---: | --- |
| B独立基线 | 723 | 261 | 0 | 190.35 | [pytest.txt](evidence/W15/baseline_20261107/pytest.txt) |
| A最终 | 741 | 261 | 0 | 164.15 | [pytest.txt](evidence/W15/a_pytest_r3_20261107/pytest.txt) |
| B迁移 | 758 | 261 | 0 | 167.84 | [pytest.txt](evidence/W15/b_pytest_20261107/pytest.txt) |
| C手册 | 760 | 261 | 0 | 221.47 | [pytest.txt](evidence/W15/c_pytest_20261107/pytest.txt) |
| D MySQL | 770 | 261 | 0 | 217.33 | [pytest.txt](evidence/W15/d_pytest_20261107/pytest.txt) |
| E最终 | 774 | 261 | 0 | 249.11 | [pytest.txt](evidence/W15/e_pytest_20261107/pytest.txt) |

各完成阶段均高于723基线、261子测试未减少。最终774=723+18+17+2+10+4。所有完成阶段回执都有command/head/summary/exit_code/log_sha256；原A失败回执未覆盖。最终20份代码/测试/忽略规则的SHA快照与工作区逐项一致。

数字命令：

```powershell
.venv/Scripts/python.exe -B scripts/ci_local.py --only numbers
```

本轮43项 / 41 MATCH / 2 WITHDRAWN / 0 MISMATCH，用时0.565秒，见[数字回执](evidence/W15/final_numbers_20261108/checks.json)。这是冻结证据核对，不当作新模型或新性能测量。

## 7. 硬约束自查

[约束回执](evidence/W15/final_scope_20261108/checks.json)：RULES、RISK_SCALE、evaluate_rules源片段逐字未改；五条规则及门槛未改，草案未入表；requirements、W9 bench、W13数字脚本、W15原指令SHA不变。旧测试与旧证据无改动，真人完整复核0组，本轮新增报告及新增行未出现禁止的评测表述。

没有新依赖、没有安装包、没有force push或提交运行时/索引/第三方原件/扫描图片。未改主库，未hash或遍历正式索引。手册是任务C明确要求的现行文档变更；并行新增的LLM报告和W16指令已单列，不声称来自本轮。git diff --check返回0，仅有Git换行提示。

## 8. 未完成、未实施与需拍板事项

- **未完成主库升级。** 已交付只读预览和通过隔离验收的显式脚本；还需主人授权、库与文件备份，再追加主库version3。本轮任务只授权隔离库写入，未越界执行。
- **未添加三处可选索引。** finding/审计表当前只有写入，无对应排序读取；合同倒序确有路径，但单列索引对所有者过滤查询的收益未以代表性数据和EXPLAIN证明，未盲目加。
- **未添加通知attempts、last_error、next_retry_at。** 后续需新版本迁移/回填和明确的未知投递结果防重策略；本轮未获SMTP发送验收范围，也未假装验证实际投递。
- SQL到期窗口和四卡计数已下推；**完整义务列表未分页**，大规模列表载入问题仍在，未声称全部可扩展性问题已解决。
- **真人复核仍0组。** 自动CSV夹具不计入人工评测，真实合同日期/投递/主库恢复未作为本轮验收成果。
- 本轮未commit/push；需要独立复验后明确授权提交。W16未开始。

上述可选取舍详见[可选补强报告](W15_可选补强_20261108.md)。

报告落盘后的引用复核：1716处引用、活动错误0、历史/指令目标31条单列，PASS，11.374秒。原始[收尾引用回执](evidence/W15/final_refs_20261108/checks.json)保留。

## Yuki 独立复验（2026-11-08 13:40）

- **全量回归（我独立跑，未采信自报）**：`774 passed / 261 subtests passed / 0 failed in 324.23s`，日志与校验清单在 `docs/reports/evidence/W15/yuki_verify_pytest_20261108/`（pytest.txt＋checks.json，log_sha256 见 checks.json）。对照基线 B＝723（HEAD 3604fc5），通过数不降、failed 仍为 0；新增 51 项＝test_w15_defects(18)＋test_w15_schema(17)＋test_w15_schema_example(2)＋test_w15_mysql_scope(10)＋test_w15_due_queries(4)。
- **数字核对**：`scripts/ci_local.py --only numbers` ⇒ PASS（0.287s），43 项 / 41 MATCH / 0 MISMATCH / 2 WITHDRAWN，未受影响。
- **硬约束逐条核对（只读检查）**：`src/agents/compliance_checker.py::RULES` 五条规则的 rule_id／weight(50/80/50/50/20)／risk_level／pattern／opinion **逐字未改**，两条草案（R-INSURANCE-EXEMPTION / R-UNFAIR-FORMAT-TERM）未入库；`requirements.txt` 未改（无新增依赖）；`git status` 未跟踪文件中无 PDF/图片/第三方原件；`.runtime/`、`data/indexes/`、`data/raw/`、`data/scanned/` 仍在 .gitignore 内；未 push（仓库无 remote）。
- **六条真缺陷逐条核对（对照我 11-08 00:48 的审查报告）**：①`_flush_pending` 改为逐条 try/except（StoreError/SQLAlchemyError）并返回 failures，`claim()` 遇失败改为 pending/not_claimed，不再中断；②匿名 pending 文案加入「暂存于本次会话内存，进程重启即失效」（MEMORY_RETENTION_NOTICE）并新增 X-Persisted 响应头；③`compare()` 白名单由项目根目录收紧为 data/uploads ＋ .runtime/gradio ＋ service.storage；④`human_review.read()` 坏行降级为 skipped_rows/skipped_row_reasons 并在页面显示行号与原因；⑤`data/eval/*.csv.lock` 加入 .gitignore；⑥场景检索异常不再静默吞掉，记 `retrieval_errors`（含脱敏原因）并在报告里写「检索提示」。此外额外落地了迁移校验改按模型元数据计算（版本 3＋显式升级脚本）、到期义务窗口与 30/60/90 统计下推 SQL。
- **主库状态（未改动）**：`contract_review` 主库仍保留旧版常量迁移标记，新代码按设计将其识别为 `legacy_schema_upgrade_required`（migration_required），升级动作为**一条 INSERT、无 DDL、保留版本 1 记录**（`scripts/migrate_w15_schema.py --plan` 预览：ddl=[]、requires_apply=true）。是否对主库执行升级**待作者授权**，本轮未改主库。
