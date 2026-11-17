"""Render W40 documentation from receipts; missing measurements stay pending."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.w40_evidence_reference import load_receipt
BASE=ROOT/'docs/reports/evidence/W40'
APPENDIX=ROOT/'docs/appendix/毕设-附录-系统与实验全记录-2026-11-17.md'


def read(name,default=None):
    p=BASE/name
    return load_receipt(p) if p.is_file() else default


def measured(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':'))


def timeline():
    rows=[
    ('W1','数据类型分账、预处理、图连通骨架','W1_report.md','骨架连通不等于真实审查效果。'),
    ('W2','真实规则Agent、本地检索与中文公开模板','W2_report.md','规则链路落地；当时尚未接入LLM。'),
    ('W3','业务API、上传报告下载与可选LLM','W3_report.md','真实规则链路可用；首次云端失败记录保留。'),
    ('W3.1','DeepSeek整份合同接缝补测','W3.1_report.md','指定样本真实响应成功，不构成普适准确率。'),
    ('W4','MySQL持久化与原生多页工作台','W4_report.md','业务实现与真实长期使用验收分别记账。'),
    ('W5','认证、提醒、人工协议和本地字体','W5_round1_report.md','真实履约事实不足；人工标签不预填。'),
    ('W6','定向清单未见专项归档',None,'完成状态pending，不能补造轮次成果。'),
    ('W7','结构OCR、降级与安全审计','W7_round1_report.md','工程路径验证不等于广泛扫描件质量金标准。'),
    ('W8','OCR回填、去重、次序与资源验证','W8_round1_report.md','稳定时限与真实履约缺口保留。'),
    ('W9','对抗性自审、图像PDF端到端与真扫描来源','W9_round1_report.md','合成退化与真实原件分别统计。'),
    ('W10','OCR原生补测与来源复核','W10_completion_20261105.md','将受测源码与新旧实验收据区分。'),
    ('W11','公开扫描、格式条款、版本配对与CPU边界','W11_completion_20261105.md','AI页标注不冒充人工标注。'),
    ('W12','人工复核、交付资产、OCR及风险条款评测','W12_completion_20261106.md','原始证据保留，人工效果结论按实际输入。'),
    ('W13','工作台、开题编排与回放','W13_completion_20261107.md','交互与编排实现不替代法律效果评测。'),
    ('W14','CI、数字守门、数据库与文档核对','W14_completion_20261107.md','跳过与未验不当成通过。'),
    ('W15','缺陷修复、迁移校验与隔离真库回归','W15_completion_20261108.md','主库升级与隔离迁移明确区分。'),
    ('W16','空白模板、建议接缝、提醒状态与走查','W16_completion_20261108.md','材料不足不判断为低风险，发送状态不等于投递。'),
    ('W17','模板判据、建议采纳台账与原文回写','W17_completion_20261108.md','采纳操作不等于法律结论成立。'),
    ('W18','合同包、候选义务与建议闭环','W18_completion.md','候选日期不能充当真实履约事实。'),
    ('W19','独占MySQL交付走查与召回材料','W19_交付走查记录_20261109.md','本机复用依赖的走查不等于新电脑安装验收。'),
    ('W20','数字巡检与规则召回基线','W20_规则召回基线_20261109.md','规则效果、候选检索与人工复核分开。'),
    ('W21','绝对免责限定与未判定语义','W21_未判定语义一致性_20261109.md','未命中不表示无风险。'),
    ('W22','规则改动准入门禁','W22_规则改动准入门禁_20261109.md','历史漏判硬门禁未过，如实退出，不降阈值。'),
    ('W23','门禁分域与免责召回规格','W23_规则门禁分域说明_20261109.md','范围内、范围外和语料缺陷分别记账。'),
    ('W24','ARTICLE主句与列举证据','W24_绝对免责条款级上下文_20261109.md','保留结构关系，不能仅靠拓宽关键词。'),
    ('W25','场景重点展示','evidence/W25/scenario_focus_20261109/checks.json','展示变化不等于新增语义判断能力。'),
    ('W26','只读覆盖与检索评测','W26_检索召回与法条覆盖评测_20261109.md','覆盖、排序与法律适用不能混为一谈。'),
    ('W27','规则门禁分类与对照','evidence/W27/rule_gate_class_20261110/checks.json','分域通过不删除严格兜底与未解缺口。'),
    ('W28','冻结引文评测和离线溯源','W28_检索门禁与召回评测_20261110.md','自监督引文对照不等于真实合同人工金标准。'),
    ('W29','引用映射、收窄入库与覆盖分账','W29_B_收窄入库复测_20261111.md','候选快照未激活，覆盖不等于召回。'),
    ('W30','排序诊断、独立公开文书与转正预演','W30_report.md','正式库等待owner确认，人工抽检未完成。'),
    ('W31','显式prior_law、真MySQL与浏览器闭环','W31_report.md','实验排序没有切换产品默认lexical。'),
    ('W32','方向schema、缓存、故障回退与产品落点','W32_report.md','方向效果pending；历史零线与现行规则分栏。'),
    ('W33','排序优化','W33_report.md','阶段目标达成，不冒称所有原始返回逐字相同。'),
    ('W34','扩库与标题归一','W34_report.md','覆盖增加，排序硬门禁未通过。'),
    ('W34b','新旧条文降级与同分母复核','W34b_report.md','恢复大部分旧位次，仍未达到不退步门槛。'),
    ('W34c','条文级豁免收紧与残余诊断','W34c_report.md','候选未准入；多法并列无唯一机械选择信号。'),
    ('W35','CCL-DRR公开配对基准','W35_report.md','相对红线通过，整体仍继承W34候选门禁失败。'),
    ('W36','规则对应法条依据并列','W36_report.md','依据线索不输出针对输入合同的效力认定。'),
    ('W37','双人CSV接入口与离线指标','W37_report.md','人工列为空，准确率尚不存在。'),
    ('W38','定向检查仅见任务书',None,'未见报告/证据，交付状态pending。'),
    ('W39','两个文档未形成',None,'W40开工检查确认需补齐；不以作废指令继续施工。'),
    ('W40','账户入口、文档、快照对照与构建闸门','W40_report.md','本轮结果以W40门禁收据为准，不宣称整体全部通过。')]
    return rows


def main():
    start=read('start.json');before=read('before/pytest-r3/command.json')
    numbers=read('before/numbers/stdout.log')
    direction=json.loads((ROOT/'docs/reports/evidence/W37/direction_human_eval.json').read_text(encoding='utf-8'))
    w34=json.loads((ROOT/'docs/reports/evidence/W34c/checks.json').read_text(encoding='utf-8'))
    w35=json.loads((ROOT/'docs/reports/evidence/W35/checks.json').read_text(encoding='utf-8'))
    promotion=json.loads((ROOT/'docs/reports/evidence/W30/promotion_20261112/checks.json').read_text(encoding='utf-8'))
    alignment=read('corpus_alignment.json');checks=read('checks.json');guard=read('index_guard.json')
    successful=[]
    for p in sorted((BASE/'ui').glob('e2e_*/checks.json')):
        value=json.loads(p.read_text(encoding='utf-8'))
        if value.get('completed') and value.get('exit_code')==0:successful.append((p,value))
    ui_path,ui=successful[-1]
    ui_ref=ui_path.relative_to(ROOT).as_posix()
    after=read('after/pytest/command.json')
    regression=after.get('pytest_summary','pending') if after else 'pending（最终回归尚未执行）'
    total=len(numbers['checks'])+numbers['withdrawn_count']
    corpus_note='pending：本轮语料对照尚未完成；不能预设额外条目不影响论文指标。'
    if alignment:
        corpus_note=alignment['documentation_summary']
        corpus_note+='\n\n同分母复核单独列出；不得直接比较上表不同gold分母的MRR：\n\n| 模式/集合 | 共同在库期望对 | default hit@3 / MRR | r5 hit@3 / MRR |\n|---|---|---|---|\n'
        for mode,by_dataset in alignment['retrieval_comparisons'].items():
            for dataset,comparison in by_dataset.items():
                a,b=comparison['common_denominator_default'],comparison['common_denominator_r5']
                corpus_note+=f"| {mode}/{dataset} | {a['judged_pairs']} | {a['hit_at_3']} / {a['mrr']} | {b['hit_at_3']} / {b['mrr']} |\n"
        corpus_note+='\n覆盖按通过原eligible_law的记录计算。上游候选文件里写有某条法名/条号，不代表该条通过入库筛选；因此不能拿未过滤文件的法名计数声称default也覆盖46/55。以上是本轮现代码的两个快照对照；不是W34c扩大候选快照的准入重跑。'
    guard_note='pending：索引构建闸门尚未完成；以最终index_guard.json为准。'
    if guard:guard_note=guard['documentation_summary']
    differences=read('differences.json',[])
    difference_table='| 项目 | 指令所述 | 本轮实况 | 来源 |\n|---|---|---|---|\n'
    for row in differences:
        values=[row[key] for key in ('item','stated','observed','source')]
        difference_table+='| '+' | '.join((measured(v) if not isinstance(v,str) else v).replace('|','／').replace('\n',' ') for v in values)+' |\n'
    original=subprocess.run(['git','show',start['head']+':README.md'],cwd=ROOT,check=True,capture_output=True).stdout.decode('utf-8')
    prefix=original.split('## 主控文档',1)[0].rstrip()
    readme=f'''{prefix}

本系统辅助合同初审：读取合同、定位可疑条款、给出可回查的候选依据链。工程功能、人工法律判断与模型效果分别验收。

## 主控文档

[项目总览](项目文件/README.md)保留原始里程碑；运行方式以本文和[运行说明](docs/runtime.md)为准。[系统与实验全记录附录](docs/appendix/毕设-附录-系统与实验全记录-2026-11-17.md)串联实现、门禁、证据与负结果。本轮依据W40，W39没有形成这两个文档的交付。

## 当前系统

LangGraph编排Supervisor与条款提取、合规检查、报告生成Specialist；可选场景路由与抽取并行。解析后先在合规节点内完成本地候选检索与规则定位，再汇聚报告。规则信号不是违法概率，候选法条不是已确认适用法条。

方向层独立读取既有候选和录制缓存，只回答`obligor / direction / condition`，附原文证据；不改规则分数、不作效力认定。报告页把原文、规则信号、候选溯源、规则对应依据和独立建议分区呈现。一般LLM建议与方向三字段是不同任务。

原有业务页继续使用原生Gradio；另有人工复核评测页。顶部身份条读取现有Cookie会话：游客可进入[登录/注册与账户维护](/account)，登录后显示账号与退出。个人库的“登录/注册”“认领匿名记录”分成独立页签，认领必须手动确认。`/account/security`仍兼容；没有新增登录态存储，也没有整页SPA改造。

本轮独占真实MySQL、真实Chrome完成游客审查、注册、认领、退出、再次登录、续期、跨身份拒绝与离线下载；共{len(ui['shots'])}张页面截图（`{ui_ref}`的`shots`）。这是隔离实例验收，不是对主库的写入或正式切换。

## 官方七功能进度

| 功能 | 已实现及已验证范围 | 证据 | 仍未完成的验收 |
|---|---|---|---|
| OCR扫描识别 | 文字层优先、结构OCR与降级；有公开扫描件实测 | [W12 F](docs/reports/W12_F_扫描件OCR实测.md) | 复杂表格与更广样本的真人金标准pending |
| 六场景识别 | 规则路由与证据展示；不等于独立模型分类 | `src/agents/scenario.py::DEFAULT_SCENARIO_LABELS`、W25证据 | 独立双人标注下的识别效果pending |
| 多Agent协作 | 顺序/并行编排、重试、事件与回放 | [W13](docs/reports/W13_completion_20261107.md)、`src/agents/supervisor.py` | 不宣称已完成专家模型协商或通用法律准确率 |
| 版本对比 | 文本、条款与风险对照；有配对测试和复核界面 | [W11版本评测](docs/reports/W11_C_版本对比评测.md) | 已签真实修订合同的独立人工代表集pending |
| 数据可视化 | 原生页面展示真实身份作用域统计，并列分母、来源与样本不足 | `src/services/analytics.py`及工作台实现 | 长期真实业务记录下的完整使用验收pending |
| 免登录、注册与个人库 | Cookie认证、资料隔离、匿名记录认领、维护与续期；本轮真MySQL点击已验 | [W40 UI证据]({ui_ref})、[W5](docs/reports/W5_round1_report.md) | 主库长期使用与真实邮件投递未验收 |
| 履约提醒与到期预警 | 可追溯人工日期、站内通知、调度与幂等；邮件发送代码已实现 | `src/services/due_dates.py`、`src/notify/mail.py`及W16报告 | 真实事项/原文日期与长期调度pending；SMTP需双开关且尚无真实投递验收 |

邮件能力应表述为“已实现、opt-in双开关、未启用未实投递验收”，不能写“未实现”。实现与本轮关闭发送可同时成立；SMTP接受也不能证明收件箱实际送达。

## 启动与使用

以下命令在仓库根执行。先备好已有Python环境、本机MySQL和授权使用的本地语料/索引；raw、processed和运行索引不随Git完整交付。新电脑安装与本轮复用环境验收是不同范围。

```powershell
Set-Location -LiteralPath 'D:\\ZM\\基于多Agent协作的合同合规审查系统'
if (-not (Test-Path -LiteralPath .env)) {{ Copy-Item -LiteralPath env.example -Destination .env }}
```

仅在本机填写`.env`，不要覆盖已有配置、不要把值入库。必须核对的键名：`CONTRACT_REVIEW_HOST`、`CONTRACT_REVIEW_PORT`、`CONTRACT_REVIEW_DB_HOST`、`CONTRACT_REVIEW_DB_PORT`、`CONTRACT_REVIEW_DB_USER`、`CONTRACT_REVIEW_DB_NAME`、`CONTRACT_REVIEW_DB_PASSWORD`、`CONTRACT_REVIEW_JWT_SECRET`。OCR可选键见`env.example`；模型、预算和邮件键见[运行说明](docs/runtime.md)与对应源码，默认不授予外呼权限。

双击根目录`一键启动.cmd`，或执行`cmd /d /c .\\start.bat`；入口等待页面可访问后打开工作台。索引未就绪时按界面提示处理，不能把索引准备时间藏进单份审查时间。账户入口为`/account`，返回个人库路径为`/ui/08-auth-library/`。

本轮实际组合回归命令如下，在仓库外复制项目中执行，避免测试夹具或Chroma读写影响原项目；准备与复跑命令见附录。不要把裸跑数与组合数混比。

```powershell
.venv\\Scripts\\python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py
.venv\\Scripts\\python.exe -B scripts/w13_verify_numbers.py --format json
```

基线实跑：{before['pytest_summary']}（`docs/reports/evidence/W40/before/pytest-r3/command.json::pytest`）。最终回归：{regression}。数字守门实跑{total}项：matches={numbers['matches']}、mismatches={numbers['mismatches']}、withdrawn={numbers['withdrawn_count']}；total按活动checks与withdrawn相加（`before/numbers/stdout.log`）。这些不是法律效果指标。

### 复现首次交付走查

既有入口`cmd /d /c .\\scripts\\accept_w31.cmd`需要本机现有MySQL、Chrome、Playwright及对应数据；它会建立新独占实例并留证，不应在当前冻结目录直接重跑。W40在外部源码与物理索引副本中复用该生命周期；[验收原理](docs/reports/W31_e2e_README.md)与附录给出本轮入口。没有录制视频，截图序列不等于完整视频交付。

### 复现路径

公开来源与许可见[data/raw/_sources.md](data/raw/_sources.md)。`scripts/w12_contract_collector.py`负责受控公开材料采集，`scripts/preprocess_data.py`负责规范化，`scripts/w29_narrow_ingest.py`保留候选筛选/入库流程，`scripts/w31_ranking_bench.py`和`scripts/w35_ccl_bench.py`提供检索评测，`scripts/w37_direction_human_eval.py`只读取真人标注。W40期间不执行采集、全库索引重建、模型调用或正式库切换。

## LLM 实际状态

[W3.1](docs/reports/W3.1_report.md)记录过通用建议接缝的真实成功响应，仅证明指定样本管线通；不能移作方向模型效果证据。W37冻结方向基准实读`human_reviewed={direction['human_reviewed']}`、`recorded_model_responses={direction['recorded_model_responses']}`、`model_pairs={direction['model_pairs']}`（`docs/reports/evidence/W37/direction_human_eval.json`同名字段）。三字段`judged_pairs=0`，`accuracy=null`、`accuracy_status=pending_human_labels`：准确率尚不存在，不能写成0。

方向人审需双人独立标注与仲裁，不能用模型列或CCL近似映射回填。当前离线不确定回退、故障测试及字节一致回放不构成真实语义能力证明。本轮`provider_response_calls=0`、`external_requests=0`、`actual_model=null`，来源为本轮进程与浏览器收据；不代表其他进程在同一时段的网络活动。

## 数据与验证

系统默认与r5属于同一项目法规语料在不同阶段的快照，不是两个独立语料实验。物理文件、准入集合、审查日期和排序模式必须随论文数字一起引用。

{corpus_note}

gold与独立公开文书评测的用途是候选检索；CCL-DRR是上游生成条款的标准配对，不是真实合同的人工法律审查。CCL的test/dev原始行分母与“在库可判定对”分母不同，重复行权重与缺覆盖不能隐去。具体数字、同分母比较及引用/family/排序三套口径见附录，不能互相换算。

### 已知限制与负结果

- W34/W34b/W34c保留覆盖收益，但同分母位次/MRR仍未全部恢复；`status={w34['status']}`、`activated={measured(w34['activated'])}`、`formal_writes={w34['formal_writes']}`（W34c/checks.json）。不是“扩库后检索更准”。
- W35整体`{w35['status']}`，唯一未过项`{w35['failures'][0]}`；第三方相对红线不替代旧集准入。
- 多法并列查询没有唯一机械选择信号，不能根据评测答案挑法；原诊断见W34c/multiple_diagnostic.json。
- 邮件发送已实现，但本轮未启用；真实投递、真实履约事项和长期调度未完成验收。
- 正式库仍`{promotion['status']}`、activated={measured(promotion['activated'])}、formal_writes={promotion['formal_writes']}（W30/promotion_20261112/checks.json）；隔离验收不能称为正式上线。
- 方向准确率尚不存在；W38定向检查未见交付报告，不替后续录制或人审编结论。
- 两个阶段的法规快照不可混标；时效/来源不足的记录不能猜状态。语料差异结论以本轮复算为准。
- 开工前已有一份Chroma SQLite与批准字节基线不符。本轮不覆盖原库；索引闸门源码又与保护清单存在授权范围冲突，G3必须保留原字面结果，不能自动改绿。
- {guard_note}

## 目录

| 路径 | 内容 |
|---|---|
| `src/agents/`、`src/rag/` | 规则链路、依据挂载、本地候选检索与快照筛选 |
| `src/auth/`、`src/persistence/`、`src/notify/` | 认证、持久化与opt-in邮件 |
| `src/api/`、`src/ui/` | 同源接口、原生Gradio页面和独立账户入口 |
| `scripts/`、`tests/` | 复现、受控采集、评测与隔离回归 |
| `data/raw/`、`data/processed/`、`data/indexes/` | 原始资料、规范化语料与本机快照；不是Git克隆自带的完整数据包 |
| `docs/design/` | Open Design原静态稿、产品样式与本地字体 |
| `docs/reports/`、`docs/appendix/` | 各轮报告、原始证据与本轮自足附录 |

## 协作与禁止项

本轮只按W40授权范围更新，不改规则、排序、样本、标签或旧证据；不写原`data/`与`.runtime/`，不替换索引批准基线，不切正式库，不push。W15文档明文凭据清理由W40 §8.5单独授权，只清当前文本，不重写Git历史。

### 引用与致谢

公开合同来源为北京市市场监管局与首都之窗，需保留原机关、许可和来源台账。[CCL-DRR](https://github.com/im1129/CCL-DRR)提供上游生成条款与候选法条，[CUAD](https://github.com/TheAtticusProject/cuad)提供英文合同标注；另有[china-law-mcp](https://github.com/thu-lawyer/china-law-mcp)和[行政诉讼案例索引](https://github.com/thu-lawyer/xingzheng-susongfa-case-index)。获取方式、附条件非商业署名与再分发限制以本地来源台账和上游许可原件为准，不把生成条款、法条或案例行数写成完整合同数。本轮离线读取，没有重新下载或在线认证法律时效。

最后更新：2026-11-17；最终门禁、未验事项与受测源码见W40报告。
'''
    (ROOT/'README.md').write_text(readme,encoding='utf-8',newline='\n')
    rows=timeline();time_table='| 轮次 | 目标与做了什么 | 结论 | 留下的报告/证据 |\n|---|---|---|---|\n'
    evidence_table='| 轮次/证据 | 回答的问题 | 内容SHA-256 |\n|---|---|---|\n'
    for phase,goal,source,conclusion in rows:
        path=ROOT/'docs/reports'/source if source else None
        exists=bool(path and (path.is_file() or phase=='W40'))
        ref='`docs/reports/'+source+'`' if exists else 'pending：未见该轮独立交付文件'
        time_table+=f'| {phase} | {goal} | {conclusion} | {ref} |\n'
        # W40 report and appendix refer to one another; do not create a cyclic
        # content-hash dependency. A separate final manifest binds both files.
        content_hash=sha256(path.read_bytes()).hexdigest() if exists and phase!='W40' else ('见W40/final_manifest.json' if phase=='W40' else 'pending')
        evidence_table+=f'| {phase}：{ref} | {conclusion} | '+content_hash+' |\n'
    if checks:
        gate_table='| 门禁 | 判据 | 实测 | 是否达成 | 证据 |\n|---|---|---|---|---|\n'
        for key,value in checks['gates'].items():gate_table+=f'| {key} | {value["criterion"]} | {value["summary"]} | '+('通过' if value['passed'] else '未通过')+f' | `docs/reports/evidence/W40/checks.json::gates.{key}` |\n'
    else:
        gate_table=f'''| 判据 | 阈值/口径 | 当前实测 | 是否达成 | 证据 |
|---|---|---|---|---|
| 回归 | 组合命令不低于开工基线，失败为零 | 基线{before['pytest_summary']}；最终{regression} | 最终pending | W40/before/pytest-r3/command.json::pytest |
| 数字守门 | total/matches/mismatches/withdrawn | {total}/{numbers['matches']}/{numbers['mismatches']}/{numbers['withdrawn_count']} | 基线通过，最终pending | W40/before/numbers/stdout.log |
| 保护面 | W34c集合继承W36唯一已批哈希 | 开工前SQLite不符；本轮源码例外另记 | 原字面未通过 | W40/start.json::preexisting_protected_drift |
| 冻结面 | 六个源与历史树摘要不变 | 已取得开工快照 | 最终pending | W40/start.json::frozen_files/frozen_trees |
| UI作用域 | 真MySQL、真实点击、独占进程 | {len(ui['shots'])}张截图，completed=true | 通过本轮UI范围 | {ui_ref} |
| 索引构建 | 超限拒绝、工作集受控 | {guard_note} | pending | W40/index_guard.json（生成后） |'''
    appendix=f'''# 毕设附录：系统与实验全记录（2026-11-17）

本附录记录“实现了什么、测过什么、未通过什么、还缺什么输入”。工程回归不是法律准确率；覆盖不是召回，召回不是适用性。当前文档由本轮真实收据和原始报告生成，补测中的项目明确写pending，不把缺测转为零。

## 1. 实验时间线

{time_table}

## 2. 门禁判据与实际值

{gate_table}

本轮先冻结字节，再启动测试。源码、测试可写夹具和物理索引都在仓库外副本，原data、runtime和旧证据拒绝写入。第一次副本遗漏域规则JSON，随后发现eval与raw路径约束缺口；失败原件保留，补齐副本后用原测试重新验证，不改测试标准。裸跑与含W34专项是不同分母，本轮采用任务书指定组合命令。

W34c旧门禁的负结果不能被本轮工程回归覆盖：G1–G4分别是gold、独立集、CCL test、CCL dev上的同分母排序约束。W34c保留候选未准入；W35唯一失败项为`{w35['failures'][0]}`。这些不是W40新增失败，也没有改写为通过。

## 3. 已知限制与负结果

| 现象 | 有证据的原因/边界 | 处置或未处置 |
|---|---|---|
| W34/W34b/W34c扩库未准入 | 覆盖收益不等于旧对位次恢复；W34c/checks.json的排序红项保留 | 不激活、不写正式库；保留负结果 |
| W35整体未过 | CCL相对红线通过不能抹去W34_candidate_existing_gates=false | 原始失败保留，不改阈值 |
| 多法并列缺乏唯一选择信号 | W34c/multiple_diagnostic.json：同时明确引用的family无法靠答案反挑 | 仅诊断，未改法名选择器 |
| 方向准确率尚不存在 | W37/direction_human_eval.json：human_reviewed={direction['human_reviewed']}，三字段judged_pairs=0，accuracy=null | pending_human_labels；需双人独立标注与仲裁、真实录制来源 |
| 邮件未启用、未真实投递验收 | SMTPMailer已有opt-in双开关；本轮隔离进程关闭发送 | 不宣称未实现，也不宣称已经送达 |
| 正式库未切换 | W30/promotion_20261112/checks.json的{promotion['status']} | 需owner确认，formal_writes仍为{promotion['formal_writes']} |
| 默认与论文快照不完全同内容 | 同一项目法规语料的两个阶段快照；可入库集合与排序均须复算 | {corpus_note} |
| 时效或来源不足 | 不能由期望法条、标题相似或生成标签推断法律状态 | 只给有出处的补证建议，不改数据 |
| 历史大规模原生崩溃 | W40指令记录过大索引触发0xC0000005；本轮禁止重现全量 | {guard_note} |
| 保护字节基线差异 | W40开始前已有SQLite哈希不符，index.py又被本轮明确要求变更 | 原字面G3不能自动改绿；未修库或接纳新哈希 |

CCL-DRR条款来自法条生成，其标准配对词面重合不能推成真实合同语义审查能力。上游质检不等于本项目独立人工标注。本轮无SOTA比较，也不新增模型效果结论。

## 4. 证据索引

{evidence_table}

关键本轮证据：`docs/reports/evidence/W40/start.json`绑定开工字节与时间；`before/pytest-r3/command.json`绑定组合回归；`before/numbers/stdout.log`保留完整数字守门输出；`{ui_ref}`绑定独占MySQL和真实浏览器。W40完整下载文件只留仓库外工作区，证据记录SHA、字节数与指标，不在报告中复制第三方合同全文。

## 5. 三套口径对照

以下分表说明，不能换分母或把不同单位的coverage并列排序比较。

### 表一：引用口径

| 统计单位 | 分母与版本 | 分子/解释 | 来源 |
|---|---|---|---|
| 书名号引用出现次数 | W29的total_references；重复引用保留频次 | presence与eligibility分别统计；不是合同数、不是召回 | W29/citation_map_20261111_v3_r5/coverage_report.json |

### 表二：family口径

| 统计单位 | 可复核输入 | 当前结论 | 不可混比之处 |
|---|---|---|---|
| 操作方family统计 | 尚未找到对应原始台账与完整去重/归一策略 | 本轮实测pending；任务书提供的分母与比率只作stated项 | 不从引用次数直接换算，不反算分子 |

### 表三：排序口径

| 指标 | 计算及分母 | 含义与限制 | 来源 |
|---|---|---|---|
| hit@k | 每个可判定期望对是否进入前k；必须标明集合、模式与快照 | 是候选排序计数，不是法律正确性 | W31/ranking及本轮corpus_alignment.json |
| recall@3 | hit@3 / judged_pairs | 与语料存在覆盖是不同问题 | 同上recall字段 |
| MRR | 按原评测top10截断口径，对倒数位次求均值；未返回贡献零 | 必须同分母比较，新增覆盖不能掩盖旧对退步 | W35报告及W34c同分母收据 |

产品默认lexical，prior与prior_law是显式实验模式。W31归档数字与W33之后的新代码不能混标为同一次实验。规则也有两栏：W12历史零线属于旧实现；现行W21/W24之后结果另列，依据`docs/reports/evidence/W32/baseline_correction_20261113.md`及其中current/archived对跑，不改写历史原件。

{corpus_note}

## 6. 复现命令清单

工作目录为`D:\\ZM\\基于多Agent协作的合同合规审查系统`；使用项目现有`.venv\\Scripts\\python.exe -B`。验证副本、MySQL实例与输出必须新建，不能覆盖旧证据。准备完整公开材料、原始法规快照、既有索引、现有Chrome/MySQL/Playwright；本轮不安装依赖、不下载模型。

```powershell
Set-Location -LiteralPath 'D:\\ZM\\基于多Agent协作的合同合规审查系统'
$w40Stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$w40Project = Join-Path $env:TEMP "w40-replay-$w40Stamp"
$w40Evidence = "docs/reports/evidence/W40/replay-$w40Stamp"
.venv\\Scripts\\python.exe -B scripts/w40_prepare_validation.py --profile current --project $w40Project --receipt "$w40Evidence/copy.json"
.venv\\Scripts\\python.exe -B docs/reports/evidence/W40/runner.py --out "$w40Evidence/supervisor" launch -- scripts/w40_reproduce.py --project $w40Project --out "$w40Evidence/run"
.venv\\Scripts\\python.exe -B docs/reports/evidence/W40/runner.py --out "$w40Evidence/supervisor" status
```

最后一条查询后台进度，完成前可重复查询同一路径。`w40_reproduce.py`顺序执行下列已分别实跑的负载，避免多个大任务并发：指定组合pytest、数字门禁、两快照×三模式（每次独立进程）、20,001拒绝与新20,000片资源测试、真MySQL与Chrome。准备工具和各子命令本轮已实际使用；组合调度入口做语法/CLI检查，不宣称又完整重复一轮。首次复制需要磁盘空间，原资料/模型/原生索引取本机已有输入；测试不借此下载依赖。`copy.json`明确副本路径与归档指纹；runner保留命令、stdout、源SHA、OS内存峰值、网络审计与退出码。失败必须查看对应原始stdout，不删除失败记录。

要单独重跑真MySQL，可在同一PowerShell会话复制以下命令；每次使用新证据目录，不与上述完整调度并发：

```powershell
.venv\\Scripts\\python.exe -B docs/reports/evidence/W40/runner.py --out "$w40Evidence/mysql-only" --cwd $w40Project launch -- scripts/w40_ui_acceptance.py --run --out-root "$PWD/$w40Evidence/ui" --base-root "$w40Project/mysql-only"
.venv\\Scripts\\python.exe -B docs/reports/evidence/W40/runner.py --out "$w40Evidence/mysql-only" status
```

该入口沿用W31独占端口、PID/datadir核验和只停止自有进程策略。临时凭据仅供外部新实例使用；不读本机.env，不修改主库。原始W31启动器是历史入口，不在其冻结目录重跑。报告和仓库只保存指纹、指标与视口截图，完整第三方合同/下载文件留在外部工作区。

## 7. 未完成与所需输入

| 缺什么 | 需要谁/何种输入 | 影响的结论 |
|---|---|---|
| 方向人工基准 | 主人与第二位标注人独立填写，再按协议仲裁 | 方向准确率仍pending/null |
| 真实录制的来源与覆盖 | 操作方提供真实响应及原请求绑定；本轮不调用模型 | 管线可回放不能证明语义效果 |
| 正式库切换授权 | owner确认与运维步骤 | 不能宣称候选已进正式库 |
| family统计原件 | 操作方给原始台账、归一与去重规则 | family coverage不能当本轮实测 |
| 权威时效补证 | 官方来源、来源种类、状态和三日期 | 缺证记录不能猜成现行有效 |
| SMTP真实投递 | owner配置并授权发送、实际收件确认 | 已实现不等于已投递 |
| 真实履约事实与长期运行 | 实际事项、原文依据、真实到期日与调度记录 | 站内/发送逻辑不代表长期业务验收 |
| 论文正文同步 | 作者更新正文相应章节；本轮只补README与附录 | 不能宣称原说明书全部同步 |
| 完整演示视频 | owner确定录制与验收，现有脚本/截图不能替代 | 完整视频交付pending |
| 可信索引字节基线与保护例外 | owner确认；本轮不修库、不修改旧基线 | G3原字面差异保留 |

## 8. 与W40指令的差异表

以下由`docs/reports/evidence/W40/differences.json`直接渲染；stated为任务描述，不冒充本轮实测。正在执行的项目在最终报告前补齐observed字段。

{difference_table}
'''
    APPENDIX.parent.mkdir(parents=True,exist_ok=True)
    APPENDIX.write_text(appendix.rstrip()+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'README_bytes':(ROOT/'README.md').stat().st_size,'appendix_bytes':APPENDIX.stat().st_size,
        'corpus_alignment_present':alignment is not None,'final_checks_present':checks is not None,'ui_evidence':ui_ref},ensure_ascii=False))


if __name__=='__main__':main()
