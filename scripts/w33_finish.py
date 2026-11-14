"""Verify W33 immutable boundaries and generate the fourteen-item delivery report."""
from __future__ import annotations
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts import w31_ranking_bench as bench
from scripts.w33_compare import compare,FIELDS
BASE=ROOT/'docs/reports/evidence/W33'

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def digest(path):
    h=sha256()
    with path.open('rb') as stream:
        for part in iter(lambda:stream.read(1024*1024),b''):h.update(part)
    return h.hexdigest()
def save(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT).decode('utf-8').strip()
def ref(path):
    import os
    target=os.path.relpath(path,ROOT/'docs/reports').replace('\\','/')
    return f'[{path.relative_to(ROOT).as_posix()}]({target}) — SHA256 `{digest(path)}`'
def hits(row):return '/'.join(str(row['hit_at_'+str(k)]) for k in (1,3,5,10))

def verify(pytest_directory):
    bench.block_network();out=BASE/'final_validation'
    if out.exists():raise ValueError('fresh final validation required')
    jobs={name:read(BASE/'after'/folder/'command.json') for name,folder in (
        ('numbers','numbers'),('ranking','ranking_job'))}
    if not pytest_directory.resolve().is_relative_to(BASE):raise ValueError('W33 pytest evidence required')
    jobs['pytest']=read(pytest_directory/'command.json')
    if not all(row['accepted'] and row['sources_unchanged'] and row['blocked_external_attempts']==0 for row in jobs.values()):
        raise ValueError('final job failed or drifted')
    code_head=git('rev-parse','HEAD')
    if any(row['head']!=code_head for row in jobs.values()):raise ValueError('final jobs must test the same code HEAD')
    before=read(BASE/'before/measurements.json');start=read(BASE/'start.json')
    counts=jobs['pytest']['pytest']
    if counts['passed']<before['pytest']['passed'] or counts['subtests']<before['pytest']['subtests'] or any(counts[k] for k in (
        'failed','errors','skipped','xfail','xpass')):raise ValueError('regression test counts declined')
    numbers=read(BASE/'after/numbers/stdout.log')
    number_counts={'total':len(numbers['checks'])+len(numbers['withdrawn']),'matches':numbers['matches'],
        'mismatches':numbers['mismatches'],'withdrawn':numbers['withdrawn_count']}
    if number_counts!=before['number_gate']:raise ValueError('number gate changed')
    comparison_path=BASE/'after/comparison/comparison.json'
    if not comparison_path.exists():compare(BASE/'after/ranking',BASE/'after/comparison')
    comparison=read(BASE/'after/comparison/comparison.json')
    for dataset,filename in (('gold','gold_ranking.json'),('independent','independent_ranking.json')):
        if comparison['metrics'][dataset]['before_sha256']!=digest(BASE/'before'/filename) or comparison['metrics'][dataset]['after_sha256']!=digest(BASE/f'after/ranking/prior_law/{dataset}/checks.json'):
            raise ValueError('existing pairwise comparison source changed')
    if comparison['regressions'] or not comparison['gold_goal_passed'] or not comparison['frozen_gate_passed']:
        raise ValueError('ranking goals or nonregression failed')
    gold_definition=read(ROOT/'docs/reports/evidence/W28/retrieval_gate_20261110/gold.json')
    source_kinds={row['id']:row['source']['kind'] for row in gold_definition['samples']}
    stratified={}
    for kind in sorted(set(source_kinds.values())):
        stratified[kind]={}
        for phase,path in (('before',BASE/'before/gold_ranking.json'),('after',BASE/'after/ranking/prior_law/gold/checks.json')):
            rows=[row for row in read(path)['cases'] if source_kinds[row['id']]==kind]
            coverage,recall=bench.gate.summarize(rows)
            stratified[kind][phase]={'coverage':coverage,'recall':recall}
    controls={}
    for mode in ('lexical','prior'):
        for dataset in ('gold','independent'):
            left=read(BASE/f'before/ranking/{mode}/{dataset}/checks.json')
            right=read(BASE/f'after/ranking/{mode}/{dataset}/checks.json')
            if left['recall']!=right['recall']:raise ValueError('control metrics changed')
            if any(any(a[field]!=b[field] for field in ('id','expected','production_returned')) for a,b in zip(left['cases'],right['cases'])):
                raise ValueError('control expected ranks or production candidates changed')
            controls[mode+'/'+dataset]={'metrics_equal':True,'expected_and_production_equal':True,
                'full_cases_equal':left['cases']==right['cases'],
                'raw_case_differences':[{'id':a['id'],'before':a,'after':b} for a,b in zip(left['cases'],right['cases']) if a!=b]}
    copies={'gold_ranking.json':BASE/'after/ranking/prior_law/gold/checks.json',
        'independent_ranking.json':BASE/'after/ranking/prior_law/independent/checks.json',
        'number_gate.json':BASE/'after/numbers/stdout.log','retrieval_gate.json':BASE/'after/ranking/retrieval_gate.json'}
    for name,path in copies.items():
        if (BASE/'after'/name).exists():
            if digest(BASE/'after'/name)!=digest(path):raise ValueError('after receipt already exists with different bytes')
        else:shutil.copyfile(path,BASE/'after'/name)
    allowed={'src/rag/ranking.py'}
    protected={name:digest(ROOT/name) for name in start['protected_240']}
    changed=[name for name,value in protected.items() if value!=start['protected_240'][name]]
    if set(changed)!=allowed:raise ValueError('unexpected protected-file change')
    frozen={name:digest(ROOT/name) for name in start['frozen_files']}
    if frozen!=start['frozen_files']:raise ValueError('rules, old evidence, labels, tests, env or documentation changed')
    old_sources=read(ROOT/'docs/reports/evidence/W32/baseline_correction_20261113/closure_20261114/verification.json')['source_sha256_after']
    original_after={name:digest(ROOT/name) for name in old_sources}
    source_changes=[name for name in old_sources if original_after[name]!=old_sources[name]]
    if set(source_changes)!=allowed:raise ValueError('original 307-source scope changed')
    source_live={p.relative_to(ROOT).as_posix():digest(p) for p in sorted((ROOT/'src').rglob('*.py'))}
    if any(row['sources_after']!=source_live or row['sources_before']!=source_live for row in jobs.values()):
        raise ValueError('tested production bytes differ from delivery')
    trees={}
    for prefix in ('.runtime/llm/','.runtime/llm-w3.1-deepseek/','data/indexes/laws-chroma/',
        '.runtime/w29/narrow-20261111-r5/indexes/snapshot-32fea387ecdd37e0b4a3c1bb/',
        '.runtime/w29/narrow-20261111-r5/indexes/snapshot-77b9dca1e83dbc29765edffc/'):
        actual=sorted(p.relative_to(ROOT).as_posix() for p in (ROOT/prefix).rglob('*') if p.is_file())
        expected=sorted(name for name in start['protected_240'] if name.startswith(prefix))
        if actual!=expected:raise ValueError('index or budget file set changed')
        trees[prefix]={'files':actual,'equal':True}
    for name in ('W31','W32'):
        prefix='docs/reports/evidence/'+name+'/'
        actual=sorted(p.relative_to(ROOT).as_posix() for p in (ROOT/prefix).rglob('*') if p.is_file())
        expected=sorted(p for p in start['frozen_files'] if p.startswith(prefix))
        if actual!=expected:raise ValueError('old evidence file set changed')
        trees[prefix]={'files':actual,'equal':True}
    job_receipts={p.relative_to(ROOT).as_posix():read(p) for p in BASE.rglob('command.json')}
    if any(row['external_requests'] or row['provider_response_calls'] or row['blocked_external_attempts'] for row in job_receipts.values()):
        raise ValueError('network proof failed')
    peaks=[(name,proc) for name,row in job_receipts.items() for proc in row['process_lifetime_peaks']]
    if any(proc['peak_working_set_bytes']>=1_300_000_000 for _,proc in peaks):raise ValueError('working set limit failed')
    out.mkdir()
    save(out/'stratified_metrics.json',stratified)
    save(out/'control_comparison.json',controls)
    save(out/'boundaries.json',{'code_head':code_head,'original_protected_file_count':len(protected),
        'authorized_modified':{name:{'before':start['protected_240'][name],'after':protected[name]} for name in changed},
        'unchanged_protected_count':len(protected)-len(changed),'protected_before':start['protected_240'],'protected_after':protected,
        'original_source_file_count':len(old_sources),'unchanged_original_source_count':len(old_sources)-len(source_changes),
        'modified_original_sources':source_changes,'original_sources_after':original_after,
        'fully_frozen_file_count':len(frozen),'fully_frozen_before':start['frozen_files'],'fully_frozen_after':frozen,
        'file_sets':trees,'production_sources_tested':source_live,'formal_writes':0,'old_budget_resets':0,
        'owner_approved_sorting_exception':start['approved_exception']})
    save(out/'memory.json',{'method':'Windows GetProcessMemoryInfo / per-process OS lifetime peaks; descendants sampled, never summed',
        'processes':[{'receipt':name,**value} for name,value in peaks],
        'maximum_observed_working_set_bytes':max(proc['peak_working_set_bytes'] for _,proc in peaks),
        'maximum_observed_peak_commit_bytes':max(proc['peak_commit_bytes'] for _,proc in peaks),
        'minimum_available_bytes':min(row['minimum_available_bytes'] for row in job_receipts.values()),
        'working_set_limit':1_300_000_000,'memory_stops':[name for name,row in job_receipts.items() if row['memory_stop']],
        'limits':'supervised processes only; no claim of total-system or missed short-lived child peaks'})
    save(out/'checks.json',{'code_head':code_head,'pytest':counts,'pytest_summary':jobs['pytest']['pytest_summary'],
        'pytest_evidence':pytest_directory.relative_to(ROOT).as_posix(),
        'number_gate':number_counts,'ranking':comparison['metrics'],'regressions':comparison['regressions'],
        'gold_goals_passed':comparison['gold_goal_passed'],'independent_nonregression':comparison['independent_nonregression'],
        'frozen_gate_passed':comparison['frozen_gate_passed'],'changes':comparison['change_counts'],
        'unmodified_modes_metrics_equal':['lexical','prior'],
        'control_full_cases_equal':{name:row['full_cases_equal'] for name,row in controls.items()},
        'external_requests':0,'provider_response_calls':0,
        'protected_unchanged':len(protected)-len(changed),'authorized_changed':changed,
        'original_sources_unchanged':len(old_sources)-len(source_changes),'fully_frozen_files_unchanged':len(frozen),
        'actual_model':None,'human_reviewed':0,'direction_quality':'pending','formal_writes':0,'old_budget_resets':0,
        'after_receipt_sha256':{name:digest(BASE/'after'/name) for name in copies},'accepted':True})
    (out/'git_diff_stat.txt').write_text(git('diff','--stat',start['head'],code_head)+'\n',encoding='utf-8',newline='\n')
    frozen_paths=['src/agents','src/services/advisory_policy.py','src/services/direction.py','scripts/w13_verify_numbers.py',
        'README.md','docs/runtime.md','docs/reports/W31_report.md','docs/reports/W32_report.md','docs/reports/evidence/W31','docs/reports/evidence/W32']
    zero=git('diff','--name-only',start['head'],code_head,'--',*frozen_paths)
    if zero:raise ValueError('forbidden Git changes')
    (out/'zero_change.txt').write_text('command: git diff --name-only '+start['head']+' '+code_head+' -- '+ ' '.join(frozen_paths)+
        '\noutput: (empty)\n'+str(len(frozen))+' frozen files and 240/307 lists checked in boundaries.json; one authorized ranking.py change.\n',encoding='utf-8',newline='\n')
    print(json.dumps({'accepted':True,'pytest':counts,'gold':comparison['metrics']['gold']['after'],
        'independent':comparison['metrics']['independent']['after'],'protected_unchanged':len(protected)-len(changed)},ensure_ascii=False))

def report():
    final=read(BASE/'final_validation/checks.json');before=read(BASE/'before/measurements.json')
    diagnosis=read(BASE/'diagnosis_r2/attribution.json');comparison=read(BASE/'after/comparison/comparison.json')
    code_head=final['code_head'];start=read(BASE/'start.json')
    lines=['# W33 排序优化报告（2026-11-14）','',
        '显式prior_law排序达到本轮目标，独立集各指标均未退步；默认lexical与prior控制指标、期望位次和生产top3不变。lexical两条top10尾部差异单独保留，不称全部原始候选逐字相同。所有before数字均由本轮实跑取得。','',
        '## §0.1 实跑基线','',before['pytest_summary'],
        'gold prior_law='+hits(before['gold']['recall'])+'，MRR='+str(before['gold']['recall']['mrr'])+
        '；independent prior_law='+hits(before['independent']['recall'])+'，MRR='+str(before['independent']['recall']['mrr'])+'。',
        '', '## §0.5 任务书数字与仓库实读差异表','',
        '| 编号 | 指标 | 指令写的 | 本轮实测 | 来源字段 / 文件 | 一致 |','| --- | --- | --- | --- | --- | --- |']
    for row in before['differences']:
        lines.append('| '+' | '.join([row['id'],row['metric'],json.dumps(row['instruction'],ensure_ascii=False),
            json.dumps(row['measured'],ensure_ascii=False),row['evidence']+' / '+row['field'],'是' if row['consistent'] else '否'])+' |')
    lines.extend(['',ref(BASE/'before/baseline.md'),'',ref(BASE/'before/measurements.json'),'',
        '新增差异：实际起点为W32收尾7fdba8c；主分支main及必要排序文件保护例外已由主人明确确认。任务称“五条未命中”，实际在库46对有35对未进top3，全部归因保留。当前使用的citation_map含22条alias规则；不将其与历史1886个短名候选清单混作同一分母。',
        '本轮约束、取舍和十二条冻结边界见'+ref(BASE/'plan.md'),''])
    sections={i:[] for i in range(1,15)}
    sections[1]=['D1—D12全部填写于上表，数值取自before实跑原件；没有复用W31/W32旧JSON冒充本轮基线。',ref(ROOT/'src/rag/index.py')]
    for i,phase in ((2,'before'),(3,'after')):
        sections[i]=[ref(BASE/phase/name) for name in ('gold_ranking.json','independent_ranking.json','number_gate.json','retrieval_gate.json')]
    sections[4]=['| 集合 | coverage | hit@1/3/5/10 before | after | MRR before | after | recall@3 before | after |',
        '| --- | --- | --- | --- | --- | --- | --- | --- |']
    for dataset,row in final['ranking'].items():
        sections[4].append('| '+' | '.join([dataset,str(row['coverage']['expected_articles_in_corpus'])+'/'+str(row['coverage']['expected_articles_total']),
            hits(row['before']),hits(row['after']),str(row['before']['mrr']),str(row['after']['mrr']),
            str(row['before']['recall_at_3']),str(row['after']['recall_at_3'])])+' |')
    sections[4].append('production hit@3：gold='+str(final['ranking']['gold']['after']['production_hit_at_3'])+
        '；independent='+str(final['ranking']['independent']['after']['production_hit_at_3'])+'。self两组均6/6，frozen两组均exit0，regressions=[]。')
    for i,dataset in ((5,'gold'),(6,'independent')):
        changes=read(BASE/f'after/comparison/{dataset}_changes.json')
        sections[i]=['| 样本 | 法条 | record_id before | after | 位次 before | after | top3变化 |',
            '| --- | --- | --- | --- | --- | --- | --- |']
        for row in changes:
            if row['change']=='unchanged_at_3':continue
            sections[i].append('| '+' | '.join([row['id'],row['law_title']+row['article_number'],','.join(row['record_ids_before']),
                ','.join(row['record_ids_after']),str(row['rank_before']),str(row['rank_after']),row['change']])+' |')
        sections[i].extend([json.dumps(final['changes'][dataset],ensure_ascii=False),ref(BASE/f'after/comparison/{dataset}_changes.json')])
        worse=[row for row in changes if row['reciprocal_rank_delta']<0]
        sections[i].append('全部位次变化（不限top3）中下降项数='+str(len(worse))+'；完整JSON保留每对位次及倒数位次差。')
        for row in worse:
            sections[i].append(f"- 位次下降：{row['id']} / {row['law_title']}{row['article_number']}，{row['rank_before']}→{row['rank_after']}；record_id={row['record_ids_before']}→{row['record_ids_after']}。")
    representative=[]
    for row in diagnosis['all_pairs']:
        if row['reason'] in ('not_in_corpus','already_top3'):continue
        tag=(row['reason'],row['query_explicitly_cites_expected_article'])
        if not any((r['reason'],r['query_explicitly_cites_expected_article'])==tag for r in representative):representative.append(row)
    for row in diagnosis['all_pairs']:
        if len(representative)>=5:break
        if row['reason'] not in ('not_in_corpus','already_top3') and row not in representative:representative.append(row)
    sections[7]=['以下内容在实现前由diagnosis_r2逐条测得；完整35个在库未命中与9个未入库对均保留。']
    for row in representative[:5]:
        best=max(row['candidate_records'],key=lambda c:c['similarity'])
        sections[7].append(f"- {row['sample_id']} / {row['law_title']}{row['article_number']} / {best['record_id']}：{row['reason']}，原位次{row['baseline_top10_rank']}，cos={best['similarity']}，bigram={best['bigram_overlap']}；query显式引用={row['query_explicitly_cites_expected_article']}。")
    sections[7].extend([ref(BASE/'diagnosis_r2/attribution.md'),ref(BASE/'diagnosis_r2/attribution.json')])
    sections[8]=[
        '仅采纳方案一：新增src/rag/article_priority.py的article_key与literal_article_references；修改PriorRanking.__init__/search/metrics。仅从合格语料法名与query字面提取法名-条号对，加入可解释排序层；多个并列引文仍沿用原分值，不按答案或引用序号选。',
        '精确原文匹配优先；原0.12、bigram3、vector、top_k、as_of和语料范围不变。未知/歧义名称及异常数字不推断。生产排序不读gold、独立集、评测alias_map、样本ID或record_id白名单。',
        '最终针对性32项通过；同版本两集合通过，top3变化为'+json.dumps(final['changes'],ensure_ascii=False)+'。',
        '方案提交 '+code_head+'；需要回滚时用git revert '+code_head+'创建反向提交，不重写历史；该提交将排序实现恢复到方案前并撤销配套新测试，原始评测证据仍可按原提交读取。',
        ref(BASE/'experiments/literal_article/comparison_final/comparison.json')]
    sections[9]=[]
    for name,label in (('alias_comparison','验证过的别名扩展'),('rrf_comparison','既有BGE int8 RRF重验')):
        row=read(BASE/f'rechecks/{name}/comparison.json')
        sections[9].append(f"- {label}：{row['decision']}；gold={hits(row['metrics']['gold']['after'])}，MRR={row['metrics']['gold']['after']['mrr']}；independent={hits(row['metrics']['independent']['after'])}，MRR={row['metrics']['independent']['after']['mrr']}；regressions={row['regressions']}。")
        sections[9].append(ref(BASE/f'rechecks/{name}/comparison.json'))
    sections[9].extend(['别名扩展两集均零增量，未保留进生产；RRF两集合退步且冻结门禁失败，继续否决。最终RRF引用rrf_r2带源码快照与运行期校验的收据。旧RRF首次复核与诊断探针首次失败均保留，不充当最终通过证据。',ref(BASE/'rechecks/alias_audit/checks.json')])
    logs=git('log','--reverse','--format=%H %s',start['head']+'..'+code_head).splitlines()
    sections[10]=['- '+row for row in logs]+['随后只归档本报告、最终收据与评测辅助脚本；最终归档提交号见交付回复/Git日志，受测排序代码HEAD为'+code_head+'。']
    sections[11]=[final['pytest_summary']+'；failed/errors/skipped/xfail/xpass均0。',
        'number_gate='+json.dumps(final['number_gate'],ensure_ascii=False)+'；gold目标hit@3≥12且MRR≥0.25均满足，独立集不退步。',
        'external_requests=0、provider_response_calls=0；全部监督作业禁外部socket和DNS，网络记录为空；pytest确实通过本机D:/Git/usr/bin/nohup.exe后台运行并落原始日志。',
        ref(BASE/'final_validation/checks.json'),ref(ROOT/final['pytest_evidence']/'command.json'),ref(ROOT/final['pytest_evidence']/'stdout.log'),
        ref(BASE/'before/pytest/stdout.log'),ref(BASE/'after/numbers/command.json'),ref(BASE/'after/ranking/retrieval_gate.json'),
        '首次后测pytest仅有部分日志且无终态收据，未计为通过；代码与已完成排序收据逐字节核对后，在新目录完整重跑，旧日志保留。']
    boundary=read(BASE/'final_validation/boundaries.json');memory=read(BASE/'final_validation/memory.json')
    sections[12]=[
        f"240份原保护文件中{boundary['unchanged_protected_count']}份逐字节未变，唯一修改是主人授权的src/rag/ranking.py；新增article_priority.py属于必要排序模块。原307份源码中{boundary['unchanged_original_source_count']}份未变，原有测试期望全部未变。另{boundary['fully_frozen_file_count']}份规则/文档/旧证据/环境等全冻结文件均前后SHA一致，索引、账本、W31/W32目录文件集合一致。",
        'git diff --stat '+start['head']+' '+code_head+' 的完整输出见下面原文文件；对冻结路径的git diff --name-only输出为空。新增源文件仅排序模块、排序测试及评测脚本，文档仅W33目录和本报告。',
        ref(BASE/'final_validation/git_diff_stat.txt'),ref(BASE/'final_validation/zero_change.txt'),ref(BASE/'final_validation/boundaries.json'),
        f"内存方法为Windows GetProcessMemoryInfo逐进程OS生命周期峰值，子进程采样且不相加。最大观测工作集{memory['maximum_observed_working_set_bytes']}B，最大观测提交{memory['maximum_observed_peak_commit_bytes']}B；工作集均低于十进制1.3GB，提交超过1.3GB原样披露；没有索引重建或全量语义构建。",
        ref(BASE/'final_validation/memory.json')]
    sections[12].extend(['| 冻结项 | 核验结果 |','| --- | --- |',
        '| 1 规则、RISK_SCALE及保险正则 | 原文件SHA256相同 |',
        '| 2 advisory_policy定性词关卡 | 原文件SHA256相同 |',
        '| 3 gold、独立冻结集与标注 | 原件SHA256相同，样本/期望未改 |',
        '| 4 number_gate期望 | 原脚本SHA256相同，实跑四数相同 |',
        '| 5 W31/W32既有证据 | 全部文件SHA256及路径集合相同 |',
        '| 6 direction及W32接口 | 原源码SHA256相同，效果pending |',
        '| 7 .env | 仅摘要核验，内容未写未输出 |',
        '| 8 daily脚本与仓库外脚本 | 未执行未修改；RRF仅只读外置模型文件 |',
        '| 9 README/runtime | 原件SHA256相同 |',
        '| 10 W31/W32报告 | 原件SHA256相同 |',
        '| 11 240/307保护范围 | 仅主人批准的ranking.py变化，其余原件相同 |',
        '| 12 分支/远程/后续阶段 | 按主人确认留在main；无push或远程操作，无下一阶段 |'])
    sections[13]=[
        '本轮排序目标与门禁无未达项。保留限制：gold仍有9对、独立集42对未入库，未删除或入库补答案；原门槛排除的条款不靠降低阈值救回。',
        '反向案例及独立集保留原文引文，改善包含字面引用定位带来的收益，不等于不含引文合同的法律适用准确率。人工复核human_reviewed仍0；W32真实模型与方向效果继续pending。默认lexical和正式库切换状态不变，formal_writes=0；不把实验模式指标写成线上默认效果。',
        '提交后停在本轮，不push、不动远程、不开始下一阶段。']
    sections[13].extend(['额外控制诊断：lexical独立集两条top10尾部候选不同，全部指标、期望命中位次与生产top3相同；prior两集合逐条相同。首次归档校验额外要求所有控制候选JSON完全一致，因上述差异中止；现按任务要求核验指标和冻结内容，并将原始差异作为非隐藏的诊断事实保留，没有修改测试、指标阈值或原始收据。',
        ref(BASE/'final_validation/control_comparison.json'),ref(BASE/'controls/lexical_repeats/checks.json')])
    strata=read(BASE/'final_validation/stratified_metrics.json')
    sections[13].extend(['| gold原始来源分组（额外诊断，非替换总分母） | 在库期望 | hit@3 before | after | MRR before | after |',
        '| --- | --- | --- | --- | --- | --- |'])
    for kind,row in strata.items():
        sections[13].append('| '+' | '.join([kind,str(row['after']['recall']['judged_pairs']),
            str(row['before']['recall']['hit_at_3']),str(row['after']['recall']['hit_at_3']),
            str(row['before']['recall']['mrr']),str(row['after']['recall']['mrr'])])+' |')
    sections[13].extend(['该分组直接来自冻结gold的source.kind；不把字面引文定位的增量称为无引文合同语义理解提升。',
        ref(BASE/'final_validation/stratified_metrics.json'),
        '后续若要提高无引文合同组，应另建人工核验评测并单独立项；本轮不追加执行。'])
    g=final['ranking']['gold'];ind=final['ranking']['independent']
    sections[14]=[f"本轮显式prior_law排序变好：gold hit@3 {g['before']['hit_at_3']}→{g['after']['hit_at_3']}/46、MRR {g['before']['mrr']}→{g['after']['mrr']}；独立集hit@3 {ind['before']['hit_at_3']}→{ind['after']['hit_at_3']}/66、MRR {ind['before']['mrr']}→{ind['after']['mrr']}，各项均未退步。"]
    titles=['差异表','before原始收据','after原始收据','完整排序指标','gold逐条命中变化','独立集逐条命中变化',
        '实现前五条代表归因','采纳方案与回滚','否决方案与重验','提交列表','四项最终门禁','零改动与内存证明','未达项与限制','一句话结论']
    for i,title in enumerate(titles,1):lines.extend([f'## {i}. {title}','',*sections[i],''])
    formatted=[]
    for line in lines:
        previous=formatted[-1] if formatted else ''
        table=line.startswith('|');previous_table=previous.startswith('|')
        reference=line.startswith('[');previous_reference=previous.startswith('[')
        bullet=line.startswith('- ');previous_bullet=previous.startswith('- ')
        if previous and line and ((table!=previous_table) or reference or previous_reference or (bullet!=previous_bullet)):
            formatted.append('')
        formatted.append(line)
    text='\n'.join(formatted).rstrip('\n')+'\n'
    (ROOT/'docs/reports/W33_report.md').write_text(text,encoding='utf-8',newline='\n')
    print(json.dumps({'report_sha256':digest(ROOT/'docs/reports/W33_report.md'),'sections':14,'tested_code_head':code_head},ensure_ascii=False))

def package():
    final=read(BASE/'final_validation/checks.json')
    if not final['accepted']:raise ValueError('final verification is not accepted')
    report=ROOT/'docs/reports/W33_report.md';text=report.read_text(encoding='utf-8')
    if re.findall(r'^## (\d+)\.',text,flags=re.M)!=[str(i) for i in range(1,15)]:raise ValueError('fourteen sections required')
    links=re.findall(r'\[[^\]]+\]\(([^)]+)\)',text)
    for target in links:
        if not (report.parent/target).resolve().is_file():raise ValueError('report link missing: '+target)
    linked=re.findall(r'\[[^\]]+\]\(([^)]+)\)\s+— SHA256 `([a-f0-9]{64})`',text)
    for target,expected in linked:
        if digest((report.parent/target).resolve())!=expected:raise ValueError('report hash mismatch: '+target)
    pending=[];raw_logs=[]
    for running in BASE.rglob('running.json'):
        folder=running.parent;command=folder/'command.json'
        if not command.exists():pending.append({'path':folder.relative_to(ROOT).as_posix(),
            'accepted':False,'reason':'no terminal receipt; original partial log retained; replaced by completed pytest_r2'})
        elif digest(folder/'stdout.log')!=read(command)['stdout_sha256']:raise ValueError('raw stdout changed')
    for path in sorted(BASE.rglob('*.log')):
        if path.name not in ('stdout.log','supervisor.log') or not path.resolve().is_relative_to(BASE):
            raise ValueError('unexpected raw log path')
        raw_logs.append(path.relative_to(ROOT).as_posix())
    out=BASE/'final_validation'
    save(out/'incomplete_jobs.json',pending)
    save(out/'raw_logs.json',{'paths':raw_logs,'sha256':{name:digest(ROOT/name) for name in raw_logs},
        'git_note':'raw .log files are intentionally added by explicit W33 path, despite the general ignore rule'})
    save(out/'report_qa.json',{'sections':14,'local_links':len(links),'linked_hashes_verified':len(linked),
        'report_sha256':digest(report),'all_complete_job_raw_logs_match':True,'incomplete_jobs_not_counted':pending})
    manifest=out/'manifest.json'
    if manifest.exists() and read(manifest)['code_head']!=final['code_head']:
        raise ValueError('existing manifest belongs to another code version')
    files={p.relative_to(ROOT).as_posix():{'sha256':digest(p),'bytes':p.stat().st_size}
        for p in sorted(BASE.rglob('*')) if p.is_file() and p!=manifest}
    delivery={p.relative_to(ROOT).as_posix():digest(p) for p in sorted((ROOT/'scripts').glob('w33_*.py'))}
    delivery.update({name:digest(ROOT/name) for name in ('src/rag/ranking.py','src/rag/article_priority.py',
        'tests/test_w33_article_priority.py','docs/reports/W33_report.md')})
    save(manifest,{'code_head':final['code_head'],'head_before_archive':git('rev-parse','HEAD'),
        'report_sha256':digest(report),'delivery_files':delivery,'evidence_files':files,
        'external_requests':0,'provider_response_calls':0,'formal_writes':0,'next_stage_started':False,
        'limits':'manifest excludes itself; final archival commit changes no production ranking bytes'})
    print(json.dumps({'report_sha256':digest(report),'manifest_sha256':digest(manifest),
        'raw_logs':len(raw_logs),'evidence_files':len(files),'report_links':len(links),'sections':14},ensure_ascii=False))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['verify','report','package'])
    p.add_argument('--pytest-dir',type=Path,default=BASE/'after/pytest');args=p.parse_args()
    if args.action=='verify':verify(args.pytest_dir.resolve())
    elif args.action=='report':report()
    else:package()

if __name__=='__main__':main()
