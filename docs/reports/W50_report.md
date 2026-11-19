# W50 功能完整性与业务逻辑实机验收

开工工作树基线为 `6922c53`。期间已有数据库与部署文档提交 `fc755b2`，只新增说明、DDL 和导出工具。干净启动使用这份源码，开工与收尾回归仍按同一开工工作树取数。W50 在外部源码副本、独占 MySQL 和系统 Chrome 上实测。五条写入路径中，个人库和双账号隔离通过，差异历史、重复履约保存、审查条款人工流转未通过。系统具备受控演示所需的主审查流程，学院七项要求仍有实际交付缺口。

## 七项核心功能

| 功能 | 验收结论 | 本轮证据与边界 |
| --- | --- | --- |
| OCR 扫描件识别 | 部分达到 | 本轮公开 PDF 5 页均无文字层，RapidOCR 取出 2,441 字。5 页标记结构丢失，表格返回 0 条，学院指定 PaddleOCR-VL 路径未验收。 |
| 自动类型识别和 Specialist 路由 | 部分达到 | 采购样本场景为「采购」，方法 `text_evidence_v1`，输入登记类型为「其他」。定位由确定性规则完成。学院要求的五类 LLM 分类未通过交付验收。 |
| 多 Agent 审查、单步与回放 | 本轮通过 | 实际条款抽取、合规、报告完成，协作页限定当前身份。既有失败回放用例现场重跑 1 项通过，错误节点有留痕。 |
| 合同版本对比 | 部分达到 | 两个真实保存版本可做文本与条款差异，正反方向一致。W50 单独要求的比较结果持久化未通过。 |
| 数据可视化 | 本轮通过 | 依据当前账号的审查数据读取实际统计接口和 Gradio 图表，规则风险类别及未判定分列。 |
| 注册登录和个人合同库 | 本轮通过 | 页面实际注册、上传、保存与导出，两账号分别获得自己的合同、审查及认证状态。干净副本的游客与登录启动另外留证。 |
| 履约提醒及到期预警 | 部分达到 | 由样本原文抽出 `2026-12-09`，经确认入库并产生 30 天窗口站内通知。重复调度不新增，同事项二次人工提交新增。多窗口长期调度和邮件未实投。 |

工程使用 FastAPI 0.136.0 和 Gradio 6.19.0。学院原文列 Gradio 4，定稿需与项目当前版本统一。CUAD、CCL-DRR、china-law-mcp 与行政诉讼案例沿用本机来源台账。GitHub 公开可访问性未在本轮离线环境核验。

## 1. 五条写入路径

| 路径 | 现场操作 | SQL before→after | 截图 | 结论 |
| --- | --- | --- | --- | --- |
| S1 注册用户保存审查 | 页面注册、文件控件上传、查资料库和下载，断网重开报告 | `contracts` 0→1，`reviews` 0→1，`review_findings` 0→3 | [上传](evidence/W50/screenshots/s1-01-upload.png)、[审查](evidence/W50/screenshots/s1-02-result.png)、[个人库](evidence/W50/screenshots/s1-03-library.png)、[报告](evidence/W50/screenshots/s1-04-report.png)、[离线](evidence/W50/screenshots/s1-05-offline.png) | pass |
| S2 两版本差异 | 正常上传接口保存 v2，页面点击比较、重开、再比较，API 核对正反向 | `contracts` 1→1，`reviews` 1→2，`review_findings` 3→7，比较阶段逐表零新增 | [首次对比](evidence/W50/screenshots/s2-01-first-diff.png)、[重开](evidence/W50/screenshots/s2-02-reopened-empty.png)、[重算](evidence/W50/screenshots/s2-03-recomputed.png) | failed，差异结果无落库和自动恢复 |
| S3 到期窗口 | 读取到期日候选，正常接口确认保存、执行两次提醒、重复提交相同表单值 | `obligations` 0→2，`obligation_audits` 0→2，`notifications` 0→1，第一次保存和检查分别新增 1 条义务、1 条通知 | [履约页](evidence/W50/screenshots/s3-01-before.png)、[实际通知](evidence/W50/screenshots/s3-02-notification.png) | failed，重复人工提交产生不同义务 ID |
| S4 审查条款人工复核 | 核对报告中的真实 finding、人工复核页接受的编辑 ID 和数据库字段 | `review_findings` 7→7，既有表均零变更 | [规则 finding](evidence/W50/screenshots/s4-01-finding.png)、[版本复核入口](evidence/W50/screenshots/s4-02-version-review.png) | failed，产品没有此 finding 的状态写入入口 |
| S5 双账号审相同合同 | 第一账号查看协作结果，第二账号上传相同字节，查询各自审查和通知 | `contracts` 1→2，`reviews` 2→3，`review_findings` 7→10，`auth_user_state` 1→2，`notifications` 1→1 | [所有者](evidence/W50/screenshots/s5-01-owner.png)、[第二账号](evidence/W50/screenshots/s5-02-peer.png) | pass，所测业务作用域隔离 |

S1 使用明确标记的 W50 测试合同，审查 ID 与数据库一致。S5 所有者得到 200，另一账户读取该合同、审查和 HTML 报告均为 404，两个账号可见通知分别为 1、0。完整 SQL 快照、步骤、逐图 URL 和失败原文见 [工作流收据](evidence/W50/workflows.json)。

## 2. 数据库核对

| 项目 | 现场证据 | 结论 |
| --- | --- | --- |
| 字段、键、约束和索引 | 11 张表、88 字段、11 主键、9 外键、3 唯一约束、24 个索引。履约状态与到期日窗口查询的 EXPLAIN 为全表扫描，索引清单无 `(status, due_date)` 联合项。样本库仅 2 条义务。 | 基础约束在位，按生产负载评估到期查询索引。 |
| 迁移 | 独占库应用版本 1、2，再执行时业务、认证 `applied=false`。`src/persistence/database.py:264`、`src/auth/security.py:121` 是正向入口，现有脚本无对应向下迁移。 | 正向及重复执行通过，降级需备份还原或另建回退迁移。 |
| 并发 | 两个进程同时保存同合同新版本，1 成功、1 失败。MySQL 实报 `1062`，冲突键 `reviews.uq_review_sequence`。另测人工台账的两个进程写入共 10 次，无遗漏，哨兵 1 字节。 | 同合同同版本号竞争未通过，人工台账文件锁通过。 |
| 事务 | 在写完合同和审查、首次写 finding 前注入受控失败，三表计数恢复原值，审查 ID 不存在。业务保存使用同一事务。`src/persistence/repository.py:102`、`src/persistence/database.py:192` | 数据库事务通过。文件归档在该事务之外，跨存储恢复未验收。 |
| 敏感字段 | 2 个账户使用 scrypt，2 个 token 行仅存 64 位十六进制哈希。授权 SQL 可直接读取 `reviews.result_json` 的合同原文，`review_findings.text` 也定义为明文字段。`src/auth/service.py:25`、`src/auth/service.py:147`、`src/persistence/models.py:64` | 认证秘密采用哈希，正文与备份的部署加密需单独核验。 |

[information_schema 查询原文及返回、EXPLAIN、并发与事务收据](evidence/W50/schema_review.json)

并行提交的手工建表 SQL 只生成 DDL，缺少 `schema_migrations` 版本记录。`src/persistence/database.py:213` 显示，版本表空白时程序启动会要求迁移。W50 实际验收的是 `start.bat` 自动初始化，手工导入未执行。

## 3. 业务逻辑十二项

| 项 | 结论 | 现场证据与文件行号 | 建议 |
| --- | --- | --- | --- |
| 1 未判定与低风险 | 通过 | `risk_score=null`，3 条均为未判定，页面和两份导出一致。`src/ui/app.py:81`、`src/agents/report_generator.py:40` | 继续在图表和分母中独立计入未判定。 |
| 2 规则命中与风险 | 通过 | 页面说明规则指数不是违法概率，报告把等级标为规则信号。`src/ui/app.py:111`、`src/agents/report_generator.py:162` | 保留规则优先复核与模型独立建议。 |
| 3 法条候选与适用 | 通过 | 实际 HTML 确认候选法条需人工核对适用性，Markdown 标记 `candidate_only`。`scripts/w28_html_report.py:191`、`src/agents/report_generator.py:141` | 保留出处、时效与适用边界。 |
| 4 确定性场景的呈现 | 通过 | 实测采购、`text_evidence_v1`，未以 LLM 分类结果呈现。`src/agents/scenario.py:8`、`src/ui/workspace.py:491` | 独立展示登记类型与规则路由。按学院要求补验真正的 LLM 分类。 |
| 5 方向模型触发 | 通过 | 产品普通方向入口只读候选与缓存，默认无 transport。实测 18 对均为 `cache_miss`，0 次调用。`src/services/workspace.py:176`、`src/services/direction.py:395` | 保持方向回放与可选通用模型审查分开。 |
| 6 不确定输出 | 通过 | 方向返回保留回退值，页面与方向 HTML 共用渲染，标准审查报告保留风险未判定。`src/ui/direction.py:5`、`src/ui/direction.py:29` | 展示回退数，并保留人工核对提示。 |
| 7 匿名与账户作用域 | 通过 | 实测所有者 200、第二账户跨读 404，干净副本多登录态另验。过滤同时使用归属类型和归属 ID。`src/services/workspace.py:54`、`src/persistence/repository.py:62`、`src/persistence/repository.py:230` | 继续覆盖游客与多账号隔离。 |
| 8 提醒重复及漏报 | 不通过 | 同义务重跑零新增，重复人工保存写入另一义务。服务停止期间不调度，跨窗口实测未覆盖。`src/persistence/models.py:114`、`src/persistence/repository.py:358`、`src/notify/service.py:183` | 对重复保存实施幂等，单独验收停机补检和各窗口。 |
| 9 比较方向性 | 通过 | 正向新增 1、删除 0、修改 1，反向新增 0、删除 1、修改 1，同方向复算一致。`src/version_diff/service.py:180`、`src/ui/workspace.py:726` | 持久化时保留左右版本标识与计算时间。 |
| 10 人工意见与模型分离 | 待确认 | 现有版本人工标注与模型采纳各有独立台账。审查 finding 尚无人工写入口和状态，无法验证该对象的分离存储。`src/services/human_review.py:110`、`src/ui/human_review.py:15`、`src/persistence/models.py:64` | 给 finding 保存独立人工状态、操作者和意见，保留模型原值。 |
| 11 协作共享边界 | 通过 | 两账号各自审查同一原件，归属和通知独立。协作页读取当前身份的多 Agent 执行结果。`src/ui/workspace.py:581`、`src/services/workspace.py:158` | 演示明确当前是代理协作，另行定义需要共享时的授权与撤销。 |
| 12 故障可观测 | 通过 | 注入抽取节点失败的现有专项测试 1 项现场通过，错误节点有 stage 和 error，界面明确提示未完成阶段。`tests/test_w10_replay.py:62`、`src/agents/supervisor.py:39`、`src/ui/app.py:102` | 继续逐节点验证页面与故障报告一致。 |

## 4. 干净副本启动

从提交 `fc755b2` 导出纯源码。起初缺 .env、项目 venv、规范法规文件与物理索引。在副本新建 venv 并复用现有的本地依赖，新增包安装 0 项，生成专用 .env 并复制规范法规与物理快照。启动前 `start.bat --check` 返回 1，因为干净实例尚未迁移。随后 `cmd /d /c start.bat` 实际完成迁移 1, 2、启动 FastAPI 与 Gradio。到服务首次可用 260.14 秒，含游客、注册、重新登录及索引核对共 283.797 秒。索引 `ready`，模式 `reused`，as_of=`2026-11-19`，fingerprint=`77b9dca1e83dbc29765edffce0b8d58c14ffb828435fde21107e9e2df17f3a5a`。

首页截图是游客首次打开时的画面，索引当时仍在校验。后续健康检查确认复用索引已就绪。

[启动 stdout](evidence/W50/fresh_start.log) · [首页截图](evidence/W50/screenshots/fresh-home.png) · [索引健康收据](evidence/W50/workflows.json)

## 5. 组合回归

实测命令 `.venv\Scripts\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py`。两次均以开工工作树的隔离副本为基础。

开工 1499 passed、268 subtests、0 failed，耗时 827.50 秒。收尾 1505 passed, 268 subtests passed in 616.59s (0:10:16)，0 failed，比开工新增 6 项通过。两轮退出码均为 0。[回归收据](evidence/W50/regression.json)

## 6. 数字门禁与检索复跑

实测命令 `.venv\Scripts\python.exe -B scripts/w13_verify_numbers.py --format json`。开工及收尾均为 43 项、41 项匹配、0 项不符、2 项撤回。

用已有 r5 物理快照的隔离副本重跑 `prior_law`。gold 在库 46/55，hit@3 为 22/46，MRR 为 0.4157608695652173。独立集在库 66/108，hit@3 为 62/66，MRR 为 0.8868686868686869。[复跑命令与摘要](evidence/W50/retrieval_recheck.json)

## 7. 正式库边界

正式 3306 在开工与收尾均为 PID 9300 的 IPv4、IPv6 监听。审计限制 Python 网络只到非 3306 回环地址，Chrome 只到本轮应用。规范法规 SHA-256 均为 `2c4dd286ceddace1c79bc3c7660f3b4e4b674cedc719ad333b92cf7e37c465bc`。51 个正式索引文件逐一相同，聚合 SHA-256 为 `d95dcac2c55ecd9c9f3a6f43b0f28faba429fecb5b22f838b2711565706dd22c`。21 个方向缓存文件逐一相同。[前后核验](evidence/W50/integrity.json)

## 8. 清理

独占 MySQL 与审计、干净启动两个应用进程退出。端口 14583、14584 无监听。独占实例中 `contract_review_e2e_b1543dbae1f863c5` 和启动用 `contract_review` 两个 schema 均查证不存在。主审计和回归临时根均已删除。[清理收据](evidence/W50/integrity.json)

## 9. 离线与外呼

`external_requests=0`、`provider_response_calls=0`、`navigator.onLine=false`，离线 HTML 控制台错误 0。本轮标准 Markdown 本地 UTF-8 重读通过，方向判断观测 18 个候选对、0 命中，保留 `cache_miss` 18 个。[导出的 Markdown](evidence/W50/exports/review.md) · [离线 HTML](evidence/W50/exports/review.html)

## 10. 差距清单

[按必须修、建议修、不用修列明并附证据](evidence/W50/gaps.md)。

## 11. 文件边界

本轮新增审计脚本、专项测试、本报告与 W50 证据。开工前已有工作树变动按原样保留。[文件清单与 SHA-256](evidence/W50/file_manifest.json)

## 12. 未完成范围

差异结果持久化、重复人工保存幂等和 finding 复核状态未验收通过，均未修改实现。结构 OCR 表格恢复、学院指定 LLM 分类、全新机器依赖安装、长期调度与真实邮件留待相应验收。
