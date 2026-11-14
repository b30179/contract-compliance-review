"""Post-measurement rank changes, with fixed old denominators also reported."""
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate

BASE=Path(__file__).resolve().parent

def reciprocal(row):
    rank=row['hit_position']
    return 1/rank if rank is not None else 0

def top3(row):
    return row['hit_position'] is not None and row['hit_position']<=3

def main():
    selected=gate.json_file(BASE/'selection.json')
    new_ids={row['record_id'] for row in selected['admitted_additions']}
    results={}
    for mode in ('lexical','prior_law'):
        results[mode]={}
        for dataset in ('gold','independent'):
            old=gate.json_file(BASE/'before/evaluation'/mode/(dataset+'.json'))
            new=gate.json_file(BASE/'after/evaluation'/mode/(dataset+'.json'))
            if [r['id'] for r in old['cases']] != [r['id'] for r in new['cases']]:
                raise ValueError('case identity/order changed')
            changes=[]
            for before,after in zip(old['cases'],new['cases']):
                if len(before['expected']) != len(after['expected']):
                    raise ValueError('expectation count changed')
                for x,y in zip(before['expected'],after['expected']):
                    if any(x[k]!=y[k] for k in ('law_title','article_number')):
                        raise ValueError('expectation text changed')
                    old_present=x['status']!='not_in_corpus'
                    new_present=y['status']!='not_in_corpus'
                    candidates=[]
                    for candidate in after['production_returned']:
                        candidates.append({**{k:candidate[k] for k in ('record_id','law_title','article_number','similarity') if k in candidate},
                                           'new_S4_row':candidate['record_id'] in new_ids})
                    changes.append({'id':before['id'],'law_title':x['law_title'],'article_number':x['article_number'],
                        'before_present':old_present,'after_present':new_present,
                        'rank_before':x['hit_position'],'rank_after':y['hit_position'],
                        'production_rank_before':x['production_hit_position'],'production_rank_after':y['production_hit_position'],
                        'reciprocal_before':reciprocal(x),'reciprocal_after':reciprocal(y),
                        'newly_covered':not old_present and new_present,'lost_coverage':old_present and not new_present,
                        'old_pair_top3_gained':old_present and not top3(x) and top3(y),
                        'old_pair_top3_lost':old_present and top3(x) and not top3(y),
                        'newly_covered_top3_hit':not old_present and new_present and top3(y),
                        'after_production_candidates':candidates})
            fixed=[r for r in changes if r['before_present']]
            keys=('hit_at_1','hit_at_3','hit_at_5','hit_at_10','recall_at_1','recall_at_3','recall_at_5','recall_at_10',
                  'mrr','production_hit_at_3','production_recall_at_3')
            declines={key:{'before':old['recall'][key],'after':new['recall'][key]}
                      for key in keys if new['recall'][key]<old['recall'][key]}
            flags=('newly_covered','lost_coverage','old_pair_top3_gained','old_pair_top3_lost','newly_covered_top3_hit')
            results[mode][dataset]={'summary':{flag:sum(r[flag] for r in changes) for flag in flags},
                'fixed_before_denominator':len(fixed),
                'fixed_before_MRR':sum(r['reciprocal_before'] for r in fixed)/len(fixed),
                'fixed_after_MRR':sum(r['reciprocal_after'] for r in fixed)/len(fixed),
                'metric_declines':declines,'details':changes,
                'old_receipt_sha256':gate.digest(BASE/'before/evaluation'/mode/(dataset+'.json')),
                'new_receipt_sha256':gate.digest(BASE/'after/evaluation'/mode/(dataset+'.json'))}
    gate.atomic_json(BASE/'pair_changes.json',{'results':results,'post_measurement_only':True,
        'did_not_change_corpus_or_aliases':True,'external_requests':0,'provider_response_calls':0})
    print(json.dumps({m:{d:{'summary':r['summary'],'metric_declines':r['metric_declines']} for d,r in datasets.items()}
                      for m,datasets in results.items()},ensure_ascii=False))
    return 0

if __name__=='__main__':
    raise SystemExit(main())
