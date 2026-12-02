# W3.1 本机启动与复现

## 启动与界面

在项目根目录运行：

```bat
cmd /d /c .\start.bat
```

打开 <http://127.0.0.1:17860>，一个 FastAPI 进程挂载当前工作台的多个 Gradio 页面。以下是审查主流程，其他功能从侧栏进入：

1. “上传审查”：选择 TXT、DOCX 或文字型 PDF，选择自动或仅离线规则模式，点击“解析并开始审查”。进度来自实际阶段回调，没有倒计时或伪进度。
2. “合规报告”：审查完成后点击结果卡片的“查看本次合规报告”，显示条款级规则结果、实际信号计数、独立 LLM 建议和用量、完整 Markdown 与真实报告文件下载。不会自动切换页面。

3. “协作审查”：核对本次三个 Specialist 的真实状态、返回值及实际 events，图后 LLM 独立显示。

默认未配置可用且已授权的 LLM 时执行真实离线规则，明确展示模式与降级原因，不调用 W1 stub 冒充审查。
规则未命中/未判定不表示合同安全；法规结果只为待核对候选，模型意见标记为建议、待人工确认。

本机 Windows 的排除范围 `7774..7873` 包含 7860，故默认使用 17860；没有更改系统排除范围。
[port_exclusion.txt](reports/evidence/W3/port_exclusion.txt)保存实际输出。
可在当前启动进程设置 `CONTRACT_REVIEW_PORT`，范围为 1024–65535；端口不可用时不结束占用它的其他进程。
默认只绑定 `127.0.0.1`，不开放 Gradio 分享链接；需要被外部访问时用 `CONTRACT_REVIEW_HOST` 显式改成 `0.0.0.0`，脚本会打印警告。

## 环境变量总表

所有配置都只从进程环境读取，代码里不加载 `.env` 文件。`start.bat` 会读项目根目录的 `.env`
（已存在的同名环境变量优先，`.env` 只补空缺），模板见根目录 `env.example`，复制成 `.env` 再填。
`.env` 已被 `.gitignore` 忽略，真实密码和密钥不进版本库。

**全部留空也能启动**：此时只有匿名审查可用，注册/登录/个人库/履约提醒/统计会明确返回 503，
而不是静默降级或假装成功。`start.bat` 启动前跑 `scripts/preflight_env.py`，把缺什么、哪条功能不可用
用中文讲清楚；它只是提示，不阻止启动。

### 服务与监听

|变量|默认|说明|
|---|---|---|
|`CONTRACT_REVIEW_PORT`|`17860`|1024–65535；不结束占用该端口的其他进程|
|`CONTRACT_REVIEW_HOST`|`127.0.0.1`|只接受 `127.0.0.1` / `localhost` / `0.0.0.0` / `::`|

### 数据库（MySQL 8.0+）

二选一：完整给 `CONTRACT_REVIEW_DB_*`，或者给一个 `CONTRACT_REVIEW_DATABASE_URL`。
代码硬校验：只允许 `mysql+pymysql`、库名必须是 `contract_review`、host 只能是 `127.0.0.1` 或 `localhost`
（`src/persistence/database.py:40-45`）。

|变量|默认|说明|
|---|---|---|
|`CONTRACT_REVIEW_DB_HOST`|`127.0.0.1`|只允许本机|
|`CONTRACT_REVIEW_DB_PORT`|`3306`||
|`CONTRACT_REVIEW_DB_USER`|`root`||
|`CONTRACT_REVIEW_DB_NAME`|`contract_review`|写死必须是这个库名|
|`CONTRACT_REVIEW_DB_PASSWORD`|无|**必须显式设置**，空密码也要给|
|`CONTRACT_REVIEW_DATABASE_URL`|无|完整 URL，给了它就不用上面五项|

只要设置了任意一个 `CONTRACT_REVIEW_DB_*` 却没给 `PASSWORD`，启动会报
`503 database_configuration`（「分段数据库配置缺少 CONTRACT_REVIEW_DB_PASSWORD；空密码也须显式设置。」），
不会静默退回无库模式。

注意 cmd 无法把变量设成空字符串：真的用空密码时请改用 `CONTRACT_REVIEW_DATABASE_URL=mysql+pymysql://root:@127.0.0.1:3306/contract_review`，
或者在 `.env` 里写 `CONTRACT_REVIEW_DB_PASSWORD=` 时接受 preflight 的提示（`Database.from_environment` 仍会拒）。

### JWT 密钥（功能⑥ 的硬门槛）

|变量|默认|说明|
|---|---|---|
|`CONTRACT_REVIEW_JWT_SECRET`|无|**必须 ≥ 32 字节**|

不足 32 字节时 `src/auth/service.py:68-70` 直接抛 `StoreError(503, "authentication_unconfigured", ...)`，
注册、登录、个人库、履约提醒、统计整条链路不可用，只剩匿名审查。
生成：`python -c "import secrets;print(secrets.token_urlsafe(48))"`。换密钥会让所有现有登录态失效。

`CONTRACT_REVIEW_JWT_EPHEMERAL` **服务端不读**，只有 `scripts/` 下的验收脚本自己设置它。

### OCR（可选，默认关）

|变量|默认|说明|
|---|---|---|
|`CONTRACT_REVIEW_OCR_ENABLED`|`0`|只有 `1` 才启用；有文字层的 PDF 永远直抽，不走 OCR|
|`CONTRACT_REVIEW_OCR_MODEL_ROOT`|`.runtime/ocr-models`|模型目录|
|`CONTRACT_REVIEW_OCR_EXTRA_LIBS`|`.runtime/ocr-extras`|额外库目录|
|`CONTRACT_REVIEW_OCR_CPU_THREADS`|`8`|实测 8 线程比 4 线程快|
|`CONTRACT_REVIEW_OCR_PAGE_TIMEOUT`|`120`|单页识别超时（秒）|
|`CONTRACT_REVIEW_OCR_STARTUP_TIMEOUT`|`180`|启动预算（秒）；表格模型与基础模型**共用**这一个预算|

### 邮件提醒（可选，默认关）

|变量|默认|说明|
|---|---|---|
|`CONTRACT_REVIEW_SMTP_ENABLED`|`0`|必须与 `APPROVED` **同时**为 `1` 才真发信|
|`CONTRACT_REVIEW_SMTP_APPROVED`|`0`||
|`CONTRACT_REVIEW_SMTP_HOST`|空||
|`CONTRACT_REVIEW_SMTP_PORT`|`587`||
|`CONTRACT_REVIEW_SMTP_FROM`|空|发件人|
|`CONTRACT_REVIEW_SMTP_USERNAME`|空|也接受 `..._USER`|
|`CONTRACT_REVIEW_SMTP_PASSWORD`|空||
|`CONTRACT_REVIEW_SMTP_SECURITY`|`starttls`|`starttls` / `ssl` / `none`|
|`CONTRACT_REVIEW_SMTP_TIMEOUT_SECONDS`|`5`||

## 索引准备与输入边界

启动后单任务后台准备当日法规索引，页面刷新“准备中/已就绪/失败”；首次缺失可自建，不要求用户先跑 CLI。
未就绪时 API 返回 503，界面给出具体原因。日期变化、法规文件或索引变化会重新准备，旧快照不能冒充当日依据。
只运行单 worker，不同时启动多个进程写同一索引。

2026-10-22 跨日真正冷建记录为 23,039 条、准备耗时 643.395877 秒。
当时同时运行回归测试，这是实际并发负载下的结果，不是无其他负载的性能基准。冷建期间真实文件 POST 返回 503，实测 0.010982 秒，没有偷偷排入审查。
冷建时间单列，不包含在每份合同的上传审查耗时中；首次安装到出报告全流程没有 30 秒保证。

输入限制如下：

| 限制 | 上限或处理 |
| --- | --- |
| TXT / DOCX / 文字型 PDF 原文件 | 5 MiB |
| DOCX 解压后合计体积 | 30 MiB |
| PDF 页数 | 100 页 |
| 解析文字 | 60,000 字符 |
| 结构分段预检 | 150 段 |
| 扫描 PDF 无文字 | 明确要求文字版，不声称已 OCR |
| PDF 部分页缺文字 | 醒目标注输入完整性边界，不能当作全文已审 |

文件真实格式、空内容、损坏和超限均明确拒绝。忙碌时拒绝并发审查。
DeepSeek完整模式按入口30秒目标减已用时间和2秒后处理预留取得预算，最多24秒；不足1秒不发送，连接最多5秒且受同一整体预算约束，发送后超时明确降级。旧Qwen/MiniMax保留19秒门禁和8秒上限。端到端仍实测，不承诺任意合同都小于30秒。

索引就绪后的真实浏览器验证：TXT 4.3188 秒、DOCX 6.28669 秒、文字 PDF 25.862491 秒（点击到报告）；
下载报告 SHA256 与实际落盘文件一致。详见 [browser-final/results.json](reports/evidence/W3/browser-final/results.json)。

## 本地业务接口

| 接口 | 用途 |
| --- | --- |
| `GET /api/health` | 实际准备状态、快照日期与模式说明 |
| `POST /api/review` | multipart 字段 `file`，可选表单 `mode=auto` 或 `rule_based`，返回实际审查 |
| `GET /api/review/{review_id}` | 查询已知 UUID 的落盘结果，重启后可复查 |
| `GET /api/review/{review_id}/report` | 下载实际 Markdown 报告 |

错误包括 415 格式不支持、413 超限、422 空文件或解析失败、503 索引未就绪、429 正忙、404 未知结果。
上传和结果保存到项目 `data/reviews/<UUID>/`，不是个人合同库；没有历史列表、登录或跨用户权限体系。

以下为可选的本机接口核验；界面完成上传不需要碰命令行：

```powershell
curl.exe -F "file=@data/raw/chinese_contracts/beijing-market-contracts/texts/t20221017_2837494.txt" -F "mode=rule_based" http://127.0.0.1:17860/api/review
```

## 环境准备与限制

项目 `.venv` 使用 Python 3.11.9，继承 `C:\Program Files\Python311` 的现有 Gradio 6.19.0、LangGraph 1.2.16 等包及解释器可见的用户 site 依赖。
它依赖原 Python 安装，并非干净环境或独立便携包。历史 `pip check` 共享依赖冲突不能当作已全部修复。

W3 只在项目 `.venv` 补齐 Starlette 1.0.1，满足 Gradio 当前最低版本要求；没有全局升级，没有降级 Gradio。
W3.1 回归实跑 `189 tests / OK`，含原180项，测试内部耗时71.731秒。
见 [all_tests_w3.1.txt](reports/evidence/W3.1/all_tests_w3.1.txt)。模型成功另有真实响应和浏览器证据，不能用测试夹具替代。
原有 W2 规则模块、字段与 CLI 保留。

不要额外设置 `PYTHONNOUSERSITE=1`：现有 Gradio 的 Brotli 包需要正常用户 site 搜索路径。
W1 首次错误保存在 `docs/reports/evidence/start_attempt1.log`，不是当前启动失败。

首次配置或重建依赖时，使用已有的 64 位 Python 3.11。需要审查扫描件时加 `--with-ocr`。

```powershell
& 'C:\Program Files\Python311\python.exe' -B scripts/bootstrap.py
# 需要扫描件结构 OCR 时，执行下面这一种安装方式
& 'C:\Program Files\Python311\python.exe' -B scripts/bootstrap.py --with-ocr
```

脚本在 `.runtime/venv` 创建独立环境，安装项目清单并实跑 `pip check`。首次安装需访问官方 PyPI，过程记录在 `.runtime/bootstrap.log`。一键启动优先使用验证通过的独立环境。已有 `.venv` 仍可作启动回退；回退路径沿用原有可选 conda 激活。两种路径均使用自己的项目解释器。

在项目根目录运行只读自检。

```bat
cmd /d /c .\start.bat --check
```

此入口使用与启动脚本相同的环境变量优先级。检查 MySQL、业务表、认证 v2、JWT、监听地址、编排与法规源文件。启用 OCR 后还检查结构 OCR SDK 和各模型文件。网页可访问后，仍需分别查看法规索引和表格 OCR 的就绪状态。可选的第十页复核台账缺件时，该页提示处理办法，其余页面仍可用。

临时文件和 pip/Gradio/Hugging Face 缓存均进入项目 `.runtime`，关闭字节码、Gradio 统计与 LangSmith tracing。
脚本只修改当前进程环境，不改系统配置。

Gradio 固定 6.19.0，主题与 CSS 放 `mount_gradio_app()` 或 `launch()`，不照搬 4.x 的 `Blocks` 参数。
三Tab用 File、只读 Dataframe、Markdown 与折叠 JSON；风险分布是实际计数表。
登录、个人合同库、履约提醒、版本与统计已在 W4–W5 实现，见上文环境变量总表的数据库与 JWT 两节。
OCR 已实现但默认关闭；大型模型权重不进版本库，需预置到 `CONTRACT_REVIEW_OCR_MODEL_ROOT`。

### 履约维护与恢复

在「合同履约提醒」的「维护履约事项」中，选择本人或当前匿名会话的待履约事项，再更正日期、标记完成或取消。更正必须填写日期依据。事项变化进入既有审计记录，旧通知在页面标为历史。完成和取消后的事项不再进入新提醒。首页分别展示到期合同数和到期事项数。

备份日常使用的 MySQL 库时，可用 `mysqldump --single-transaction --no-tablespaces --databases contract_review`，通过本机密码提示认证，并用 `--result-file` 指定受限目录中的新文件。恢复演练使用独立 MySQL 进程、新数据目录和回环端口。在 Windows 可用 `mysql.exe --default-character-set=utf8mb4 --binary-mode=1` 读取 SQL 文件作为标准输入。恢复后检查账户、合同与审查、履约状态和站内通知，并在应用启动后核对 `/api/health` 的 `scheduler.last_run`。应用每日 09:00 在运行中检查，到期窗口在启动后补检。

## 规则编排与回放

默认 `CONTRACT_REVIEW_AGENT_ORCHESTRATION=sequential`。在启动环境中设置 `CONTRACT_REVIEW_AGENT_ORCHESTRATION=parallel` 后，Supervisor 在同一超步派发场景识别和条款抽取，合规节点等待两路完成，再依次汇聚并生成报告。规则、索引口径和原有失败处理在两种模式共用。该编排采用 [LangGraph 的超步与汇聚机制](https://docs.langchain.com/oss/python/langgraph/graph-api#super-steps)。

```powershell
.venv\Scripts\python.exe -B -m src.agents.supervisor --mode rule_based --orchestration parallel --graph
.venv\Scripts\python.exe -B scripts/replay_review.py --review data/reviews/<审查标识>/result.json --out .runtime/replay.json
```

回放使用存档的正文、合同来源类型、审查日期和编排。旧存档没有编排字段时按顺序执行。并行轨迹逐项记录节点返回，两个分支使用同一个汇聚前快照。比较存档时应提供对应法规快照，复制快照会改变报告中记录的绝对目录。

## 可选 LLM 与真实补测

W16 只读体检：`.venv/Scripts/python.exe -B scripts/w16_llm_preflight.py`。检查当前进程的提供商、官方接口／模型组合、key变量名是否存在、预算／次数、独立账本位置与授权状态；不加载 `.env`，不读取key值、不联网、不写账本、不改开关。变量名存在也不代表凭据有效；本命令不会授予调用权限。

报告页“模型建议”提供独立呈现位，当前关闭时显示“未启用（作者未开启）”。已保存的有效建议显示复核意见、精确原文证据和待人工确认标记；偏移可核验时才能跳回原文高亮。“已采纳／不采纳”仅记录在当前浏览器会话，未写业务库，不能算完成人工复核或形成金标准。W16只用合成夹具验证这些交互，没有启用模型。

默认 DeepSeek，Qwen 与 MiniMax 显式选择保留，不自动换 provider、协议或重试。只查专用 `CONTRACT_REVIEW_LLM_*` 配置，不读取旧 OPENAI/DASHSCOPE key。
DeepSeek发送完整正文和全部完整条款，每条最多3个300字符候选上下文；使用非思考JSON模式、temperature=0、max_tokens=1500，最多3条重点建议。未发送片段不能冒充已覆盖；候选覆盖也不是完整法规覆盖。
结构、条款ID、精确原文证据、候选ID、枚举及数值事实本地校验后才采纳；不覆盖W2规则分数。请求体/输入/提示词哈希、实际model/usage/cache分别保存，缺失null，不以配置模型冒充实际model。

|进程变量|DeepSeek W3.1|保留的MiniMax配置|
|---|---|---|
|`CONTRACT_REVIEW_LLM_PROVIDER`|`deepseek`|`minimax`|
|`CONTRACT_REVIEW_LLM_PROTOCOL`|`openai`|`anthropic`|
|`CONTRACT_REVIEW_LLM_MODEL`|`deepseek-flash`|`MiniMax-M3.1-Flash`|
|`CONTRACT_REVIEW_LLM_BASE_URL`|`https://api.deepseek.com`|`https://api.minimaxi.com/anthropic/v1`|
|`CONTRACT_REVIEW_LLM_AUTHORIZATION_SCOPE`|`W3.1`|历史W3|
|`CONTRACT_REVIEW_LLM_ENABLED`/`APPROVED`|均为1，需已有实际授权|旧授权已用尽，不能重新尝试|
|`CONTRACT_REVIEW_LLM_BUDGET_CNY`/`MAX_REQUESTS`|最多2/5|原5/3，不重置|
|`CONTRACT_REVIEW_LLM_API_KEY`|专用进程key|不得混用DeepSeek key|

`start.bat` 仅设置默认provider，由适配器成套选择其model/protocol/base URL；不注入key或开启收费。已授权的本轮可用 `scripts/authorized_w31.py --authorize-w31-five-requests-two-cny --state live --log <新的项目内W3.1日志>` 经隐藏输入启动。日志必须新文件，不能覆盖既有证据。helper仅在本次进程设变量，不写用户/系统环境。

DeepSeek账本 `.runtime/llm-w3.1-deepseek/` 与旧 `.runtime/llm/` 分离，重启不重置、失败占槽、不自动重试。**本轮已实际占用4/5槽，剩余不以用完为目标。** 1次连接超时后经诊断调整连接预算，之后TXT完整、同文重复、完整文字PDF共3次有效响应；保守预留0.47852元，实际账单未知。不要删除账本以重复验收或越过授权。

真实TXT浏览器8.850088秒、9423/337/9760 token，PDF HTTP全程10.816361秒、19554/251/19805 token；同文复测意见不同。无key真实浏览器4.989672秒，0次请求、实际model/usage为null；实际超时浏览器12.629997秒，规则报告仍成功。三种状态的下载和SHA均留证。

当前服务留在无key规则状态；重新开启模型需在本机当前进程提供专用key及仍有效的剩余授权。不要把key写到命令行或聊天，不把公开模板补测授权当所有未来客户合同的外发授权。页面说明完整正文外发；云API域名不能证明跨境机房或留存政策，具体API数据处理约定尚待核实。

合同追问、缺失条款起草、谈判函、版本差异解读、合同包冲突核对、履约拆解和管理简报会在执行前要求确认本次发送范围。直接调用对应生成 API 时，每次都须在 JSON 请求体中传入布尔值 `"confirmed_cloud": true`。缺少确认时返回 HTTP 422，错误码为 `cloud_confirmation_required`。每次请求仍受现有数据权限、云模型授权和预算限制。

### 共享法规库维护

普通账号可查看本地法规状态。发布快照需由部署人员为服务进程提供 `CONTRACT_REVIEW_LAW_SYNC_MAINTAINER_IDS`，值为已授权账号的 ID（多个 ID 用逗号分隔）。ID 可由对应账号登录后从 `/api/auth/me` 返回的 `id` 获取。未配置时保留离线审查和状态查看，发布按钮不可用。每次联网检查或发布仍需勾选当次授权。

检查结果来自 GitHub 上的法规整理库 `thu-lawyer/china-law-mcp`。同步按完整提交 SHA 下载，记录下载文件的 SHA-256。候选快照缺少已有同源条目时拒绝发布，由维护人员核对上游变更。通过校验后备份原法规源，再原子切换。新索引就绪前审查会提示等待。若重建失败，维护人员可重启服务重新校验。原法规源备份位于 `.runtime/law_sync_backups/`。需要回退时先停止服务，核对并恢复所选备份后再启动，等待索引就绪。

W3历史MiniMax3次HTTP402/1008的结论不变，不执行第四次MiniMax。官方OCR、五场景分类路由、MySQL/双模式库、版本、业务图与提醒均未在W3.1实现。完整差距、冲突和至2027-04-30的建议排期见 [W3.1报告](reports/W3.1_report.md)。

截至 W10 的实际状态：官方 OCR 已实现（默认关闭，需预置权重）、MySQL 持久化与本机直接部署已实现（`start.bat` 启动前自动建库并执行迁移）、五场景分类路由已实现（`src/agents/scenario.py`：场景只决定「按哪套政策审」——检索范围、规则侧重、提示词侧重，不改变风险分、风险分布与法条清单；判定不出来就是「未确定」，不拿「其他」冒充五类之一；标签集合可用 `CONTRACT_REVIEW_SCENARIO_LABELS` 覆盖）。版本、业务图与提醒口径仍按上文 W4–W5 的说明。

## 证据与停止

[W3.1计划](reports/W3.1_plan.md)、[W3.1报告](reports/W3.1_report.md)、[完整真实响应](reports/evidence/W3.1/full_contract_llm.json)，以及历史[W3 报告](reports/W3_report.md)、
[三格式浏览器验证](reports/evidence/W3/browser-final/results.json)和[最终模型失败降级](reports/evidence/W3/browser-llm/result.json)分别记录边界与实际结果。
W1 `docs/reports/evidence/start.log`、`http_check.json` 是历史证据，里面的 7860/stub 入口不代表当前业务入口。
在启动终端按 `Ctrl+C` 停止当前服务，不结束其他进程。
