"""Assemble the W3.1 supplement exclusively from saved real evidence."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/reports/evidence/W3.1'

def read(name):return json.loads((OUT/name).read_text(encoding='utf-8'))

def embed(path):
    text=path.read_text(encoding='utf-8')
    text=re.sub(r'^(#{1,5}) ',lambda m:'##'+m.group(1)+' ',text,flags=re.M)
    def link(m):
        label,target=m.group(1),m.group(2)
        if re.match(r'https?://|[A-Za-z]:[/\\]|#',target):return m.group(0)
        resolved=(path.parent/target).resolve().as_posix()
        return '['+label+']('+resolved+')'
    return re.sub(r'\[([^\]]+)\]\(([^)]+)\)',link,text)

def main():
    success=read('full_contract_llm_live-2.json')['review_result']
    live=read('browser_w3.1/live-2/results.json')
    failed=read('browser_w3.1/live/results.json')
    offline=read('browser_w3.1/no-key/results.json')
    repeated=read('reproducibility.json');repeat=repeated['review_result']
    pdf=read('pdf_auto.json');budget=read('budget_summary.json')
    integrity=read('integrity_w3.1.json')
    llm=success['llm_result']
    doc='# W3.1 DeepSeek整份合同补测报告\n\n'
    doc+='更新于 '+datetime.now(timezone.utc).isoformat()+'。**W3 本轮补测硬指标通过；官方七功能和原始15项整体尚未完成。** 本轮没有开始W4。\n\n'
    doc+='## 1. 目标自审A–I与7个方案题完整答案\n\n'
    doc+='两份最高依据已完整读取并重新逐字复核；官方定版优先，原始总任务书其次，阶段话术不得冒充最终课题范围。以下自审和计划保留**实施前时点**，“未实现/当前两Tab”等是当时状态；本轮新增进展见1.3及第4–8节。\n\n'
    doc+='A–I先落盘，7题计划与JSON随后落盘，再开始实现。用户追加要求汇入本报告第1节后，先合并答案再继续；合并前已有启动配置、辅助脚本和协作页局部编辑，未虚称本报告早于全部编辑。过程证据见 [合并记录](evidence/W3.1/report_section1_before_continuation.json) 和 [实施前基线](evidence/W3.1/baseline.json)。\n\n'
    doc+=embed(OUT/'goal_audit.md')+'\n\n'+embed(ROOT/'docs/reports/W3.1_plan.md')
    doc+=r'''

### 1.3 九页设计稿与最终实装版式逐页对照

已解析九份HTML的标题、面板、网格、导航和页内Tab，并与UI需求及实际Gradio组件核对。**设计令牌迁入不等于九页均已实现。** 九份HTML都有侧边栏九导航，实装仍是三个Tab，独立URL及总导航待后续批准；不能称为原任务书“不是Tabs”的完成。未因源代码不引用HTML路径就断言开发者从未读稿：关键证据是最终组件结构。

|页|设计版式|最终状态与版式判断|有理由的偏离/后续|
|---|---|---|---|
|01 仪表板|四业务卡+四资料卡、3:2资料摘录/趋势|未落地，未对齐|业务库与真实指标尚缺；2027-01做真实概览，不把语料量冒充已审数|
|02 上传|3:2文件入口/边界与OCR卡，下方来源原文|部分落地，主双栏有对齐，侧栏和分区有理由偏离|现为真实文件/模式/阶段进度与原文预览；替换W1禁用入口，扫描件明确不支持，后续补OCR；未搬来源选择器和九导航|
|03 实时审查|原文/CUAD标注页内Tab、正式状态与待评风险区|部分能力并入02；独立页面及版式未落地|实际阶段回调已可用，不拿上游CUAD标注或假的实时风险数当结果；2026-11/12确定独立路由|
|04 协作审查|输入摘要→grid-3三卡→实际JSON→events文本|核心版式已落地，第三Tab真实浏览器可用；全站外壳仍偏离|保留三等宽卡/折叠JSON/events；W1stub改本次真返回，LLM是图后服务独立显示，不画假并行图|
|05 报告|正式报告/上游条款标注Tab，甲乙视角与上游依据|部分落地，有理由偏离|现为真实规则原始输出/主题筛选展示/模型建议三层、并列等级、真实MD下载；不拿CCL来源标签当本次报告；未照搬旧来源页内Tab|
|06 版本对比|左右grid-2输入与差异图例/风险空态|未落地，未对齐|官方必需；2026-12先版本/合同模型再实现，不在本轮解禁|
|07 可视化|grid-2四来源图，趋势/性能两个Tab空态|未落地，未对齐|设计只是W1源数据统计，不是原任务书五个业务图；2027-01基于真实库做，模型比较等真实评测|
|08 登录资料库|grid-3公开资料摘录与详情，登录禁用|未落地，未对齐|静态公开资料浏览也不能代替注册个人库；2026-12按MySQL/归属隔离及双模式实施|
|09 履约提醒|grid-4缺字段状态卡+提醒表空态|未落地，未对齐|2027-01依赖真实合同日期、用户与调度/授权邮件，不把空态页面算提醒完成|

三页实装沿用深蓝#1E3A8A、深绿#0F766E、浅灰背景/边框、中文思源黑体/苹方与Inter字体栈、12px白卡、等宽JSON和focus-visible，无渐变/玻璃/粒子。保留非颜色状态文字；字体是否安装取决于本机，不宣称已下载字体。WCAG AA对比度设计约束保留，未做全站所有交互状态的独立无障碍认证。04核心已补后，尚未独立落地的是01/03/06/07/08/09共6页；原称“剩7页”包括尚未补的04，不能继续错计。

## 2. W3.1补测缘由

W3的180项回归和规则/API/UI链路通过，但MiniMax实际3次HTTP402/1008余额错误，没有有效模型结果。历史DeepSeek单条款probe HTTP200、7.091949秒、761总token只证明连通，不能叫13段合同完成。此次将默认提供商切为DeepSeek，保留Qwen/MiniMax显式配置与旧协议，不重试MiniMax；新增完整正文批量、真实状态卡及独立预算scope。

## 3. 先答后做、命令与设计落地

第1节含完整A–I/7题，原独立文件及其哈希保留。原brief的goal A–F/报告7节与实际A–I/8节有冲突，本报告采用完整九题和实际八节。协作子任务遇平台使用额度限制后由主代理接手，未把未完成编辑当交付。

主要实跑命令如下，均未将密钥写入参数。首次整份调用连接超时，留证后用不带认证的GET检查端点，1.140163秒返回401，说明当时可达；再把DeepSeek连接等待从2秒提高到最多5秒，仍受整体剩余时限约束。这是分析后另一次有记录补测，不是程序自动重试。首次失败文件和账本未清除。

```powershell
.venv\Scripts\python.exe -B scripts\capture_w31_provider_docs.py
.venv\Scripts\python.exe -B -m unittest tests.test_w3_llm tests.test_w3_service tests.test_w3_ui tests.test_w3_app -v
.venv\Scripts\python.exe -B -m unittest tests.test_w31 tests.test_w3_llm tests.test_w3_ui -q
.venv\Scripts\python.exe -u -B scripts\authorized_w31.py --authorize-w31-five-requests-two-cny --state live --log docs\reports\evidence\W3.1\server-live-2.log
.venv\Scripts\python.exe -u -B scripts\verify_w31_browser.py --state live --label live-2 --repeat-same-input
.venv\Scripts\python.exe -u -B scripts\authorized_w31.py --authorize-w31-five-requests-two-cny --state no-key --log docs\reports\evidence\W3.1\server-no-key.log
.venv\Scripts\python.exe -u -B scripts\verify_w31_browser.py --state no-key
.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

初次局部回归有9个子断言失败：原Qwen门禁测试未显式选provider，默认改DeepSeek后其未返回usage为null，与旧0断言冲突。保留所有原门禁断言并使这些Qwen测试显式选Qwen，另加DeepSeek缺授权/缺key/零外呼及null测试；没有放宽计时目标或篡改性能断言。之后57项局部通过，最终全量见第7节。原UI两Tab计数更新为3，保留未运行审查/无Plot/未启动服务器的原断言。原W2八测试文件未动。

## 4. 整份合同真实LLM结果、用量与时间

'''
    doc+='[完整成功响应与首轮失败保留](evidence/W3.1/full_contract_llm.json)、[逐字段复核](evidence/W3.1/full_contract_validation.json)、[同文复测](evidence/W3.1/reproducibility.json)、[文字PDF](evidence/W3.1/pdf_auto.json)。\n\n'
    doc+='|实测|规则秒|LLM秒|其他秒|服务合计秒|外部全程秒|30秒结果|\n|---|---:|---:|---:|---:|---:|---|\n'
    rows=[('TXT首次连接超时',failed,failed['click_to_report_seconds']),('TXT完整成功',live,live['click_to_report_seconds']),('TXT同文独立重复',{'timing_breakdown':repeat['timing_breakdown']},repeated['http_total_seconds']),('22页文字PDF完整成功',{'timing_breakdown':pdf['result']['timing_breakdown']},pdf['http_total_seconds']),('TXT无key规则',offline,offline['click_to_report_seconds'])]
    for label,item,elapsed in rows:
        t=item['timing_breakdown'];doc+=f"|{label}|{t['rule_seconds']}|{t['llm_seconds']}|{t['other_seconds']}|{t['total_seconds']}|{elapsed}|{'本次未破' if elapsed<30 else '本次超过'}|\n"
    doc+='\n外部全程：三次浏览器测量为点击到报告；同文重复与PDF为HTTP请求到完整响应，不能当浏览器时间。规则列含入口验证、输入保存/解析、预检、原W2图及主题筛选；服务合计含主要报告/JSON保存，最后计时元数据提交和HTTP/浏览器调度由外部测量覆盖。未把LLM剔出30秒。当前PDF规则耗时与W3旧24秒样本不同，不把两次负载差异归因于不存在的W2优化；本轮未改保护解析/检索模块。\n\n'
    doc+='|真实尝试|实际model|输入|输出|总token|缓存命中/未命中|结果|\n|---|---|---:|---:|---:|---|---|\n'
    for v in budget['ledger']:
        usage=v['usage'];cache=(llm.get('cache_usage') if v['file'].endswith('request-2.json') else repeat['llm_result'].get('cache_usage') if v['file'].endswith('request-3.json') else pdf['result']['llm_result'].get('cache_usage') if v['file'].endswith('request-4.json') else None)
        doc+=f"|{Path(v['file']).name}|{v.get('model')}|{usage.get('prompt_tokens')}|{usage.get('completion_tokens')}|{usage.get('total_tokens')}|{cache}|{v['status']} {v.get('failure_code') or ''}|\n"
    doc+='\nNone即供应商未返回的null，不估算也不补0。prompt_tokens包含缓存命中+未命中，不能再加一次。' +f"本轮4/5槽、3次通过校验、保守预留合计{budget['reserved_upper_sum_cny']}元≤2元；实际账单null/未知，预留不是扣费证据。"+' [独立预算账本摘要](evidence/W3.1/budget_summary.json)保留每槽时间/预留/usage；历史单条DeepSeek和MiniMax3槽独立且字节未变。\n\n'
    doc+='TXT完整正文5840字符，13段共5828字符，段间空白不混算；发送体另含完整原正文，逐段text与真实规则原文逐项相等，没有遗漏或截短。PDF完整正文13692字符、13段13680字符，同样无条款截短。候选仍每条最多3项/每项300字符，是局部候选上下文，不能称完整法规覆盖。\n\n'
    doc+='三条真实建议原文如下（clause_index为0基编号）：\n\n'
    doc+='```json\n'+json.dumps(llm['suggestions'],ensure_ascii=False,indent=2)+'\n```\n\n'
    doc+='三条通过严格JSON/重复键、条款ID、精确子串、候选ID、枚举及数值/法规名检查。仍是辅助意见，不是违法/有效性认定；原规则13条均未判定，不解释为安全。最多3重点建议不代表已逐项评价13条质量；输入全覆盖不是召回率。\n\n'
    doc+='同文两次input_sha256和完整request_body_sha256相同，实际model均deepseek-flash，3个建议条款ID及风险等级相同，但复核意见措辞不同，第二次总token9751而非9760。temperature=0并未保证逐字确定性；别名可更新，实际返回model与可用fingerprint分别记录，不以官网版本名替代实际model。[官方模型/价格](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)及[接口usage口径](https://api-docs.deepseek.com/api/create-chat-completion/)已保存带时间/HTTP状态/SHA的本地副本，见[provider_docs](evidence/W3.1/provider_docs/manifest.json)。\n\n'
    doc+='## 5. 模式三态与真实降级\n\n'
    doc+='|三态|真实证据|结果|\n|---|---|---|\n|有key且授权|[live-2](evidence/W3.1/browser_w3.1/live-2/results.json)|完整TXT模型success，实际建议/usage可见，下载一致|\n|无专用key|[no-key](evidence/W3.1/browser_w3.1/no-key/results.json)|skipped，0次尝试，实际model和token均null，页面明确未配置专用key|\n|已尝试后超时|[首次live](evidence/W3.1/browser_w3.1/live/results.json)|ConnectTimeout，1次失败，响应model/usage均null，规则和下载仍成功；这是实际网络超时，不是夹具|\n\n'
    doc+='没有额外发失效key请求；“失效或超时”以本次真实连接超时验证，其他HTTP认证/证据失效路径由离线测试验证并区分。MiniMax仍可显式切换，但当前3槽已满，后续新授权前不再外呼。日常start.bat只选默认provider、不注入key/不开收费开关；当前验收后服务保持无key规则状态，不把密钥持久化成自动收费配置。\n\n'
    doc+='三份浏览器记录page_errors=[]、browser_external_requests=[]；每份还如实保留一个本机Gradio队列SSE `net::ERR_ABORTED`，不能说所有网络请求均无失败。云API是后端授权外呼，不出现在浏览器网络列表，已单独进provider账本。页面明确完整合同外发范围和规则选择；域名不能证明出境，具体API处理地域/留存尚未核实，不作法律保证。\n\n'
    doc+='成功页截图：[模型/usage/建议](evidence/W3.1/browser_w3.1/live-2/03-llm-usage-and-suggestions.png)、[协作三卡](evidence/W3.1/browser_w3.1/live-2/04-collaboration.png)；对照：[无key](evidence/W3.1/browser_w3.1/no-key/02-report-mode.png)、[真实超时](evidence/W3.1/browser_w3.1/live/02-report-mode.png)。\n\n'
    doc+='实际浏览器下载：[成功MD](evidence/W3.1/browser_w3.1/live-2/actual-report.md)，SHA256 `'+live['report_download_sha256']+'`，与该UUID report.md逐字节相等。无key和超时目录也各有真实MD和哈希。\n\n'
    doc+='## 6. 04协作审查页的真实返回\n\n第三Tab已在浏览器实际打开：抽取success/13段、校验success/13段/规则指数null即未判定、报告success/正文已生成。JSON直接取本次extraction_result/compliance_result/report_result，不合成假结果。events实际为supervisor→clause_extractor→compliance_checker→aggregate→report_generator→finalize；这是有依赖的功能专家流水线，不冒充三个法律领域LLM并行。图后LLM单列success/skipped/failed、实际model/usage和降级原因，不将其token摊给规则节点。新审查提交时清空旧三卡和报告层，等待实际返回，不造时间戳或完成率。\n\n'
    doc+='## 7. 回归、数据与密钥保护\n\n'
    doc+='全套 **189 tests / OK**，包括原180项及新增9项；测试内部71.731秒，完整进程84.764353秒、exit=0。[全部原始输出](evidence/W3.1/all_tests_w3.1.txt)。测试含上游Gradio事件循环ResourceWarning，未隐藏警告；它不是失败，也不代表共享环境依赖冲突已修复。没有安装新依赖或全局包。\n\n'
    doc+=f"[完整性核验](evidence/W3.1/integrity_w3.1.json)：raw基线{integrity['raw_baseline_files']}，变化/缺失{len(integrity['changed_or_missing_raw'])}；W2保护文件{integrity['protected_w2_files']}，变化{len(integrity['changed_w2_files'])}；W3定稿及历史MiniMax/DeepSeek单条账本变化{len(integrity['changed_sealed_files'])}。\n\n"
    doc+='去密钥检查见 [secret_scan_w3.1.json](evidence/W3.1/secret_scan_w3.1.json)，只输出路径/行号/匹配类型，不输出值。真实key经不回显输入进入受限服务进程，停进程后不持久化；源码、命令行和报告无真实凭据。\n\n'
    doc+='## 8. W3硬指标最终结论与后续边界\n\n**W3 硬指标通过（本轮任务约定的完整真实LLM建议补测、三态、协作页、回归和数据保护范围）。** 证据是完整TXT浏览器真实建议、真实usage、实际下载和校验；不是把单条连通/测试夹具/预算预留当成功。另有完整文字PDF实测成功。两样本均未破30秒，但未证明任意合同或整个5–20页/扫描件代表集都达标，原同步审查API<2秒仍未满足。\n\n'
    doc+='这不等于官方七功能全部完成：①OCR未实现；②五场景LLM分类路由未实现；③真实功能专家协作及本轮状态页已实现，官方字面并行/领域专家/单步回放仍有差距；④版本对比、⑤业务五图、⑥注册个人库/MySQL、⑦自动邮件提醒均未实现。第1节C表给每项差距，G及1.3给各页处置，H列论文空白，I逐条判15项；未实现项没有被永久删除或默默解禁。\n\n'
    doc+='后续仅为待批准排期：2026-11 W4a确认正式标签/并行语义/版本偏差，做OCR与分类路由；12月W4b先MySQL/所有权/双模式，再版本对比；2027-01 W4c真实统计、五图和授权提醒；2月人工金标准/家族隔离/基线消融；3月性能、清洁环境复验与论文初稿；4月定稿、5/20分钟视频、许可与发布核查，4/21–4/30留缓冲。起止仍按官方2026-10-13至2027-04-30，11/23只是旧MVP安排，不是毕业设计截止。\n\n'
    doc+='需Yuki/主人及必要时导师决定的是21项冲突中的正式标签、阶段/领域专家与合法并行粒度、Gradio6与独立路由偏差、MySQL落地及性能计时契约。当前已把具体冲突及建议写入第1节，没有发外部消息，没有开始W4，也没有声称已经得到这些未来变更批准。\n'
    (ROOT/'docs/reports/W3.1_report.md').write_text(doc,encoding='utf-8')
    print('W3.1 report assembled from evidence; W3_report.md untouched.')

if __name__=='__main__':main()
