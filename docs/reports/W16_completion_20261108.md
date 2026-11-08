# W16 完整回报（2026-11-08）

本报告按任务书§8八条组织，追加任务F列入第3、6、7条。实现顺序A→B→C→D→F；不推送。测试数字来自本轮实际收据，不能当成人工法律审查或模型质量评价。

## 1. 基线B与工作区

开工HEAD为77d70aadbda386a89e6a6a11d0e4364ca40ad23e，工作区干净；没有代提交W14/W15。新跑全量命令 `.venv/Scripts/python.exe -B -m pytest -q`，实际 **774 passed / 261 subtests / 0 failed，196.16秒**（wall 201.711秒），exit_code=0。记录时间2026-11-08T15:06:46.149266+08:00。

[基线收据](evidence/W16/baseline_20261108/checks.json) / [原始输出](evidence/W16/baseline_20261108/pytest.txt)。log_sha256 `cb9f58204c637793efe1f06787187cc17e4100e91bf14ea2cc085d267e427666`。以下各项均与此实测B比较。

## 2. A：模板空白识别

新增 `extraction_result.template_blank`：blank_ratio、substantive_characters、blank_fields、is_mostly_blank，并附字段识别覆盖及判据来源。空白符区间合并去重、保留Unicode偏移。覆盖指令全部7类形式和至少12个字段关键词。

判据：≥4种字段留白、≥3种核心字段留白、核心已填字段≤1种、识别字段留白率≥80%；或仅有填空符且无非空白字符。长缩进不能单凭密度判空。理由是标准条款字数可能多但交易事实仍未填，采用字段语义与核心覆盖共同限制误判；该输入充分性启发值没有进入RULES。

| 真实来源样本 | blank_ratio | substantive_characters | blank_fields | mostly_blank |
| --- | ---: | ---: | ---: | --- |
| 指定工业品买卖空白PDF | 0.6610655738 | 668 | 62 | True |
| CUAD已填写英文经销协议 | 0.2533431571 | 32445 | 658 | False |

blank_fields包含排版长空格候选，不等于缺失交易字段数；实质字数仍包括模板条款。空白PDF语义留白22/25。真实已填反例为英文；中文已填及缩进用合成测试补覆盖，没有声称全语种效果已经评估。A新增测试15项。[A报告](W16_A_模板空白识别_20261108.md) / [真实样本元数据](evidence/W16/template_blank_20261108/samples.json)。

## 3. B：报告／API／界面；追加F

报告首段之后、结论之前的实际句子：

> 本文件为未填写或未填完的合同模板，关键约定内容尚未补全，本次审查未覆盖实体条款；请补全合同后再审查。

API保留嵌套标记并透出顶层template_blank及assessment_status=skipped_template_blank。指定PDF抽取19段、校验0段，compliance_result.status=skipped、risk_score=null；没有把未审判成无风险。既有status=success仅指报告文件生成，应同时读取assessment_status。LLM尝试0次。

上传结果顶部、阅读原文上方、报告风险摘要之前显示“未填写模板，已跳过实质审查”。B新增9项；组合定向62 passed /32 subtests。[B报告与证据](W16_B_空白模板呈现_20261108.md)。

F沿用通知既有status：

| status | 用户标签 |
| --- | --- |
| created_in_app | 站内提醒 |
| accepted_by_smtp | 已发送（不代表已投递到收件箱） |
| failed_not_retried | 发送失败 |

失败正文仅追加固定白名单分类，例如“（发送失败：连接超时）”；不读异常文本，不保留账号、域名或报文。API没有新增通知字段，仍用原有message/status。重复同义务/修订/窗口不新增同渠道通知、不自动重发；首次站内和邮件各一条是原有两渠道设计。新增16项；组合定向56 passed /32 subtests /0 failed，19.92秒，exit_code=0。真实API响应notifications投影及渲染片段均来自合成隔离测试。[F报告](W16_F_提醒发送状态_20261108.md) / [场景收据](evidence/W16/notification_status_20261108/scenarios/checks.json)。

## 4. C：交付走查

新源码目录、新物理MySQL实例、新索引；仅复制公开法规JSONL，复用已安装venv与软件。未读取原库连接密码或复用作者索引；未连接3306。合成TXT无真实个人信息。命令 `.venv/Scripts/python.exe -B scripts/w16_delivery_walkthrough.py --run --out-dir docs/reports/evidence/W16/delivery_walkthrough_20261108`。

| 步骤 | 实际秒 | 结果 |
| --- | ---: | --- |
| 准备全新源码目录 | 11.745 | ok |
| 初始化独占MySQL数据目录 | 4.052 | ok |
| 启动独占MySQL并确认归属 | 1.811 | ok |
| 准备.env | 0.003 | ok |
| 按README启动服务 | 22.393 | ok |
| 等待首次冷建索引就绪 | 115.722 | ok |
| 访问上传页面 | 1.430 | ok |
| 浏览器上传合成合同 | 0.072 | ok |
| 点击开始审查并等待真实结果 | 5.099 | ok |
| 打开并核对报告与下载 | 1.498 | ok |
| 停止本轮服务进程树 | 2.321 | ok |
| 停止独占MySQL实例 | 0.964 | ok |

冷建产品记录112.655668秒、23160条、build_mode=fresh；轮询等待115.722秒另列。真实规则抽取/校验3段，规则指数80，仅是合成输入的规则结果。报告下载12628字节，与落盘完全一致；LLM请求0。停止仅针对本轮进程组，健康接口已关闭；MySQL核对数据目录及端口后SHUTDOWN，退出0。

报错均列入[走查报告](W16_交付走查记录_20261108.md)：①conda路径找不到/Access is denied，后续venv继续，无阻塞；②新库创建前Unknown database，后续初始化及health ready，无阻塞；③CTRL_BREAK后cmd退出3，属于停止中断，未伪写退出0。脚本步骤异常0、整体exit_code=0。

文档修正：补环境/.env/法规源前置说明；自动跳报告改为点击报告链接；三个Tab说明改为当前多页面；校正按钮与就绪文案；十几秒准备改为按实际冷建等待；自检固定字节数/文案改为配置依赖说明，并解释conda可选失败及全新库前置日志。只改README、runtime与交付手册，没有为走查改产品代码。

结论：具备已安装依赖、本机MySQL及法规源时，可以按修订README跑通；全新电脑安装、真人同学交接仍未验证。临时独占环境保留用于复核，进程已停。

## 5. D：LLM接缝

**未启用、未配 key、未改 llm.py。** 命令 `.venv/Scripts/python.exe -B scripts/w16_llm_preflight.py`，只检查当前进程、不加载.env、不读key值、不联网、不写配置或账本。

实际八项：provider=default deepseek；base_url=default https://api.deepseek.com；model=default deepseek-flash；key_placeholder=missing；budget_cny=missing_or_invalid；max_requests=missing_or_invalid；ledger_directory=ok（独立.runtime目录存在，未读内容）；authorization=closed（enabled/approved false，scope不匹配）。每项输出缺项及建议，标记存在也不代表key有效或已获授权。[只读输出](evidence/W16/llm_preflight_20261108/preflight_final.json)。

UI独立建议卡显示意见、精确证据、待人工确认及两种可点击选择；原文定位先验证Unicode偏移。选择只保存当前浏览器sessionStorage，未入业务库或人工金标准。真实浏览器合成夹具完成六项检查（两按钮、定位高亮、会话恢复、记录未变等），实际模型请求0。新增preflight14项、UI契约5项；组合定向28 passed /21 subtests。[D报告](W16_D_LLM接缝_20261108.md) / [浏览器收据](evidence/W16/llm_preflight_20261108/ui_final/checks.json)。

## 6. 各项全量回归

同一命令：`.venv/Scripts/python.exe -B -m pytest -q`。各项均failed=0、errors=0、exit_code=0，passed≥实测B。

| 阶段 | passed | subtests | pytest秒 | 收据与日志 |
| --- | ---: | ---: | ---: | --- |
| B基线 | 774 | 261 | 196.16 | [checks](evidence/W16/baseline_20261108/checks.json) / [pytest](evidence/W16/baseline_20261108/pytest.txt) |
| A | 789 | 261 | 173.20 | [checks](evidence/W16/a_pytest_20261108/checks.json) / [pytest](evidence/W16/a_pytest_20261108/pytest.txt) |
| B | 798 | 261 | 175.12 | [checks](evidence/W16/b_pytest_20261108/checks.json) / [pytest](evidence/W16/b_pytest_20261108/pytest.txt) |
| C | 806 | 261 | 178.55 | [checks](evidence/W16/c_pytest_20261108/checks.json) / [pytest](evidence/W16/c_pytest_20261108/pytest.txt) |
| D | 825 | 261 | 191.49 | [checks](evidence/W16/d_pytest_20261108/checks.json) / [pytest](evidence/W16/d_pytest_20261108/pytest.txt) |
| F | 841 | 261 | 184.02 | [checks](evidence/W16/f_pytest_20261108/checks.json) / [pytest](evidence/W16/f_pytest_20261108/pytest.txt) |

收据保留实际command/head/recorded_at/exit_code/log_sha256；全部完整日志SHA已重算一致。每项回归在前一提交HEAD加本项工作区运行，source_snapshot记录该阶段源码；归档后不将前一HEAD冒充包含未提交改动的提交。最终业务源码与F回归快照一致，仅随后增加回报和证据。新增gitattributes仅保护日志／本轮新通知证据字节，旧W9规则未动，旧证据未重写。

已完成四笔前置提交：A d11d6c5、B 303b3e4、C 34d2482、D 1121ce3；本报告与F归入第五笔W16提交。无push，最后SHA与工作区由提交后命令核对。

## 7. 硬约束自检

[约束收据](evidence/W16/final_audit_20261108/checks.json)：9个保护文件SHA与开工完全一致，包括整个compliance_checker.py、llm.py、requirements、业务及认证模型、schema定义、W9 bench、W13数字核对及W16指令。RULES五条仍为50/80/50/50/20、等级中/高/中/中/低；两条草案未加入，空白规则pattern未改。未改既有门槛、旧测试、历史报告、旧证据或docs/plans。

没有.runtime、data/indexes、data/raw或第三方原件进入本轮变更；无新增依赖、无迁移/列/索引/模型变更、无Docker、无删除旧文件、无历史改写、无push。C仅操作本轮独占新实例；D/F测试均隔离合成。人工完整复核仍0组，不把本轮界面按钮或测试计成人工审查。

## 8. 未完成／范围限制

- 交付链路只在本机已有解释器依赖与MySQL程序上以自动化走查验证；没有安装依赖或开展全新电脑／真人同学交接。conda含空格目录的激活报错仅记录文档，按任务C未改启动代码。
- A的真实已填反例来自CUAD英文合同；中文已填边界为合成验证。模板启发式没有全语料人工标注效果结论。
- LLM仍关闭，没有配置key、试调用供应商或验证剩余额度；采纳只在浏览器会话内，没有持久化人工审批。
- SMTP只验证模拟结果与API／界面留痕，没有实际发信或收件箱投递结论；故意保留不自动重试。
- 真人完整复核0组的缺口仍在；本轮未开展新的OCR或模型质量实验，不新增扫描件效果结论。

定向验证遇到的3个新夹具/探针问题已留痕并修正：D目录边界夹具、D数据库返回体断言、F清空系统环境导致Path.home失败。均未修改旧测试或产品规则来迎合验证，失败证据保留、重验使用新目录。

## Yuki 独立复验（2026-11-08 16:50）

- **全量回归（我独立跑，未采信自报）**：`841 passed / 261 subtests passed / 0 failed in 252.87s`，与 Codex 的 f_pytest 阶段（841/261/0，184.02 秒）**数字一致**；比 W15 归档基线 774 多 67 项。日志与校验清单：`docs/reports/evidence/W16/yuki_verify_pytest_20261108/`（pytest.txt＋checks.json，log_sha256 见 checks.json）。
- **数字核对**：`scripts/ci_local.py --only numbers` ⇒ PASS（0.416 秒），43 项 / 41 MATCH / 0 MISMATCH / 2 WITHDRAWN。
- **硬约束逐条核对（只读）**：`src/agents/compliance_checker.py::RULES` 五条规则的 id／weight(50/80/50/50/20)／risk_level 未改，两条草案未入库；`requirements.txt` 与 `src/services/llm.py` 字节未改；`git diff 2209134..HEAD -- src/persistence/` 只改了 `repository.py` 5 行（`finish_email_notification` 增加 `failure_reason` 参数，并把**脱敏后的失败原因追加进既有 message 列**，**未新增字段、未加列、未引入自动重试**）；本次提交范围内无 PDF／图片／第三方原件；未 push（仓库无 remote）；LLM 体检读数 `enabled=false / network_requests=0 / ledger_writes=0`。
- **任务 A/B 我用真实合同独立复验（不是合成夹具）**：拿仓库 `data/raw/chinese_contracts/` 三份真实 PDF 跑新写的 `analyze_template_blank`：
  - `67c0297b…`（北京市工业品买卖合同 BF—2001—0101，1 页 916 字）：`criterion=critical_fields_unfilled`、识别标签 25／空标签 22（占比 0.88）、`is_mostly_blank=true` ⇒ **空白模板被正确认出** ✔
  - `67e646e9…`（北京市建设工程施工专业承包合同，22 页 14,205 字）：空标签 1、占比 0.04、`not_mostly_blank` ⇒ **已填合同没有被误判** ✔
  - `67c02aff…`（北京市**租赁合同** BF—2001—0601，1 页 944 字）：识别标签 19／空标签 13（占比 0.68），但判据 `missing_core` 要求「出卖人／买受人／合同编号／金额／单价／总价／签订日期／期限」八个**售卖类**核心字段里 ≥3 个为空；租赁合同用的是**出租人／承租人**，核心字段只对上「合同编号／期限」两个 ⇒ 判据不成立，`criterion=not_mostly_blank`。⇒ **这是一处真实假阴性**：一张没填的租赁合同模板会被当成"有内容"照常出报告，报告里仍写"未检出风险信号"。
- **据此记一条待办（留给下一轮）**：空白模板判据需要按合同类型扩词表（租赁／服务／委托／承揽／采购／雇佣／股权转让／特许经营各自的当事人与金额字段名），并补一条与词表无关的兜底判据（例如「识别标签 ≥6 且空标签占比 ≥0.6」），同时保留已填合同作反例防止误判。此项属**产品行为**（不改 RULES、不改门槛），已写进下一轮指令书。
- **F 阶段那条定向失败的真实原因（Codex 已如实留痕，我复跑确认不是产品缺陷）**：`evidence/W16/notification_status_20261108/targeted_checks.json` 记 exit_code=1（`test_api_retains_existing_status_field_without_new_notification_fields`）——Codex 的 F 定向夹具**清空了系统环境**以验证体检在干净环境下可用，导致 `src/services/review.py` 导入时 `Path.home()` 抛 `RuntimeError: Could not determine home directory.`；同一用例我在正常环境复跑 `tests/test_w16_notification_status.py` ⇒ **16 passed in 18.72s**，全量回归亦 0 failed ⇒ 是夹具环境问题，不是产品缺陷，旧测试也未被改动迁就实现。
