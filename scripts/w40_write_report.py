"""Render the twelve W40 delivery answers from actual receipts and path audits."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.w40_evidence_reference import load_receipt
BASE=ROOT/'docs/reports/evidence/W40'
APPENDIX=ROOT/'docs/appendix/毕设-附录-系统与实验全记录-2026-11-17.md'


def read(name):return load_receipt(BASE/name)
def cell(value):return str(value).replace('|','／').replace('\n',' ')
def table(headers,rows):
    return '| '+' | '.join(headers)+' |\n|'+'|'.join('---' for _ in headers)+'|\n'+''.join('| '+' | '.join(cell(v) for v in row)+' |\n' for row in rows)
def line(path,needle):
    return next(i for i,t in enumerate((ROOT/path).read_text('utf-8').splitlines(),1) if needle in t)


def main():
    start=read('start.json');checks=read('checks.json');bounds=read('boundaries.json');corpus=read('corpus_alignment.json');guard=read('index_guard.json')
    ui_index=read('ui_index.json');ui=json.loads((ROOT/ui_index['receipt']).read_text('utf-8'))
    before=read('before/pytest-r3/command.json');after=read('after/pytest/command.json');diff=read('differences.json')
    entries=[
        ('src/api/account.py',line('src/api/account.py','@app.get("/account",'),'完整/account入口、兼容旧路径，共享身份条与原auth_forms；保留维护处理器'),
        ('src/ui/app.py',line('src/ui/app.py','def mount_identity_bar'),'Gradio顶栏挂载同源Cookie身份；复用共享HTML/JS'),
        ('src/ui/workspace.py',line('src/ui/workspace.py','def _blocks'),'原生页统一挂载身份条，拆账户/认领页签，补人工复核页'),
        ('src/rag/index.py',line('src/rag/index.py','def build_index'),'仅构建函数：默认20000/64，超量原生打开前拒绝，保留既有快照复用'),
        ('README.md',1,'保留原标题及8个H2，更新运行、七功能、快照与负结果'),
        (APPENDIX.relative_to(ROOT).as_posix(),1,'新建8节自足附录，串联历史、判据、证据、三套单位、复现与缺口'),
        ('docs/plans/毕设-W15-Codex-开工指令-2026-11-07.md',line('docs/plans/毕设-W15-Codex-开工指令-2026-11-07.md','凭据见本机'),'W40 §8.5明确额外授权：只清当前文本1处明文，不改历史'),
        ('docs/reports/W40_report.md',1,'本轮12项回报；不把未过G3改写为通过')]
    meanings={
        'w40_prepare_validation.py':'按初始Git快照导出外部源/物理索引与夹具，支持current叠加；避免原data/runtime写入',
        'w40_ui_acceptance.py':'复用W31独占MySQL生命周期，真实Chrome做注册/认领/登录/续期/隔离/离线',
        'w40_corpus_alignment.py':'原eligible_law盘点与冻结题对检索，记录每对覆盖/位次与补证线索',
        'w40_run_measurements.py':'两快照三模式逐个进程执行，避免多个大任务并行',
        'w40_index_guard_probe.py':'真实20,000新分片及20,001拒绝的OS资源实测',
        'w40_audit.py':'重算保护面、源AST、9项门禁与差异表，保留原字面失败',
        'w40_reproduce.py':'组合顺序调度已分别实跑负载；新增入口仅语法/CLI检查，不冒充再跑整轮',
        'w40_write_docs.py':'从原件和W40收据生成README/8节附录，缺项保持pending',
        'w40_write_report.py':'从收据生成此12项报告与逐文件变更清单'}
    for path in sorted((ROOT/'scripts').glob('w40_*.py')):entries.append((path.relative_to(ROOT).as_posix(),1,meanings[path.name]))
    for path in sorted((ROOT/'tests').glob('test_w40_*.py')):entries.append((path.relative_to(ROOT).as_posix(),1,
        '真实现有Cookie/API与10页身份组件验证' if 'auth_ui' in path.name else '原生打开前拒绝、可入库计数、边界/类型/复用/增量/部分恢复/显式关闭验证'))
    # Every artifact has a row, including failed preparations; binary files have
    # no invented line number. Final hashes live in a separate manifest.
    artifacts=[]
    for path in sorted(BASE.rglob('*')):
        if not path.is_file():continue
        relative=path.relative_to(BASE).as_posix();name=path.relative_to(ROOT).as_posix()
        purpose=('原始基线/前置探针及失败原件' if relative.startswith('before/') else
                 '最终指定回归/数字守门原始命令与日志' if relative.startswith('after/') else
                 '真实MySQL/浏览器或界面单测证据，含失败探针' if relative.startswith('ui/') else
                 '语料选择/两快照三模式明细及失败预备日志' if relative.startswith('corpus/') else
                 '索引边界单测或资源原始记录' if relative.startswith('index/') else
                 '审计守卫/计划/派生汇总/字节证明；不能替代原始测试输出')
        purpose={'.gitattributes':'W40原始日志按字节归档，保留CRLF；仅本目录禁文本转换/原始日志空白检查',
            'runner.py':'nohup后台执行、OS进程峰值/网络/源摘要监督，禁止原根直接pytest',
            'bootstrap.py':'所有测试前冻结240原始字节、六源SHA、历史树与初始状态，拒绝覆盖start',
            'archive_verify.py':'校验文档/敏感模式、生成raw字节manifest、逐暂存blob比对与白名单检查',
            'network_bootstrap/sitecustomize.py':'仅本轮子进程：阻止外部网络及原data/runtime/冻结证据写入，保留审计',
            'validation_source_binding.json':'说明Git导出换行差异，原始冻结SHA与副本代码等价性分开记账'}.get(relative,purpose)
        artifacts.append({'path':name,'line':None if path.suffix=='.png' else 1,'purpose':purpose})
    primary=[{'path':p,'line':n,'purpose':reason} for p,n,reason in entries]
    registry={'primary_files':primary,'evidence_files':artifacts,'self_reference':'本清单、报告、最终manifest的完整路径/哈希以final_manifest.json为准；manifest不包含自身摘要'}
    (BASE/'file_changes.json').write_text(json.dumps(registry,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    gate_table=table(['门禁','判据','实测','是否达成'],[(k,v['criterion'],v['summary'],'通过' if v['passed'] else '未通过') for k,v in checks['gates'].items()])
    difference_table=table(['事项','stated','observed','source'],[(x['item'],x['stated'],x['observed'],x['source']) for x in diff])
    file_table=table(['文件:行号','改动与原因'],[(f'`{p}:{n}`',reason) for p,n,reason in entries])
    shots=table(['截图','位置'],[(x['step'],'`'+x['path']+'`') for x in ui['shots']])
    readme_sections=re.findall(r'^## (.+)$',(ROOT/'README.md').read_text('utf-8'),re.M)
    appendix_sections=re.findall(r'^## (.+)$',APPENDIX.read_text('utf-8'),re.M)
    appendix_table=table(['节','实际内容'],zip(appendix_sections,[
        'W1到W40逐轮目标/实现/结论/留下的文件；W6、W38与W39缺失不补造',
        'G1–G9阈值、实测与证据；原字面G3未通过',
        'W34x与W35负结果、无真实邮件、未切库、方向无准确率、历史大索引崩溃',
        '逐轮实际报告/证据文件内容SHA、本轮关键收据及最终manifest边界',
        '引用/family/排序分表；family原件缺失pending；当前两个快照同分母另列',
        'PowerShell外部副本准备、nohup后台顺序验证、进度查询和独占MySQL单跑',
        '人工/录制、正式库、论文/视频、family原件、时效、邮件/履约与可信哈希',
        '直接渲染同一份differences.json，不另造口径']))
    snap_table=table(['快照','文件SHA-256','索引指纹','输入/可入库/排除'],[(n,v['source_sha256'],v['fingerprint'],f"{v['input_count']}/{v['eligible_count']}/{v['excluded_count']}") for n,v in corpus['snapshots'].items()])
    common_table=table(['模式/集合','共同在库对','default hit@3 / MRR','r5 hit@3 / MRR'],[(mode+'/'+dataset,
        v['common_denominator_default']['judged_pairs'],str(v['common_denominator_default']['hit_at_3'])+' / '+str(v['common_denominator_default']['mrr']),
        str(v['common_denominator_r5']['hit_at_3'])+' / '+str(v['common_denominator_r5']['mrr'])) for mode,ds in corpus['retrieval_comparisons'].items() for dataset,v in ds.items()])
    unknown=corpus['unknown_validity'];classes=unknown['local_reference_classes'];total=unknown['count']
    unknown_table=table(['本地线索类别','条数','占4327比例','含义'],[(k,classes.get(k,0),f"{classes.get(k,0)/total:.6%}",desc) for k,desc in [
        ('byte_exact_reference','逐字相同记录'),('presentation_normalized_reference','仅去展示空白/标点并NFKC后同family/条号/正文一致'),
        ('same_family_article_only','仅family条号一致，正文不一致，不能移植状态'),('no_local_reference','未找到对应，继续缺证')]])
    frozen_table=table(['冻结文件','本轮SHA-256','结论'],[(p,value,'MATCH' if bounds['frozen_files_match'][p] else '不一致') for p,value in bounds['frozen_files'].items()])
    tree_table=table(['W32树','文件数','本轮树SHA-256','结论'],[(p,bounds['frozen_trees'][p]['file_count'],bounds['frozen_trees'][p]['sha256'],'MATCH' if bounds['frozen_trees_match'][p] else '不一致') for p in ('docs/reports/evidence/W32','docs/reports/evidence/W32/cache_replay')])
    drift=table(['路径','批准参考','开工实测','本轮结束','本轮是否改变'],[(x['path'],x['expected'],x['at_start'],x['observed'],str(x['changed_this_round']).lower()) for x in bounds['protected_reference_differences']])
    status='\n'.join(bounds['status_before_commit'])
    report=f'''# W40 回报：账户入口、文档、语料口径与索引闸门

本轮按§2→§3→§4→§5执行并完成实现与实测。**整体门禁未全部通过：G3未通过**，其余结果见第2项。没有更改旧批准字节、规则/排序、样本/标签、原data/runtime或冻结证据；没有重现全量大索引崩溃。

## 1. 实际改动（文件:行号、原因）

{file_table}

全部新增证据逐文件、文本行号/二进制说明与用途见`docs/reports/evidence/W40/file_changes.json`；每个最终文件的字节摘要见`final_manifest.json`。未修改W40指令书和作废W39指令书。脚本与测试均为本轮新增，既有测试/阈值未迁就实现。

## 2. G1–G9逐条实测

{gate_table}

完整JSON：`docs/reports/evidence/W40/checks.json`。基线{before['pytest_summary']}；最终{after['pytest_summary']}。相同组合负载为`.venv/Scripts/python.exe -B -m pytest -q tests docs/reports/evidence/W34/verification.py`，两次都在物理副本中由nohup后台运行，源文件before/after相同；不与裸tests分母混用。各作业的OS峰值、命令、退出码、原始stdout与网络日志见`execution_inventory.json`和相应`command.json`。

基线准备遗漏域规则JSON、eval及raw根边界曾失败；语料副本先缺gold再缺默认manifest；新guard夹具先遗漏Windows Chroma CWD条件；新UI探针先继承了旧backend标签。所有失败原件保留。修复的是新验证副本/探针，未改既有产品排序、原测试或期望。最终选择收据路径明确，不拿失败历史冒充当前产品错误，也不删除它们。

## 3. §0.1逐行差异（同一份JSON）

{difference_table}

来源：`docs/reports/evidence/W40/differences.json`。数据库描述的stated字段仅保留问题类别，不转录真实值。G3与§5冲突及§8.5的范围例外都在同一表内；没有自行批准新的哈希基线。

## 4. UI入口、身份条与真实点击

个人库`/ui/08-auth-library/`中分为“登录/注册”与“认领匿名记录”；沿用`auth_forms()`原表单，不自动认领。工作台的10个业务/复核页右上角游客显示“游客·登录/注册”，用户显示现有email/登录标识、账户管理与退出。只请求同源`/api/auth/me`、使用既有HttpOnly Cookie；没有读取/保存令牌到Web Storage。取身份失败明示无法确认，不编游客/用户状态。

独立完整页`/account`，旧`/account/security`兼容；两页链回`/ui/08-auth-library/`。邮箱验证、密码找回、续期的处理器与原维护脚本保留。没有整页SPA：原生Blocks/页签和后端路由已能完成此交互，替换路由/会话会超出本轮“入口可发现”的目标。

真实验收收据：`{ui_index['receipt']}`。独占新MySQL datadir/端口/PID核验，现有迁移，真实Chrome上传公开模板、规则链生成并持久化报告、注册、手动认领匿名记录、退出、再次登录、续期200、另一身份404、离线下载、人工复核顶栏；completed=true、exit_code=0、errors=[]。沿用W31隔离服务器，显式固定r5、2026-11-01和prior_law，不代表切换产品默认模式。只停止本轮自有服务与实例，不写主库。UI源文件与收据相符；随后index.py只加构建闸门，单测与全量回归验证其复用兼容性。

{shots}

已直接查看独立账户、注册后顶栏与人工复核顶栏截图。只留视口截图和文件指纹/指标；完整下载与中间payload位于外部临时工作区，不在报告粘贴第三方合同全文。历史W31实际9张截图与本轮{len(ui['shots'])}张分别记账。

## 5. README章节及负结果

保留原H1与8个H2骨架：{'；'.join(readme_sections)}。保留“复现首次交付走查”子节，补同源认证、七功能范围、实际配置键名、启动/测试/数字门禁、三字段分工、两快照对照、目录和来源许可。

负结果已写入“数据与验证/已知限制与负结果”：W34/W34b/W34c未准入与W35整体未过；邮件已实现但双开关未启用且无真实投递；正式库等待owner；两个阶段快照与分母差异；方向准确率不存在/null/pending；多法并列歧义；人工/真实履约/论文/视频缺口；保护基线差异与大索引历史风险。邮件未写成“未实现”。默认检索仍lexical，prior/prior_law为显式实验模式。本轮无模型响应，不新增模型效果结论。

## 6. 附录八节与大小

路径：`{APPENDIX.relative_to(ROOT).as_posix()}`；UTF-8、{APPENDIX.stat().st_size}字节。

{appendix_table}

引用统计、family统计和排序统计分成三张表，不以不同单位的coverage互相比优。family的3896/.3419只有owner口径描述，缺原始统计文件、分子/归一规则，标为stated/pending，不冒充本轮复算。

## 7. 两快照、集合及624条是否影响论文数字

{snap_table}

{corpus['documentation_summary']}

{common_table}

结论：**影响**。gold有效覆盖多16对（30/55→46/55），共同30对的prior_law hit@3仍14，但MRR从0.4436507936507937变0.4263888888888889；不能用各自分母MRR直接归因为“更好/更坏”。独立集在prior_law的66对指标相同；prior模式有位次差异。所有查询/答案、别名表、向量/排序代码固定，只改变这两个快照输入；原法律有效性过滤不变。这是本轮r5与default的对照，不是W34c扩库候选重新准入，也不是法律审查准确率。

逐行排除与可入库record哈希、交集/差集ID及逐对覆盖/位次在`corpus_alignment.json`，六份完整检索收据在`corpus/final/`。已入库快照只经W28物理复制读取，无重建、无正式切换。三日期策略只反映上游快照，不认证审查日现行法律。

## 8. 4327条来源、可救比例与建议

来源分布：{json.dumps(unknown['source_datasets'],ensure_ascii=False)}；全部来自`candidate_law_4327.json`的CCL候选，没有可据以确认现行状态的嵌套元数据和三日期。原filter首先因来源不支持排除，不能把生成标签当权威时效。

{unknown_table}

现有证据足以直接补状态的比例：{unknown['directly_supported_status_repairs']}/{total}，即{unknown['directly_supported_status_repair_ratio']:.2%}。3,631条（83.91%）只是优先补证线索，不是可直接放行83.91%。逐条record_id、正文SHA、对应参考记录与版本歧义保留在JSON；没有依据expected答案选取参考或状态。

建议：回查现有权威来源批次的来源文件指纹/source_id，核对仓库FLK_KINDS允许种类、明确状态及发布/施行/版本三日期；只在出处与版本一致后另建可溯源规范记录，保留CCL原记录身份。仅family条号同而正文不同者须按版本核验，无参考/多版本歧义继续pending。本轮只建议，data修改数为0。

## 9. 索引闸门与资源

{guard['documentation_summary']}

默认API`build_index(...,batch_size=64,max_documents=20000)`，batch限1..64；上限必须正整数或显式None。新建、恢复未完成目标、增量增长都对完整合格目标计数，先筛选再限制，不能靠分批输入规避总量。拒绝发生在mkdir、seed_incremental及_client之前；已有完整、验证成功的旧快照不重建，可继续读取大于20,000的已有库。None关闭仅用3条合成夹具验证，本轮未用它放大真实索引。

实际报错：`{guard['oversize_error']}`。20,001原生调用={guard['oversize_native_client_calls']}、建目录={str(guard['oversize_directory_created']).lower()}。真实20,000片按原文件顺序取首批eligible，不用金标选条。新指纹`{guard['index_fingerprint']}`，native持久化/计数/建后真实查询通过。

Windows OS lifetime峰值：working_set={guard['peak_memory']['peak_working_set_bytes']}B；commit={guard['peak_memory']['peak_commit_bytes']}B。门槛针对working set，不把commit冒充工作集，也不把不同进程错时峰值相加。runner资源收据`index/resource-job/command.json` accepted=true；原生原始输出`stdout.log`；`index_guard.json`列来源/分片/native文件SHA。未新增依赖，未下载模型，未重建既有窄库，未重现16万条历史崩溃。

index.py中除build_index外的AST节点（含eligible_law、FILTER_POLICY、VECTOR_CONFIG与所有查询/排序）与开工版本一致，详见boundaries.json。

验证源字节绑定见`validation_source_binding.json`：本轮四个产品改动文件与最终测试副本逐字节相同；Git archive导出的部分未改源存在LF/CRLF差异，逐文件换行归一内容和Python AST相同。基线副本也可仅通过换行变体还原开工SHA。这里仅说明测试副本来源，**G3仍使用原仓库原始字节，不用换行归一化替代冻结SHA**。准备工具已为今后新副本按开工SHA恢复baseline源字节，并为current复制当前全部src字节；未修改本轮已归档的原始测试副本/输出。

## 10. 六SHA、两个树摘要与240保护面

{frozen_table}

{tree_table}

W33/W34c/W35/W36/W37整树也全部MATCH，算法为排序POSIX相对路径LF+文件SHA十六进制LF后再SHA，未混用其他算法。

**G3原字面未通过，不擅自修库或覆盖参考。** 与继承W36唯一批准例外后的240份参考比较：

{drift}

SQLite差异开工快照已存在，结束仍相同；index.py从本轮起改变是§5要求，但它也在240份清单里。两者都不能凭解释抹掉原字节门禁红项。其余{len(bounds['protected_after'])-len(bounds['protected_reference_differences'])}份按继承基线一致，六文件/两W32树/其余历史树不受影响。unauthorized_paths和forbidden_additions均为空，§8.5旧W15文本是明确授权额外路径。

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

开工HEAD：`{start['head']}`，分支保持`{bounds['branch']}`。本报告及代码/文档/证据随本轮提交；最终提交号在交付回报与`git log -1`核对，报告不编造自身提交号。逐文件字节由提交前final_manifest.json绑定，提交时逐blob复核，manifest不包含自身摘要。

归档检查曾把原始Windows requests.txt的CRLF识别为尾空白；补W40的*.txt归档属性，保留日志原字节，仅裁掉生成附录末尾多余空行。原检查输出保留在staged_whitespace_initial.stdout.txt，最终逐blob与空白复核结果以staged_verification.json为准。

提交前、暂存前实测git status（不含任何文件内容）：

```text
{status}
```

保留开工已有8项未跟踪用户资料，未删除/移动/忽略。提交后工作区若仅这些原有资料，应表述“非干净：8项既有未跟踪；本轮无遗留”，不能声称全仓干净。未push、未开始下一轮。没有新分支/历史改写、CI改动、外部API或系统配置改动。
'''
    (ROOT/'docs/reports/W40_report.md').write_text(report,encoding='utf-8',newline='\n')
    print(json.dumps({'report_bytes':len(report.encode()),'appendix_bytes':APPENDIX.stat().st_size,'primary_files':len(entries),'evidence_files':len(artifacts)},ensure_ascii=False))


if __name__=='__main__':main()
