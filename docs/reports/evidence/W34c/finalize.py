"""Archive W34c results without changing admission state or any metric floor."""
from pathlib import Path
from difflib import SequenceMatcher
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w34c_analysis as analysis

BASE = Path(__file__).resolve().parent
REPORT = ROOT/'docs/reports/W34c_report.md'


def read(path):
    return gate.json_file(path)


def git(*args):
    return subprocess.check_output(['git','-c','core.quotePath=false',*args],cwd=ROOT).decode('utf-8').strip()


def allowed(path):
    return (path in {'src/rag/domain_tier.py','src/rag/ranking.py','docs/reports/W34c_report.md'}
            or path.startswith('scripts/w34c_') and path.endswith('.py')
            or path.startswith('tests/test_w34c_') and path.endswith('.py')
            or path.startswith('docs/reports/evidence/W34c/') or path.startswith('docs/plans/w34c/'))


def boundaries():
    start = read(BASE/'start.json')
    after = {name:gate.digest(ROOT/name) for name in start['protected']}
    changed = [name for name,sha in start['protected'].items() if after[name]!=sha]
    frozen_changed = [name for name,sha in start['frozen'].items()
                      if not (ROOT/name).is_file() or gate.digest(ROOT/name)!=sha]
    unauthorized = [name for name in git('diff','--name-only',start['head']).splitlines() if not allowed(name)]
    initial_untracked = [line[3:] for line in start['status'] if line.startswith('?? ')]
    unauthorized += [name for name in git('ls-files','--others','--exclude-standard').splitlines()
                     if not allowed(name) and not any(name==old or old.endswith('/') and name.startswith(old) for old in initial_untracked)]
    additions = [p.relative_to(ROOT).as_posix() for folder in start['frozen_folders']
                 for p in (ROOT/folder).rglob('*') if p.is_file() and p.relative_to(ROOT).as_posix() not in start['frozen']]
    forbidden_additions = [name for name in additions if not allowed(name)]
    old = subprocess.check_output(['git','show',start['head']+':src/rag/ranking.py'],cwd=ROOT).decode('utf-8').splitlines()
    new = (ROOT/'src/rag/ranking.py').read_text(encoding='utf-8').splitlines()
    opcodes = SequenceMatcher(None,old,new,autojunk=False).get_opcodes()
    additive = all(op[0] in ('equal','insert') for op in opcodes)
    authorized = [{'path':name,'before':start['protected'][name],'after':after[name],
                   'owner_approved_exception':'W34c §0.7 additive key/trace only'} for name in changed if name=='src/rag/ranking.py']
    row = {'protected_count':len(after),'protected_unchanged':len(after)-len(changed),
           'protected_before':start['protected'],'protected_after':after,'protected_original_W33':start['protected_original_W33'],
           'authorized_modified':authorized,'inherited_authorized_modified':start['inherited_authorized_modified'],
           'frozen_existing_files':len(start['frozen']),'frozen_changed':frozen_changed,
           'unauthorized_paths':unauthorized,'forbidden_additions':forbidden_additions,
           'ranking_lines_removed_or_replaced':sum(op[0] not in ('equal','insert') for op in opcodes),
           'ranking_lines_added':sum(op[4]-op[3] for op in opcodes if op[0]=='insert'),
           'domain_tier_before':start['frozen']['src/rag/domain_tier.py'],
           'domain_tier_after':gate.digest(ROOT/'src/rag/domain_tier.py'),
           'instruction_unchanged':gate.digest(ROOT/'docs/plans/毕设-W34c-Codex-开工指令-2026-11-16.md')==start['instruction_sha256'],
           'passed':not unauthorized and not forbidden_additions and additive
                    and gate.digest(ROOT/'docs/plans/毕设-W34c-Codex-开工指令-2026-11-16.md')==start['instruction_sha256']
                    and set(changed)<={'src/rag/ranking.py'}
                    and set(frozen_changed)<={'src/rag/domain_tier.py','src/rag/ranking.py'}}
    gate.atomic_json(BASE/'boundaries.json',row)
    return row


def resources():
    peaks,executions = [],[]
    for path in sorted(BASE.rglob('command.json')):
        row = read(path)
        executions.append({'path':path.relative_to(ROOT).as_posix(),'accepted':row['accepted'],'exit_code':row['exit_code'],
                           'seconds':row['seconds'],'memory_stop':row['memory_stop'],
                           'blocked_external_attempts':row['blocked_external_attempts']})
        peaks += [{**p,'source':path.relative_to(ROOT).as_posix()} for p in row['process_lifetime_peaks']]
    indexes = []
    for root in (ROOT/'.runtime/w29/narrow-20261111-r5/indexes',ROOT/'.runtime/w34/narrow-20261114-v1/indexes'):
        for directory in sorted(root.iterdir()):
            if directory.is_dir() and (directory/'manifest.json').is_file():
                manifest = read(directory/'manifest.json')
                indexes.append({'path':directory.relative_to(ROOT).as_posix(),'indexed_count':manifest['indexed_count'],
                                'bytes':sum(p.stat().st_size for p in directory.rglob('*') if p.is_file()),
                                'fingerprint':manifest['fingerprint']})
    largest = max(peaks,key=lambda p:p['peak_working_set_bytes'])
    interrupted = read(BASE/'interruption.json')['jobs'] if (BASE/'interruption.json').exists() else []
    row = {'peak':largest,'max_commit_separately':max(p['peak_commit_bytes'] for p in peaks),
           'method':'Windows per-process lifetime OS peaks; sampled descendants; not summed across processes',
           'peak_scope':'jobs with completed execution receipts; lost processes have no final OS peak receipt',
           'interrupted_jobs_without_final_peaks':interrupted,
           'working_set_limit_bytes':1_300_000_000,'passed':largest['peak_working_set_bytes']<=1_300_000_000,
           'indexes':indexes,'executions':executions,'new_index_builds':0,'formal_writes':0}
    gate.atomic_json(BASE/'resources.json',row)
    return row


def numbers(phase):
    row = read(BASE/f'{phase}/numbers/stdout.log')
    return {'total':row['matches']+row['mismatches']+row['withdrawn_count'],
            'matches':row['matches'],'mismatches':row['mismatches'],'withdrawn':row['withdrawn_count']}


def frozen_evaluations():
    start = read(BASE/'start.json')
    result = []
    for path in (gate.EVIDENCE/'gold.json',analysis.bench.FREEZE):
        name = path.relative_to(ROOT).as_posix()
        before,after = start['frozen'][name],gate.digest(path)
        result.append({'path':name,'before':before,'after':after,'unchanged':before==after})
    if not all(row['unchanged'] for row in result):
        raise ValueError('evaluation freeze changed')
    return result


def main():
    batch = analysis.completion()
    if not batch['all_completed']:
        raise ValueError('complete the full measurement matrix first')
    comparisons = read(BASE/'comparisons.json')
    coverage = read(BASE/'coverage.json')
    bounds, memory = boundaries(),resources()
    gates = {}
    for name,key,hit,mrr in (('G1','gold/prior_law',22,.4157608695652173),
                             ('G2','independent/prior_law',62,.8868686868686869),
                             ('G3','test/prior_law',714,.3563279903705437),
                             ('G4','dev/prior_law',350,.3467165828972139)):
        values = comparisons[key]['v2']
        current,baseline = values['after'],values['before']
        gates[name] = {'observed':current,'fresh_r5':baseline,'fresh_v1':comparisons[key]['v1']['after'],
                       'literal_threshold':{'hit_at_3':hit,'mrr':mrr},
                       'literal_passed':current['hit_at_3']>=hit and current['mrr']>=mrr,
                       'fresh_r5_passed':current['hit_at_3']>=baseline['hit_at_3'] and current['mrr']>=baseline['mrr']}
        gates[name]['passed'] = gates[name]['literal_passed'] and gates[name]['fresh_r5_passed']
    matrix = coverage['coverage_matrix']
    gates['G5'] = {'passed':matrix['w34/extra']['gold']['expected_articles_in_corpus']>=46
                            and matrix['w34/extra']['independent']['expected_articles_in_corpus']>=88}
    residual = read(BASE/'residuals.json')['details']
    qualified = [r for r in residual if r['unnamed_new_leading_records']]
    gates['G6'] = {'all_8_not_worse':all(r['not_worse_than_r5'] for r in residual),
                   'qualified_unnamed_same_family_cases':len(qualified),
                   'qualified_subset_not_worse':all(r['not_worse_than_r5'] for r in qualified) if qualified else None}
    rollback = read(BASE/'rollback.json')
    gates['G7'] = {'passed':all(r['metrics_identical'] and r['candidate_id_order_identical'] for r in rollback.values()),
                   'datasets':rollback}
    frozen = []
    for mode in ('lexical','prior','prior_law'):
        for corpus in ('r5','w34'):
            for version in ('v1','v2'):
                row = read(analysis.folder(corpus,version,'internal',mode)/'checks.json')
                frozen.append({'corpus':corpus,'version':version,'mode':mode,
                               'gold':row['gold']['frozen_gate_exit_code'],
                               'independent':row['independent']['frozen_gate_exit_code']})
    before = read(BASE/'before/pytest/command.json')
    final_path = BASE/'after/pytest-io-retry1/command.json'
    if not final_path.exists():
        raise ValueError('run the final full suite including accounting tests and the progress I/O fix')
    after = read(final_path)
    audit,static = read(BASE/'decision_audit.json'),read(BASE/'static_decision_audit.json')
    checks = {'gates':gates,'ranking_evaluation_passed':all(gates[n]['passed'] for n in ('G1','G2','G3','G4')),
              'status':'not_admitted','activated':False,'formal_writes':0,'new_index_builds':0,
              'protected_passed':bounds['passed'],'memory_passed':memory['passed'],
              'pytest_before':before['pytest'],'pytest_after':after['pytest'],
              'pytest_summaries':[before['pytest_summary'],after['pytest_summary']],
              'pytest_literal_floor_passed':after['accepted'] and after['pytest']['passed']>=1308 and after['pytest']['subtests']>=268,
              'pytest_actual_baseline_not_reduced':after['pytest']['passed']>=before['pytest']['passed']
                                                   and after['pytest']['subtests']>=before['pytest']['subtests'],
              'number_gate_before':numbers('before'),'number_gate_after':numbers('after'),
              'frozen_gate_receipts':frozen,
              'prior_law_frozen_gate_exit_code':max(r[k] for r in frozen if r['mode']=='prior_law' for k in ('gold','independent')),
              'all_modes_frozen_gate_max':max(r[k] for r in frozen for k in ('gold','independent')),
              'evaluation_frozen_sha256':frozen_evaluations(),
              'fixed_judged_pairs_unchanged':all(row['v2']['before']['judged_pairs']==row['v2']['after']['judged_pairs']
                                                for row in comparisons.values()),
              'blocked_external_attempts':sum(row['blocked_external_attempts'] for row in memory['executions']),
              'decision_expected_file_reads':audit['evaluation_expectation_file_reads'],
              'decision_expected_list_references':static['evaluation_expected_list_reference_count'],
              'batch_sources_unchanged':all(gate.digest(ROOT/p)==sha for p,sha in batch['source_sha256'].items()),
              'external_requests':0,'provider_response_calls':0,'actual_model':None,'network_access':False,
              'baseline_head':read(BASE/'start.json')['head'],'archive_preparation_head':git('rev-parse','HEAD'),
              'push_performed':False,'next_stage_started':False}
    gate.atomic_json(BASE/'checks.json',checks)
    report(checks,bounds,memory)
    print(json.dumps({'status':checks['status'],'hard_gates':{n:gates[n]['passed'] for n in ('G1','G2','G3','G4')},
                      'boundaries':bounds['passed'],'memory':memory['passed']},ensure_ascii=False))


def hits(row):
    return '/'.join(str(row[f'hit_at_{k}']) for k in (1,3,5,10))


def report(checks,bounds,memory):
    comp = read(BASE/'comparisons.json')
    stats = read(BASE/'exemption_statistics.json')
    total = read(BASE/'exemption_global.json')
    coverage = read(BASE/'coverage.json')
    multiple = read(BASE/'multiple_diagnostic.json')
    residual = read(BASE/'residuals.json')['details']
    inventory = read(BASE/'tightened_inventory.json')
    history = read(BASE/'recovery_history.json')
    batch = analysis.completion()
    lines = ['# W34c 报告：条文级豁免收紧与同分母复核','',
             '## 1. 结论与 G1—G4','',
             'v2豁免粒度已真正收紧，但不把豁免数量下降等同于位次恢复；硬门禁失败项保留，候选未准入、未激活。','',
             '| 门禁 | 固定分母 | 本轮r5实跑 hit@3 / MRR | v1鲜跑 | v2鲜跑 | 通过 |',
             '|---|---:|---|---|---|---|']
    for name in ('G1','G2','G3','G4'):
        row = checks['gates'][name]
        a,b,c = row['fresh_r5'],row['fresh_v1'],row['observed']
        lines.append(f"| {name} | {a['judged_pairs']} | {a['hit_at_3']} / {a['mrr']:.16f} | {b['hit_at_3']} / {b['mrr']:.16f} | {c['hit_at_3']} / {c['mrr']:.16f} | {row['passed']} |")
    lines += ['', 'r5与扩库的v1/v2、test/dev×三模式全部重新检索，共24组CCL；内部gold/独立集还有12组（含完整原型）。不以旧W34b收据替代本轮基线。固定分母使用本轮r5/v1可用的case id＋期望序号；保留重复行权重，不把新增覆盖混入旧对召回。','',
              '任务书的残余成因预期与原始查询信号并不完全相符：4个CCL残余中3个只有法名，没有可解析条号；另1个明确点名前移的新条文第三十九条。按D3/D1必须继续豁免，不从law_reference答案补条号。完整信号见residual_query_signals.json。','',
              '## 2. 豁免集合大小','',
              '豁免随查询变化，不能伪装成一份固定全库名单。以下分开给原始查询行加权的“查询×新记录”次数和跨查询唯一ID并集；gold多期望的一次查询只算一次，重复case行保留权重，自检索probe排除。','',
              f"四集合prior_law合计：加权次数 {total['weighted_query_record_exemptions_v1']} → {total['weighted_query_record_exemptions_v2']}，减少 {total['weighted_reduction']}；唯一新ID并集 {total['unique_exempt_new_records_v1']} → {total['unique_exempt_new_records_v2']}，减少 {total['unique_union_reduction']}。",'',
              '| 集合/模式 | 加权v1 | 加权v2 | 减少 | 唯一ID并集v1/v2 | 至少一查询被收紧的唯一ID |',
              '|---|---:|---:|---:|---|---:|']
    for key,row in stats.items():
        lines.append(f"| {key} | {row['weighted_query_record_exemptions_v1']} | {row['weighted_query_record_exemptions_v2']} | {row['weighted_reduction']} | {row['union_exempt_new_records_v1']}/{row['union_exempt_new_records_v2']} | {row['union_records_tightened_in_at_least_one_query']} |")
    lines += ['', '同一记录可能在甲查询被降级、在乙查询仍豁免，因此“至少一次收紧ID数”不必等于两个并集大小之差。缺失观察的查询SHA也显式记录在exemption_statistics.json，不把缺测当成0。','',
              '## 3. 因收紧而降级的新记录逐条清单','',
              f"[完整逐条清单](evidence/W34c/tightened_with_returned_ranks.jsonl)：{inventory['query_record_rows']} 条查询×新记录观察。每条包含真实law_title、article_number、record_id、family_article_named、v1/v2完整排序键位置，以及各原始case中实际top10返回名次。",'',
              '[逐条可读表](evidence/W34c/tightened_records.md)将每个case的法名、条号、点名标志、完整键位置和实际返回名次完整展开；机器原件仍为上面的JSONL。','',
              '完整排序键位置发生在相似度/字符重叠门槛之前，不是过滤后的名次；returned_rank=None表示没进返回top10或被门槛排除，不伪造具体第11名。原始query_effects.jsonl、tightened_records.jsonl连同probe观察均保留；主清单不把仅probe观察混成评测case。','',
              '## 4. 8条残余反例逐条','',
              '| 集合/id | r5鲜跑 | W34b归档 | v1鲜跑 | v2鲜跑 | 成因 |',
              '|---|---:|---:|---:|---:|---|']
    for row in residual:
        lines.append(f"| {row['dataset']} / {row['id']} | {row['r5_before']} | {row['W34b_after_archived']} | {row['v1_fresh']} | {row['W34c_after']} | {row['cause']} |")
    lines += ['', f"G6完整8条不差于r5={checks['gates']['G6']['all_8_not_worse']}；实际满足‘该family已点具体条、却被同法其他未点名新条文挤位’的残余数={checks['gates']['G6']['qualified_unnamed_same_family_cases']}。没有符合条件的子集时记为不适用，不伪装成修复成功。task表中‘全都只差1位’也不符合test一对3→9的原始记录。",'',
              '## 5. multiple回退诊断与是否修改','',
              '| 集合 | 固定旧对 | 固定case行 | 单family→multiple查询行/唯一SHA | 关联变位v1/v2 | v2最大可观测差 | 与收紧重叠查询行 | 唯一更强条号family |',
              '|---|---:|---:|---|---|---:|---:|---:|']
    for key,row in multiple['datasets'].items():
        lines.append(f"| {key} | {row['fixed_pairs']} | {row['fixed_case_rows']} | {row['single_to_multiple_case_rows']}/{row['single_to_multiple_unique_query_sha']} | {row['associated_changed_pairs_v1']}/{row['associated_changed_pairs_v2']} | {row['max_absolute_observed_delta_v2']} | {row['overlap_tightening_case_rows']} | {row['unique_stronger_article_family_case_rows']} |")
    lines += ['', '未改法名识别或选择逻辑。独立集3个转multiple查询都同时有两个family的具体条号，不能依期望挑选优先family。这里只报告关联与逐对位次，不冒称完成单变量因果隔离。按§3.3风险退路仅交诊断，建议下一轮单独处理；相关判断在selection_decision.md。law_names.py、LAW_PRIORITY_PARAMETERS及ranking.py原字节不变。','',
              '## 6. 旧对名次变化统计','',
              '| 集合/模式 | 固定分母 | r5→v1变位 | r5→v2变位 | v2最大可观测绝对差 | v2掉出top3 | 双方均没返回 |',
              '|---|---:|---:|---:|---:|---:|---:|']
    for key,row in comp.items():
        a,b = row['v1']['rank_changes'],row['v2']['rank_changes']
        lines.append(f"| {key} | {b['fixed_pairs']} | {a['changed_observed_pairs']} | {b['changed_observed_pairs']} | {b['max_absolute_delta_both_observed']} | {b['top3_losses']} | {b['both_outside_observation']} |")
    lines += ['', '全部逐对结果及删失下界见comparisons.json。双方都未返回时，实际全局名次未知；未据此宣布所有名次完全不变。','',
              '内部两集合的完整同分母召回：hit依次为@1/@3/@5/@10；三列均固定为本轮r5可用旧对。','',
              '| 集合/模式 | 固定分母 | r5 hit / MRR / prod@3 | 扩库v1 hit / MRR / prod@3 | 扩库v2 hit / MRR / prod@3 |',
              '|---|---:|---|---|---|']
    for dataset in ('gold','independent'):
        for mode in ('lexical','prior','prior_law'):
            row = comp[dataset+'/'+mode]
            values = [row['v1']['before'],row['v1']['after'],row['v2']['after']]
            cells = [f"{hits(value)} / {value['mrr']:.16f} / {value['production_hit_at_3']}" for value in values]
            lines.append(f"| {dataset}/{mode} | {values[0]['judged_pairs']} | " + ' | '.join(cells) + ' |')
    lines += ['',
              '降级与本轮收紧的恢复量（prior_law、同一批旧对）：','',
              '| 集合 | 未降级历史top3损失 | v1鲜跑剩余 | v2鲜跑剩余 | W34b降级补回 | 本轮收紧再补回 |',
              '|---|---:|---:|---:|---:|---:|']
    for dataset,row in history.items():
        lines.append(f"| {dataset} | {row['without_demotion_archived']['top3_losses']} | {row['v1_fresh']['top3_losses']} | {row['v2_fresh']['top3_losses']} | {row['top3_losses_recovered_by_v1']} | {row['top3_losses_recovered_this_round']} |")
    lines += ['', '未降级列由W34b/W35只读原始检索归档重新汇总，不冒称本轮再跑第三种排序；本轮v1/v2及r5分母均鲜跑。逐对历史参照与SHA见recovery_history.json。','',
              '## 7. 新增覆盖对位置与MRR','',
              '| 集合/模式 | 新增覆盖 | 1—3 | 4—10 | >10/未返回 | 新增对MRR |',
              '|---|---:|---:|---:|---:|---:|']
    for key,row in comp.items():
        new = row['v2']['newly_covered']
        new_mrr = new['recall']['mrr'] if new['count'] else '—（无新增对）'
        lines.append(f"| {key} | {new['count']} | {new['bins']['1_3']} | {new['bins']['4_10']} | {new['bins']['outside_top10_or_gate']} | {new_mrr} |")
    lines += ['', '覆盖指语料中存在，不等于已被正确召回，更不等于合同法律适用性已获人工验证。','',
              '## 8. 两套覆盖率与单独归一效果','', '| 语料/别名 | gold | 独立集 |','|---|---:|---:|']
    for key,row in coverage['coverage_matrix'].items():
        lines.append(f"| {key} | {row['gold']['expected_articles_in_corpus']}/{row['gold']['expected_articles_total']} | {row['independent']['expected_articles_in_corpus']}/{row['independent']['expected_articles_total']} |")
    lines += ['', '书名号归一单独在旧语料上不产生覆盖增益。直接只读使用W34b的60变体附加表，未改别名、域规则、语料或入库状态。','',
              '## 9. CCL-DRR十二组同分母完整对照','',
              'before=v1本轮实跑，after=v2本轮实跑；每行hit依次@1/@3/@5/@10，test固定1833、dev固定919。表中的r5两版本也分别真正检索，并未复制一份结果。','',
              '| 语料 | split/模式 | before hit | after hit | before MRR | after MRR | prod@3 before/after |',
              '|---|---|---|---|---:|---:|---|']
    for corpus in ('r5','w34'):
        for dataset in ('test','dev'):
            for mode in ('lexical','prior','prior_law'):
                row = comp[dataset+'/'+mode]
                a = row['v1']['before' if corpus=='r5' else 'after']
                b = row['r5_v2' if corpus=='r5' else 'v2']['after']
                lines.append(f"| {corpus} | {dataset}/{mode} | {hits(a)} | {hits(b)} | {a['mrr']:.16f} | {b['mrr']:.16f} | {a['production_hit_at_3']}/{b['production_hit_at_3']} |")
    lines += ['', 'lexical直接绕过ranking.py，未接入该独立降级键，保持控制组；其原生候选复跑变化不归功于v2，不修改其检索参数来消除波动。prior/prior_law为真正生效的后端。','',
              '## 10. 峰值工作集、语料和索引规模','',
              f"完整退出收据中的最大工作集 {memory['peak']['peak_working_set_bytes']:,} B，来源 {memory['peak']['source']}，≤1.3GB={memory['passed']}。峰值提交量另记 {memory['max_commit_separately']:,} B；不同进程生命周期峰值不相加。中断进程无最终OS峰值收据，不能把该最大值宣称为这些进程的完整测量。",'',
              '| 语料 | 行数/标题数 | SHA256 |','|---|---|---|']
    for corpus in ('r5','w34'):
        row = coverage['coverage_matrix'][corpus+'/default']['corpus']
        lines.append(f"| {corpus} | {row['article_entries']}/{row['law_titles']} | {row['sha256']} |")
    lines += ['']+[f"- {row['path']}：{row['indexed_count']}条，{row['bytes']:,} B。" for row in memory['indexes']]
    lines += ['', f"计划后台作业{len(batch['completed'])}组全部完成，另含完整原型；可确证执行时长下界{batch['elapsed_seconds']}秒，计时范围：{batch['elapsed_scope']}；批次槽数{batch['max_parallel_jobs']}。nohup原始日志、进程峰值与命令全部归档。既有画像batch仍64，prior_law分片仍20000；仅复用现有索引的隔离副本，未重建、未激活，formal_writes=0。",'',
              '首次矩阵的扩库v1/test/prior在替换进度JSON时出现WinError 5，原失败收据与batch_status.json保留；共享读取探针也未通过。最终仅将本轮进度发布改成追加JSONL，journal_probe.json通过；resume_plan.json校验查询和评分源码不变，复用10组成功结果，将失败组改在新目录重跑。有效完成收据为completion_status.json，run_overrides.json记录重跑路径；不覆盖旧失败，不把遥测修复当作排序改进。完整报错见原job日志与tooling_notes.md。', '',
              '随后工具会话重置后发现3个测量进程、第一次续跑监督进程和pytest-io进程均已不存在，且没有退出收据。interruption.json逐PID保留OpenProcess=87的检查，退出码记null，不猜测终止原因。第二次续跑复用11组完整结果，在retry2新目录重跑中断测量；pytest在pytest-io-retry1重新完整执行。旧日志保留，未把中断的78%进度算作通过。', '',
              '## 11. 剩余缺口与原因','',
              '仅按本机缓存元数据分类，未联网核定法律效力，不用缺口清单反推豁免或新增规则。','',
              '| 集合 | id/期望序号 | 法名与条号 | 类别 |','|---|---|---|---|']
    for dataset, row in coverage['remaining_gaps'].items():
        for item in row['details']:
            lines.append(f"| {dataset} | {item['id']}/{item['expectation_ordinal']} | {item['law_title']} {item['article_number']} | {item['category']} |")
    gaps = read(BASE/'ccl_remaining_gaps.json')
    lines += ['', 'CCL完整逐条缺口见ccl_remaining_gaps.json：']
    for dataset,row in gaps['split'].items():
        lines.append(f"- {dataset}：{row['count']}条；{json.dumps(row['categories'],ensure_ascii=False)}。")
    lines += ['', '## 12. 泄漏审计与外部调用','',
              f"决策源码期望清单引用={checks['decision_expected_list_references']}，决策构造/版本执行读取期望文件={checks['decision_expected_file_reads']}。评测与诊断读取答案仅用于固定分母及指标，不导入决策模块；观察器接收不可变数据，返回值不用于排序。",'',
              'external_requests=0，provider_response_calls=0，actual_model=null。所有后台作业阻断非本机连接；未联网、未调用模型、未安装依赖。脚本输出和报错原件保留，审计范围不伪装成“全仓库没有任何评测字段”。','',
              '## 13. 240份受保护文件与例外','',
              f"以W33的240个路径为清单、以W34b批准后的SHA为开工状态，逐个核对：{bounds['protected_unchanged']}/240不变。本轮authorized_modified={json.dumps(bounds['authorized_modified'],ensure_ascii=False)}。ranking.py新增{bounds['ranking_lines_added']}行、删除/替换{bounds['ranking_lines_removed_or_replaced']}行。",'',
              'W34b的历史唯一例外被保留，不伪装成本轮新增批准：']
    for row in bounds['inherited_authorized_modified']:
        lines += [f"- {row['path']}：历史before `{row['before']}` → 开工及本轮after `{row['after']}`。"]
    lines += ['',f"主改动domain_tier.py（不在该240份中）的SHA：`{bounds['domain_tier_before']}` → `{bounds['domain_tier_after']}`。{bounds['frozen_existing_files']}个起点快照除授权主模块外保持原字节；原始W34/W34b/W35收据、评测、规则、索引与法名库未改。详见boundaries.json。",'',
              '## 14. 验证、提交与停止边界','',
              f"- pytest before：{checks['pytest_summaries'][0]}；{json.dumps(checks['pytest_before'],ensure_ascii=False)}。",
              f"- pytest after：{checks['pytest_summaries'][1]}；{json.dumps(checks['pytest_after'],ensure_ascii=False)}。",
              '- 两次完整范围均为 tests 与 docs/reports/evidence/W34/verification.py；没有缩小范围迁就通过。',
              f"- number_gate before/after：{json.dumps(checks['number_gate_before'],ensure_ascii=False)} / {json.dumps(checks['number_gate_after'],ensure_ascii=False)}。",
              f"- 主模式prior_law frozen_gate_exit_code={checks['prior_law_frozen_gate_exit_code']}；全模式最大值={checks['all_modes_frozen_gate_max']}，逐份控制组非零收据保留，阈值未改。",
              '- 扩库lexical的v1/v2两组均为gold=1、independent=1，其余内部组合为0；不把控制组报红写成全模式门禁通过。',
              f"- 全12个集合/模式的固定judged_pairs前后相同={checks['fixed_judged_pairs_unchanged']}；新增覆盖对另列，不扩充旧对分母。",
              f"- G7 v1回退复现={checks['gates']['G7']['passed']}，四集合指标及候选ID顺序对照见rollback.json。",'',
              f"坐标纠错：开工HEAD为{read(BASE/'start.json')['head']}；旧W34b_report.md实际{(ROOT/'docs/reports/W34b_report.md').stat().st_size}字节、{(ROOT/'docs/reports/W34b_report.md').read_text(encoding='utf-8').count(chr(10)+'## ')}节，并非参考表的12875字节/7节。",'',
              '差异表：','', '| 编号 | 实跑与处置 |','|---|---|',
              '| D1 | 有具体family/article时仅该条豁免，真实观察留痕。 |',
              '| D2 | 同法其他新条降级；精确文本不能绕过该具体点名限制，既有阈值未改。 |',
              '| D3 | 仅法名无可解析条号时仍全family豁免，3个CCL残余正属于此情况。 |',
              '| D4 | 新脚本默认显式v2；旧API默认v1兼容既有断言，可显式切回v1。 |',
              '| D5 | 逐查询次数、带权次数与唯一ID并集分别见第2节，未混淆口径。 |',
              '| D6 | 8例逐条见第4节；task“全差1”不实，含3→9；按真实查询信号判断收紧是否适用。 |',
              '| D7 | 全固定分母的multiple数量/关联位次/收紧重叠见第5节，不猜唯一family。 |',
              '| D8 | gold门禁和实测见第1节，未放宽。 |',
              '| D9 | 独立集按真实r5 66对比较，不用旧38阈值。 |',
              '| D10 | CCL按本轮r5鲜跑固定分母，完整前后12行见第9节。 |',
              '| D11 | 覆盖四格鲜跑见第8节，不以排序数字代替覆盖。 |',
              '| D12 | ranking.py本轮优先完全不动；历史owner例外及全部哈希明确留痕。 |','',
              '诚实披露：扩库换覆盖、代价是同分母位次；W34b降级及本轮收紧补回/残余数量见第6节，未把豁免数减少当成召回提高。书名号归一单独在旧语料上不产生覆盖增益。','',
              '最可能出问题的地方：指标要求恢复旧对绝对位次，但D3仍允许仅法名时的所有新增条文竞争，且明确点名的新条文必须豁免；不能用评测答案替查询补信号。法名选择存在多个同等明确条号时，同样不能凭期望猜优先法。','']
    lines += ['评测冻结文件SHA（before与after逐字一致）：','']
    for row in checks['evaluation_frozen_sha256']:
        lines.append(f"- {row['path']}：`{row['before']}` → `{row['after']}`；unchanged={row['unchanged']}。")
    lines += ['',f"所有完整执行收据中的blocked_external_attempts合计={checks['blocked_external_attempts']}。",'']
    if (BASE/'commits.json').exists():
        for row in read(BASE/'commits.json')['commits']:
            lines.append(f"- `{row['hash']}`：{row['subject']}。")
    lines += ['- 本报告与完整原始收据另作归档提交，最终哈希在回报提供，避免自引用。','',
              '未 push，未开始下一阶段。候选仍status=not_admitted、activated=false、formal_writes=0。','']
    REPORT.write_text('\n'.join(lines),encoding='utf-8',newline='\n')


if __name__ == '__main__':
    main()
