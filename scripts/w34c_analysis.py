"""Post-measurement accounting; never imported by retrieval decisions."""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w31_ranking_bench as bench
from scripts import w35_ccl_bench as public
from scripts.w30_independent_eval import load_frozen
from scripts.w34b_metrics import compare, pairs, fixed_keys
from src.rag.domain_tier import DomainTier
from src.rag.law_names import LiteralLawNames
from src.rag.article_priority import literal_article_references

BASE = ROOT/'docs/reports/evidence/W34c'


def completion():
    path = BASE/'completion_status.json'
    return gate.json_file(path if path.exists() else BASE/'batch_status.json')


def folder(corpus, version, dataset, mode):
    overrides_path = BASE/'run_overrides.json'
    overrides = gate.json_file(overrides_path) if overrides_path.exists() else {}
    label = f'{corpus}/{version}/{dataset}/{mode}'
    if label in overrides:
        selected = (ROOT/overrides[label]).resolve()
        if not selected.is_relative_to(BASE):
            raise ValueError('override outside W34c evidence')
        return selected
    if (corpus, version, dataset, mode) == ('w34', 'v2', 'internal', 'prior_law'):
        return BASE/'prototype/internal'
    return BASE/f'runs/{corpus}/{version}/{dataset}/{mode}'


def receipt(corpus, version, dataset, mode):
    internal = dataset in ('gold', 'independent')
    return gate.json_file(folder(corpus, version, 'internal' if internal else dataset, mode) /
                          (dataset+'.json' if internal else 'checks.json'))


def query_maps():
    gold = gate.validated_gold(gate.EVIDENCE/'gold.json')
    materialized, _, _ = gate.materialize_gold(gold, ROOT/'data/processed/cases.jsonl')
    _, independent = load_frozen(bench.FREEZE)
    result = {'gold':materialized, 'independent':{r['id']:r['query'] for r in independent}}
    for split in ('test', 'dev'):
        result[split] = {r['id']:r['query'] for r in public.prepare_rows(gate.json_file(public.DATA/(split+'.json')), split, 0)}
    return result


def effects(path):
    source = path/'query_effects.jsonl'
    return {row['query_sha256']:row for _, row in gate.jsonl(source)} if source.exists() else {}


def multiple_diagnostic(datasets, queries, policy, preview=False):
    old_names = LiteralLawNames({policy.records[ident][0] for ident in policy.baseline_ids})
    result = {}
    for dataset in datasets:
        if preview:
            old = gate.json_file(BASE/f'before/r5/{dataset}.json')
            v1 = gate.json_file(BASE/f'before/w34/{dataset}.json')
            v2 = gate.json_file(BASE/f'prototype/internal/{dataset}.json')
        else:
            old, v1, v2 = [receipt(c, v, dataset, 'prior_law') for c,v in (('r5','v1'),('w34','v1'),('w34','v2'))]
        mappings = [pairs(row) for row in (old,v1,v2)]
        keys = fixed_keys(old)
        by_case = defaultdict(list)
        for key in keys:
            by_case[key[0]].append(key)
        observations = effects(folder('w34','v2','internal' if dataset in ('gold','independent') else dataset,'prior_law'))
        details = []
        for case_id, case_keys in by_case.items():
            query = queries[dataset][case_id]
            before, after = old_names.extract(query), policy.names.extract(query)
            if before['selected_family'] is None or after['fallback'] != 'multiple':
                continue
            refs = literal_article_references(query, policy.names)
            explicit = sorted({r['family'] for r in refs})
            positions = [{'expectation_ordinal':key[1], 'r5':mappings[0][key]['hit_position'],
                          'v1':mappings[1][key]['hit_position'], 'v2':mappings[2][key]['hit_position']}
                         for key in case_keys]
            for position in positions:
                for version in ('v1','v2'):
                    position['delta_'+version] = (position[version]-position['r5']
                        if position[version] is not None and position['r5'] is not None else None)
            digest = gate.text_digest(query)
            details.append({'id':case_id, 'query_sha256':digest, 'before_law_audit':before, 'after_law_audit':after,
                            'literal_articles':refs, 'article_named_families':explicit,
                            'unique_stronger_article_family':explicit[0] if len(explicit)==1 else None,
                            'positions':positions, 'overlap_tightened_records':observations.get(digest,{}).get('tightened_count',0)})
        result[dataset] = {
            'fixed_pairs':len(keys), 'fixed_case_rows':len(by_case), 'single_to_multiple_case_rows':len(details),
            'single_to_multiple_unique_query_sha':len({r['query_sha256'] for r in details}),
            'associated_changed_pairs_v1':sum(p['r5'] != p['v1'] for r in details for p in r['positions']),
            'associated_changed_pairs_v2':sum(p['r5'] != p['v2'] for r in details for p in r['positions']),
            'associated_worsened_pairs_v2':sum(p['r5'] is not None and (p['v2'] is None or p['v2']>p['r5'])
                                              for r in details for p in r['positions']),
            'max_absolute_observed_delta_v2':max((abs(p['delta_v2']) for r in details for p in r['positions']
                                                 if p['delta_v2'] is not None),default=0),
            'overlap_tightening_case_rows':sum(r['overlap_tightened_records']>0 for r in details),
            'unique_stronger_article_family_case_rows':sum(r['unique_stronger_article_family'] is not None for r in details),
            'details':details,
            'causal_effect_isolated':False,
            'qualification':'observed overlap and position association, not a single-variable causal estimate',
        }
    return {'datasets':result, 'selection_logic_changed':False,
            'decision':'diagnosis only; equally explicit article references do not identify a unique preferred family',
            'followup':'建议下一轮单独处理', 'external_requests':0,'provider_response_calls':0}


def exemption_statistics(path, cases, queries):
    observed = effects(path)
    frequencies = Counter(gate.text_digest(queries[case['id']]) for case in cases
                          if any(row['status'] != 'not_in_corpus' for row in case['expected']))
    counts = [0,0]
    unions = [set(),set()]
    tightened = set()
    omitted = []
    for sha, weight in frequencies.items():
        effect = observed.get(sha)
        if effect is None:
            omitted.append(sha)
            continue
        for i, version in enumerate(('v1','v2')):
            counts[i] += weight*effect['exempt_'+version]
            unions[i].update(effect['exempt_ids_'+version])
        tightened.update(set(effect['exempt_ids_v1'])-set(effect['exempt_ids_v2']))
    return {'retrieved_case_row_weight':sum(frequencies.values()), 'unique_query_sha':len(frequencies),
            'weighted_query_record_exemptions_v1':counts[0], 'weighted_query_record_exemptions_v2':counts[1],
            'weighted_reduction':counts[0]-counts[1], 'union_exempt_new_records_v1':len(unions[0]),
            'union_exempt_new_records_v2':len(unions[1]), 'union_difference':len(unions[0])-len(unions[1]),
            'union_records_tightened_in_at_least_one_query':len(tightened),
            'queries_without_hook_observation':omitted,
            'weight_policy':'original case rows including duplicate clauses; multiple targets in one gold case are one retrieval query; probes excluded'}


def tightened_with_returned_ranks(queries):
    target = BASE/'tightened_with_returned_ranks.jsonl'
    count = 0
    with target.open('w',encoding='utf-8',newline='\n') as stream:
        for mode in ('prior','prior_law'):
            for group, datasets in (('internal',('gold','independent')),('test',('test',)),('dev',('dev',))):
                path = folder('w34','v2',group,mode)
                contexts = defaultdict(list)
                for dataset in datasets:
                    left,right = [receipt('w34',v,dataset,mode) for v in ('v1','v2')]
                    old = {row['id']:row for row in left['cases']}
                    for case in right['cases']:
                        sha = gate.text_digest(queries[dataset][case['id']])
                        contexts[sha].append((dataset,old[case['id']],case))
                for _, row in gate.jsonl(path/'tightened_records.jsonl'):
                    returned = []
                    for dataset, left, right in contexts.get(row['query_sha256'],()):
                        ranks = [next((i for i,c in enumerate(case['returned'],1) if c['record_id']==row['record_id']),None)
                                 for case in (left,right)]
                        returned.append({'dataset':dataset,'case_id':left['id'],'returned_rank_v1':ranks[0],
                                         'returned_rank_v2':ranks[1],
                                         'observed_delta':ranks[1]-ranks[0] if all(r is not None for r in ranks) else None})
                    if not returned:
                        continue  # Probe-only queries have their original full observation retained separately.
                    stream.write(json.dumps({**row,'mode':mode,'returned_positions':returned,
                        'censoring':'None means outside returned top10 or filtered; exact filtered rank unknown'},ensure_ascii=False)+'\n')
                    count += 1
    return {'query_record_rows':count,'path':target.relative_to(ROOT).as_posix(),'sha256':gate.digest(target)}


def residuals(queries, policy):
    result = []
    sources = [('independent',BASE.parent/'W34b/residual_diagnostic.json')]
    old_independent = gate.json_file(sources[0][1])['details']
    old_ccl = gate.json_file(BASE.parent/'W34b/ccl_residual_diagnostic.json')['details']
    for dataset, archived in [('independent',r) for r in old_independent] + [(r['split'],r) for r in old_ccl]:
        case_id = archived['id']
        current = [receipt(c,v,dataset,'prior_law') for c,v in (('r5','v1'),('w34','v1'),('w34','v2'))]
        cases = [next(case for case in row['cases'] if case['id']==case_id) for row in current]
        ranks = [case['expected'][0]['hit_position'] for case in cases]
        query = queries[dataset][case_id]
        refs = {(r['family'],tuple(r['article_key'])) for r in literal_article_references(query,policy.names)}
        ref_families = {family for family,_ in refs}
        leading = cases[1]['returned'][:ranks[1]-1] if ranks[1] is not None else cases[1]['returned']
        new = [row for row in leading if row['record_id'] in policy.new_ids]
        unnamed = [row['record_id'] for row in new if policy.records[row['record_id']][0] in ref_families
                   and policy.records[row['record_id']] not in refs]
        explicitly_named = [row['record_id'] for row in new if policy.records[row['record_id']] in refs]
        names = set(policy.names.extract(query)['families'])
        name_only = [row['record_id'] for row in new if policy.records[row['record_id']][0] in names
                     and policy.records[row['record_id']][0] not in ref_families]
        result.append({'dataset':dataset,'id':case_id,'query_sha256':gate.text_digest(query),
                       'r5_before':ranks[0],'W34b_after_archived':archived['after'],'v1_fresh':ranks[1],
                       'W34c_after':ranks[2],'unnamed_new_leading_records':unnamed,
                       'evaluation_target':{k:cases[0]['expected'][0][k] for k in ('law_title','article_number')},
                       'explicitly_named_new_leading_records':explicitly_named,
                       'law_name_only_new_leading_records':name_only,
                       'literal_articles':[{'family':family,'article_key':list(number)} for family,number in sorted(refs)],
                       'not_worse_than_r5':ranks[2] is not None and ranks[0] is not None and ranks[2]<=ranks[0],
                       'cause':'same-family unnamed new articles' if unnamed else
                               'law-name-only exemption required by D3' if name_only else
                               'explicit new law/article exemption required by D1' if explicitly_named else
                               'no narrowed leading record identified; no causal guess'})
    return result


def residual_query_signals(queries, policy):
    old = BASE.parent/'W34b'
    sources = [('independent',row) for row in gate.json_file(old/'residual_diagnostic.json')['details']]
    sources += [(row['split'],row) for row in gate.json_file(old/'ccl_residual_diagnostic.json')['details']]
    rows = []
    for dataset, row in sources:
        query = queries[dataset][row['id']]
        refs = literal_article_references(query,policy.names)
        rows.append({'dataset':dataset,'id':row['id'],'query_sha256':gate.text_digest(query),
                     'law_audit':policy.names.extract(query),'literal_articles':refs,
                     'article_named_families':sorted({r['family'] for r in refs}),
                     'law_name_without_any_parsed_article':not refs,
                     'archived_r5_rank':row['before'],'archived_W34b_rank':row['after']})
    return {'details':rows,'purpose':'query signal diagnosis only; no answer appended to query or policy',
            'external_requests':0,'provider_response_calls':0}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview',action='store_true')
    parser.add_argument('--signals',action='store_true')
    args = parser.parse_args(argv)
    queries = query_maps()
    policy = DomainTier.from_corpora(bench.LAWS,ROOT/'.runtime/w34/narrow-20261114-v1/data/processed/laws.jsonl',gate.AS_OF)
    if args.signals:
        result = residual_query_signals(queries,policy)
        gate.atomic_json(BASE/'residual_query_signals.json',result)
        print([{k:r[k] for k in ('dataset','id','literal_articles','archived_r5_rank','archived_W34b_rank')} for r in result['details']])
        return 0
    if args.preview:
        result = multiple_diagnostic(('gold','independent'),queries,policy,preview=True)
        gate.atomic_json(BASE/'multiple_preview.json',result)
        print({key:{k:v for k,v in row.items() if k not in ('details','qualification')} for key,row in result['datasets'].items()})
        return 0
    if not completion()['all_completed']:
        raise ValueError('full batch required')
    comparisons, statistics, rollback = {},{},{}
    for dataset in ('gold','independent','test','dev'):
        for mode in ('lexical','prior','prior_law'):
            r5, v1, v2, r5v2 = [receipt(c,v,dataset,mode) for c,v in (('r5','v1'),('w34','v1'),('w34','v2'),('r5','v2'))]
            key = dataset+'/'+mode
            comparisons[key] = {'v1':compare(r5,v1),'v2':compare(r5,v2),'r5_v2':compare(r5,r5v2)}
            if mode != 'lexical':
                statistics[key] = exemption_statistics(folder('w34','v2','internal' if dataset in ('gold','independent') else dataset,mode),v2['cases'],queries[dataset])
            if mode == 'prior_law':
                old_path = BASE.parent/('W34b/prototype/internal/'+dataset+'.json' if dataset in ('gold','independent')
                                        else f'W34b/after/w34/{dataset}/prior_law/checks.json')
                archived = gate.json_file(old_path)
                old_fixed = compare(r5,archived)['after']
                rollback[dataset] = {'archived_fixed':old_fixed,'fresh_v1_fixed':comparisons[key]['v1']['after'],
                                     'metrics_identical':old_fixed==comparisons[key]['v1']['after'],
                                     'candidate_id_order_identical':len(archived['cases'])==len(v1['cases']) and all(
                                         a['id']==b['id'] and all([r['record_id'] for r in a[field]]==[r['record_id'] for r in b[field]]
                                                                  for field in ('returned','production_returned'))
                                         for a,b in zip(archived['cases'],v1['cases'])),
                                     'source_sha256':gate.digest(old_path)}
    gate.atomic_json(BASE/'comparisons.json',comparisons)
    gate.atomic_json(BASE/'exemption_statistics.json',statistics)
    global_union = [set(),set()]
    global_counts = [0,0]
    for dataset in ('gold','independent','test','dev'):
        candidate = receipt('w34','v2',dataset,'prior_law')
        applicable = {gate.text_digest(queries[dataset][case['id']]) for case in candidate['cases']
                      if any(row['status'] != 'not_in_corpus' for row in case['expected'])}
        observed = effects(folder('w34','v2','internal' if dataset in ('gold','independent') else dataset,'prior_law'))
        for i,version in enumerate(('v1','v2')):
            global_counts[i] += statistics[dataset+'/prior_law']['weighted_query_record_exemptions_'+version]
            for sha in applicable:
                global_union[i].update(observed.get(sha,{}).get('exempt_ids_'+version,()))
    gate.atomic_json(BASE/'exemption_global.json',{'mode':'prior_law','scope':'four datasets, original case-row weights; probes excluded',
        'weighted_query_record_exemptions_v1':global_counts[0], 'weighted_query_record_exemptions_v2':global_counts[1],
        'weighted_reduction':global_counts[0]-global_counts[1], 'unique_exempt_new_records_v1':len(global_union[0]),
        'unique_exempt_new_records_v2':len(global_union[1]), 'unique_union_reduction':len(global_union[0])-len(global_union[1])})
    gate.atomic_json(BASE/'rollback.json',rollback)
    history = {}
    for dataset in ('gold','independent','test','dev'):
        path = (BASE.parent/f'W34b/before/w34/{dataset}.json' if dataset in ('gold','independent')
                else BASE.parent/f'W35/benchmarks/w34/{dataset}/prior_law/checks.json')
        unmodified = gate.json_file(path)
        baseline = receipt('r5','v1',dataset,'prior_law')
        before_demotion = compare(baseline,unmodified)['rank_changes']
        first = comparisons[dataset+'/prior_law']['v1']['rank_changes']
        second = comparisons[dataset+'/prior_law']['v2']['rank_changes']
        history[dataset] = {'without_demotion_archived':before_demotion,'v1_fresh':first,'v2_fresh':second,
                            'top3_losses_recovered_by_v1':before_demotion['top3_losses']-first['top3_losses'],
                            'top3_losses_recovered_this_round':first['top3_losses']-second['top3_losses'],
                            'source_path':path.relative_to(ROOT).as_posix(),'source_sha256':gate.digest(path),
                            'scope':'unmodified expansion is read-only historical retrieval, recomputed on fresh r5 fixed keys; v1/v2 are this-round fresh retrieval'}
    gate.atomic_json(BASE/'recovery_history.json',history)
    gate.atomic_json(BASE/'multiple_diagnostic.json',multiple_diagnostic(('gold','independent','test','dev'),queries,policy))
    gate.atomic_json(BASE/'residuals.json',{'details':residuals(queries,policy)})
    tightened = tightened_with_returned_ranks(queries)
    gate.atomic_json(BASE/'tightened_inventory.json',tightened)
    print(json.dumps({'rollback':{k:v['metrics_identical'] for k,v in rollback.items()},'tightened':tightened},ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
