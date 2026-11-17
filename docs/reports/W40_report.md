# W40 回报：账户入口、文档、语料口径与索引闸门

本轮按§2→§3→§4→§5执行并完成实现与实测。**整体门禁未全部通过：G3未通过**，其余结果见第2项。没有更改旧批准字节、规则/排序、样本/标签、原data/runtime或冻结证据；没有重现全量大索引崩溃。

## 1. 实际改动（文件:行号、原因）

| 文件:行号 | 改动与原因 |
|---|---|
| `src/api/account.py:52` | 完整/account入口、兼容旧路径，共享身份条与原auth_forms；保留维护处理器 |
| `src/ui/app.py:351` | Gradio顶栏挂载同源Cookie身份；复用共享HTML/JS |
| `src/ui/workspace.py:374` | 原生页统一挂载身份条，拆账户/认领页签，补人工复核页 |
| `src/rag/index.py:285` | 仅构建函数：默认20000/64，超量原生打开前拒绝，保留既有快照复用 |
| `README.md:1` | 保留原标题及8个H2，更新运行、七功能、快照与负结果 |
| `docs/appendix/毕设-附录-系统与实验全记录-2026-11-17.md:1` | 新建8节自足附录，串联历史、判据、证据、三套单位、复现与缺口 |
| `docs/plans/毕设-W15-Codex-开工指令-2026-11-07.md:97` | W40 §8.5明确额外授权：只清当前文本1处明文，不改历史 |
| `docs/reports/W40_report.md:1` | 本轮12项回报；不把未过G3改写为通过 |
| `scripts/w40_audit.py:1` | 重算保护面、源AST、9项门禁与差异表，保留原字面失败 |
| `scripts/w40_corpus_alignment.py:1` | 原eligible_law盘点与冻结题对检索，记录每对覆盖/位次与补证线索 |
| `scripts/w40_index_guard_probe.py:1` | 真实20,000新分片及20,001拒绝的OS资源实测 |
| `scripts/w40_prepare_validation.py:1` | 按初始Git快照导出外部源/物理索引与夹具，支持current叠加；避免原data/runtime写入 |
| `scripts/w40_reproduce.py:1` | 组合顺序调度已分别实跑负载；新增入口仅语法/CLI检查，不冒充再跑整轮 |
| `scripts/w40_run_measurements.py:1` | 两快照三模式逐个进程执行，避免多个大任务并行 |
| `scripts/w40_ui_acceptance.py:1` | 复用W31独占MySQL生命周期，真实Chrome做注册/认领/登录/续期/隔离/离线 |
| `scripts/w40_write_docs.py:1` | 从原件和W40收据生成README/8节附录，缺项保持pending |
| `scripts/w40_write_report.py:1` | 从收据生成此12项报告与逐文件变更清单 |
| `tests/test_w40_auth_ui.py:1` | 真实现有Cookie/API与10页身份组件验证 |
| `tests/test_w40_index_guard.py:1` | 原生打开前拒绝、可入库计数、边界/类型/复用/增量/部分恢复/显式关闭验证 |


全部新增证据逐文件、文本行号/二进制说明与用途见`docs/reports/evidence/W40/file_changes.json`；每个最终文件的字节摘要见`final_manifest.json`。未修改W40指令书和作废W39指令书。脚本与测试均为本轮新增，既有测试/阈值未迁就实现。

## 2. G1–G9逐条实测

| 门禁 | 判据 | 实测 | 是否达成 |
|---|---|---|---|
| G1 | 指定组合回归≥1380 passed、≥268 subtests、零失败 | 1398 passed, 268 subtests passed in 266.16s (0:04:26) | 通过 |
| G2 | 数字门禁43/41/0/2 | 43/41/0/2 | 通过 |
| G3 | 继承W36后240份不变、六SHA及冻结树不变 | 参考差异2份；本轮改变1份（明确授权的index.py）；冻结六SHA及两W32树MATCH；原字面未通过 | 未通过 |
| G4 | 仅白名单与§8.5明确例外；index非build节点不变 | unauthorized_paths=[]；forbidden_additions=[]；保留既有未跟踪8项；index非build AST=True | 通过 |
| G5 | W32/W33/W34c/W35/W36/W37证据零改动 | 六目录与W32子树全部MATCH | 通过 |
| G6 | 外部/供应商/阻止外部请求0，实际模型null | network log entries=0；actual_model=null；未下载模型 | 通过 |
| G7 | pending/null保留、负结果保留、无真实凭据 | 见honesty.json；本机.env未读取，旧W15明文仅清本次文本 | 通过 |
| G8 | 超限原生打开前拒绝；工作集≤1300000000B | 20001拒绝/原生调用0；20000实建；WS=518963200B；batch=64 | 通过 |
| G9 | 独占真MySQL、真实Chrome、截图、可复制复现 | completed=True；exit=0；10张截图，哈希均一致；复用W31生命周期 | 通过 |


完整JSON：`docs/reports/evidence/W40/checks.json`。基线1380 passed, 268 subtests passed in 199.20s (0:03:19)；最终1398 passed, 268 subtests passed in 266.16s (0:04:26)。相同组合负载为`.venv/Scripts/python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py`，两次都在物理副本中由nohup后台运行，源文件before/after相同；不与裸tests分母混用。各作业的OS峰值、命令、退出码、原始stdout与网络日志见`execution_inventory.json`和相应`command.json`。

基线准备遗漏域规则JSON、eval及raw根边界曾失败；语料副本先缺gold再缺默认manifest；新guard夹具先遗漏Windows Chroma CWD条件；新UI探针先继承了旧backend标签。所有失败原件保留。修复的是新验证副本/探针，未改既有产品排序、原测试或期望。最终选择收据路径明确，不拿失败历史冒充当前产品错误，也不删除它们。

## 3. §0.1逐行差异（同一份JSON）

| 事项 | stated | observed | source |
|---|---|---|---|
| HEAD | 开工实际HEAD | b9cc22573831e142e6e2654f9a066b557e1a7fe0 | W40/start.json |
| 已交付轮次 | W32/W33/W34x/W35/W36/W37 | 报告均存在；W34c未准入，W35整体未过；W38未见交付报告 | 各轮原始报告/checks.json |
| 回归 | 1380 passed / 268 subtests / 0 failed | before 1380 passed, 268 subtests passed in 199.20s (0:03:19)；after 1398 passed, 268 subtests passed in 266.16s (0:04:26) | W40/before/pytest-r3/command.json |
| 数字门禁 | 43 / 41 / 0 / 2 | 43 / 41 / 0 / 2 | W40/before/numbers/stdout.log |
| README现状 | 停留W31/W32，13492字节；无附录 | 开工确认为13492字节且附录不存在；本轮补建，最终内容见文档 | W40/start.json |
| W39状态 | 尚未贴给Codex、无交付 | 会话中曾启动W39并因保护哈希差异停止；开工无W39文档交付。仅以W40继续 | 用户历史消息与W40/start.json |
| 登录注册入口 | 个人库→账户与认领，混卡 | 拆为登录/注册、认领匿名记录两个原生页签；复用auth_forms | docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/checks.json |
| 顶部身份态 | 无 | 10个原生业务/复核页均添加身份条，读取现有Cookie，不存新令牌 | docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/checks.json |
| 独立账户页 | /account/security维护页 | 新增/account，保留/account/security同一页面与原维护脚本 | docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/checks.json |
| 邮件投递 | 已实现、双开关、未启用未实投递 | 代码与任务描述一致；本轮禁外联，不以离线回执证明真实投递 | src/notify/mail.py；W40进程环境/网络日志 |
| 数据库口令 | 本机配置未跟踪；旧W15文档含明文（值已遮蔽） | 未读取本机.env；W15当前文本中明文替换1处，未改历史；临时MySQL随机凭据仅在外部实例使用 | W40/credential_cleanup.json |
| 法规库快照 | default30523→23160；r5 23784；交集23160，差624 | default 30523→23160，r5 23784，交集23160、r5独有624；影响gold覆盖与部分位次，不能混论文数字 | W40/corpus_alignment.json |
| 方向准确率 | 不存在、human_reviewed=0、recorded_model_responses=0、accuracy=null | 复核W37原件一致；不把尚无判断结果的准确率填0 | W37/direction_human_eval.json |
| 正式库 | awaiting_owner_confirmation / false / 0 | 复核W30原件一致，未切正式库 | W30/promotion_20261112/checks.json |
| 索引闸门 | batch128、无总量保护；历史大规模崩溃 | 索引闸门默认最多20,000条合格记录、写入batch≤64；旧完整已验快照允许只读复用，部分/增量目标仍按完整目标计数。实际20,001条在原生客户端打开与目录创建前拒绝；新建外部真实20,000条分片用时113.544秒，Windows GetProcessMemoryInfo峰值工作集518963200字节（≤1,300,000,000），batch实际最大64。未重建既有窄库；本机大索引仍未验证安全。 | W40/index_guard.json |
| SPA范围 | 不要整页SPA化 | 保留Gradio和现有同源表单/会话；身份导航为局部HTML，不重建业务与认证路由 | docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/checks.json |
| 保护G3冲突 | 240份不变，仅继承W36已批例外 | 参考差异2份；本轮改变1份（明确授权的index.py）；冻结六SHA及两W32树MATCH；原字面未通过；开工SQLite差异原样保留，未修库、未替换批准基线。 | W40/start.json::preexisting_protected_drift；W40/boundaries.json |
| 旧资料范围 | 本轮新增路径白名单 | 保留用户先前批准的8项既有未跟踪资料，排除本轮验收，未移动删除忽略 | W40/start.json |
| family证据 | 3896 / coverage .3419 | 仅见任务/owner口述，未找到可核验原始收据；不冒充本轮实测，原件待提供 | W40附录§5表二 |
| 验证副本 | 原仓库data/runtime禁写 | 测试、MySQL、原生索引全在外部物理副本；原目录Python写审计拒绝，既有证据只读 | W40/validation_copy.json；各command.json |
| 开工状态计数 | 既有未跟踪用户资料8项 | start.status另含本轮bootstrap先创建的W40目录；它计入本轮授权面，仅其余8项是原有用户资料 | W40/start.json；W40/boundaries.json |
| 验证源码换行 | 隔离副本来自开工Git快照 | Git blob与原工作区部分源仅LF/CRLF不同；76源逐文件规范化内容和AST一致，本轮4个修改源与最终副本原始字节一致。G3始终按原仓库字节计算，不用换行归一代替冻结SHA | W40/validation_source_binding.json |
| UI验收检索配置 | 复用W31真MySQL点击验收 | 复用服务器显式固定r5/2026-11-01/prior_law；W40语料对照另用2026-11-17；未切换产品默认lexical | scripts/w31_e2e_server.py:72；W40/ui_index.json |


来源：`docs/reports/evidence/W40/differences.json`。数据库描述的stated字段仅保留问题类别，不转录真实值。G3与§5冲突及§8.5的范围例外都在同一表内；没有自行批准新的哈希基线。

## 4. UI入口、身份条与真实点击

个人库`/ui/08-auth-library/`中分为“登录/注册”与“认领匿名记录”；沿用`auth_forms()`原表单，不自动认领。工作台的10个业务/复核页右上角游客显示“游客·登录/注册”，用户显示现有email/登录标识、账户管理与退出。只请求同源`/api/auth/me`、使用既有HttpOnly Cookie；没有读取/保存令牌到Web Storage。取身份失败明示无法确认，不编游客/用户状态。

独立完整页`/account`，旧`/account/security`兼容；两页链回`/ui/08-auth-library/`。邮箱验证、密码找回、续期的处理器与原维护脚本保留。没有整页SPA：原生Blocks/页签和后端路由已能完成此交互，替换路由/会话会超出本轮“入口可发现”的目标。

真实验收收据：`docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/checks.json`。独占新MySQL datadir/端口/PID核验，现有迁移，真实Chrome上传公开模板、规则链生成并持久化报告、注册、手动认领匿名记录、退出、再次登录、续期200、另一身份404、离线下载、人工复核顶栏；completed=true、exit_code=0、errors=[]。沿用W31隔离服务器，显式固定r5、2026-11-01和prior_law，不代表切换产品默认模式。只停止本轮自有服务与实例，不写主库。UI源文件与收据相符；随后index.py只加构建闸门，单测与全量回归验证其复用兼容性。

| 截图 | 位置 |
|---|---|
| 00-guest-header | `docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/00-guest-header.png` |
| 01-guest-report | `docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/01-guest-report.png` |
| 02-account-entry | `docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/02-account-entry.png` |
| 03-registered-header | `docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/03-registered-header.png` |
| 04-auth-tab | `docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/04-auth-tab.png` |
| 05-claim-tab | `docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/05-claim-tab.png` |
| 06-login-restored | `docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/06-login-restored.png` |
| 07-account-compatibility | `docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/07-account-compatibility.png` |
| 08-human-review-identity | `docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/08-human-review-identity.png` |
| 09-offline-report | `docs/reports/evidence/W40/ui/e2e_20261117T190935-c3106a31/09-offline-report.png` |


已直接查看独立账户、注册后顶栏与人工复核顶栏截图。只留视口截图和文件指纹/指标；完整下载与中间payload位于外部临时工作区，不在报告粘贴第三方合同全文。历史W31实际9张截图与本轮10张分别记账。

## 5. README章节及负结果

保留原H1与8个H2骨架：主控文档；当前系统；官方七功能进度；启动与使用；LLM 实际状态；数据与验证；目录；协作与禁止项。保留“复现首次交付走查”子节，补同源认证、七功能范围、实际配置键名、启动/测试/数字门禁、三字段分工、两快照对照、目录和来源许可。

负结果已写入“数据与验证/已知限制与负结果”：W34/W34b/W34c未准入与W35整体未过；邮件已实现但双开关未启用且无真实投递；正式库等待owner；两个阶段快照与分母差异；方向准确率不存在/null/pending；多法并列歧义；人工/真实履约/论文/视频缺口；保护基线差异与大索引历史风险。邮件未写成“未实现”。默认检索仍lexical，prior/prior_law为显式实验模式。本轮无模型响应，不新增模型效果结论。

## 6. 附录八节与大小

路径：`docs/appendix/毕设-附录-系统与实验全记录-2026-11-17.md`；UTF-8、34508字节。

| 节 | 实际内容 |
|---|---|
| 1. 实验时间线 | W1到W40逐轮目标/实现/结论/留下的文件；W6、W38与W39缺失不补造 |
| 2. 门禁判据与实际值 | G1–G9阈值、实测与证据；原字面G3未通过 |
| 3. 已知限制与负结果 | W34x与W35负结果、无真实邮件、未切库、方向无准确率、历史大索引崩溃 |
| 4. 证据索引 | 逐轮实际报告/证据文件内容SHA、本轮关键收据及最终manifest边界 |
| 5. 三套口径对照 | 引用/family/排序分表；family原件缺失pending；当前两个快照同分母另列 |
| 6. 复现命令清单 | PowerShell外部副本准备、nohup后台顺序验证、进度查询和独占MySQL单跑 |
| 7. 未完成与所需输入 | 人工/录制、正式库、论文/视频、family原件、时效、邮件/履约与可信哈希 |
| 8. 与W40指令的差异表 | 直接渲染同一份differences.json，不另造口径 |


引用统计、family统计和排序统计分成三张表，不以不同单位的coverage互相比优。family的3896/.3419只有owner口径描述，缺原始统计文件、分子/归一规则，标为stated/pending，不冒充本轮复算。

## 7. 两快照、集合及624条是否影响论文数字

| 快照 | 文件SHA-256 | 索引指纹 | 输入/可入库/排除 |
|---|---|---|---|
| default | 2c4dd286ceddace1c79bc3c7660f3b4e4b674cedc719ad333b92cf7e37c465bc | 77b9dca1e83dbc29765edffce0b8d58c14ffb828435fde21107e9e2df17f3a5a | 30523/23160/7363 |
| r5 | 648b74321051b37a48a621bee6afbcc6dacde64c3c377d7ad1d9eb6a4cc7a151 | 32fea387ecdd37e0b4a3c1bb1175d5ea3aa0c2382b1b8123c2f06d520ddab762 | 23784/23784/0 |


本轮2026-11-17按sqlite-current-three-dates-v1实测：default输入30523、可入库23160；r5输入23784、可入库23784；交集23160，default独有0，r5独有624，交集内容变化0。同一项目语料的两个阶段快照，不是两套独立语料。 固定查询与代码，对比lexical/prior/prior_law后，额外记录会改变部分覆盖或排序指标，不能把两快照论文数字混用。

| 模式/集合 | default覆盖 | r5覆盖 | default hit@3 / MRR | r5 hit@3 / MRR | 同分母位次变化对数 |
|---|---|---|---|---|---|
| lexical/gold | 30/55 | 46/55 | 5 / 0.15 | 8 / 0.151268115942029 | 2 |
| lexical/independent | 66/108 | 66/108 | 26 / 0.38131313131313127 | 26 / 0.38131313131313127 | 0 |
| prior/gold | 30/55 | 46/55 | 5 / 0.15476190476190474 | 10 / 0.1983695652173913 | 1 |
| prior/independent | 66/108 | 66/108 | 36 / 0.4993686868686869 | 36 / 0.49179292929292934 | 1 |
| prior_law/gold | 30/55 | 46/55 | 14 / 0.4436507936507937 | 22 / 0.4157608695652173 | 2 |
| prior_law/independent | 66/108 | 66/108 | 62 / 0.8868686868686869 | 62 / 0.8868686868686869 | 0 |

时效/来源未知4327条，来源分布{"CCL-DRR": 4327}；直接可据现有状态/来源/三日期修复0条（0.00%）。正文对应比例83.91%只是补证线索，不能当可入库比例；没有修改原数据。指纹、排除逐行明细与每对位次见W40/corpus_alignment.json。

| 模式/集合 | 共同在库对 | default hit@3 / MRR | r5 hit@3 / MRR |
|---|---|---|---|
| lexical/gold | 30 | 5 / 0.15 | 5 / 0.12777777777777777 |
| lexical/independent | 66 | 26 / 0.38131313131313127 | 26 / 0.38131313131313127 |
| prior/gold | 30 | 5 / 0.15476190476190474 | 5 / 0.15416666666666667 |
| prior/independent | 66 | 36 / 0.4993686868686869 | 36 / 0.49179292929292934 |
| prior_law/gold | 30 | 14 / 0.4436507936507937 | 14 / 0.4263888888888889 |
| prior_law/independent | 66 | 62 / 0.8868686868686869 | 62 / 0.8868686868686869 |


结论：**影响**。gold有效覆盖多16对（30/55→46/55），共同30对的prior_law hit@3仍14，但MRR从0.4436507936507937变0.4263888888888889；不能用各自分母MRR直接归因为“更好/更坏”。独立集在prior_law的66对指标相同；prior模式有位次差异。所有查询/答案、别名表、向量/排序代码固定，只改变这两个快照输入；原法律有效性过滤不变。这是本轮r5与default的对照，不是W34c扩库候选重新准入，也不是法律审查准确率。

逐行排除与可入库record哈希、交集/差集ID及逐对覆盖/位次在`corpus_alignment.json`，六份完整检索收据在`corpus/final/`。已入库快照只经W28物理复制读取，无重建、无正式切换。三日期策略只反映上游快照，不认证审查日现行法律。

## 8. 4327条来源、可救比例与建议

来源分布：{"CCL-DRR": 4327}；全部来自`candidate_law_4327.json`的CCL候选，没有可据以确认现行状态的嵌套元数据和三日期。原filter首先因来源不支持排除，不能把生成标签当权威时效。

| 本地线索类别 | 条数 | 占4327比例 | 含义 |
|---|---|---|---|
| byte_exact_reference | 0 | 0.000000% | 逐字相同记录 |
| presentation_normalized_reference | 3631 | 83.914953% | 仅去展示空白/标点并NFKC后同family/条号/正文一致 |
| same_family_article_only | 369 | 8.527848% | 仅family条号一致，正文不一致，不能移植状态 |
| no_local_reference | 327 | 7.557199% | 未找到对应，继续缺证 |


现有证据足以直接补状态的比例：0/4327，即0.00%。3,631条（83.91%）只是优先补证线索，不是可直接放行83.91%。逐条record_id、正文SHA、对应参考记录与版本歧义保留在JSON；没有依据expected答案选取参考或状态。

建议：回查现有权威来源批次的来源文件指纹/source_id，核对仓库FLK_KINDS允许种类、明确状态及发布/施行/版本三日期；只在出处与版本一致后另建可溯源规范记录，保留CCL原记录身份。仅family条号同而正文不同者须按版本核验，无参考/多版本歧义继续pending。本轮只建议，data修改数为0。

## 9. 索引闸门与资源

索引闸门默认最多20,000条合格记录、写入batch≤64；旧完整已验快照允许只读复用，部分/增量目标仍按完整目标计数。实际20,001条在原生客户端打开与目录创建前拒绝；新建外部真实20,000条分片用时113.544秒，Windows GetProcessMemoryInfo峰值工作集518963200字节（≤1,300,000,000），batch实际最大64。未重建既有窄库；本机大索引仍未验证安全。

默认API`build_index(...,batch_size=64,max_documents=20000)`，batch限1..64；上限必须正整数或显式None。新建、恢复未完成目标、增量增长都对完整合格目标计数，先筛选再限制，不能靠分批输入规避总量。拒绝发生在mkdir、seed_incremental及_client之前；已有完整、验证成功的旧快照不重建，可继续读取大于20,000的已有库。None关闭仅用3条合成夹具验证，本轮未用它放大真实索引。

实际报错：`索引构建拒绝：合格记录 20001 条超过总量上限 20000 条；请显式准备不超过上限的分片后分别构建。尚未创建快照或打开原生索引。`。20,001原生调用=0、建目录=false。真实20,000片按原文件顺序取首批eligible，不用金标选条。新指纹`53d5a8ff436544857f65ddfcbaccb054537775d5973cbb44c883e5e2f08b3dc0`，native持久化/计数/建后真实查询通过。

Windows OS lifetime峰值：working_set=518963200B；commit=1388187648B。门槛针对working set，不把commit冒充工作集，也不把不同进程错时峰值相加。runner资源收据`index/resource-job/command.json` accepted=true；原生原始输出`stdout.log`；`index_guard.json`列来源/分片/native文件SHA。未新增依赖，未下载模型，未重建既有窄库，未重现16万条历史崩溃。

index.py中除build_index外的AST节点（含eligible_law、FILTER_POLICY、VECTOR_CONFIG与所有查询/排序）与开工版本一致，详见boundaries.json。

验证源字节绑定见`validation_source_binding.json`：本轮四个产品改动文件与最终测试副本逐字节相同；Git archive导出的部分未改源存在LF/CRLF差异，逐文件换行归一内容和Python AST相同。基线副本也可仅通过换行变体还原开工SHA。这里仅说明测试副本来源，**G3仍使用原仓库原始字节，不用换行归一化替代冻结SHA**。准备工具已为今后新副本按开工SHA恢复baseline源字节，并为current复制当前全部src字节；未修改本轮已归档的原始测试副本/输出。

## 10. 六SHA、两个树摘要与240保护面

| 冻结文件 | 本轮SHA-256 | 结论 |
|---|---|---|
| scripts/w32_direction_bench.py | f611c84d650013cc8b81fcd99481a362a47172d3004f206aee42b1baab646248 | MATCH |
| src/services/direction.py | 4d546f950b556fc7e994a779a1a065f2256ace21b8f3f5c81a1841b48eac13a3 | MATCH |
| scripts/w32_direction_cache.py | 4c3bb813a583ebf5b9906f113da56707d126a6206cb36b853aef88786a606463 | MATCH |
| scripts/w37_direction_human_eval.py | 98217b157886b5a55640c84ca2285ce0a73cfbe355c9f88a5bbb0a78ed96f207 | MATCH |
| tests/test_w37_direction_human_eval.py | 34244bfe7ef1e1c6a6e757aa601a67799031983d4b3c056a32539ad1ff4f5d03 | MATCH |
| src/rag/domain_tier.py | c34726007ea6090708ec3004872370bb31afebd5bb3382bfef64aac3e5ddfb9e | MATCH |


| W32树 | 文件数 | 本轮树SHA-256 | 结论 |
|---|---|---|---|
| docs/reports/evidence/W32 | 136 | a35fef5fb6920d48653136bee5d1a4e4d5f5c69520e83872c1c5b0790805b87f | MATCH |
| docs/reports/evidence/W32/cache_replay | 8 | 77001d6e0e54c9a9f7e96eff19e5cfc5d082b1a37a78da9f92603c01245b7433 | MATCH |


W33/W34c/W35/W36/W37整树也全部MATCH，算法为排序POSIX相对路径LF+文件SHA十六进制LF后再SHA，未混用其他算法。

**G3原字面未通过，不擅自修库或覆盖参考。** 与继承W36唯一批准例外后的240份参考比较：

| 路径 | 批准参考 | 开工实测 | 本轮结束 | 本轮是否改变 |
|---|---|---|---|---|
| data/indexes/laws-chroma/snapshot-77b9dca1e83dbc29765edffc/chroma/chroma.sqlite3 | ef31cceab21952b04645feb28b59a8d611f93141c87f02820bffce6bc4ebe4d7 | beef7ad33f6c72cd76c6254c9b84429e26aaad44780983cd9e4015e0cdfb0b29 | beef7ad33f6c72cd76c6254c9b84429e26aaad44780983cd9e4015e0cdfb0b29 | false |
| src/rag/index.py | 5dc6fb2593320633169def6d20bc2377b615dbe807653f606150699dd890bd85 | 5dc6fb2593320633169def6d20bc2377b615dbe807653f606150699dd890bd85 | ba0661618c3c8b95628128cc52d4be080147c9227ca8646d95f360282958c4b7 | true |


SQLite差异开工快照已存在，结束仍相同；index.py从本轮起改变是§5要求，但它也在240份清单里。两者都不能凭解释抹掉原字节门禁红项。其余238份按继承基线一致，六文件/两W32树/其余历史树不受影响。unauthorized_paths和forbidden_additions均为空，§8.5旧W15文本是明确授权额外路径。

## 11. 未完成/未验与owner决策

- 方向真实录制来源/模型身份、双人独立标签及仲裁：准确率仍不存在，三字段均null/pending，不由AI代填。
- 正式库仍awaiting_owner_confirmation、activated=false、formal_writes=0；W34x未准入不能切换。
- owner决定可信SQLite字节参考及index构建闸门的保护清单例外；本轮不接纳新哈希、不修原库。
- family3896/.3419的原始统计收据/单位/归一规则未提供，不能当实测数据。
- 4327时效/来源缺证只完成离线诊断与建议，需要权威补证和单独入库授权。
- SMTP真实投递、真实履约事项/原文日期与长期调度待验；本轮零外发。
- 论文正文更新与完整20分钟视频尚未交付；本附录与截图不代替它们。
- 新电脑依赖/资料完整安装未验；本轮复用本机现有环境，外部物理副本可复现工程范围，不代表生产上线。

## 12. 收尾、提交前状态与边界

开工HEAD：`b9cc22573831e142e6e2654f9a066b557e1a7fe0`，分支保持`main`。本报告及代码/文档/证据随本轮提交；最终提交号在交付回报与`git log -1`核对，报告不编造自身提交号。逐文件字节由提交前final_manifest.json绑定，提交时逐blob复核，manifest不包含自身摘要。

归档检查曾把原始Windows requests.txt的CRLF识别为尾空白；补W40的*.txt归档属性，保留日志原字节，仅裁掉生成附录末尾多余空行。原检查输出保留在staged_whitespace_initial.stdout.txt，最终逐blob与空白复核结果以staged_verification.json为准。

提交前、暂存前实测git status（不含任何文件内容）：

```text
M README.md
 M docs/plans/毕设-W15-Codex-开工指令-2026-11-07.md
 M src/api/account.py
 M src/rag/index.py
 M src/ui/app.py
 M src/ui/workspace.py
?? docs/appendix/
?? docs/reports/W40_report.md
?? docs/reports/evidence/W12/collector/2026-11-11/
?? docs/reports/evidence/W12/collector/2026-11-12/
?? docs/reports/evidence/W12/collector/2026-11-13/
?? docs/reports/evidence/W12/collector/2026-11-14/
?? docs/reports/evidence/W12/collector/2026-11-15/
?? docs/reports/evidence/W12/collector/2026-11-16/
?? docs/reports/evidence/W12/collector/2026-11-17/
?? docs/reports/evidence/W30_w30_ranking_failure_analysis_20261112.json
?? docs/reports/evidence/W40/
?? scripts/w40_audit.py
?? scripts/w40_corpus_alignment.py
?? scripts/w40_index_guard_probe.py
?? scripts/w40_prepare_validation.py
?? scripts/w40_reproduce.py
?? scripts/w40_run_measurements.py
?? scripts/w40_ui_acceptance.py
?? scripts/w40_write_docs.py
?? scripts/w40_write_report.py
?? tests/test_w40_auth_ui.py
?? tests/test_w40_index_guard.py
```

保留开工已有8项未跟踪用户资料，未删除/移动/忽略。提交后工作区若仅这些原有资料，应表述“非干净：8项既有未跟踪；本轮无遗留”，不能声称全仓干净。未push、未开始下一轮。没有新分支/历史改写、CI改动、外部API或系统配置改动。
