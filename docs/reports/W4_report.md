# W4 阶段报告：持久化底座与九页业务界面

日期：2026-10-28。本文为第二轮第⑦件要求的新建 **8 节报告骨架**；第①至⑦件的实测结果及最终静态检查已填写，后续人工操作验收仍标为待实测。未修改 W3、W3.1 报告或历史证据。

执行依据为 [第二轮开工指令](D:/Yuki/projects/毕设-W4-Codex-开工指令-2026-10-28-第二轮.md)、[10-26 任务书](D:/Yuki/projects/毕设-W4-Codex任务书-2026-10-26.md)及最早的 W4 任务书；正式功能要求仍以官方定版题目和原始 TASKS_Codex 为准。第二轮基线是第一轮提交 `cd66931` 的 256 项测试，不再使用旧任务书的 230 项基线。W2 99、W3 180、W3.1 189 是包含关系，不能累加。

## 1. 5 个页面 × 九页设计稿的版式对照

路线 A 已按 [W4_plan](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/W4_plan.md)确定：9 个原生 Gradio Blocks 页面由 FastAPI 同源挂载。沿用 Open Design 交付的侧栏、顶部栏、面板、网格和 CSS；页面数据经所有权服务与数据库取得，未用 `data.js` 快照填充业务数据。本轮第二轮冻结 UI，未重新设计。

| 本轮五页 | 设计稿与运行路径 | 已落地部分 | 偏离、尚未验证的部分 |
|---|---|---|---|
| 01 仪表板 | `docs/design/pages/01-dashboard.html`；`/ui/01-dashboard/` | 原设计壳、业务卡片、最近合同、履约通知；真实所有权范围的聚合 | Gradio 包装布局有适配 CSS；所有尺寸和设计细节的逐项视觉对照待实测 |
| 06 版本对比 | `06-version-diff.html`；`/ui/06-version-diff/` | 左右输入、历史审查选择、新增/删除/修改、真实返回详情 | 文本提取差异不等同于已签合同修订；完整浏览器选择与比较操作待实测 |
| 07 可视化 | `07-analytics.html`；`/ui/07-analytics/` | 五个统计面板、真实分母和来源、零分母与样本不足状态 | 实际采用 `gr.HTML` 加 HTML/CSS 条形展示，未采用原生 `gr.BarPlot/LinePlot`；风险趋势数据按日期返回，当前显示方式与折线图仍有差异 |
| 08 登录资料库 | `08-auth-library.html`；`/ui/08-auth-library/` | 注册/登录、真实列表、筛选、详情、删除/导出二次确认、匿名认领入口 | 表单和交互按 Gradio/同源接口适配；生产 MySQL 注册操作与完整浏览器交互待实测 |
| 09 履约提醒 | `09-obligation.html`；`/ui/09-obligation/` | 人工有依据录入、30/60/90 天累计卡、站内列表和手动检查 | 真实库没有已录入到期日，允许空态；邮件未实现实发，不能用假日期补齐 |

02 上传、03 实时审查、04 协作、05 报告均在同一九页导航。第一轮已添加真实 readiness 提示，03/04/05 读取失败有稳定错误状态，已有审查内容不因索引准备而冒充“暂无数据”。最小原型的双分辨率证据在 [原型结果](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/ui-prototype/result.json)。九页首屏浏览器结果来自 Yuki 的独立复验，详见第 4 节；本轮 Codex 未重跑九页浏览器。

## 2. 数据库选型论证

生产采用 MySQL 9.5.0（本机 `MySQL95`、3306）＋ SQLAlchemy 2.0.55 ＋ PyMySQL 1.2.3。题目写 MySQL 8.0，实际版本差异按主人已批准的 W4 决定记录；不降级现有服务，不修改其他项目库、root 认证或 MySQL 全局参数。SQLite 只用于显式隔离测试，未作为生产数据库替代。

| Python 连接方案 | 取舍 |
|---|---|
| SQLAlchemy ＋ PyMySQL | 已选；统一模型、事务和所有权查询，与现有实现一致 |
| SQLAlchemy ＋ mysql-connector-python | 可作为驱动替代；本轮没有安装、切换或验证，不并列维护 |
| 直接使用 PyMySQL 写 SQL | 可连接，但需另行维护当前 ORM 已承担的模型与事务逻辑，本轮不改用 |

连接配置由 `Database.from_environment()` 统一处理：优先专用完整 URL 环境变量；否则从 `CONTRACT_REVIEW_DB_HOST/PORT/USER/NAME/PASSWORD` 构造 URL 对象。操作脚本仅传分段环境变量，不再重复实现连接串拼装。密码保留原字符，由 URL 对象处理编码；缺少密码的部分配置明确报错，显式空密码有单独测试。本文及证据不记录凭据或实际连接串。

第二轮四个坑的修法及验收边界：

| 坑 | 修复位置和行为 | 已取得证据 |
|---|---|---|
| ① 建库前误选尚不存在的库 | `src/persistence/database.py:100` 的 `create_database` 用 `_replace(database=None)` 得到 server URL，再执行幂等建库 | 模拟缺库时断言 server URL 的 database 为空，确认目标 URL 不变；现有真库幂等初始化通过。**未删除真库，空库从零创建/完整恢复仍待实测** |
| ② 分段变量无法驱动数据库 | `src/persistence/database.py:50` 的 `from_environment` 统一兼容分段变量；保留完整 URL 的明确优先级 | 只有分段变量的真实 operator 运行成功；另测保留字符、缺项、非法配置及空密码 |
| ③ 无 TTY 的 getpass 挂住 | `scripts/w4_operator.py:24` 优先读密码环境变量；仅真实终端才隐藏输入，否则立即报错 | [无终端证据](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/round2-20261028/operator-no-tty.json)：0.38565 秒、exit 2、未创建证据文件 |
| ④ 根目录误收第三方测试 | 新增 `pytest.ini:1`，限定 `testpaths=tests`，排除 data 等目录 | 显式 tests 与根目录默认两次收集均 269 节点、节点完全相同、没有 tests 外节点；其后新增认证测试使总数变为 283 |

数据库答辩说明：“生产使用题目要求的 MySQL，现场已安装版本为 9.5.0；SQLAlchemy 负责事务与模型，PyMySQL 负责连接。凭据只在受控进程环境中，初始化有版本记录且可重复执行；本轮没有通过删库来证明恢复。”

## 3. 表结构与迁移

以当前 [models.py](D:/ZM/基于多Agent协作的合同合规审查系统/src/persistence/models.py)的 **8 张表**为准。计划中曾讨论的 `anonymous_sessions` 独立表、`normalized_login` 等字段尚未落地，不列为已实现 schema。

| 表 | 实际主要字段 | 使用页 |
|---|---|---|
| `users` | `id,email,password_hash,created_at_utc` | 08；其他页身份校验 |
| `contracts` | `id,owner_kind,owner_id,title,contract_type,type_method,input_sha256,created_at_utc,updated_at_utc,archived_at_utc` | 01/02/06/07/08/09 |
| `reviews` | `id,contract_id,review_sequence,filename,input_sha256,created_at_utc,mode,status,elapsed_seconds,result_json,result_sha256,source_folder,imported_legacy` | 01/03/04/05/06/07/08 |
| `review_findings` | `review_id,clause_index,origin,clause_type,risk_level,text,start_offset,end_offset,detail_json` | 03/05/06/07 |
| `obligations` | `id,contract_id,content,due_date,source_kind,source_note,status,revision,created_at_utc,updated_at_utc` | 01/09 |
| `obligation_audits` | `obligation_id,revision,actor_kind,actor_id,changed_at_utc,before_json,after_json` | 09 |
| `notifications` | `id,obligation_id,revision,threshold,channel,status,message,created_at_utc` | 01/09 |
| `schema_migrations` | `version,checksum,applied_at_utc` | 初始化与健康诊断 |

`review_sequence` 表示审查序号，不代表已签订或修订的法律版本。匿名身份由高熵 cookie 的摘要形成 `Principal`，合同保存 `owner_kind/owner_id`；历史无归属资料为 legacy 隔离集合，不自动公开给访客或第一个注册用户。

迁移 v1 有版本与 checksum，重复运行不破坏既有表。第二轮真实库前后两次迁移均 `applied=false`，schema_version=1、8 表、健康状态 ready。前后行数一致：

| contracts | reviews | review_findings | users | obligations | obligation_audits | notifications | schema_migrations |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 4 | 12 | 164 | 0 | 0 | 0 | 0 | 1 |

合同归属为 anonymous 1、legacy 3。来源：[真实库前后核对](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/round2-20261028/mysql-prepare-check.json)。零用户、零义务是实际状态，未预置演示账户或到期日。

历史导入分两次时点说明：

- Yuki 的 10-26 初始证据记录 11 份 legacy 成功导入，第二次 0 导入/11 跳过、原文件修改 0；该历史文件保持原样。
- 第二轮重跑时目录已有 12 份审查，两次均为 **0 导入、11 legacy 跳过、1 条 `record_not_found` 拒绝、原文件修改 0**。被拒的是 `398bb5c7-c8a2-4c16-b123-7c934ce3ec57`，已属于真实匿名会话，不能由 legacy 导入越权覆盖，**不能把这两次写成 errors 为空**。来源：[本轮 operator](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/round2-20261028-operator.json)。

本轮未执行删库验收，也未修改既有 `data/reviews` 或生产法规索引。

## 4. 五页功能说明、真实截图与来源

以下浏览器结果均为 **Yuki 第一轮独立复验资料**，本轮只读核对文件，不能称本轮 Codex 亲测。来源：[post 浏览器证据](D:/Yuki/logs/w4_reverify_post/browser_pages_post/browser_evidence.json)、[对照报告](D:/Yuki/logs/w4_reverify_post/reverify_report_post.md)。

| 页面 | 已有功能与数据来源 | Yuki post 首屏 | 真实截图 |
|---|---|---:|---|
| 08 登录资料库 | 当前身份的 contracts/reviews，标题/类型/日期筛选；同源注册登录、显式认领、受保护导出与归档 | 3.1 秒 | [08](D:/Yuki/logs/w4_reverify_post/browser_pages_post/08-auth-library.png) |
| 06 版本对比 | 真实双文件或所属同一合同的两次审查；逐行和条款对齐，风险仅比较真实已审结果 | 3.1 秒 | [06](D:/Yuki/logs/w4_reverify_post/browser_pages_post/06-version-diff.png) |
| 07 可视化 | 所有权过滤后的真实 reviews 聚合，分母、日期范围、source_review_ids 可展开 | 1.7 秒 | [07](D:/Yuki/logs/w4_reverify_post/browser_pages_post/07-analytics.png) |
| 09 履约提醒 | obligations/audits/notifications；人工日期及依据，站内提醒与手动检查 | 2.9 秒 | [09](D:/Yuki/logs/w4_reverify_post/browser_pages_post/09-obligation.png) |
| 01 仪表板 | 当前身份合同、审查次数、规则高风险、真实履约信息汇总；无日期保持未知 | 4.1 秒 | [01](D:/Yuki/logs/w4_reverify_post/browser_pages_post/01-dashboard.png) |

Yuki post 的九页均 HTTP 200、content_ready=true、iframe 0、page_errors 为空；03/05/08 能看到真实采购合同标题。其余四页首屏为 02 上传 3.2 秒、03 实时审查 2.8 秒、04 协作 3.3 秒、05 报告 2.9 秒，启动响应 `startup_ui_latency=0.04s`。证据保留运行时 alias/defer 补丁标记，health/等待 ready 等字段不完整；因此这批资料证明对应探针九页首屏与内容门槛，**不单独证明无补丁生产启动、全功能操作、跨日复用或真库注册的完整验收**。最新第二轮指令另明确告知第一轮已经验收通过，两类来源分开记录。

06 的真实样本测试使用北京市公开同模板 TXT 与 DOCX，分别抽取 13/12 段，检查双侧原文重建与输入 SHA 未变。差异属于提取文本/载体，不编造已签 v1/v2 或日期；浏览器完整比较动作仍待实测。

历史比较当前按返回对象的合同标识校验；数据库归组下不同输入版本的完整链路仍待实测，不能视为已经验收。

五图统计口径：

| 图 | 分母与空态 |
|---|---|
| 每日已审合同 | 按真实日期和合同 ID 去重，附审查次数；没有时间戳不借用文件时间 |
| 规则风险条款类型 | 每合同最新规则结果中高/中/低条款数；未判定另列，无命中不等于安全 |
| 每日规则等级趋势 | 每日每合同最新结果；少于两个真实日期显示样本不足，不补历史曲线 |
| 已审合同类型 | 当前作用域已审合同去重数；type/type_method 为当前弱规则/来源分类，不冒充五场景 LLM 分类 |
| 审查模式分布 | 成功 review UUID 去重，规则与模型辅助分开，可追溯降级来源 |

认证/匿名归属的本轮新增 14 项隔离接口测试覆盖首次请求 cookie、无效匿名 cookie 替换、跨身份读取/报告/详情/导出拒绝、归档后拒绝、注册认领退出再登录、待入库记录恢复、认领并发、DB 故障文件回退、失效/伪造登录 token 拒绝、Gradio 文件直读旁路禁止，以及历史入口同样采用当前所有权边界。密码为加盐 scrypt，JWT 密钥取环境变量；测试使用隔离 SQLite 与明确的测试结果，**未把测试用户或日期写入生产 MySQL**。本轮真实库注册浏览器操作仍待实测。

第⑤件代码位置为 `src/services/workspace.py:34`（Cookie）、`:76`（保存互斥）、`:127`（恢复读取）、`:221`（认领），以及 `src/api/app.py:59`（历史工厂委托安全入口）；新接口测试为 `tests/test_w4_round2_auth.py`。

提醒按本机服务运行期间的 Asia/Shanghai 每日 09:00 Cron、启动补检及手动检查执行，同一义务 revision/阈值/渠道幂等。公开模板没有可用真实到期日，真实库义务为 0；阈值与幂等测试属于隔离夹具证据。当前没有邮件实发实现或授权结果，不能声称已完成自动邮件通知。

## 5. 测试结果与数据完整性

所有测试均使用本项目 `.venv/Scripts/python.exe`。第二轮每项修改后均跑全量回归；第①至⑦件的证据在 [本轮新证据目录](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/round2-20261028/)。

| 阶段 | pytest 结果 | pytest 内部耗时 | 原始输出 |
|---|---|---:|---|
| 坑① | 257 passed / 117 subtests / exit 0 | 273.22 秒 | [step1](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/round2-20261028/pytest-step1.txt) |
| 坑② | 266 passed / 117 subtests / exit 0 | 207.28 秒 | [step2](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/round2-20261028/pytest-step2.txt) |
| 坑③ | 269 passed / 117 subtests / exit 0 | 219.39 秒 | [step3](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/round2-20261028/pytest-step3.txt) |
| 坑④ 显式 tests | 269 passed / 117 subtests / exit 0 | 236.01 秒 | [step4-explicit](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/round2-20261028/pytest-step4-explicit.txt) |
| 坑④ 根目录默认 | 269 passed / 117 subtests / exit 0 | 199.85 秒 | [step4-default](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/round2-20261028/pytest-step4-default.txt) |
| 第⑤件 认证/归属 | 283 passed / 125 subtests / exit 0 | 224.15 秒 | [step5](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/round2-20261028/pytest-step5.txt) |
| 第⑥件 完整性复核后 | 283 passed / 125 subtests / exit 0 | 197.14 秒 | [step6](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/round2-20261028/pytest-step6.txt) |
| 第⑦件 文档完成后的最终回归 | **283 passed / 125 subtests / exit 0** | 201.93 秒 | [step7](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/round2-20261028/pytest-step7.txt) |
| 第四轮 版本比较修复后 | 323 passed / 160 subtests / 0 failed | 284.12 秒 | [step-round4](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/round4-20261029/pytest-final.txt) |

最终静态检查已按指定命令执行，坑⑤、⑥、⑦a、⑦b及异常日志共 5/5 判定已修；脚本可达，没有跳过。来源：[static-w4r2](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/round2-20261028/static-w4r2.txt)。该静态结果不替代行为测试。

两种收集方式的 [节点对照](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/round2-20261028/collection-comparison.json)为 269 对 269、完全一致、无 tests 外节点；这是新增第⑤件测试之前的检查。全部修改完成后的 `collection-comparison-final.json` 再次核对为 **283 对 283、节点完全一致、无 tests 外节点**。

第一轮仓库实跑日志 `.runtime/w4-fixes-20261028/pytest-final.txt` 为 256 passed/117 subtests/exit 0。Yuki post 目录里的另一轮旧日志为 255 passed/1 failed，失败在 `test_w3_app.py` 的 30 秒冷建等待；第二轮指令明确冻结该 deadline，未改动它，也未覆盖该失败日志。最新第一轮验收告知与本轮独立回归分别记录，不掩盖旧失败。

[第⑥件完整性结果](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/round2-20261028/integrity-step6.json)：

- 原封存基线 raw 1081 文件、reviews 33 文件、sealed 9 文件，全部 SHA256 无不符。
- 第二轮保护基线 1884 文件全部未变；该时点实际目录计数为 raw 1086、reviews 36、design 549、reports 207。前两项与原封存基线的数量差异来自此前已有增量，不能把目录总数变化直接称本轮修改。
- 第一轮冻结文件及指定函数与 `cd66931` 相等，第二轮未重改坑⑤⑥⑦。
- 生产法规索引 44 文件、2,597,125,838 字节，检查文件名/大小/mtime 和 manifest SHA256 无变化；**不是对整个大索引逐字节重新哈希**，未重建生产索引。
- 凭据只经进程环境或隐藏输入，未引入凭据文件。**密钥扫描由 Yuki 负责，本轮 Codex 未执行，不能写“扫描 0 命中”。**

## 6. 官方 7 大功能最终完成度对照

此表反映当前阶段边界，不代表正式毕设已经全部完成。

| 官方核心功能 | 当前真实状态 | 仍缺或待实测 |
|---|---|---|
| ① OCR 扫描件识别 | 未实现；文字型 PDF/TXT/DOCX 可读，扫描件明确拒绝 | OCR 安装、真实扫描样本与识别验收 |
| ② 五场景合同类型识别 | 现有弱规则/来源类别；W3.1 有整份合同 DeepSeek 建议成功证据 | 正式五场景分类、路由与评价未完成；MiniMax 历史失败仍保留 |
| ③ 多 Agent 协作审查 | LangGraph 三 Specialist 的真实规则依赖流水线、报告与独立模型建议 | 不等于三个法律领域 LLM 并行协商；正式专家语义/质量评价仍有差距 |
| ④ 合同版本对比 | 文本与条款差异、三类变动和真实风险比较已有实现/测试 | 完整用户操作和已签真实修订合同代表集待实测 |
| ⑤ 数据可视化 | 五类真实作用域统计、分母/来源/不足样本有实现与测试 | 当前采用 HTML/CSS 展示，原生图表与折线展示差异；完整交互/长期真实记录待验 |
| ⑥ 免登录＋注册/个人库 | 双身份、密码哈希、JWT、显式认领、隔离读取/下载/归档有隔离接口测试 | 真库注册、重启恢复及完整浏览器业务操作待实测；密码恢复/邮箱验证未实现 |
| ⑦ 履约提醒与到期预警 | 人工可追溯日期、30/60/90、站内通知、Cron/手动及幂等已有实现/测试 | 真库无真实日期；实际长期调度与邮件通知未完成验收，邮件不宣称已实现 |

W3.1 的有效 DeepSeek 输出已由独立报告证明，不能因为历史 MiniMax 402/1008 就写“从未取得有效 LLM 输出”；也不能因此宣布 OCR 或正式分类路由完成。W3/W3.1 封存报告继续作为各自时点的证据，未改写。

## 7. UI 路线选型论证

沿用已完成最小原型后确定的 A 路线；第二轮不重新选路线，不修改 UI。评分为 1–5 分，官方符合性权重 3，其余各 1，是工程判断而非性能实验分数。

| 维度 | A 原生 Gradio 九页 | B 原生 HTML 九页＋Gradio 辅助 | C Gradio＋iframe |
|---|---:|---:|---:|
| 官方符合性 | 5 | 2 | 3 |
| 到手速度 | 3 | 5 | 3 |
| 稳定性 | 4 | 5 | 2 |
| 可维护性 | 4 | 4 | 2 |
| 已验证链路冲突 | 4 | 5 | 3 |
| 换路线代价 | 4 | 4 | 2 |
| 加权总分 | 34 | 29 | 21 |

A 使主要界面直接由 Gradio 组件构成，解释成本最低；B 的 DOM 复用较直接，但主要界面会脱离官方指定的 Gradio；C 增加嵌套与滚动故障面。评分细节、兼容旧测试与回退判断见 W4_plan，未用一页原型推算九页完成时间。

原型真实运行于 1440×1000 与 1280×900，两者侧栏 224px、顶部栏 76px、三卡同排，无横向溢出、无 iframe、未加载 data.js；采用已有真实审查结果而非快照。来源：[1440 截图](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/ui-prototype/04-gradio-1440x1000.png)、[1280 截图](D:/ZM/基于多Agent协作的合同合规审查系统/docs/reports/evidence/W4/ui-prototype/04-gradio-1280x900.png)。原三次验证失败和用户明确继续授权都留在原目录，未删除或改写。

答辩解释原话：“主要九页都是 Gradio 组件构成的独立页面，由 FastAPI 提供同源接口；依据已有 Open Design 稿复用了侧栏、网格和样式。实际用 Gradio 6.19.0 替代题目早期 4.x 版本，业务接口和权限统一在服务层；没有用 iframe 或静态快照冒充 Gradio 页面。”

第一轮 CPU 索引构建已移到独立 worker，父进程读取状态；受限 worker 的隔离小样本测试有真实子进程、CPU 控制、就绪转换与跨日复用证据。它和 Yuki 九页复验分别证明各自场景，不扩大成生产大快照跨日端到端结论；该项由 Yuki 后续复测。

## 8. 已知问题与 W5 待办

| 项目 | 当前边界与下一步 |
|---|---|
| 最终交付门禁 | 第四轮最终回归 323 passed / 160 subtests / exit 0；`--label w4r4 --stage static` 已 5/5 通过。完整业务人工验收仍待进行，不宣布 W4 整体验收完成 |
| 建库恢复 | 无 database 的 server URL 已模拟验证，现有真库幂等初始化已实测；未删真库，空库从零完整恢复待另行安全验收 |
| UI 与浏览器 | 第一轮九页已有 Yuki 复验；第二轮按指令冻结 UI，不跑九页探针。登录/筛选/导出/版本对比/真实义务录入等完整生产交互待实测；同一数据库合同归组下不同输入版本的历史比较链路亦待实测 |
| 跨日与冷启动 | 隔离小样本已证明集合指纹复用、worker 和响应性；生产大快照跨日复用由 Yuki 负责，本轮不拷贝或重建大索引 |
| 模型与 OCR | OCR、五场景分类/路由未完成；不使用新预算或重试历史 MiniMax |
| 提醒 | 真实到期日仍为空；不编日期，不把隔离阈值样本写进业务库；邮件尚未实现实发 |
| 安全和认证 | 所有权接口覆盖不等于完整安全审计；邮箱未验证、密码恢复/长期会话策略仍缺。数据库故障匿名兜底只有当前进程持有的所有权证据可用；注册身份在鉴权后遇到保存失败仍不进入 pending，相关恢复边界留待后续处理 |
| 性能指标 | 九页首屏改善不等于任意 5–20 页合同都低于 30 秒；同步审查 API 实测 P50 5.75s / P95及max 12.40s（LLM 关闭、mode=rule_based，三格式各两次共6/6均超过2秒，主要耗时在含输入处理与真实法规检索的规则阶段）；“小于2秒”不再是本架构的承诺指标，代表集准确性与人工金标准仍待验收。证据：[第三轮计时](evidence/W4/round3-20261029/api-latency.json) |
| 完整性与密钥 | 第⑥件哈希及第⑦件最终保护项/文档链接核对已通过（本轮证据目录 `final-check.json`）；密钥扫描已由 Yuki 于 2026-10-29 执行：1947 个文本文件、7 类凭据模式、0 真实凭据命中，证据 [secret-scan-w4r2.json](evidence/W4/round2-20261028/secret-scan-w4r2.json) |
| 正式交付 | 人工金标准、基线/消融、清洁环境复验、论文/PPT/视频与公开发布按后续批准范围安排。本轮未提前编写这些材料，也不 push |

本轮保留主人放入的两份未跟踪文件，不删除、不顺手提交；不改 Yuki 脚本或系统计划任务。官方截止为 2027-04-30，旧 W1–W5 周期仅作历史排期，不能当作已完成或正式论文截止。
