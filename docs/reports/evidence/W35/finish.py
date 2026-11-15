"""W35 frozen-boundary proof and fourteen-item measured report."""
from pathlib import Path
import argparse
import json
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w33_runner as util

BASE=Path(__file__).resolve().parent
REPORT=ROOT/'docs/reports/W35_report.md'
REFERENCE={
    'test':{'judged_pairs':1833,'total':1946,
        'lexical':([396,504,545,589],0.2505),'prior':([473,643,705,806],0.3136),
        'prior_law':([564,714,768,853],0.3563)},
    'dev':{'judged_pairs':919,'total':976,
        'lexical':([178,235,251,272],0.2285),'prior':([229,322,363,416],0.3117),
        'prior_law':([269,350,385,431],0.3467)}}
LIMITS=[
    'CCL-DRR 条款由法条生成，词面重合度天然偏高 ⇒ 只能说明「标准配对任务上的词面+排序管线表现」。',
    '该数据集不是真实合同，不构成「真实合同语义审查能力」的证据。',
    '论文 README 未给基线数字、正文不可得 ⇒ 不得与 SOTA 比较，只能与自己三档对照。',
    'coverage 判据是「期望条号是否在语料」，不是准确率。']
NEXT='建议先处理W34候选在既有gold上的回归，再决定是否进入规则依据展示。需先由owner确认独立于CCL期望的域规则或排序评估方案，继续保留旧库与冻结集；CCL三档对照仅作补充证据，不替代候选入库门禁。本轮未执行后续工作。'

def read(name):
    return gate.json_file(BASE/name)

def boundaries():
    start=read('start.json')
    baseline={**start['frozen'],**start['protected']}
    current={}
    for index,(name,old) in enumerate(sorted(baseline.items()),1):
        path=ROOT/name
        current[name]=util.digest(path) if path.is_file() else None
        if index%100==0:
            print(json.dumps({'hashed':index,'total':len(baseline)}),flush=True)
    changes=[name for name,value in baseline.items() if current[name]!=value]
    sets={}
    for folder in start['frozen_folders']:
        old={name for name in start['frozen'] if name.startswith(folder+'/')}
        new={p.relative_to(ROOT).as_posix() for p in (ROOT/folder).rglob('*') if p.is_file()}
        allowed={'tests/test_w35_ccl_bench.py'} if folder=='tests' else set()
        sets[folder]={'added':sorted(new-old),'removed':sorted(old-new),
                      'accepted':not (old-new) and not ((new-old)-allowed)}
    result={'protected_baseline':start['protected_baseline'],'protected_count':len(start['protected']),
        'protected_unchanged':sum(current[p]==h for p,h in start['protected'].items()),
        'frozen_count':len(start['frozen']),'frozen_unchanged':sum(current[p]==h for p,h in start['frozen'].items()),
        'changed':changes,'before':baseline,'after':current,'file_sets':sets,
        'data_readme_authorized_change':{'before':start['data_readme_before_sha256'],
            'after':util.digest(ROOT/'data/README.md'),'approval':'W35 task §3 and §9'},
        'accepted':not changes and all(row['accepted'] for row in sets.values())}
    gate.atomic_json(BASE/'boundaries.json',result)
    diff=subprocess.check_output(['git','diff','--','data/README.md'],cwd=ROOT)
    (BASE/'data_readme_diff.txt').write_bytes(diff)
    command=['git','diff','--name-only',start['head'],'--','src','README.md','docs/runtime.md','requirements.txt',
        'scripts/w28_retrieval_gate.py','scripts/w29_narrow_ingest.py','scripts/w31_ranking_bench.py','scripts/w33_ranking_bench.py',
        *('docs/reports/evidence/W'+str(n) for n in range(28,35))]
    output=subprocess.check_output(command,cwd=ROOT)
    (BASE/'zero_protected_diff.txt').write_bytes(output)
    if output:
        raise ValueError('old tracked protected paths changed')
    print(json.dumps({k:result[k] for k in ('protected_count','protected_unchanged','frozen_count','frozen_unchanged','changed','accepted')},ensure_ascii=False))
    return 0 if result['accepted'] else 1

def hits(result):
    return [result['recall']['hit_at_'+str(k)] for k in gate.KS]

def collect():
    batch=read('batch_status.json')
    if not batch['all_completed']:
        raise ValueError('full CCL measurements not complete; never substitute zero scores')
    measured={}
    for corpus in ('r5','w34'):
        measured[corpus]={}
        for split in ('test','dev'):
            measured[corpus][split]={}
            for mode in ('lexical','prior','prior_law'):
                row=read(f'benchmarks/{corpus}/{split}/{mode}/checks.json')
                if row['status']!='measured' or not row['full_split'] or row['limit_requested']!=0:
                    raise ValueError('incomplete benchmark receipt')
                measured[corpus][split][mode]=row
    differences={}
    reference_matches={}
    for corpus,splits in measured.items():
        differences[corpus]={}
        for split,modes in splits.items():
            lexical,law=modes['lexical']['recall'],modes['prior_law']['recall']
            names=('hit_at_1','hit_at_3','hit_at_5','hit_at_10','recall_at_3','mrr','production_hit_at_3')
            differences[corpus][split]={key:{'lexical':lexical[key],'prior_law':law[key],
                'absolute':law[key]-lexical[key],
                'relative':(law[key]-lexical[key])/lexical[key] if lexical[key] else None} for key in names}
            differences[corpus][split]['same_direction']=law['hit_at_3']>lexical['hit_at_3']
    for split,modes in measured['r5'].items():
        reference_matches[split]={}
        for mode,row in modes.items():
            ref=REFERENCE[split][mode]
            reference_matches[split][mode]={'hits_match':hits(row)==ref[0],
                'mrr_matches_reported_4dp':round(row['recall']['mrr'],4)==ref[1],
                'measured_hits':hits(row),'measured_mrr':row['recall']['mrr'],
                'instruction_reference_hits':ref[0],'instruction_reference_mrr_4dp':ref[1]}
    inventory=read('data_inventory.json')
    expected_stats={split:inventory['splits'][split] for split in ('test','dev')}
    w34=measured['w34']
    actual_stats={split:{'rows':w34[split]['lexical']['rows'],
        'parsed_rows':w34[split]['lexical']['parsed_rows'],'unparsed_rows':w34[split]['lexical']['unparsed_rows']} for split in ('test','dev')}
    before=read('before/baseline.json')
    after=read('after/pytest/command.json')
    numbers=read('after/numbers/stdout.log')
    number_counts={'total':len(numbers['checks'])+len(numbers['withdrawn']),'matches':numbers['matches'],
                   'mismatches':numbers['mismatches'],'withdrawn':numbers['withdrawn_count']}
    boundary=read('boundaries.json')
    jobs={p.parent.relative_to(BASE).as_posix():gate.json_file(p) for p in BASE.rglob('command.json')}
    peaks=[peak for job in jobs.values() for peak in job.get('process_lifetime_peaks',[])]
    memory={'maximum_observed_working_set_bytes':max(p['peak_working_set_bytes'] for p in peaks),
            'maximum_observed_commit_bytes':max(p['peak_commit_bytes'] for p in peaks),
            'method':'Windows per-process lifetime peaks; sampled descendants, not summed.',
            'job_peaks':{name:row.get('process_lifetime_peaks',[]) for name,row in jobs.items()}}
    gates={'full_CCL_12_runs_completed':len(batch['completed'])==12,
        'W34_test_prior_law_h3_above_lexical':differences['w34']['test']['same_direction'],
        'W34_dev_prior_law_h3_above_lexical':differences['w34']['dev']['same_direction'],
        'r5_existing_gates':before['r5']['accepted'],
        'W34_candidate_existing_gates':before['w34']['accepted'],
        'pytest':after['accepted'] and after['pytest']['passed']>=1225 and after['pytest']['subtests']>=268,
        'pytest_zero_failures_skips':all(after['pytest'][k]==0 for k in ('failed','errors','skipped','xfail','xpass')),
        'number_gate':number_counts=={'total':43,'matches':41,'mismatches':0,'withdrawn':2},
        'protected_and_frozen':boundary['accepted'],'no_data_unit':read('no_data_unit.json')['accepted'],
        'network_audit':all(row['blocked_external_attempts']==0 for row in jobs.values()),
        'all_supervised_commands_complete':all(row['accepted'] for row in jobs.values()),
        'memory_working_set':memory['maximum_observed_working_set_bytes']<=1300000000,
        'benchmark_source_unchanged':batch['source_sha256']==gate.digest(ROOT/'scripts/w35_ccl_bench.py')}
    checks={'status':'passed' if all(gates.values()) else 'not_all_gates_passed','accepted':all(gates.values()),
        'gates':gates,'failures':[k for k,v in gates.items() if not v],
        'CCL_relative_redline_passed':all(differences['w34'][s]['same_direction'] for s in ('test','dev')),
        'inherited_W34_failure_preserved':not before['w34']['accepted'],
        'pytest':after['pytest'],'pytest_summary':after['pytest_summary'],'baseline_pytest':before['pytest'],
        'number_gate':number_counts,'network_access':False,'external_requests':0,'provider_response_calls':0,
        'actual_model':None,'human_reviewed':0,'formal_writes':0,'new_index_builds':0,'activated':False}
    gate.atomic_json(BASE/'comparison.json',{'differences':differences,'r5_reference_comparison':reference_matches,
        'reference_source':'W35 instruction §0.6; reference values are comparison-only, never measured receipts',
        'all_values_derived_from_full_receipts':True})
    gate.atomic_json(BASE/'memory.json',memory)
    gate.atomic_json(BASE/'checks.json',checks)
    measured_summary={corpus:{split:{mode:{key:row[key] for key in ('rows','parsed_rows','unparsed_rows','coverage','recall','corpus','seconds','peak_memory','network_access')}
        for mode,row in modes.items()} for split,modes in splits.items()} for corpus,splits in measured.items()}
    gate.atomic_json(BASE/'measurements.json',measured_summary)
    return checks,measured,inventory,differences,reference_matches,memory,actual_stats,expected_stats

def report():
    checks,measured,inventory,differences,reference_matches,memory,actual_stats,expected_stats=collect()
    start=read('start.json')
    before=read('before/baseline.json')
    lines=['# W35 第三方公开检索基准报告（2026-11-15）','',
        '所有分数来自本轮完整实跑。CCL相对红线：'+str(checks['CCL_relative_redline_passed'])+'；整体门禁：'+checks['status']+'。',
        'W34候选未获准入库的事实保留；本轮仅增加评测与溯源，不启用候选。','',
        '## 1. 起点HEAD与差异','',f"起点HEAD `{start['head']}`，分支`{start['branch']}`；任务书要求以开工git日志为准，无固定旧HEAD。",
        'W34已经提交，但并未通过其排序门禁。r5与W34候选的既有gold/独立集分别重新实跑，结果分开记录，不将r5的通过转写为W34通过。','',
        '## 2. §0.3 D1—D10差异表原文','',
        '| 编号 | 指令书所写 | 本轮实读/实测 | 差异原因与证据 |','| --- | --- | --- | --- |']
    r5=inventory['corpora']['r5']; w34=inventory['corpora']['w34']
    def modes_text(split,key):
        return {mode:(hits(row) if key=='hits' else row['recall'][key]) for mode,row in measured['w34'][split].items()}
    ds=[('D1','开工时git log为准',start['head'],'start.json'),
        ('D2','before r5=23784行/436标题；after以W34收据为准',str({'r5':r5,'w34':w34}),'两套语料只读，data_inventory.json'),
        ('D3','r5 SHA648b...；W34以产出为准',r5['sha256']+' / '+w34['sha256'],'本轮逐字节重算，非假定W34预估规模'),
        ('D4','test1946/1944唯一；dev976/976；跨split5/13/0',str({s:{k:inventory['splits'][s][k] for k in ('rows','unique_clauses')} for s in ('test','dev')})+'；'+str(inventory['exact_original_text_hash_intersections']),'一致；派生manifest另为29重复组，其中18跨split、11组内，非29跨split'),
        ('D5','参考分母test1946/dev976',str(actual_stats),'解析失败显式排除，不猜条号；data_inventory.json与完整收据'),
        ('D6','r5覆盖1833/1946、919/976',str({s:measured['w34'][s]['lexical']['coverage'] for s in ('test','dev')}),'W34语料扩充；r5控制组独立复算保留'),
        ('D7','r5 test hit@1=396/473/564；dev178/229/269',str({s:modes_text(s,'hit_at_1') for s in ('test','dev')}),'实际W34口径；r5参考是否复现见comparison.json'),
        ('D8','r5 test hit@3=504/643/714；dev235/322/350',str({s:modes_text(s,'hit_at_3') for s in ('test','dev')}),'同上，不换库追分'),
        ('D9','r5 test MRR=.2505/.3136/.3563；dev.2285/.3117/.3467',str({s:modes_text(s,'mrr') for s in ('test','dev')}),'W34实测保留全精度；r5按参考4位小数另比'),
        ('D10','prior_law hit@3必须高于lexical',str({s:{'成立':differences['w34'][s]['same_direction'],'差值':differences['w34'][s]['hit_at_3']['absolute']} for s in ('test','dev')}),'若不成立如实记录，不调参数；comparison.json')]
    lines+=['| '+' | '.join(map(str,row))+' |' for row in ds]
    def ref(relative):
        path=BASE/relative
        lines.extend(['',f"[evidence/W35/{relative}](evidence/W35/{relative}) — SHA256 `{gate.digest(path)}`",''])
    ref('start.json'); ref('before/baseline.json')
    lines+=['## 3. 数据文件SHA256与可用性','',
        '数据集CCL-DRR，上游<https://github.com/im1129/CCL-DRR>，本地`'+inventory['local_path']+'`，MIT许可。',
        '本轮未联网。复现者可自行从上游下载main分支ZIP或clone，再按原目录放置；必须核对下面内容摘要。若上游更新导致摘要不同，应报告版本不一致，不能猜commit或宣称相同数据复现。',
        'raw与processed数据均未纳入Git，未重新预处理。Git clone本仓库并不自带这些本机数据或法规索引。',
        '复现还需同SHA的r5/W34法规语料和已完成的对应索引：可按原入库收据在授权环境重建，或使用持有者核验后的本机副本。仅下载CCL文件不能直接复现本轮全部结果；本轮没有联网分发这些材料。','',
        '| 本地相对路径 | 本轮SHA256 |','| --- | --- |']
    for path,sha in inventory['source_files_sha256'].items():
        lines.append('| '+path+' | `'+sha+'` |')
    ref('data_inventory.json')
    ref('candidate_inventory.json')
    lines+=['## 4. 原始行数、唯一条款与交集','',
        '| split | 原始行数 | 精确原文唯一条款 | 重复出现 |','| --- | --- | --- | --- |']
    for split,row in inventory['splits'].items():
        lines.append('| '+' | '.join(map(str,(split,row['rows'],row['unique_clauses'],row['duplicate_occurrences'])))+' |')
    lines+=['','交集（精确原文UTF-8 SHA256）：`'+str(inventory['exact_original_text_hash_intersections'])+'`。',
        '派生manifest只读核对：`'+str(inventory['processed_manifest'])+'`。原始split所有行均按原权重评测，未应用no_leakage视图，也未做训练。','',
        '## 5. law_reference解析','',
        '首个书名号内法名与相邻首个非分隔token；条号复用gate.article_key，仅接受可解析条号。不以正文、标注或候选法条猜测。','',
        '| split | 原始行 | 解析成功 | unparsed | 成功率 |','| --- | --- | --- | --- | --- |']
    for split in ('test','dev'):
        row=measured['w34'][split]['lexical']
        lines.append('| '+' | '.join(map(str,(split,row['rows'],row['parsed_rows'],row['unparsed_rows'],row['parse_success_rate'])))+' |')
    lines+=['','解析失败保留原行定位与引用摘要，排除judged；全部失败时coverage/recall为null，状态no_parseable_references，绝不写成0命中。对应37项单测及无本地数据读取审计见no_data_unit.json。','']
    ref('no_data_unit.json')
    lines+=['## 6. coverage','',
        '| 语料 | split | expected_articles_total | expected_articles_in_corpus | missing | coverage_rate |',
        '| --- | --- | --- | --- | --- | --- |']
    for corpus in ('r5','w34'):
        for split in ('test','dev'):
            row=measured[corpus][split]['lexical']['coverage']
            lines.append('| '+' | '.join(map(str,(corpus,split,row['expected_articles_total'],row['expected_articles_in_corpus'],row['expected_articles_missing'],row['coverage_rate'])))+' |')
    ref('measurements.json')
    lines+=['## 7. 三档完整指标（test/dev各三档，含r5控制）','',
        '| 语料 | split | mode | judged | hit@1/3/5/10 | recall@3 | MRR | production_hit_at_3 |',
        '| --- | --- | --- | --- | --- | --- | --- | --- |']
    for corpus in ('r5','w34'):
        for split in ('test','dev'):
            for mode,row in measured[corpus][split].items():
                recall=row['recall']
                lines.append('| '+' | '.join(map(str,(corpus,split,mode,recall['judged_pairs'],
                    '/'.join(map(str,hits(row))),recall['recall_at_3'],recall['mrr'],recall['production_hit_at_3'])))+' |')
    lines+=['','production_top_k固定3，评测top_k固定10。原ranking_policy、gate.ranked分别调用top10与top3，不以top10的切片冒充生产结果。',
        'MRR沿用原门禁的top10截断口径：目标未进入top10时贡献0；未在库对排除judged，coverage另报。所有阈值、向量和排序实现均未修改。','']
    for corpus in ('r5','w34'):
        for split in ('test','dev'):
            for mode in ('lexical','prior','prior_law'):
                ref(f'benchmarks/{corpus}/{split}/{mode}/checks.json')
    lines+=['## 8. prior_law与lexical的绝对差/相对差','',
        '以下主表为W34默认语料；相对差=(prior_law-lexical)/lexical，分母为0时为null，不伪造比例。r5完整对照同存comparison.json。','',
        '| split | 指标 | lexical | prior_law | 绝对差 | 相对差 |','| --- | --- | --- | --- | --- | --- |']
    for split in ('test','dev'):
        for key,row in differences['w34'][split].items():
            if key=='same_direction':
                continue
            lines.append('| '+' | '.join(map(str,(split,key,row['lexical'],row['prior_law'],row['absolute'],row['relative'])))+' |')
    lines+=['','同向判断：`'+str({s:differences['w34'][s]['same_direction'] for s in ('test','dev')})+'`；不成立时不作通过结论，不更换语料或阈值。','']
    ref('comparison.json')
    lines+=['## 9. 语料路径与SHA256','',
        '| 标签 | 本机路径 | 行数/标题 | SHA256 |','| --- | --- | --- | --- |']
    for name,row in inventory['corpora'].items():
        lines.append('| '+' | '.join(map(str,(name,row['path'],str(row['rows'])+'/'+str(row['raw_law_titles']),row['sha256'])))+' |')
    lines+=['','脚本缺省指向W34候选；r5只作明确标记的参考口径控制，未切换默认值或产品活动库。所有语料、索引与CCL来源文件前后哈希不变；没有把law_reference用于入库。','']
    ref('boundaries.json')
    lines+=['## 10. 封网与内存','',
        '每次CLI均调用仓库原block_network；network_access=false、external_requests=0、provider_response_calls=0。',
        '无模型调用、无索引重建；只在原门禁内部新建读取副本，原索引只读。OS监督按单进程生命周期峰值记录，子进程采样，不把各进程峰值相加。','',
        '| 语料/split/mode | seconds | peak working set B | peak commit B | network_access |','| --- | --- | --- | --- | --- |']
    for corpus,splits in measured.items():
        for split,modes in splits.items():
            for mode,row in modes.items():
                peak=row['peak_memory']
                lines.append('| '+' | '.join(map(str,(corpus+'/'+split+'/'+mode,row['seconds'],
                    peak.get('peak_working_set_bytes'),peak.get('peak_commit_bytes'),row['network_access'])))+' |')
    lines+=['','全部监督作业最大观测工作集/commit：`'+str({k:v for k,v in memory.items() if k!='job_peaks'})+'`；工作集与commit分开披露。','']
    ref('memory.json')
    lines+=['## 11. 口径限制（按任务书§2.3原文）','',
        '以下四条为任务书要求的原文。关于论文正文可获取性的句子未由本轮联网验证；本地README确实只列指标定义，本轮离线执行。','']
    lines += [str(i)+'. '+value for i,value in enumerate(LIMITS,1)]
    lines+=['','额外事实：原始query中含书名号紧邻条号结构的条数为test '+str(inventory['splits']['test']['original_queries_with_adjacent_book_article'])+
        '、dev '+str(inventory['splits']['dev']['original_queries_with_adjacent_book_article'])+'。本轮只是不注入law_reference，不能把所有原文称为无引文；也未删掉这些行。',
        '上游README所述人工质检是上游描述；本轮human_reviewed=0。原候选文件含4327法条，本轮检索库更大，只作同库三档对照。','',
        '## 12. 文件清单、SHA256与提交','',
        '完整新增/修改文件路径及SHA256见本目录file_manifest.json，包含源脚本、测试、data/README.md、报告、原始收据与日志。manifest排除自身；报告自身摘要及最终提交号另见交付回复与Git日志，避免自引用循环。',
        '本轮只允许脚本/测试/数据README/W35报告与证据；不提交raw、processed、runtime或collector。不amend、不push。','']
    for name in ('scripts/w35_ccl_bench.py','tests/test_w35_ccl_bench.py','data/README.md'):
        lines.append('- `'+name+'` — SHA256 `'+gate.digest(ROOT/name)+'`')
    lines+=['','## 13. pytest、number_gate与既有回归','',
        'before：'+before['pytest_summary']+'。after：'+checks['pytest_summary']+'。',
        '命令显式包含tests及W34证据目录的18项专项；新增W35测试37项均不读取本机原始数据。最终计数：`'+str(checks['pytest'])+'`。',
        'number_gate：`'+str(checks['number_gate'])+'`。',
        'r5实跑门禁：`'+str(before['r5']['hard_gates'])+'`。W34候选实跑门禁：`'+str(before['w34']['hard_gates'])+'`。',
        '整体判定：`'+checks['status']+'`；未通过项：`'+str(checks['failures'])+'`。W34遗留失败不得因CCL相对红线通过而转写为入库通过。','']
    lines+=['| 既有回归使用的语料 | 集合 | hit@3 | MRR |','| --- | --- | --- | --- |']
    for corpus in ('r5','w34'):
        for dataset in ('gold','independent'):
            value=before[corpus][dataset]['recall']
            lines.append('| '+' | '.join(map(str,(corpus,dataset,value['hit_at_3'],value['mrr'])))+' |')
    ref('after/pytest/command.json');ref('after/numbers/command.json');ref('before/r5/checks.json');ref('before/w34/checks.json');ref('checks.json')
    lines+=['## 14. 下一轮建议（只建议，未执行）','',NEXT,'']
    if len(NEXT)>200:
        raise ValueError('next-stage recommendation exceeds 200 characters')
    REPORT.write_text('\n'.join(lines),encoding='utf-8',newline='\n')
    print(json.dumps({'report_sha256':gate.digest(REPORT),'status':checks['status'],
        'CCL_relative_redline_passed':checks['CCL_relative_redline_passed'],'failures':checks['failures']},ensure_ascii=False))
    return 0

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['boundaries','report'])
    args=p.parse_args()
    return boundaries() if args.action=='boundaries' else report()

if __name__=='__main__':
    raise SystemExit(main())
