"""Collect immutable W34 validation and generate the thirteen-item report."""
from pathlib import Path
import argparse
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w34_narrow_ingest as ingest
from scripts import w33_runner as original_runner

BASE = Path(__file__).resolve().parent

def read(path):
    return gate.json_file(path)

def save(path, value):
    gate.atomic_json(path, value)

def boundaries():
    start = read(BASE/'start.json')
    all_files = {**start['frozen'], **start['protected']}
    current, missing = {}, []
    for i,(name,old_hash) in enumerate(sorted(all_files.items()),1):
        path = ROOT/name
        if path.is_file():
            current[name] = original_runner.digest(path)
        else:
            missing.append(name)
        if i%100 == 0:
            print(json.dumps({'hashed':i,'total':len(all_files)}),flush=True)
    changed = [name for name,value in all_files.items() if current.get(name) != value]
    folders = ['src','tests','.runtime/w29',*('docs/reports/evidence/W'+str(n) for n in range(28,34))]
    sets = {}
    for folder in folders:
        prior = {name for name in start['frozen'] if name.startswith(folder+'/')}
        now = {p.relative_to(ROOT).as_posix() for p in (ROOT/folder).rglob('*') if p.is_file()}
        sets[folder] = {'added':sorted(now-prior),'removed':sorted(prior-now),'unchanged':prior==now}
    result = {'protected_baseline':start['protected_baseline'], 'protected_count':len(start['protected']),
              'protected_unchanged':sum(current.get(p)==h for p,h in start['protected'].items()),
              'frozen_count':len(start['frozen']), 'frozen_unchanged':sum(current.get(p)==h for p,h in start['frozen'].items()),
              'changed':changed,'missing':missing,'before':all_files,'after':current,'file_sets':sets,
              'accepted':not changed and all(s['unchanged'] for s in sets.values()),
              'formal_writes':0,'old_corpus_writes':0,'old_index_writes':0,
              'source_files_modified':[], 'existing_tests_modified':[]}
    save(BASE/'boundaries.json',result)
    print(json.dumps({k:result[k] for k in ('protected_count','protected_unchanged','frozen_count','frozen_unchanged','changed','accepted')},ensure_ascii=False))
    return 0 if result['accepted'] else 1

def collect():
    before = BASE/'before/evaluation'
    after = BASE/'after/evaluation'
    row = lambda base,mode,dataset:read(base/mode/(dataset+'.json'))
    b = {m:{d:row(before,m,d) for d in ('gold','independent')} for m in ('lexical','prior_law')}
    a = {m:{d:row(after,m,d) for d in ('gold','independent')} for m in ('lexical','prior_law')}
    selected = read(BASE/'selection.json')
    diagnostic = read(BASE/'diagnostics.json')
    alias_deterministic = gate.digest(BASE/'alias_map_w34.json') == gate.digest(BASE/'reproduction/alias_map_w34.json')
    pytest = read(BASE/'after/pytest/command.json')
    numbers = read(BASE/'after/numbers/stdout.log')
    number_counts = {'total':len(numbers['checks'])+len(numbers['withdrawn']),
                     'matches':numbers['matches'],'mismatches':numbers['mismatches'],'withdrawn':numbers['withdrawn_count']}
    lexical, prior = a['lexical']['gold'], a['prior_law']
    recall = lexical['recall']
    title = diagnostic['legacy_title_coverage']['after']
    build = read(BASE/'full_build.json')
    scope = read(BASE/'boundaries.json')
    jobs = {str(p.parent.relative_to(BASE)):read(p) for p in sorted(BASE.rglob('command.json')) if 'command' in read(p)}
    admission = {
        'literal_coverage_0.8364':lexical['coverage']['coverage_rate']>=46/55,
        'coverage_at_least_exact_46_of_55':lexical['coverage']['coverage_rate']>=46/55,
        'no_frozen_regression':lexical['baseline']['passed'],
        'index_below_50000':build['index']['indexed_count']<50000,
        'hit_at_1_count':recall['hit_at_1']>=4, 'hit_at_3_count':recall['hit_at_3']>=5,
        'hit_at_5_count':recall['hit_at_5']>=5,'hit_at_10_count':recall['hit_at_10']>=5,
        'recall_at_3':recall['recall_at_3']>=0.1613,'mrr':recall['mrr']>=0.14516,
        'production_hit_count':recall['production_hit_at_3']>=5,
        'self_retrieval':lexical['self_retrieval']['self_hit_at_1']==6,
        'eligibility_coverage':title['coverage_by_eligibility']>=0.2595,
        'presence_coverage':title['coverage_by_presence']>=0.2866,
        'truly_missing':title['gaps_after_alias']['truly_missing']['references']<=4301,
        'G1_gold_hit_at_3':prior['gold']['recall']['hit_at_3']>=22,
        'G1_gold_mrr':prior['gold']['recall']['mrr']>=0.4157608695652173,
        'G1_independent_hit_at_3':prior['independent']['recall']['hit_at_3']>=62,
        'G1_independent_mrr':prior['independent']['recall']['mrr']>=0.8868686868686869,
        'gold_coverage_unchanged':prior['gold']['coverage']['expected_articles_in_corpus']==46,
        'independent_self_retrieval':prior['independent']['self_retrieval']['self_hit_at_1']==6,
        'pytest':pytest['accepted'] and pytest['pytest']['passed']>=1225 and pytest['pytest']['subtests']>=268,
        'pytest_no_failures_or_skips':all(pytest['pytest'][key]==0 for key in ('failed','errors','skipped','xfail','xpass')),
        'number_gate':number_counts=={'total':43,'matches':41,'mismatches':0,'withdrawn':2},
        'pilot':read(BASE/'pilot_build.json')['accepted'],'full_build':build['accepted'],
        'protected_and_frozen':scope['accepted'],
        'no_external_attempts':all(v['blocked_external_attempts']==0 for v in jobs.values()),
        'all_jobs_accepted':all(v['accepted'] for v in jobs.values()),
        'leak_grep_zero':read(BASE/'leak_audit.json')['reference_count']==0,
        'S0_S3_preserved':read(BASE/'S0_S3_preservation.json')['same_original_bytes'],
        'all_S4_rule_compliant':read(BASE/'s4_entries_diff.json')['all_admitted_rows_pass_same_rule_fields'],
        'selection_unchanged_after_diagnostics':diagnostic['diagnostic_did_not_change_selection'],
        'aliases_unchanged_after_diagnostics':diagnostic['diagnostic_did_not_change_aliases'],
        'alias_deterministic_reproduction':alias_deterministic,
        'coverage_matrix_matches_fresh_gate':all(
            a['lexical'][d]['coverage']==diagnostic['coverage_matrix']['after_bracket'][d]
            and b['lexical'][d]['coverage']==diagnostic['coverage_matrix']['before_strict'][d]
            for d in ('gold','independent')),
    }
    peaks = [v for job in jobs.values() for v in job.get('process_lifetime_peaks',[])]
    memory = {'maximum_observed_working_set_bytes':max(p['peak_working_set_bytes'] for p in peaks),
              'maximum_observed_commit_bytes':max(p['peak_commit_bytes'] for p in peaks),
              'method':'Windows per-process OS lifetime peaks; sampled descendants, not summed.',
              'job_receipts':{name:{key:job[key] for key in ('seconds','memory_stop','process_lifetime_peaks','minimum_available_bytes')} for name,job in jobs.items()}}
    admission['peak_working_set_below_1_3GB'] = memory['maximum_observed_working_set_bytes']<=1300000000
    pair_changes = read(BASE/'pair_changes.json')['results']
    result = {'hard_gates':admission,'accepted':all(admission.values()),
              'status':'candidate_ready' if all(admission.values()) else 'not_admitted',
              'pair_change_summary':{mode:{dataset:{key:value[key] for key in (
                  'summary','fixed_before_denominator','fixed_before_MRR','fixed_after_MRR','metric_declines')}
                  for dataset,value in datasets.items()} for mode,datasets in pair_changes.items()},
              'G2_target_met':prior['independent']['coverage']['expected_articles_in_corpus']>=85,
              'G2_target_is_not_veto':True,'failures':[k for k,v in admission.items() if not v],
              'before':{m:{d:{key:v[key] for key in ('coverage','recall')} for d,v in datasets.items()} for m,datasets in b.items()},
              'after':{m:{d:{key:v[key] for key in ('coverage','recall')} for d,v in datasets.items()} for m,datasets in a.items()},
              'pytest':pytest['pytest'],'pytest_summary':pytest['pytest_summary'],'number_gate':number_counts,
              'external_requests':0,'provider_response_calls':0,'actual_model':None,'human_reviewed':0,
              'formal_writes':0,'activated':False,'memory':{k:v for k,v in memory.items() if k!='job_receipts'},
              'tested_generation_sources':{n:gate.digest(ROOT/n) for n in ('scripts/w34_narrow_ingest.py','scripts/w34_alias_variants.py')},
              'existing_numerical_gates_unchanged':True,'threshold_changes':selected['threshold_changes']}
    save(BASE/'memory.json',memory)
    save(BASE/'checks.json',result)
    print(json.dumps({k:result[k] for k in ('accepted','failures','G2_target_met','pytest','number_gate','memory')},ensure_ascii=False))
    return result

def report():
    checks = collect()
    selection, diagnostic = read(BASE/'selection.json'), read(BASE/'diagnostics.json')
    diff, norm = read(BASE/'s4_entries_diff.json'), read(BASE/'normalization_probes.json')
    alias, start = read(BASE/'alias_generation.json'), read(BASE/'start.json')
    baseline = read(BASE/'before/baseline.json')
    build = read(BASE/'full_build.json')
    inventory = read(BASE/'index_inventory.json')
    scope = read(BASE/'boundaries.json')
    lines = ['# W34 语料补全与标题归一报告（2026-11-15）','',
             '本轮全部数字来自本次实跑；旧 W29 库和所有生产源码未改，候选未激活。硬门禁结果：'+('通过' if checks['accepted'] else '未通过')+'。',
             f"起点 HEAD `{start['head']}`，分支 `{start['branch']}`。当前已有后续轮指令仅作为原文件保留，未执行。",'',
             '## 1. D1—D12 差异表','',
             '| 编号 | 实读问题 | 结论与本轮证据 |','| --- | --- | --- |']
    matrix = diagnostic['coverage_matrix']
    rows = [
        ('D1','旧窄库 S0/S1/S2/S3、S2 只吃 W28 gold','是。S0=23160，旧库23784行原字节前缀完整保留；S0_S3_preservation.json，旧selection.json来源链。'),
        ('D2','独立集进入过入库决策吗','否。S4与别名生成器不读取独立期望；规则/别名冻结后才做缺口诊断，见leak_audit.json、selection_frozen.json、aliases_frozen.json。'),
        ('D3','四域是否均覆盖','是。'+json.dumps(selection['S4_rows_by_domain_nonexclusive'],ensure_ascii=False)+'；selection.json。'),
        ('D4','括号变体是否只影响括号','是。新增'+str(alias['new_alias_count'])+'条；未改其它字符或旧别名字段，alias_generation.json、verification.py。'),
        ('D5','loose剥前缀是否伤gold','是。前缀only='+str(norm['experiments']['prefix_only']['in_corpus'])+'/55；复合title_key='+str(norm['experiments']['citation_title_key_loose']['in_corpus'])+'/55，原46/55；任务所写38未复现，不照抄。normalization_probes.json。'),
        ('D6','扩库后gold覆盖不变','是。'+str(matrix['after_bracket']['gold'])+'；coverage_matrix.json。'),
        ('D7','独立集覆盖变化','66/108→'+str(matrix['after_bracket']['independent']['expected_articles_in_corpus'])+'/108；strict结果'+str(matrix['after_strict']['independent']['expected_articles_in_corpus'])+'/108，均为补全度。coverage_matrix.json。'),
        ('D8','召回/排序是否退化','有。完整before/after见第3、4节；原有在库对的下降见pair_changes.json。G1与原门槛状态：'+str({k:v for k,v in checks['hard_gates'].items() if k.startswith('G1') or k=='no_frozen_regression'})+'；checks.json。'),
        ('D9','规模与内存',str(selection['candidate_rows'])+'行；'+str(checks['memory'])+'；full_build.json、memory.json。'),
        ('D10','是否触发过旧30000门槛','新库规模超过原门槛，原逻辑会拒绝；没有先故意跑出失败。仅按§3.3授权放宽两处到50000；selection.json.threshold_changes。'),
        ('D11','是否有期望泄漏','本轮新增决策无。grep引用数0；历史S2原有gold参与如实保留，不把旧S2说成盲测。leak_audit.json。'),
        ('D12','原缺失42条真实构成',json.dumps(diagnostic['independent_missing']['before']['categories'],ensure_ascii=False)+'；independent_missing_before.json完整42行。'),
    ]
    lines += ['| '+' | '.join(row)+' |' for row in rows]
    def ref(relative):
        path=BASE/relative
        lines.extend(['',f"[evidence/W34/{relative}](evidence/W34/{relative}) — SHA256 `{gate.digest(path)}`",''])
    ref('start.json'); ref('before/baseline.json')
    lines += ['## 2. before / after 覆盖','',
              '| 语料/别名 | 集合 | 总期望 | 在库 | 缺失 | coverage_rate |','| --- | --- | --- | --- | --- | --- |']
    for state in ('before_strict','before_bracket','after_strict','after_bracket'):
        for dataset,v in matrix[state].items():
            lines.append('| '+' | '.join(map(str,(state,dataset,v['expected_articles_total'],v['expected_articles_in_corpus'],v['expected_articles_missing'],v['coverage_rate'])))+' |')
    ref('coverage_matrix.json')
    lines += ['## 3. before / after 召回（默认lexical）','',
              '| 阶段/集合 | judged_pairs | hit@1/3/5/10 | recall@1/3/5/10 | MRR | production_top_k | production_hit_at_3 | production_recall_at_3 |',
              '| --- | --- | --- | --- | --- | --- | --- | --- |']
    for stage in ('before','after'):
        for dataset in ('gold','independent'):
            r=checks[stage]['lexical'][dataset]['recall']
            lines.append('| '+' | '.join(map(str,(stage+'/'+dataset,r['judged_pairs'],'/'.join(str(r['hit_at_'+str(k)]) for k in gate.KS),'/'.join(str(r['recall_at_'+str(k)]) for k in gate.KS),r['mrr'],r['production_top_k'],r['production_hit_at_3'],r['production_recall_at_3'])))+' |')
    for stage in ('before','after'):
        for dataset in ('gold','independent'):
            ref(stage+'/evaluation/lexical/'+dataset+'.json')
    lines += ['## 4. before / after prior_law 排序','',
              '| 阶段/集合 | judged_pairs | hit@1/3/5/10 | MRR | recall@3 | production_hit_at_3 | production_recall_at_3 |',
              '| --- | --- | --- | --- | --- | --- | --- |']
    for stage in ('before','after'):
        for dataset in ('gold','independent'):
            r=checks[stage]['prior_law'][dataset]['recall']
            lines.append('| '+' | '.join(map(str,(stage+'/'+dataset,r['judged_pairs'],'/'.join(str(r['hit_at_'+str(k)]) for k in gate.KS),r['mrr'],r['recall_at_3'],r['production_hit_at_3'],r['production_recall_at_3'])))+' |')
    for stage in ('before','after'):
        for dataset in ('gold','independent'):
            ref(stage+'/evaluation/prior_law/'+dataset+'.json')
    lines += ['G1逐项：`'+json.dumps({k:v for k,v in checks['hard_gates'].items() if k.startswith('G1')},ensure_ascii=False)+'`。分母随覆盖变化，不能只比较命中条数。','']
    changes = read(BASE/'pair_changes.json')['results']
    lines += ['原有在库对另固定before分母对照，防止新增覆盖掩盖退化：','',
              '| 模式/集合 | 旧在库分母 | 旧对MRR before | after | 旧对top3丢失 | 新覆盖对 |','| --- | --- | --- | --- | --- | --- |']
    for mode,datasets in changes.items():
        for dataset,value in datasets.items():
            lines.append('| '+' | '.join(map(str,(mode+'/'+dataset,value['fixed_before_denominator'],
                value['fixed_before_MRR'],value['fixed_after_MRR'],value['summary']['old_pair_top3_lost'],
                value['summary']['newly_covered'])))+' |')
    lines += ['','gold/prior_law的RS-14（侵害消费者权益行为处罚办法第十二条）由第2位掉出top10；其after前3含两条新增S4金融消费者条文。这里仅描述检索挤占，不判定法规法律适用性。','']
    ref('pair_changes.json')
    lines += ['## 5. 语料、索引与内存','',
              '旧库：23784行，gate标题口径436；SHA256 `'+gate.digest(ingest.PRIOR)+'`。',
              '新库：'+str(selection['candidate_rows'])+'行，原始law_ref标题'+str(selection['law_titles'])+'；gate统计见after原件的corpus。SHA256 `'+selection['candidate']['sha256']+'`。',
              'S4实际追加'+str(selection['S4_added_rows'])+'行，涉及'+str(selection['S4_added_titles'])+'个标题；“涉及标题数”不是净增标题数。',
              '四分之一试跑'+str(read(BASE/'pilot_build.json')['rows'])+'行通过后完整构建。完整索引：`'+str(build['index'])+'`。',
              '新目录固定为`.runtime/w34/narrow-20261114-v1/`；JSONL分片≤20000，原生批量64，完整语料未裁样。',
              '索引落盘字节（包括旧目录两份快照）：`'+str({name:v['disk_bytes'] for name,v in inventory.items()})+'`；文件清单与摘要见index_inventory.json。',
              '内存：`'+json.dumps(checks['memory'],ensure_ascii=False)+'`。工作集与commit分别披露，不将commit称为工作集。','']
    ref('selection.json'); ref('pilot_build.json'); ref('full_build.json'); ref('memory.json'); ref('index_inventory.json')
    lines += ['## 6. S4规则重算与entries逐条差异','',
              '规则文件整体SHA256 `'+gate.digest(ingest.RULE)+'`；内嵌manifest_sha256 `'+selection['rule_manifest_sha256_descriptive_only']+'`，两者不混用。',
              '按规则字段选取，未按entries裁样。原始交叉比较包含NFKC标题格式和域列表顺序差异；规范比较只消除这两种表示差异，不改变任何入库决定。',
              f"描述性entries共{diff['supplied_rows']}行、{diff['supplied_unique_rows']}个不重复项，含{diff['supplied_duplicate_occurrences']}个重复出现；实算{diff['recomputed_rows']}行。",
              f"规范比较：遗漏描述性唯一项{diff['missing_unique_rows']}，额外规则命中唯一项{diff['extra_unique_rows']}。每一额外项均附record_id、标题命中词、层级词、现行性、来源；没有猜测规则文件为何少列这些项。",
              '两层统计：标题 `'+str(selection['S4_titles_by_tier'])+'`；条文 `'+str(selection['S4_rows_by_tier'])+'`。与任务预估不同，保留实算值。','']
    ref('s4_entries_diff.json'); ref('s4_recomputed_entries.json')
    lines += ['## 7. 书名号别名生成','',
              '脚本：`scripts/w34_alias_variants.py`；遍历新语料每个法律标题，机械替换《》↔〈〉，标题和变体排序，UTF-8输出。',
              '原W28全部字段/实体/旧变体保留；新增'+str(alias['new_alias_count'])+'条别名。新表SHA256 `'+alias['output']['sha256']+'`。',
              '默认bench和原别名路径均未改；W34专用评测适配器显式读取新表。原CLI身份锁会拒绝不同摘要，适配器保留新旧身份，原比较函数的数值门槛完全不变，未改旧基线文件。','']
    ref('alias_generation.json'); ref('alias_map_w34.json'); ref('aliases_frozen.json')
    lines += ['## 8. loose归一反例','',
              '实测：`'+json.dumps({k:v['in_corpus'] for k,v in norm['experiments'].items()},ensure_ascii=False)+'`，分母均55。',
              '未复现指令所写46→38：只剥国家前缀得到45，现有citation.title_key同时移除书名号/空白并剥前缀得到39，不能把复合归一的影响全归因于前缀。逐条丢失项见原件。',
              '以上反例只在冻结后的诊断中执行，均未写入W34别名或生产代码。机械生成括号变体保持gold=46/55。','']
    ref('normalization_probes.json')
    lines += ['## 9. 泄漏审计','',
              '实际执行rg扫描规则输入与两份生成脚本，gold.json / freeze.json / expected字段引用数0，退出码1表示没有匹配；stdout、stderr和命令均保存。',
              '生成器不读取独立期望；旧S2来自历史W28gold的事实保留。S4/别名冻结SHA在诊断前后相同。','']
    ref('leak_audit.json'); ref('selection_frozen.json'); ref('S0_S3_preservation.json')
    lines += ['## 10. 两处规模门槛批准记录','',
              '| 位置 | 原值 | 新值 | 理由/批准来源 |','| --- | --- | --- | --- |']
    for change in selection['threshold_changes']:
        lines.append('| '+' | '.join(map(str,(change['location'],change['old'],change['new'],change['reason']+' / '+change['approval'])))+' |')
    lines += ['','其它所有原门槛与新增G1逐项：`'+json.dumps(checks['hard_gates'],ensure_ascii=False)+'`。G2目标是否达到：'+str(checks['G2_target_met'])+'。','']
    lines += ['**扩库入库判定：'+checks['status']+'。未通过项：`'+str(checks['failures'])+'`。技术构建成功不等于入库门禁通过。**','',
              '| 未通过的数值门槛 | 要求 | 实测 |','| --- | --- | --- |']
    failures = [
        ('lexical gold recall@3','>=0.1613',checks['after']['lexical']['gold']['recall']['recall_at_3']),
        ('lexical gold MRR','>=0.14516',checks['after']['lexical']['gold']['recall']['mrr']),
        ('G1 gold hit@3','>=22',checks['after']['prior_law']['gold']['recall']['hit_at_3']),
        ('G1 gold MRR','>=0.4157608695652173',checks['after']['prior_law']['gold']['recall']['mrr']),
        ('G1 independent MRR','>=0.8868686868686869',checks['after']['prior_law']['independent']['recall']['mrr'])]
    lines += ['| '+' | '.join(map(str,row))+' |' for row in failures]
    lines += ['','原冻结回归比较也未通过，详见after/lexical/gold.json的baseline.comparison。本轮不修改排序、词表或阈值，也不依据期望裁样来救分；保留未获准候选，不切换正式库。','']
    ref('checks.json')
    lines += ['## 11. pytest与number_gate','',
              'before：'+baseline['pytest_summary']+'。',
              'after：'+checks['pytest_summary']+'；`'+str(checks['pytest'])+'`。原tests目录全部未改，新增定向18项放本轮证据目录；after命令同时运行两者。',
              'number_gate：`'+str(checks['number_gate'])+'`。external_requests=0，provider_response_calls=0，actual_model=null，human_reviewed=0。',
              f"保护文件{scope['protected_unchanged']}/{scope['protected_count']}一致；另封存{scope['frozen_unchanged']}/{scope['frozen_count']}文件一致，目录集合也相同。",
              'pytest与长任务使用本机nohup后台执行、Windows逐进程峰值监控和外网审计。原始stdout与命令收据保留。','']
    ref('before/pytest/command.json'); ref('after/pytest/command.json'); ref('after/numbers/command.json'); ref('boundaries.json')
    lines += ['## 12. 独立集剩余缺口与原因','',
              'before缺失'+str(diagnostic['independent_missing']['before']['count'])+'条；after缺失'+str(diagnostic['independent_missing']['after']['count'])+'条。',
              '分类仅依据缓存版本元数据和名称对照，未联网核定法律效力；可能同实体但未有获准别名的，仅列为诊断线索，不补别名。','',
              '| 样本 | 法律标题 | 条号 | 离线证据分类 |','| --- | --- | --- | --- |']
    for missing in diagnostic['independent_missing']['after']['details']:
        lines.append('| '+' | '.join(str(missing[k]) for k in ('id','law_title','article_number','category'))+' |')
    ref('independent_missing_before.json'); ref('independent_missing_after.json')
    lines += ['## 13. 诚实披露与非评测集对照','',
              '**S4域规则是在观察到覆盖缺口后制定的；independent coverage提升只能说明语料补全度，不能说明泛化能力提升。**',
              'S1非评测对照取cases.jsonl正文紧邻法条引文；它参与过旧入库，只是sanity check，不是新的盲测。',
              '| 阶段 | 引文总数（排噪后） | 命中次数 | 次数coverage | 唯一对 | 命中唯一对 | 对coverage |',
              '| --- | --- | --- | --- | --- | --- | --- |']
    s1 = read(BASE/'S1_sanity.json')
    for stage in ('before','after'):
        v = s1[stage]
        lines.append('| '+' | '.join(map(str,(stage,v['eligible_reference_occurrences'],v['covered_occurrences'],v['occurrence_coverage'],v['unique_pairs'],v['covered_unique_pairs'],v['pair_coverage'])))+' |')
    lines += ['','完整的legacy标题覆盖及原三项门槛见diagnostics.json。',
              '本轮未更改规则、排序、检索参数、原评测集、标注、W28别名、既有证据或默认模式；没有联网、调用模型、重置历史账本、写正式库。',
              '未达：G1的gold hit@3、gold MRR、independent MRR未过；lexical gold recall@3、MRR与原冻结回归未过，故本轮扩库失败，候选not_admitted。覆盖目标达成不能替代排序门禁。',
              '其它差异：实算S4范围与entries预估不同；loose的38未复现；真实人工复核和模型方向质量仍pending。',
              '候选未激活；没有push，没有下一阶段。用户原有collector及W30未跟踪产物不纳入本轮提交。','']
    lines += ['旧S1原始canonicalizer与reference_targets均直接复用，前后同一口径；严格gate.legal_key口径的额外对照保留于diagnostics.json，二者不混作同一分母。','']
    ref('S1_sanity.json'); ref('diagnostics.json')
    (ROOT/'docs/reports/W34_report.md').write_text('\n'.join(lines),encoding='utf-8',newline='\n')
    print('report_written',gate.digest(ROOT/'docs/reports/W34_report.md'))
    return 0

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['boundaries','report'])
    a=p.parse_args()
    return boundaries() if a.action=='boundaries' else report()

if __name__=='__main__':
    raise SystemExit(main())
