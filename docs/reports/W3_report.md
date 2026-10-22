# W3 业务 API、多页面与可选 LLM 接入报告

日期：2026-10-22（Asia/Shanghai）。任务依据为 `D:/Yuki/毕设工作区/脚手架归档/话术/09_W3_任务书.md`；开工前已先写完 [W3_plan.md](W3_plan.md) 的13题，再实施。

补测说明：正文为首次交付时点的180项测试及MiniMax三次失败归档。用户随后另行授权的DeepSeek单条款试调用已成功，见第5节追加记录；这次试调用没有切换主服务提供商，也不替代整份合同和页面的LLM成功验收。

已验证本地上传→真实规则审查→报告→下载，以及索引准备、错误提示和重启按ID查询。三种真实文件均从浏览器完成操作，最终180项测试全部通过。**LLM尚无成功建议响应，不能据此宣称W3全部硬指标通过**：3次授权真实请求均HTTP402，第三次供应商明确返回`insufficient balance (1008)`。规则结果、未判定、调用失败和未知token均如实保存；已停止继续尝试LLM请求。

## 1. W2 复盘：7个问题

### 1.1 五类规则覆盖多少真实风险，其他高频风险为什么没做？

覆盖比例未知。W2没有完整人工风险标注集，没有实测召回率、误报率或覆盖率。绝对免责、单方解释/任意解除、每日违约金工程阈值、旧《合同法》引用、模板空白这5类只构成有限的复核信号；W2三份E2E均为公开模板且指数null，证明链路能运行，不能证明复杂风险识别有效。

付款条件苛刻、知识产权归属、保密安排缺失、不利管辖并非技术上不能做，而是W2没有实现。这些判断需要交易立场、背景和跨条款关联；简单关键词会把没有写到某事项误判为违法。W3保留5类规则，增加独立LLM建议协议及证据校验，不给真实模板注入风险。目前模型请求失败，因此这些语义问题仍没有可用的真实LLM审查结论，不能写成已经解决。

### 1.2 无条号合同怎样处理，有没有测试？

W2已有兜底：第X条（含断行条号）→中文编号→阿拉伯编号→空行→物理行→句子；无条号不等于无法抽取。[原抽取测试](../../tests/test_extraction.py)覆盖编号、空行、单行句子、原文Unicode偏移等，局部13项通过。W2对58份中文模板实际抽得962段并核验精确偏移和非空白覆盖，见[来源抽取审计](evidence/W2/extraction_final_audit.json)。

仍存在语义边界不足：一条约定可能跨物理行，前言、签章也可能成为片段。W3保持原文和偏移，不让LLM重写后冒充原文；在图外先用同一真实抽取器做150段工作量门禁，合格后仍由原W2图重新抽取。该门禁限制检索工作量，不代表抽取质量达标。

### 1.3 分类8类与CUAD41类覆盖不足怎样解释？

实际为8个显式中文标签加“其他”，共9类；不是CUAD41类分类器。W2中文962段中“其他”245段，约25.47%，含前言和签章，不能直接当分类错误率。中文粗类别、英文CUAD标注任务和风险主题分别有不同含义，不能用类别数量暗示已完成同一评测。

W3显示真实规则标签，LLM建议另列，不静默覆盖原标签。论文只能表述为有限中文条款组织与辅助复核；尚未证明全面识别41类或达到某个分类准确率。

### 1.4 max(weight)怎样写进论文？

它是规则复核优先级指数：高80、中50、低20，取命中权重最大值，无命中为null。它不是模型输出、违法概率、经校准风险分或CCL上游0–4标签；还会丢失风险数量与累积信息，不能直接比较两份合同整体法律风险大小。

W3没有改W2公式。界面保留规则信号、未判定和计数，LLM建议与调用信息单独保存，不混合成伪精确的AI评分。PDF样本出现50分只对应真实旧法引用规则信号，不构成司法认定。

### 1.5 检索漏检率测过吗，要换语义向量吗？

没有测漏检率。任务书“ChromaDB默认词法”不准确：W2显式使用2048维HashingVectorizer字符2–4gram，Chroma负责持久化和近邻检索，默认embedding函数禁用，另加真实bigram门禁。哈希碰撞、同义改写和通用法律用词仍会造成不相关召回或漏检；W2采购前言曾召回湿地、专属经济区等条文，候选不等于适用依据。

W3在服务层独立增加商务法律名称主题筛选，保留原`rule_result`，另生成`display_rule_result`；无关主题剔除后允许空候选，并重建展示引用、重新渲染报告。该筛选只是保守主题约束，不是语义模型、法律适用性判断或检索效果评测。没有自动下载embedding模型，也没有发送未授权嵌入请求；是否替换须先有资源、标注和检索验证。

### 1.6 首次建索引497–608秒对现场演示有什么影响？

冷建库不能放进首次上传后静默等待，更不能与已建索引后的单份计时混为一谈。W3把当日索引准备放到启动后的独立后台任务，界面显示准备中/就绪/失败；未就绪审查明确503，用户无需再执行CLI命令。准备包含持久化校验和实际query；单进程单任务防止重复冷建，日期或索引来源变化会重新准备。

本轮运行跨至2026-10-22，实际触发了次日冷建：23,039条，643.395877秒，见[cold_index_ready.json](evidence/W3/cold_index_ready.json)。期间真实POST返回503，不能声称从首次启动到报告30秒。30秒只按索引就绪后的单份真实上传链路测量。

### 1.7 还有哪些W2隐患？

W2仅有CLI输入/输出，没有受控Web上传和随机业务ID，也没有Web并发语义。W3补充UUID独占保存、重启按已知ID读取、单份审查忙锁、容器/文本/分段限额，以及项目内临时目录。Windows原生索引依赖项目根cwd和ASCII相对路径，因此入口固定项目根、单worker，运行中不改全局cwd。

W2的共享依赖环境、输入抽取边界、法规快照时效和法律质量未评测依然存在。没有把已验收规则图说成多LLM协商，也没有把测试通过等同于法律判断正确。本轮未发现使W3无法启动且无法在本范围处理的架构阻塞；冷准备、端口冲突等实际问题已保留证据。

## 2. W3方案审视：6个问题

### 2.1 LLM在W3还是W4做，先后顺序怎样？

W3实现了可选建议模块、证据协议、授权和降级，先做独立协议测试与CLI请求，再接真实UI。没有等key期间空转；本地API、Gradio和规则链路先完成。开工前Qwen只是提议，未实际调用；后续用户指定并授权MiniMax后才发真实请求。当前有真实HTTP请求，但尚无成功模型建议，效果指标没有验收通过，不能因接口已接好便写成模型能力已验证。

### 2.2 哪些保留规则，哪些使用LLM？

文件读取、正文/偏移、5类规则指数、法规来源/日期门禁、持久化、汇总和原规则报告保持确定性。服务层在完整规则结果之后可选执行LLM建议，重点补有限条款类别和语义复核；模型只能引用已给条款ID、原文证据和候选法条ID，输出严格结构校验，明确“建议，待人工确认”。未提供、截短或遗漏的部分记录覆盖范围，不能称完整模型审查。

W2只允许`offline_stub`/`rule_based`，本轮没有把新模式强塞进图；保留真实`build_graph("rule_based")`及W1兼容路径。LLM失败不覆盖规则字段、不编造模型结论。

### 2.3 模型、key、预算和离线降级怎样处理？

用户先指定MiniMax，后明确`MiniMax-M3.1-Flash`、`anthropic-messages`及`https://api.minimaxi.com/anthropic/v1`配置。实际适配支持该协议；第一次MiniMax-M3/OpenAI兼容请求与第二次Flash/Anthropic请求都返回402，见第5节。Qwen没有真实调用。

虽然用户表述为包月可用，本轮仍保留5元、总计最多3次真实请求的保守预留账本，失败请求不清零、不自动重试。专用key仅在授权进程内使用，不写源码、报告或命令行，不扫描其他旧provider key。预算预留不等于账单；未返回usage时保持null，不能推测包月一定免费或请求一定消耗0 token。

无授权、无key、断网、超时、限次/预算不足、HTTP错误或证据校验失败均降级真实规则。自动模式若输入与规则处理已耗时≥19秒，直接跳过LLM、0请求、0已知token，明确本次未发起辅助复核；未达到门禁时模型请求整体超时最多8秒。离线演示使用真实规则报告，不把W1 stub或固定mock报告当业务结果。

### 2.4 OCR现在做还是以后？

本轮没有安装PaddleOCR-VL/RapidOCR或下载权重。支持TXT、DOCX和有文字层PDF，纯扫描/空PDF明确失败；部分页面无文字、DOCX文本框/页眉页脚/修订、嵌套表格、PDF阅读顺序的边界通过输入警告显示。OCR另作输入能力验证，不能把OCR未完成扩大为其余W3不可交付，也不能宣称已经支持扫描合同。

### 2.5 Gradio6还是降级4？

按现有Gradio6.19.0实现，不降级；theme/css按实际6.x挂载接口使用。只在项目`.venv`补Starlette1.0.1，解决Gradio对最低版本的要求，未卸载/修改全局环境。实际FastAPI0.136.0、uvicorn0.45.0、httpx0.28.1等版本及安装位置见[environment.json](evidence/W3/environment.json)，安装输出见[starlette_install.txt](evidence/W3/starlette_install.txt)。

这不是干净隔离环境：部分依赖仍来自用户/系统site-packages，`pip check`仍有原共享环境冲突，本轮未做无关全局修复。

### 2.6 其他关键前置与范围取舍？

API和两页共用一个业务服务，统一输入限制、进度、LLM状态和结果契约；只提供已知随机ID查询，不做个人合同库或列表。上传前后严格校验，原raw只读，下载仅指向受控报告。全部临时目录在导入Gradio/multipart前固定到项目`.runtime`。

只实现上传审查、合规报告两个可用Tab；风险分布用真实计数表，阶段进度取真实节点完成信息，没有Trace图、风险图表、伪百分比或动画。服务仅`127.0.0.1`、单worker、不分享。Windows实际排除7774–7873端口，原7860无法绑定，默认改17860，未修改系统策略，见[port_exclusion.txt](evidence/W3/port_exclusion.txt)。

## 3. FastAPI实现与真实接口结果

统一服务位于[src/services/review.py](../../src/services/review.py)，接口位于[src/api/routes.py](../../src/api/routes.py)，挂载与启动入口位于[src/api/app.py](../../src/api/app.py)。启动[start.bat](../../start.bat)后访问`http://127.0.0.1:17860`；可用`CONTRACT_REVIEW_PORT`指定其他本机可用端口。

|接口|行为|本轮实证|
|---|---|---|
|POST `/api/review`|multipart字段`file`，`mode=auto/rule_based`；返回真实审查与UUID|真实TXT返回200|
|GET `/api/review/{review_id}`|只查询已完整保存的已知UUID|200；实际重启后旧ID仍200|
|GET `/api/review/{review_id}/report`|下载该UUID对应安全Markdown报告|200，下载SHA已记录|
|GET `/api/health`|准备状态、审查日期、索引条数/指纹、模式说明|准备中和就绪均有真实响应|

上传、`input.<格式>`、`result.json`、`report.md`保存在项目`data/reviews/<UUID>/`；不接受远程传入任意服务器路径，不信任原文件名，不写raw。`rule_result`保留原W2完整结果；`display_rule_result`为主题筛选后的展示结果，LLM建议另存在`llm_result`。报告重复调用不靠硬编码假数据。

实际成功示例：采购TXT的`review_id=937e2c95-e319-4050-b597-fd8ca787f4ee`，POST 200、HTTP耗时6.956316秒，GET 200，报告下载200。实际进程重启后查询先前浏览器ID`5540540c-12cc-40c3-9d9e-3b078b77aaaf`仍200。完整请求结果、正文及响应在[api_success.json](evidence/W3/api_success.json)。

等价请求结构如下，不含key：

```powershell
curl.exe -F "file=@data/raw/chinese_contracts/beijing-market-contracts/texts/t20221017_2837494.txt" -F "mode=rule_based" http://127.0.0.1:17860/api/review
curl.exe http://127.0.0.1:17860/api/review/937e2c95-e319-4050-b597-fd8ca787f4ee
```

实际错误响应见[api_cold_and_errors.json](evidence/W3/api_cold_and_errors.json)：CSV返回415、空文件/空白正文422、5MiB+1字节413、当日索引准备中503、不合法ID404。响应均含明确`code/message`。429忙锁、格式伪装、DOCX解压、扫描PDF、分段压力等另有单元测试，不能把这些夹具写成现场真实合同结果。

限额为单文件5MiB、DOCX展开30MiB、PDF100页、正文60,000字符、结构150段；API与Gradio上传请求体另有6MiB上限，避免无限multipart落盘。超过150段在任何检索前413，不硬杀运行中的W2图。索引准备与业务审查分离，未就绪不在请求里冷建；并发忙时明确拒绝。

## 4. Gradio页面、交互与真实浏览器验证

两个Tab为“上传审查”和“合规报告”。操作为选择TXT/DOCX/文字PDF→选择自动或真实规则模式→点击审查→看到节点完成进度→转到报告页查看条款、原文、风险计数、候选来源和模式/降级说明→下载真实Markdown。输入警告、失败和未判定醒目显示；全过程无需用户操作命令行。

页面使用深蓝/深绿、表格和文本，没有实现禁止的图表、登录、合同库、版本对比、到期提醒或Docker。CSS处理桌面排版、焦点、卡片和可读性；此次是实际Gradio交互，不是新增OD静态设计稿。

真实Chrome验证记录见[browser-final/results.json](evidence/W3/browser-final/results.json)。浏览器阻止非本机网络请求；实际外网请求列表为空、页面错误列表为空，三份下载均与持久化报告一致。这仅证明浏览器本地资源边界，不表示后来授权的服务端LLM没有外呼。

|真实输入|格式|抽取条款|浏览器点击到报告/秒|服务处理/秒|真实规则结果|
|---|---|---:|---:|---:|---|
|北京市预拌混凝土矿物掺合料采购合同文字提取稿|TXT|13|4.318800|3.419773|指数null，13条未判定|
|同采购合同官方原件`P020221017541265260286.docx`|DOCX|12|6.286690|5.360902|指数null，12条未判定|
|官方原件`67e646e941ecec12898cad9e.pdf`，22页文字PDF|PDF|13|25.862491|24.033223|旧《合同法》引用1条中信号，其余12条未判定|

TXT与DOCX来自同一模板的不同格式，不冒称3份不同交易合同。格式抽取不同，段数不保证相同。PDF旧法名称信号只提示核对年代/适用依据，不宣布合同无效。样本均原样读取，没有填写虚构当事人、金额、日期或注入风险。

截图：[上传页初态](evidence/W3/browser-final/01-upload-empty.png)、[TXT进度](evidence/W3/browser-final/05-progress-txt.png)、[TXT报告](evidence/W3/browser-final/02-report-txt.png)、[DOCX报告](evidence/W3/browser-final/03-report-docx.png)、[PDF进度](evidence/W3/browser-final/07-progress-pdf.png)、[PDF报告](evidence/W3/browser-final/04-report-pdf.png)。三份实际下载：[TXT报告](evidence/W3/browser-final/01-download.md)、[DOCX报告](evidence/W3/browser-final/02-download.md)、[PDF报告](evidence/W3/browser-final/03-download.md)。

这些三格式浏览器计时发生在LLM尚未启用时；不能拿来当作真实模型成功后的端到端计时。后加的19秒LLM门禁有针对性回归：慢规则处理后不读key、不调用建议器，保存真实规则报告。

最终一次授权真实UI上传同一采购TXT，点击到报告9.721391秒、服务8.274012秒，规则报告成功；模型HTTP402后页面明确降级。浏览器页面错误为空，下载SHA为`b62edd1a1a114053fd9247c32dd96d4167671917b290c3a226d4cdf5e557340b`。见[browser-llm/result.json](evidence/W3/browser-llm/result.json)、[模式截图](evidence/W3/browser-llm/01-report-mode.png)、[LLM用量截图](evidence/W3/browser-llm/02-llm-usage.png)、[实际下载报告](evidence/W3/browser-llm/actual-report.md)。这次验证了真实请求失败后的UI交付，仍没有验证模型成功后的端到端效果。

## 5. LLM接入、真实调用、token与降级

实现位于[src/services/llm.py](../../src/services/llm.py)。条款作为不可信数据提供，明确不执行合同中的指令；仅传有限条款片段和筛选后的真实候选，记录提供、遗漏及截短范围。要求严格JSON、已知条款ID、精确原文证据、允许的类别/等级和已提供候选ID；不从混杂文本或thinking中拼出伪合法JSON，不把建议当法律事实。

本轮先提议Qwen但没有调用，后按用户指定MiniMax实施。第一次使用MiniMax-M3/OpenAI兼容接口；第二次改用户给定MiniMax-M3.1-Flash/Anthropic消息协议和legacy域名，Bearer认证。官方协议与本轮核对记录见[OpenAI兼容记录](evidence/W3/llm_minimax_official_sources.json)、[Anthropic协议记录](evidence/W3/llm_anthropic_official_sources.json)，对应[MiniMax官方消息协议](https://platform.minimax.cn/docs/api-reference/text-anthropic-api)及[定价页](https://platform.minimax.cn/docs/pricing/overview)。价格只用于保守预算预留，不当成实际账单或包月权益证明。

|真实请求|配置模型/协议|结果|尝试次数|有效建议成功次数|实际响应模型|prompt/completion/total token|实测秒及口径|
|---|---|---|---:|---:|---|---|---:|
|CLI第1次|MiniMax-M3/OpenAI兼容|HTTP402，降级规则|1|0|null|null/null/null|请求2.235233|
|CLI第2次|MiniMax-M3.1-Flash/Anthropic，用户给定legacy地址|HTTP402，降级规则|1|0|null|null/null/null|请求3.030257|
|最终真实UI第3次|MiniMax-M3.1-Flash/Anthropic|HTTP402，余额错误，降级规则|1|0|null|null/null/null|点击到报告9.721391；服务8.274012|

前两次完整脱敏结果：[minimax_cli.json](evidence/W3/minimax_cli.json)、[minimax_anthropic_cli.json](evidence/W3/minimax_anthropic_cli.json)；第三次为[browser-llm/result.json](evidence/W3/browser-llm/result.json)。第三次记录`provider_http_402`及供应商脱敏错误：`type=insufficient_balance_error`、`message=insufficient balance (1008)`。这是供应商报告的余额错误，不能由此断言用户包月是否覆盖该API、具体账户账单或模型质量。

3次累计尝试3次，有效建议成功0次，均未返回实际模型名和usage；`configured_model`不能冒充服务商返回的`model`。token与实际费用未知，既不能填0，也不能按文本字数估算。第三次真实规则报告仍成功，未把失败响应内容采纳为审查建议。按任务书连续失败及本轮3次上限，停止LLM相关尝试，没有继续发第四次请求。

未发请求的离线/规则模式明确0次、0个已知token，见[llm_dryrun.json](evidence/W3/llm_dryrun.json)；已发送却缺usage为null。这两个口径不同。所有模型/协议共用3次与5元预留账本，失败保留次数、不自动重试；本轮实际费用没有供应商账单数据，不能编造。Anthropic仅保存实际返回usage，若未返回total_tokens也保持null，不把新增输入计数冒充含缓存总输入。

自动降级覆盖无授权/key、限次/预算、断网、8秒总超时、HTTP错误、坏JSON/证据、模型响应不完整和19秒本地处理门禁。原W2结果和报告保持可用，两页显示当前模式与降级原因。测试中的假响应只验证协议，不计真实模型成功或token。**本轮LLM有效响应硬指标未通过**；本地服务仍运行在`127.0.0.1:17860`，3次账本已满，自动模式也会拒绝第四次外呼，不会无限重试。

### 后续DeepSeek单条款试调用（独立授权）

用户提供新的DeepSeek密钥并明确要求试用后，按官方接口进行一次最小请求。原MiniMax三次账本未清空，主系统配置未变。使用真实采购模板已保存结果中的`clause_index=1`，仅提供这一段及其实际候选，没有上传整份合同。

实际结果：HTTP200，返回模型`deepseek-flash`，7.091949秒；输入657、输出104、合计761 tokens（均为供应商usage）。返回1条待人工确认的建议，严格JSON、条款ID、原文证据、数字和候选ID校验通过。模型建议不覆盖W2规则风险指数，也不作为法律事实。

证据：[deepseek_probe.json](evidence/W3/deepseek_probe.json)。费用未取得账单；`conservative_upper_usd`只是调用前保守预留，不能当实际扣费。密钥仅经隐藏输入进入本次进程环境，不写源码、命令行或证据。

## 6. 测试、回归与数据保护

W3前先复跑W2基线99项，全部通过，unittest实测50.013秒，见[w2_baseline_tests.txt](evidence/W3/w2_baseline_tests.txt)。没有删除或削弱W2测试以适配W3。

已归档的一轮Anthropic适配全套结果为177项全部通过：

```text
Ran 177 tests in 72.960s
OK
EXIT=0
PROCESS_SECONDS=87.97704
```

完整命令输出：[all_tests_anthropic.txt](evidence/W3/all_tests_anthropic.txt)。这发生在最终HTTP诊断补丁之前。最终代码的全套结果另行实跑并归档于[all_tests_delivery.txt](evidence/W3/all_tests_delivery.txt)：

```text
Ran 180 tests in 113.611s
OK
EXIT=0
PROCESS_SECONDS=134.260396
```

最终180项由W2原99项、LLM37项、服务31项、UI11项、应用挂载2项组成，全部通过；没有用旧177项日志代替最终结果。测试假响应不计真实模型调用。

新增验证涵盖真实容器解析、空/编码/伪装格式、文件/解压/PDF页数/字符限额、150段门禁（12,000段合成压力夹具在检索前拒绝）、准备和忙锁、当日变化、UUID路径/持久化/重启、展示候选与原结果隔离、HTML转义、API下载与错误、两Tab映射、进度、授权零外呼、预算/全局限次、超时/坏证据/协议差异、19秒不调用建议器。合成夹具和mock transport没有计为真实合同或真实收费调用。

数据保护见[baseline.json](evidence/W3/baseline.json)与[最终交付核验](evidence/W3/integrity_delivery.json)：2026-10-22T03:59:07.332816Z核验原raw基线1,081文件变化/缺失均为0，受保护W2源码/测试20文件变化0。只新增当日派生索引、受控审查结果和本轮证据，没有覆盖或删除既有raw；早期核验另保留于[integrity_final.json](evidence/W3/integrity_final.json)。

共享环境`pip check`退出1及具体冲突保留在[environment.json](evidence/W3/environment.json)，不声称已全环境无冲突。Gradio上游ResourceWarning与启动日志留存，不当成模型或业务成功，也未无理由全局压制警告。

## 7. W3真实用时与计时口径

可靠实现起点为`2026-10-21T15:37:26Z`，即北京时间2026-10-21 23:37:26；见[baseline.json](evidence/W3/baseline.json)。最终结束采样为`2026-10-22T03:59:39Z`，即北京时间2026-10-22 11:59:39。开工前阅读和13题答复不在这个采样内，之后报告整理未单独计时。

上述观察窗口跨度为12小时22分13秒，期间包括用户主动中断数小时、等待授权、工具等待和索引准备。它不能当净编码工时；净工时无法可靠分离，不编估计或工期完成率。

|实际阶段|实测秒|口径|
|---|---:|---|
|W2基线99项|50.013|unittest内部时间|
|177项全套|72.960 / 87.977040|unittest / 含进程导入的外部时间|
|最终180项全套|113.611 / 134.260396|unittest / 含进程导入的外部时间|
|次日索引冷准备|643.395877|后台准备；独立于单份审查|
|次日已有索引重启校验|5.825440|api_success健康响应记录|
|真实浏览器TXT|4.318800 / 3.419773|点击到报告 / 服务处理|
|真实浏览器DOCX|6.286690 / 5.360902|点击到报告 / 服务处理|
|真实浏览器22页PDF|25.862491 / 24.033223|点击到报告 / 服务处理|
|授权MiniMax请求1|2.235233|真实失败请求，不是成功推理|
|授权MiniMax请求2|3.030257|真实失败请求，不是成功推理|
|授权MiniMax请求3真实UI|9.721391 / 8.274012|点击到报告 / 服务；包含失败降级，不是成功推理|

三份已就绪离线浏览器样本均小于30秒，但PDF仅剩约4秒余量，所以加入19秒后不再发起8秒LLM请求的门禁。它不能保证所有合法大小/页数输入和任意硬件均小于30秒；没有硬杀W2图或把失败写成超时成功。未来需要更广的真实样本性能验证，不能以本轮三份替代。

## 8. 已知问题与后续边界

### 待W4及后续阶段评估

- 规则风险和检索质量没有真实人工标注评测；9类粗标签、主题筛选、精确偏移和测试通过均不等于法律效果达标。后续再验证语义检索、风险覆盖和近似模板泄漏，本文不编准确率。
- 真实LLM建议尚未成功，不能开展基于本次结果的模型效果比较或称多LLM协商已验证；授权错误、协议和账户可用性解决后才补真实成功验收。
- 法规为本地快照，主题相关不等于适用，修订生效及来源时效仍需核对；按日期冷建约10分钟，当前是单进程本地交付，不是多用户生产部署。
- 不支持OCR；DOCX文本框/修订/嵌套内容和PDF文字层顺序有限制，警告不可忽略。150段、60,000字符、100页等是工程边界，超过就明确拒绝。
- PDF性能接近30秒；19秒跳LLM优先保存可用规则报告。此策略减少可选模型机会，不等于所有输入的性能保证。
- 环境仍共享系统/用户依赖，pip冲突和Gradio ResourceWarning保留；未完成干净环境从零安装可复现验证。

### 需主人决策或补充外部条件

- 第三次真实UI明确返回`insufficient_balance_error / insufficient balance (1008)`，需要确认MiniMax包月key、API域名/协议和账户权益是否匹配；在现有3次上限外如需再试，必须明确新的次数/预算授权，不能静默清账或无限重试。本轮已停后续LLM尝试。
- 是否接受W3先以真实离线规则业务链路交付，并把LLM有效响应硬指标列为待补；本报告不能自行把402降级算成该指标通过。
- 后续语义模型、OCR、法规更新和真实人工评价集需要独立资源/样本决策；不在本轮提前实现W4/W5。

本轮未实现版本对比、图表可视化、登录、个人合同库、到期提醒、Docker或花架子Trace；未删除/覆盖原raw，未把测试夹具当业务结果。离线业务链路和180项回归有真实证据，LLM有效建议硬指标因供应商拒绝请求仍未完成。
