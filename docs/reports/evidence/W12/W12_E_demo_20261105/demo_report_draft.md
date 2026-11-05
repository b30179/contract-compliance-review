# W12 E 演示与答辩视频脚本

任务标识日`2026-11-05`；本次续作`2026-11-06`。这是供操作者使用的剧本，本执行没有代人注册、填写人工结论、保存真实义务、发送邮件或制作录屏。

## 现场演示：真实状态与异常都要保留

演示前按`docs/交付运行手册.md`确认本机数据库、法规和已授权离线模型配置；使用已有公开采购模板TXT。以下耗时是制作/操作预算，来源video_plan.json，明确不是实测性能或上界。准备/冷启动和正文审查分别录，未就绪不能剪成就绪。

| 步骤 | 页面 | 操作或核对文案 | 预算秒 | 期望结果／未具备事实时的分支 |
| --- | --- | --- | ---: | --- |
| ready | `/ui/01-dashboard/` | <span data-ui="ui0">刷新仪表板</span> | <span data-fact="budget.ready.min">15</span>—<span data-fact="budget.ready.max">30</span> | 核对审查就绪、数据库实际状态。未就绪则单列等待，不把冷初始化剪成即时响应；没有记录时应保持暂无数据。 |
| register | `/ui/08-auth-library/` | <span data-ui="ui1">注册</span> | <span data-fact="budget.register.min">15</span>—<span data-fact="budget.register.max">30</span> | 操作者使用自己选择的新验收登录名和密码。注册成功应进入资料库并取得登录会话；冲突/失败须按实际提示处理。此轮仅写剧本，未执行真库注册。 |
| login | `/ui/08-auth-library/` | <span data-ui="ui2">登录</span> | <span data-fact="budget.login.min">10</span>—<span data-fact="budget.login.max">20</span> | 用本人账户登录，资料库读取当前身份的记录；不展示密码、令牌或其他人的合同。 |
| upload | `/ui/02-upload/` | <span data-ui="ui3">选择合同文件</span> → <span data-ui="ui4">仅离线规则</span> → <span data-ui="ui5">解析并开始审查</span> | <span data-fact="budget.upload.min">10</span>—<span data-fact="budget.upload.max">20</span> | 选择已有公开采购模板TXT，保持离线规则。确认实际解析原文及进度；不要求模型建议成功。公开模板是演示输入，不称真实业务合同。 |
| review | `/ui/03-review/` | <span data-ui="ui6">读取最新审查结果</span> | <span data-fact="budget.review.min">3</span>—<span data-fact="budget.review.max">30</span> | 核对当前审查状态和真实进度。这个区间是暖态演示预算，不是响应保证；超过预算仍保留实际等待/错误。冷启动与索引准备另列。 |
| risk | `/ui/05-report/` | <span data-ui="ui7">合规报告</span> → <span data-ui="ui8">读取当前结果</span> → <span data-ui="ui9">原始规则 JSON</span> → <span data-ui="ui10">规则信号</span> | <span data-fact="budget.risk.min">20</span>—<span data-fact="budget.risk.max">35</span> | 对照条款原文、规则信号、命中规则与复核意见。展示原始/筛选/建议的来源，未命中不等于无风险，不将模型意见合并成已确认结论。 |
| export | `/ui/05-report/` | <span data-ui="ui11">我确认导出当前审查的真实报告</span> → <span data-ui="ui12">准备报告下载</span> → <span data-ui="ui13">下载真实 Markdown 报告</span> | <span data-fact="budget.export.min">10</span>—<span data-fact="budget.export.max">20</span> | 本人勾选确认并准备下载，打开真实Markdown报告；受保护报告接口核验身份。无报告或未确认应拒绝，不能换固定样例充数。 |
| date | `/ui/09-obligation/` | <span data-ui="ui14">所属真实合同</span> → <span data-ui="ui15">从所选合同最新正文抽取日期候选</span> | <span data-fact="budget.date.min">15</span>—<span data-fact="budget.date.max">30</span> | 读取日期原文、偏移与抽取状态。没有明确日期或有歧义时字段保持空白；这里展示未知分支也是真实流程。 |
| obligation | `/ui/09-obligation/` | <span data-ui="ui16">履约事项</span> → <span data-ui="ui17">日期来源与依据（必填）</span> → <span data-ui="ui18">保存真实履约事项</span> | <span data-fact="budget.obligation.min">20</span>—<span data-fact="budget.obligation.max">40</span> | 仅当操作者已有可追溯真实日期、事项与原文依据时本人保存；当前未提供这些事实时跳过保存，展示空列表。不得为演示编到期日。完整保存链可另录明确标注的隔离测试夹具，不计真实业务。 |
| reminder | `/ui/09-obligation/` | <span data-ui="ui19">刷新履约列表</span> → <span data-ui="ui20">手动检查30／60／90天窗口</span> | <span data-fact="budget.reminder.min">10</span>—<span data-fact="budget.reminder.max">20</span> | 核对站内通知与实际检查结果；无有据事项不应制造通知。邮件未授权不发送，长期定时运行尚未验收，不把手动触发说成长期调度证据。 |
| human | `/ui/10-human-review/` | <span data-ui="ui21">读取／刷新本条</span> → <span data-ui="ui22">保存本人人工判定</span> | <span data-fact="budget.human.min">30</span>—<span data-fact="budget.human.max">60</span> | 可选附录：展示原文/修改/程序位置及空的人工字段。仅真人核对并输入范围后主动保存；本次录屏脚本不代填结论，未复核仍显示未复核。 |

本轮真实人工台账：总计<span data-fact="human.total_pairs">28</span>组／<span data-fact="human.total_edits">30</span>编辑，已复核<span data-fact="human.reviewed_pairs">0</span>组／<span data-fact="human.reviewed_edits">0</span>编辑，未复核<span data-fact="human.unreviewed_pairs">28</span>组／<span data-fact="human.unreviewed_edits">30</span>编辑。无完整人工组时P/R、严格事件召回和FPR为null，不填程序台账分数。这里的进度是取证快照，不是录屏后臆测。

## 录屏顺序与制作设置

使用操作者已有的本机录屏工具，先设置画面<span data-fact="record.width">1920</span>×<span data-fact="record.height">1080</span>、帧率<span data-fact="record.fps">30</span> fps。分辨率与帧率是制作设置，不是系统性能测量。

先录就绪检查，再录注册登录与上传；等待阶段保留状态及真实经过时间，旁白解释是否已预热。随后录报告原文/规则与导出，再录日期候选、可保存或未知分支、站内提醒；人工复核页作为可选附录。密码输入和凭据内容不入画。

报告层次与导出确认可在剪辑阶段按<span data-fact="record.slowdown">0.5</span>倍播放；关键条款、日期依据和未知提示建议停留<span data-fact="record.pause">2</span>秒并配旁白。这些是编辑建议，不是已经录制完成的事实。不能用慢放或剪接掩盖等待、失败和缺少真实日期。

如需展示完整到期通知而没有真实可用事项，只能另录明确标注“隔离测试夹具”的片段；主业务流程保持空白/未知。手动检查不等于长期调度成功，站内结果不等于邮件已投递。

## 三分钟讲稿：问题—方法—证据—局限

以下时间轴总长<span data-fact="voice.total">180</span>秒，是分配预算；实际语速与录制时长需真人试读后核对，尚未实录计时。

**问题（<span data-fact="voice.0.start">0</span>—<span data-fact="voice.0.end">25</span>秒）**

合同初审既需要找到风险线索，也需要指出这些线索对应的原文和依据。本课题面向本机审查工作流，从文件上传，到条款抽取、规则校验、报告导出和履约提醒，尽量让每条结果有据可查。未命中规则不代表没有风险，系统输出仍要由人复核。

**方法（<span data-fact="voice.1.start">25</span>—<span data-fact="voice.1.end">80</span>秒）**

方法上，系统采用带共享状态的Agent流水线。先识别场景并抽取条款，再使用本地法规检索和规则进行校验，然后汇总覆盖情况并生成报告。阶段之间有真实依赖，所以顺序执行。规则原始结果、商务主题筛选和可选模型建议分层展示，发生失败时保留状态与原因。现在演示从注册登录、选择公开模板、执行离线审查，到查看原文和证据、下载真实报告。资料库按身份隔离；录入履约事项必须给出明确日期及原文依据，不能用来源日期替代。人工复核工作台也不会预先选好答案，只记录操作者主动输入的标签和位置。

**证据（<span data-fact="voice.2.start">80</span>—<span data-fact="voice.2.end">135</span>秒）**

证据方面，这次交付的全量回归是<span data-fact="pytest.passed">662</span>项测试、<span data-fact="pytest.subtests">261</span>项子测试，通过数和日志一一对应。源码资产自动统计得到基础表<span data-fact="schema.business">8</span>张、认证表<span data-fact="schema.auth">3</span>张；正式入口有<span data-fact="http.workspace">31</span>个源码自定义端点，旧兼容入口另计。版本评测覆盖同一公开模板的<span data-fact="human.total_pairs">28</span>组受控修订、<span data-fact="human.total_edits">30</span>处编辑，这些数字来自生成台账和原始证据，不是业务合同质量的宣传指标。可以在代码与证据目录里追到每个数值的位置。现有公开合同影像共<span data-fact="scan.files">2</span>份、<span data-fact="scan.pages">29</span>页，提供了补充观察，但参考文本仍需人工核对。

**局限（<span data-fact="voice.3.start">135</span>—<span data-fact="voice.3.end">180</span>秒）**

局限也需要明确。当前人工版本复核完成<span data-fact="human.reviewed_pairs">0</span>组，真实业务合同的人类金标准没有补齐。OCR覆盖守卫的通用次数性质存在反例，条件化证明依赖可靠区域和出现身份，并不保证现有识别器天然满足前提。多GPU和资源硬上限未验证，附加回放还有类型信息遗漏。后续应先补真人复核、授权样本与这些缺口，再扩大场景，不能用一次绿色回归宣布系统全部合格。

## 数字与文案核验

上述回归数字来自本轮完整日志：<span data-fact="pytest.passed">662</span> passed／<span data-fact="pytest.subtests">261</span> subtests／<span data-fact="pytest.failed">0</span> failed，<span data-fact="pytest.seconds">216.3</span>秒。只证明所跑测试范围，未宣布项目全部通过。

numbers.csv与citations.json逐项列值、源文件、JSON pointer、准确行号、SHA和取证命令；计划值另标planned。所有操作文案按源AST字符串定位，保留源SHA和行号，不能用自己想象的按钮名。

并发F已提供公示影像上的视觉转写参考实验，原报告与数字原件保留；本执行未独立重跑OCR。其参考非人工金标准，真实业务授权样本、独立验真与人类转写仍欠缺，不把这些状态混为已补齐。
