# W5 第一批执行报告

W14 引用说明：文中 W4 问题清单是当时未跟踪的本机材料，当前仓库无该文件。保留这一历史事实，不据此声称文件已入库；当前使用入口见 [交付运行手册](../交付运行手册.md)。
<!-- w14-retained-ref: docs/W4-问题清单-2026-10-28.md -->

> 本轮按①—⑧顺序执行：①②③⑤⑥⑦⑧已取得所需交付证据，④生产交互部分完成，缺口详见§3/§7；最终全量387 passed / 219 subtests / 0 failed。任务批次日期为北京时间 2026-10-29；起始提交为 `5bfaf21449f7bb7b1e77b4f019898860765c3ca5`。字体首提交为 `24558f4`，其余实现与本报告一并提交；主提交号见交付消息及 `git log -1 -- docs/reports/W5_round1_report.md`，未push。
>
> 执行依据：仓库根临时 `W5_instruction.md` 已按主人明确指令读完后删除；原件保留在 `D:\Yuki\projects\毕设-W5-Codex-开工指令-2026-10-29.md`。官方定版题目、原始总任务书及已验收报告的效力高于本批指令。本轮没有开展模型效果评测或消融实验，没有生成人工标签。

## 1. 八件事逐件状态、证据与实测数字

|序号|状态|已取得的结果与边界|主要证据|
|---|---|---|---|
|① 实验协议|做完|写清数据边界、候选家族、四路消融定义、分类/抽取/风险/检索指标、未知值、误差格式及复现清单；没有执行四路实验或填报效果数值。W2 manifest 为29组精确同文，其中18组跨 split，排除18行；保留目标实际为 test 13 / dev 5。|[协议](W5_experiment_protocol.md)、[阶段核验](evidence/W5/protocol_check.json)|
|② 金标准方案与工具|做完；人工标注未开始|原始60份模板边界补证实测989条、空模板0，与历史989差值0；去重后58份中文模板产生962段/804种精确原文。候选240条、覆盖55份模板，配额其他95/采购62/劳务37/销售33/租赁13；人工字段、难度与 split 全空。10项定向测试通过。|[方案](W5_gold_standard.md)、[CSV模板](W5_gold_standard_template.csv)、[240候选](W5_gold_standard_candidates.csv)、[边界证据](evidence/W5/clause_boundaries.json)、[抽样清单](evidence/W5/gold_sampling_manifest.json)、[工具核验](evidence/W5/gold_tools_checks.json)|
|③ 家族划分脚本与运行|做完；属于待人工校准的候选家族|输入9698行、9687种精确原文；候选家族9669个。train/dev/test 为6789/970/1939行，新划分跨 split 家族0，较旧视图移动4486行。9项定向测试通过；反向输入复算一致。|[脚本](../../scripts/w5_family_split.py)、[运行输出](evidence/W5/family_split_run.txt)、[清单](evidence/W5/family-v1/family_split_manifest.json)、[复现核验](evidence/W5/family_reproduction_check.json)、[单测输出](evidence/W5/family_unit_tests.txt)|
|④ 生产交互|部分做完|真实浏览器续测15项：13通过、2失败。仅新增1账户、1合同记录、2次公开模板规则审查、25条规则明细；所有旧业务行修改0、缺失0。版本比较与确认归档受到自动化选择器/遮挡失败影响，不能记为通过；真实履约事项及日期未提供，未创建履约记录。|[续测明细](evidence/W5/interaction_check_20261029_cache-fixed.json)、[原始失败保留](evidence/W5/interaction_check_20261029.json)、[生产范围核对](evidence/W5/production_scope_check.json)|
|⑤ 认证补齐|做完：最小可用范围；真实邮件未验收|邮箱验证与密码恢复采用有期限、单次、用途绑定的摘要令牌；15分钟 access + 最长30天 refresh 会话、旋转与重放撤销。经另行授权，真库仅显式新增3张认证表和迁移版本2，重复执行不新增表，旧业务行修改/缺失0。认证定向回归23 passed / 4 subtests passed。|[API实现](../../src/api/account.py)、[认证服务](../../src/auth/service.py)、[迁移脚本](../../scripts/migrate_w5_auth.py)、[SQL预览](evidence/W5/auth_v2_migration_plan.sql)、[真实迁移](evidence/W5/auth_v2_production_migration.json)、[测试记录](evidence/W5/auth-final.json)、[完整输出](evidence/W5/auth-final.txt)|
|⑥ 提醒链路|做完；生产真实事项及实际邮件未覆盖|修复窗口字符串传入整型持久化边界的问题；真实Repository隔离集成验证30/60/90/逾期、修订/归属/归档、幂等与分渠道预留；13项新增测试。连同既有领域与持久化测试共49 passed / 18 subtests passed，未发真实邮件、未写真库履约日期。|[实现](../../src/notify/service.py)、[真实Repository](../../src/persistence/repository.py)、[完整测试输出](evidence/W5/reminder-tests.txt)|
|⑦ 九页视觉|做完；范围例外与取舍见§5|最终新标签`20261029-w5-v2-label14`探针18/18，两尺寸各9页HTTP200、键盘九入口、208px侧栏、3组9个SVG、三字体实际加载、无横向溢出/iframe；556个可见文本采样字号最小14px，对比度全部通过；18张最终截图。字体3个文件合计33845500字节，连许可及清单为6文件；未重新下载。|[最终探针](evidence/W5/ui-visual/20261029-w5-v2-label14/probe.json)、[失败历史](evidence/W5/visual_probe_attempts.json)、[字体复制](evidence/W5/font_copy.json)、[字体最终索引字节](evidence/W5/font_manifest_final_index.json)|
|⑧ OCR依赖评估|做完；未安装/下载/推理|官方VL1.6与LayoutV3仓库资产合计2062481034字节，完整运行环境/峰值/安装时间未知；本机Python3.11.9、RTX2070 8192MiB/CC7.5有直接推理候选路线，但当前Paddle3.2.0低于要求3.2.1且共享环境15条依赖冲突，不能宣布可用；扫描件性能未覆盖。|[评估报告](W5_ocr_dependency.md)、[环境与官方来源证据](evidence/W5/ocr_assessment.json)|

**本轮授权边界。** 主人明确批准：按修正来源分布抽样并补缺失边界证据；仅新增一个验收账户、两次公开模板审查及显式认领，并允许对本轮新增合同测试软归档与导出；真实日期另行提供。认证 v2 的三表及版本2迁移已经另行获准并实际执行。字体公开白名单接线所需的API两行注册代码，以及视觉探针连续三次失败后的修正验证，也均另获主人明确批准。没有据此修改或删除旧业务记录。

**回归边界。** 起始验收基线为328 passed / 174 subtests。首轮全量为383 passed / 1 failed / 219 subtests，失败是隔离冷索引状态文件原子改名时Windows短暂拒绝访问，不能记为全绿。修复后最终全量为 **387 passed / 219 subtests passed / 0 failed**，即保留328项旧节点并新增59项，subtests比旧基线增加45。全量与最终视觉之后的[保护核验](evidence/W5/preservation_postregression.json)为1157个基线文件修改/缺失0、`:root`令牌相等、未遍历受保护索引；[旧测试保留核验](evidence/W5/retention_and_secret_check.json)确认原26份Python测试文件均未改。

## 2. 家族划分结果及与 W2 的只读比较

读取固定输入：`data/processed/ccl_train_no_leakage.jsonl`、`ccl_dev_no_leakage.jsonl`、`ccl_test_no_leakage.jsonl`、`ccl_split_manifest.json`。所有输出仅新增至 [family-v1](evidence/W5/family-v1/family_split_manifest.json)，没有重写旧 split。

原文 UTF-8 SHA256 用于精确同文；近似表示另行采用 NFKC、空白折叠，保留数字与标点。参数在运行前写入协议：种子20261029、字符3-gram、频次加权64位 SimHash、4个16位分桶、Hamming距离≤3、少于20字符仅做精确分组；连通分量形成候选家族。按7:1:2和最大余数行数目标，以家族为不可分割单位分配。参数没有经过人工语义校准，结果不代表已证明的语义同族；连通链与漏检仍须复核。

|实测项|结果|
|---|---:|
|输入行数|9698|
|精确原文种数|9687|
|同 split 内精确重复的额外行数|11|
|候选对比较次数|4473|
|通过阈值的近似边|18|
|候选家族数|9669|
|1行家族 / 2行家族 / 3行家族|9642 / 25 / 2|
|最大家族行数|3|
|旧 split 中跨集合候选家族|5|
|新 split 中跨集合候选家族|0|
|相较旧 split 移动行数|4486|

|维度|train|dev|test|合计|
|---|---:|---:|---:|---:|
|W2 no_leakage 视图行数|6776|976|1946|9698|
|本批新视图行数|6789|970|1939|9698|
|本批家族数|6760|970|1939|9669|
|本批各视图精确原文数|6778|970|1939|9687|

|旧 split → 新 split|train|dev|test|
|---|---:|---:|---:|
|旧 train|4727|686|1363|
|旧 dev|693|96|187|
|旧 test|1369|188|389|

W2 原始清单的29组精确重复与本批9698行中的11个额外精确重复不是同一分母。W2 跨 split 的18组已经从较低优先级视图排除18行；原始清单实际保留到 test 的13组、保留到 dev 的5组，不能写成18组全部保留 test。本批不改该清单；在当前视图上补同 split 重复与近似候选的分组。

[独立复现证据](evidence/W5/family_reproduction_check.json) 记录：反向输入重新计算的 families/pairs/assignments 均一致，9698行全部有分配，独立计算跨 split 家族0，来源和输出 SHA256 全匹配；复算耗时49.060903秒。正式人工语义家族验证尚未开展。本批没有训练、模型评测或准确率结论。

## 3. 生产交互实测表

实测使用既有 Chrome 的新匿名上下文与同源本地服务，业务动作通过真实 UI 控件完成；只读 GET 用于核对。没有保存密码、Cookie 或浏览器 storage，也未发外部请求。两次输入来自同一现有公开采购模板的 TXT/DOCX 载体，不推定存在已签署交易或真实修订关系。

第一次上传因操作脚本的 ReviewService 根目录与 Gradio 缓存根不一致而失败，实际新增审查0、用户0。[错误与修正](evidence/W5/interaction_initial_runtime_error.json) 已保留；仅修正运行配置，未改冻结的 UI 业务文件。[续测缓存核验](evidence/W5/ui_upload_cache_check_resume2.json) 证明上传缓存均在本轮受控服务根下。

下表对应续测，截图前缀为 `docs/reports/evidence/W5/interaction/cache-fixed/`，完整动作、实际返回及耗时见 [JSON](evidence/W5/interaction_check_20261029_cache-fixed.json)。

|动作|期望|实际|结论|截图|
|---|---|---|---|---|
|新匿名就绪|服务/数据库ready；新身份库为空|ready、匿名、可见合同0|通过|[01](evidence/W5/interaction/cache-fixed/01-ready-anonymous.png)|
|匿名上传TXT|只新增第1次审查|真实规则审查1次；LLM调用0；点击至结果8.761530秒|通过|[02](evidence/W5/interaction/cache-fixed/02-anonymous-txt.png)|
|注册唯一验收账户|成功但不自动认领|303、user、隐式认领false|通过|[03](evidence/W5/interaction/cache-fixed/03-register.png)|
|显式认领|只认领本轮匿名合同|勾选后认领1合同|通过|[04](evidence/W5/interaction/cache-fixed/04-explicit-claim.png)|
|登出|回匿名，已认领记录不可见|303、匿名、认领合同不可见|通过|[05](evidence/W5/interaction/cache-fixed/05-logout.png)|
|错误密码|拒绝且保持匿名|401、匿名|通过|[06](evidence/W5/interaction/cache-fixed/06-wrong-password.png)|
|正确登录|恢复同一个用户|303、同一user|通过|[07](evidence/W5/interaction/cache-fixed/07-login.png)|
|同组上传DOCX|仅第2次审查，归入本轮合同|第2次规则审查、同一contract；LLM调用0；点击至结果9.338061秒|通过|[08](evidence/W5/interaction/cache-fixed/08-grouped-docx.png)|
|标题/类型/日期筛选、详情|正负查询符合真实记录|标题、类型、起止日期均完成正负筛选；详情含2次审查|通过|[09](evidence/W5/interaction/cache-fixed/09-library-filters-detail.png)|
|未确认导出|拒绝，不给下载|UI明确拒绝；只读接口422|通过|[10](evidence/W5/interaction/cache-fixed/10-export-unconfirmed.png)|
|确认导出|实际下载且仅本轮合同|下载1785482字节JSON，含本合同两次审查；有SHA256|通过|[11](evidence/W5/interaction/cache-fixed/11-export-confirmed.png)|
|版本比较|选择两次真实审查并渲染结果|自动化下拉选项无法唯一匹配，比较按钮未完成触发；没有本轮渲染证据|失败：验证脚本失败，业务结果未确认|[12](evidence/W5/interaction/cache-fixed/12-version-comparison.png)|
|空日期/抽取/手动检查|不造日期，不造真实事项|默认日期空；抽取not_found；空范围手动检查；事项0/通知0|通过：仅空值边界，不代表真实履约闭环|[13](evidence/W5/interaction/cache-fixed/13-obligations-unknown.png)|
|未确认删除|拒绝且合同仍未归档|UI拒绝；archived_at_utc为null|通过|[14](evidence/W5/interaction/cache-fixed/14-delete-unconfirmed.png)|
|确认软归档|仅归档本轮合同|确认框被Gradio status-tracker遮挡，30秒超时；未完成勾选/删除按钮点击|失败：验证脚本失败，本轮合同未归档|[15](evidence/W5/interaction/cache-fixed/15-soft-archive.png)|

**统计为13通过、2失败、0未执行。** 真实履约录入及30/60/90天生产闭环不在这13个通过项中：主人回复真实日期另提供，目前没有真实事项、到期日和依据事实，故未制造履约记录或日期。旧第五轮的版本渲染实测不替代本轮失败证据；没有改用后台接口绕过 UI 后将失败记成通过。

[生产范围哈希核对](evidence/W5/production_scope_check.json) 相较操作前仅新增：users 1、contracts 1、reviews 2、review_findings 25；obligations/notifications/obligation_audits均0，旧行修改0、缺失0。新增合同为 `dd24d077-73c8-4286-a6ab-98b1a464ff1b`；两次review为 `4d520cd9-66a5-4911-b26f-aa652dbcb3ef`、`51f1e81b-bf2f-425b-9ad6-b6401f524c30`。本批没有改旧业务记录。

## 4. 认证与提醒实现、测试结果

### 4.1 认证的最小可用范围

[AuthService](../../src/auth/service.py) 保留既有注册/登录与 scrypt 加盐摘要。新认证状态、会话和令牌使用独立元数据的 `auth_user_state`、`auth_sessions`、`auth_tokens`，不会由既有 v1 启动流程自动创建。验证/重置令牌为随机不透明值，数据库仅保存 SHA256 摘要，限定用户、邮箱快照、凭据版本、用途、有效期和单次消费；只通过邮件接口交付，HTTP 响应、源码和证据不提供原始令牌。

|策略|本批实现|
|---|---|
|邮箱验证|24小时有效期、单次、用途/邮箱/凭据版本绑定；成功后标记当前邮箱，未投递成功不激活挑战|
|密码恢复|30分钟有效期；重置后增加凭据版本，撤销旧会话及其他挑战，要求重新登录|
|长期登录|15分钟 access JWT + 最长30天绝对期限 refresh；refresh逐次旋转，重放旧值撤销对应会话；退出撤销当前会话|
|浏览器存储|access/refresh均HttpOnly、SameSite=Lax；HTTPS下Secure；refresh Cookie仅`/api/auth`路径；不向JSON返回令牌|
|未迁移范围|完全未创建v2时保留既有8小时会话；验证、重置、刷新明确不可用；已有v2结构但校验异常时拒绝降级|
|账户维护|同源`/account/security`独立页；链接令牌放URL fragment，页面读取后清除fragment，不送入请求URL或服务访问日志|
|SMTP|仅读取专用环境变量；同时启用并批准发送才连接；未配置明确降级，测试使用内存或模拟传输，没有真实外部邮件|

真库迁移经主人单独批准后执行。[SQL预览](evidence/W5/auth_v2_migration_plan.sql) 与 [真实执行证据](evidence/W5/auth_v2_production_migration.json) 记录第一次新增3表及版本2；第二次幂等执行 `applied=false/created_tables=[]`；认证健康 `ready/enabled=true/schema_version=2`。迁移前后合同8、用户1、审查24、规则明细315、履约/通知/审计0保持一致，仅schema_migrations由1行增至2行；旧业务行修改或缺失列表为空。没有ALTER/DROP/DELETE。启用后无会话标识的旧JWT须重新登录。

已经执行的认证定向命令：

```powershell
.venv\Scripts\python.exe -B -m pytest tests/test_w5_auth_security.py tests/test_w5_account_api.py -q --tb=short
```

[实际输出](evidence/W5/auth-final.txt)：`23 passed, 4 subtests passed in 35.33s`，exit 0；外层测得耗时42.572174秒，两个计时口径分开记录。覆盖密码摘要/错误密码、未登录和跨用户边界、过期、刷新旋转与重放、退出撤销、验证与重置用途隔离/单次/过期/邮箱绑定、迁移幂等/结构漂移/校验异常拒绝降级、SMTP禁用/拒收/超时异常脱敏。独立只读复核另在SQLite验证12个认证边界均通过，未接触真库或真实SMTP。

残余安全范围：密码恢复申请对存在邮箱同步调用邮件接口，对未知邮箱直接返回；公开返回形状一致，但SMTP延迟仍可能产生账户存在性的时序信号。因此不宣称完全消除账户枚举；本批仅承诺本机最小可用链路。真实邮箱投递、收件箱到达与公网部署尚未验收。

### 4.2 提醒链路

修复根因是 `threshold_for()` 返回字符串 `"30"/"60"/"90"/"overdue"`，原持久化边界只接收整数；现在在服务边界转换为30/60/90，逾期单列用持久值-1。返回记录新增 `threshold_days` 解释“已逾期（持久值-1）”，不把-1描述成提前一天。分段通知窗口与仪表板的累计30/60/90窗口意义不同，累计数不可相加；未知日期不当作0天。

仅处理 `open`、`source_kind=manual`、有明确 `source_note`、有效完整日期的真实持久化事项；资料归属、修订号、合同未归档与非legacy身份在Repository再次核验。站内通知按义务/修订/阈值/渠道唯一键幂等。用户手动触发沿用当前Principal隔离范围；内部调度器每日09:00 Asia/Shanghai、启动补检，也调用同一服务，应用停止后不运行。

邮件通道复用专用SMTP环境变量，须启用且批准发送；未配置或配置无效时真实保留站内通知，并由返回的 `message/mail_status.reason` 在现有界面说明原因，没有修改冻结的UI业务文案。仅合同所属用户已验证的当前邮箱可以收邮件，匿名或未验证邮箱只保留站内提醒；不接收用户任意填写的收件地址。

邮件独立于站内通知预留，因此后来配置SMTP时不会因已有站内通知而漏掉邮件检查。预留状态 `pending` 在调用传输前持久化，成功仅记 `accepted_by_smtp`，不宣称收件箱到达；失败记 `failed_not_retried`。失败、网络结果不明或发送后记账中断均不自动重发，须人工对账，避免重复投递；因此本批提供的是单键最多一次尝试，不能宣称跨SMTP与数据库的恰好一次投递。

已执行：

```powershell
.venv\Scripts\python.exe -B -m pytest tests/test_w5_reminders.py tests/test_w4_domain.py tests/test_w4_persistence.py -q --tb=short
```

[完整输出](evidence/W5/reminder-tests.txt) 为 `49 passed, 18 subtests passed in 11.47s`，exit 0，其中13项新增测试使用真实Repository与隔离SQLite，不是只用FakeRepository；覆盖边界、逾期、修订、归属与归档、无依据拒绝、未配置降级、两渠道幂等、后配置SMTP、未验证/匿名邮箱禁止、失败/异常不自动重试及中断记账。SMTP仅用内存/模拟传输；进程内 `NO_PROXY=*` 绕过本机异常代理变量，没有修改系统或仓库代理配置。第④件的空范围检查仍只证明空值路径；主人尚未提供真实事项和日期，本轮没有在生产制造履约事实。

## 5. 视觉增量十二项、截图、对比度与回归

产品保持Gradio 6.19.0原生组件及九页路由，视觉在 `src/ui/layout.py` 的SHELL_CSS与 `sidebar_html()` 落地；没有使用iframe或静态data.js作为业务数据源。字体公开路由需要在 `src/api/workspace.py` 增加两行注册接线，这一“只改layout.py”之外的最小例外已经主人单独明确批准。路由只允许三个固定字体文件，未知文件404，私有Gradio文件通道继续403；[隔离路由原型测试](evidence/W5/font-route-prototype.json) 为1 passed / 8 subtests passed。

|清单项|状态|实现及实测|
|---|---|---|
|1 侧栏浅底与细分隔线|已落地|白色背景，右侧`1px solid var(--line)`；实际背景rgb(255,255,255)|
|2 208px侧栏宽度|已落地|两个尺寸各九页均测得sidebar_width=208|
|3 品牌区深色文字|已落地|品牌字使用ink、说明使用muted，浅底描边使用line|
|4 主蓝选中、浅色hover|已落地|选中深蓝字/左边线/浅蓝底；hover为surface-subtle；选中文字对比度8.909074|
|5 底部说明与分隔线|已落地|muted文字、line分隔线，底部说明对白底对比度7.577664|
|6 删除数字编号|已落地|产品DOM每页nav_index_count=0；既有静态V1样式保留，不拿静态快照当产品DOM|
|7 三组导航|已落地|工作台/审查与证据/分析与履约；每页group_count=3、nav_count=9，九路由保持|
|8 九个20px内联SVG|已落地|每页svg_count=9；20×20、1.75描边、currentColor、fill=none、aria-hidden=true，保留可读链接文字|
|9 导航行高44px|已落地|每页九行实测44px；逐页Tab走遍九入口，深蓝3px焦点环可见|
|10 本地字体保真接线|已落地|复制既有3字体＋2份OFL＋manifest共6文件，字体合计33845500字节；三font-face实际loaded|
|11 系统栈备选方案|不采用|主人已批准本地字体进版本库；系统字体栈仍作缺失回退，不以回退冒充思源/Inter已加载|
|12 静态原型/产品口径说明|已落地|[设计README](../design/README.md)区分静态V1交付快照与产品V2；九份静态HTML字节受保护未改|

### 5.1 字体来源、字节核验与取舍

[复制证据](evidence/W5/font_copy.json) 记录：InterVariable.woff2为352240字节，SourceHanSansSC-Regular.otf为16529832字节，Bold为16963428字节；三字体合计33845500字节。加两份OFL许可与manifest实际为6文件，不照抄任务书“2个字体/5文件”的笔误。来源是既有 `.runtime/visual-v2-fonts/`，未联网重新下载、未安装系统字体。`@font-face`的家族名、格式、400/700及Inter100–900字重匹配，采用font-display:swap；数字使用tnum。

字体单独首提交为 `24558f4`。不能说该次Git字节核验全绿：[首次证据](evidence/W5/font_git_bytes.json) 显示manifest被Git从6393字节CRLF归一成6230字节；添加 `.gitattributes` 的`fonts/* -text`后，[第一次索引核对](evidence/W5/font_git_bytes_after_attributes.json) 仍不相等。再显式renormalize，[最终索引证据](evidence/W5/font_manifest_final_index.json) 为6393字节、SHA256 `a1e2d08c5af7b4c69d442b477e8b6d9cef82e9ba16940d3f2a647d4a97c7c795`，与锁定来源一致；没有重写既有提交历史。

优先采用33.8MB本地字体的取舍是与交付视觉保持可复现的中文排版，同时保留OFL许可与来源锁定。旧方案“比系统栈慢约0.6秒、三档逐像素一致”属于此前预研记录，本轮没有重跑成对系统栈对照，因此不当作本轮性能结果。最终[新标签探针](evidence/W5/ui-visual/20261029-w5-v2-label14/probe.json) 记录额外等待`document.fonts.ready`为0.754200—2.158431秒、中位1.426902秒；定义是页面真实结果就绪之后的字体等待，不是完整冷字体开销或相对系统栈的差值。旧[阶段汇总](evidence/W5/visual_summary.json) 的0.896313—1.723302秒保留历史，不混作最终轮数字。

### 5.2 截图、布局与可访问性证据

最终[新标签探针](evidence/W5/ui-visual/20261029-w5-v2-label14/probe.json) 为18/18：1280×900与1440×1000各九页全部HTTP200，三组九入口、九SVG、三font-face loaded、逐页键盘九入口通过、无横向溢出、无iframe、无pageerror。探针使用新的匿名上下文；页面空结果如实为空，不为截图制造业务数据。1280下上传/阅读网格为700px＋300px，1440为844px＋300px，均保留24px间距；1360媒体规则只调padding，不再改成单列。

以下18张为`20261029-w5-v2-label14`最终验收截图；此前run3的4张、approved-run4与旧final各18张继续保留，不覆盖失败或中间证据。

|页面|1280×900|1440×1000|
|---|---|---|
|首页/仪表板|[1280-01](evidence/W5/ui-visual/20261029-w5-v2-label14/1280-01-dashboard.png)|[1440-01](evidence/W5/ui-visual/20261029-w5-v2-label14/1440-01-dashboard.png)|
|上传审查|[1280-02](evidence/W5/ui-visual/20261029-w5-v2-label14/1280-02-upload.png)|[1440-02](evidence/W5/ui-visual/20261029-w5-v2-label14/1440-02-upload.png)|
|实时审查|[1280-03](evidence/W5/ui-visual/20261029-w5-v2-label14/1280-03-review.png)|[1440-03](evidence/W5/ui-visual/20261029-w5-v2-label14/1440-03-review.png)|
|协作审查|[1280-04](evidence/W5/ui-visual/20261029-w5-v2-label14/1280-04-collaboration.png)|[1440-04](evidence/W5/ui-visual/20261029-w5-v2-label14/1440-04-collaboration.png)|
|合规报告|[1280-05](evidence/W5/ui-visual/20261029-w5-v2-label14/1280-05-report.png)|[1440-05](evidence/W5/ui-visual/20261029-w5-v2-label14/1440-05-report.png)|
|版本对比|[1280-06](evidence/W5/ui-visual/20261029-w5-v2-label14/1280-06-version-diff.png)|[1440-06](evidence/W5/ui-visual/20261029-w5-v2-label14/1440-06-version-diff.png)|
|数据可视化|[1280-07](evidence/W5/ui-visual/20261029-w5-v2-label14/1280-07-analytics.png)|[1440-07](evidence/W5/ui-visual/20261029-w5-v2-label14/1440-07-analytics.png)|
|登录/资料库|[1280-08](evidence/W5/ui-visual/20261029-w5-v2-label14/1280-08-auth-library.png)|[1440-08](evidence/W5/ui-visual/20261029-w5-v2-label14/1440-08-auth-library.png)|
|履约提醒|[1280-09](evidence/W5/ui-visual/20261029-w5-v2-label14/1280-09-obligation.png)|[1440-09](evidence/W5/ui-visual/20261029-w5-v2-label14/1440-09-obligation.png)|

[最终探针](evidence/W5/ui-visual/20261029-w5-v2-label14/probe.json) 为556个可见文本采样，包含启用的按钮：正文/辅助最小4.758843:1，大字最小17.062934:1，全部满足各自4.5:1/3:1门槛，采样字号最小14px；这是实际可见文本采样，不是完整WCAG认证。发现Gradio原主按钮白字配#3B82F6不达正文AA后，仅在允许的产品CSS层补 `.primary` 深蓝和 `.stop` 深红覆盖，分别实测10.357982:1、6.470045:1。复核还发现原生上传辅助标签12px，在同一CSS层统一设label最小14px，再增加探针字号断言并重新取得上述18张；没有改冻结的`:root`颜色令牌或业务组件。

探针失败历史按原样保留：[attempts](evidence/W5/visual_probe_attempts.json) 记录第一次监听未就绪连接拒绝、第二次探针JS字体选择器引号错误、第三次networkidle等待被页面定时器拖住，第三次留下4张截图。遵照连续三次失败停机条件提问后，主人明确回复“继续修正探针并验证”，才改为等待监听、DOMContentLoaded与明确结果状态；之后 `20261029-w5-v2-approved-run4`、旧final与最终label14完整证据均保留，不删失败证据。

### 5.3 回归失败、根因修复与保护核验

首轮[完整回归](evidence/W5/full-regression.json) exit 1，`1 failed, 383 passed, 219 subtests passed in 278.39s`：原有 `tests/test_w3_app.py::AppIntegrationTests::test_cold_real_index_review_and_fresh_service_read` 在隔离`.runtime/tests`中写索引准备状态时，原子替换`.tmp→.json`遭Windows `WinError 5`短暂拒绝访问。没有放宽120秒deadline或跳过原测试。

修复限于 [index_worker.publish](../../src/services/index_worker.py)：仍保留原子替换，仅对PermissionError进行有界重试，累计等待最多0.63秒，永久失败继续抛错；不降级为部分写入或忽略错误。[定向实际输出](evidence/W5/index-publication-tests.txt) 为 `5 passed in 42.55s`，含原冷索引测试与新增发布行为测试。随后重新运行完整套件，[最终原始输出](evidence/W5/full-regression-final.txt)为 **`387 passed, 219 subtests passed in 386.87s`**，exit 0；[进程包装记录](evidence/W5/full-regression-final.json)耗时397.879543秒。保留328个旧测试节点和174个旧subtests，新增59项测试与45个subtests；没有修改旧测试文件或放宽deadline。

[全量及最终视觉后的保护核验](evidence/W5/preservation_postregression.json)为1157个既有基线文件修改/缺失0，`:root`令牌哈希相等，未遍历受保护索引。冻结的两份UI业务文件、原120秒测试、既有raw/processed/split/审查记录与静态HTML均按基线保护；根目录临时指令删除属于主人明确授权例外。[最终真库范围比对](evidence/W5/production_scope_final.json)再次确认旧行修改0、缺失0，新增仅1合同/1账户/2审查/25明细及版本2迁移记录，没有真实履约或通知记录。

[模式扫描](evidence/W5/retention_and_secret_check.json)命中一份原有测试文件，人工核对为原有HTTP402脱敏测试的虚构值及对应断言，[复核记录](evidence/W5/secret_check_adjudication.json)确认该文件与基线一致，新交付未发现实际凭据；这不是穷尽式安全审计，报告未输出命中值。

## 6. OCR依赖评估结论与降级口径

[完整评估](W5_ocr_dependency.md) 与 [原始命令/官方元数据](evidence/W5/ocr_assessment.json) 已完成。结论是**当前环境尚不能宣布PaddleOCR-VL可用，但不能认定绝对装不上**；有本机直接推理候选路线，下一步需要获准后在隔离环境验证完整管线。本轮安装包数、权重下载字节数与推理次数均为0。

|问题|本轮可核实的结论|
|---|---|
|权重来源与规模|官方PaddlePaddle/PaddleOCR-VL-1.6与PP-DocLayoutV3锁定revision的仓库资产合计2062481034字节（约2.06GB），包含说明和配置；主权重分别1917255968与130806572字节；不是完整安装体积|
|Python与系统|Windows11、Python3.11.9/x64有官方支持路线；现有CPU Paddle3.2.0低于要求≥3.2.1，未安装GPU Paddle；.venv继承系统包，pip check退出1并列15条冲突|
|GPU与RAM|RTX2070，CC7.5，总显存8192MiB、采样时空闲5127MiB；系统RAM总17047195648字节。直接推理存在CC≥7.0路径，但完整管线显存/RAM峰值和本机最低安全余量未测，不承诺不会OOM|
|后端限制|vLLM/SGLang/FastDeploy不支持原生Windows，其加速路线要求或推荐CC≥8.0；不能直接套用这些服务端部署方案作为本机交付|
|离线包|有官方本地模型目录/离线镜像路线；须包含所有启用模型与依赖，固定版本和校验和，避免首次运行自动联网。Paddle管线官方镜像约10GB，vLLM约15GB、FastDeploy约45GB，均为官方近似声明而非本机下载实测|
|磁盘与时间|D盘采样空闲449182814208字节；完整依赖闭包、展开、缓存、副本及输出仍未知。未下载、未测有效带宽，完整安装耗时未知；只能给字节/带宽＋安装/展开/验证的计算口径|
|质量与扫描性能|没有加载模型或实际扫描输入；OCR延迟、识别质量、峰值资源及扫描件引发的审查效果均未知/未覆盖|

来源为官方PaddleOCR/PaddlePaddle文档、官方PaddleX配置与官方Hugging Face JSON元数据，详见评估报告逐项链接。本轮三个模型元数据首查成功，稍后刷新遇到TLS握手超时，证据明确保存的是本轮首查值而非伪造刷新成功；Context7查询额度用尽后改用官方来源，没有申请新key。

W5b当前继续分别报告已有TXT、DOCX和有文本层PDF的文本提取/审查范围；有文本层PDF不能当作扫描件OCR。纯图像PDF、扫描图像、旋转/模糊/盖章等输入的扫描件性能层统一写 **未覆盖**，不填0，不复用文本PDF数值，不拿人工转录冒充自动OCR结果。后续若获授权原型仍失败，保留命令、版本、原因并维持上述边界；本轮不安装、不下载，不修改共享环境。

## 7. 未完成项与真实原因

1. **真实履约生产闭环未执行。** 主人只批准限定新增并表示真实日期另提供，目前缺真实事项、到期日和原文依据；本批没有编日期或制造履约事实。
2. **本轮版本对比UI验证失败。** 自动化定位下拉选项不唯一，未完成比较触发与渲染核验；旧轮证据不替代本轮。
3. **本轮确认软归档UI验证失败。** Gradio状态遮挡导致确认勾选超时，未点击归档；新增合同仍未归档。没有改用API绕过后记为通过。

以上三项构成第④件“部分做完”的实际缺口。提醒服务、视觉实现、OCR依赖评估与最终全量回归均已另有本轮证据，不能继续写成笼统“待优化”。

**本轮交付范围限制：** 实际SMTP投递未获配置并验收，当前只能证明签发/校验和模拟传输；人工金标准尚待双人标注及仲裁，候选标签全空；OCR只评估不安装，扫描性能未覆盖。这些不应伪装成已经完成的生产/人工/性能结果，也不属于要求本轮擅自扩做的任务。

## 8. 已知问题与 W5 下一批待办

- 最终全量387 passed / 219 subtests / 0 failed，最终新标签视觉18/18，1157份保护文件及令牌复核完成。本报告与实现一并提交，禁止push；`docs/W4-问题清单-2026-10-28.md`保持未跟踪。
- 待主人提供可核验的履约事实后，按授权范围完成生产非空事项、来源说明及提醒闭环；不要把夹具日期搬进真库。
- 修正浏览器比较选择器及归档遮挡等待策略，在受控范围补测失败项；失败历史保留，不修改已取得的原始证据。
- 240条候选需双人独立标注与仲裁，风险目标只用高/中/低/未判定；CCL0–4、规则80/50/20分别保留来源意义，不能混充人工标签。
- 9669个家族为未校准的SimHash候选，需检查近似边、最大连通分量、语义误并/漏并及模板级隔离后再冻结正式实验split。当前4486行移动是重分配事实，不能据此宣称泛化效果提升。
- 验证/重置链路存在同步投递时序枚举残余风险；后续采用后台投递或统一响应时序并再次复核。真实SMTP、收件成功和公网部署安全均未被本批模拟测试证明。
- OCR存在本机直接推理候选路线，但当前环境版本/隔离与依赖冲突须先解决；安装、下载与独立完整管线原型须另获主人批准。之前继续保留扫描件“未覆盖”及文字载体回退口径，不伪造扫描件耗时或准确率。

主提交号由交付消息提供，可用本报告路径追溯对应提交；上述结果以链接到的本轮原始证据为准。验收服务已关闭，生产交互缺口继续如实保留。
