"""Pairwise before/after ranking comparisons on unchanged frozen labels."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w31_ranking_bench as bench

FIELDS=('hit_at_1','hit_at_3','hit_at_5','hit_at_10','mrr','recall_at_3','production_hit_at_3')

def compare(after,out,mode='prior_law'):
    if out.exists():raise ValueError('fresh comparison path required')
    out.mkdir(parents=True)
    cmap,_=bench.load_citation_map(bench.CMAP);aliases,_=gate.load_aliases(gate.EVIDENCE/'alias_map.json')
    aliases=cmap.article_aliases(aliases);metrics={};changes={};regressions=[]
    for dataset,filename in (('gold','gold_ranking.json'),('independent','independent_ranking.json')):
        before=gate.json_file(ROOT/'docs/reports/evidence/W33/before'/filename)
        current=gate.json_file(after/mode/dataset/'checks.json')
        if before['coverage']!=current['coverage']:raise ValueError('coverage changed')
        if [r['id'] for r in before['cases']]!=[r['id'] for r in current['cases']]:raise ValueError('case set changed')
        metrics[dataset]={'before':before['recall'],'after':current['recall'],'coverage':current['coverage'],
            'before_sha256':gate.digest(ROOT/'docs/reports/evidence/W33/before'/filename),
            'after_sha256':gate.digest(after/mode/dataset/'checks.json')}
        regressions.extend(dataset+'.'+name for name in FIELDS if current['recall'][name]<before['recall'][name])
        result=[]
        for left,right in zip(before['cases'],current['cases']):
            if len(left['expected'])!=len(right['expected']):raise ValueError('expected count changed')
            for old,new in zip(left['expected'],right['expected']):
                if any(old[k]!=new[k] for k in ('law_title','article_number','corpus_titles')):raise ValueError('label changed')
                key=gate.legal_key(old['law_title'],old['article_number'],aliases)
                oldrank,newrank=old['hit_position'],new['hit_position']
                old3=oldrank is not None and oldrank<=3;new3=newrank is not None and newrank<=3
                ids=lambda rows:[r['record_id'] for r in rows if gate.legal_key(r['law_title'],r['article_number'],aliases)==key]
                result.append({'id':left['id'],'law_title':old['law_title'],'article_number':old['article_number'],
                    'record_ids_before':ids(left['returned']),'record_ids_after':ids(right['returned']),
                    'rank_before':oldrank,'rank_after':newrank,'top3_before':old3,'top3_after':new3,
                    'change':'wrong_to_correct' if new3 and not old3 else 'correct_to_wrong' if old3 and not new3 else 'unchanged_at_3',
                    'reciprocal_rank_delta':(1/newrank if newrank else 0)-(1/oldrank if oldrank else 0)})
        changes[dataset]=result
        gate.atomic_json(out/(dataset+'_changes.json'),result)
    gold=metrics['gold']['after'];independent=metrics['independent']['after']
    goals=gold['hit_at_3']>=12 and gold['mrr']>=0.25
    improved=any(metrics[d]['after'][f]>metrics[d]['before'][f] for d in metrics for f in FIELDS)
    frozen=all(gate.json_file(after/mode/d/'checks.json')['frozen_gate_exit_code']==0 for d in metrics)
    result={'metrics':metrics,'regressions':regressions,'independent_nonregression':not any(r.startswith('independent.') for r in regressions),
        'gold_goal_passed':goals,'frozen_gate_passed':frozen,'decision':'adopt' if not regressions and improved and frozen else 'reject',
        'change_counts':{d:{kind:sum(row['change']==kind for row in changes[d]) for kind in ('wrong_to_correct','correct_to_wrong')} for d in changes},
        'external_requests':0,'provider_response_calls':0}
    gate.atomic_json(out/'comparison.json',result)
    lines=['# 冻结标签逐项比较','','| 集合 | hit@1/3/5/10 before | after | MRR before | after | recall@3 before | after |',
        '| --- | --- | --- | --- | --- | --- | --- |']
    for d,row in metrics.items():
        values=['/'.join(str(row[phase]['hit_at_'+str(k)]) for k in (1,3,5,10)) for phase in ('before','after')]
        lines.append('| '+' | '.join([d,*values,str(row['before']['mrr']),str(row['after']['mrr']),
            str(row['before']['recall_at_3']),str(row['after']['recall_at_3'])])+' |')
    for d,rows in changes.items():
        lines.extend(['',f'## {d} top3变化','', '| 样本 | 法条 | record_id before | after | 位次 before | after | 变化 |',
            '| --- | --- | --- | --- | --- | --- | --- |'])
        for row in rows:
            if row['change']=='unchanged_at_3':continue
            lines.append('| '+' | '.join([row['id'],row['law_title']+row['article_number'],','.join(row['record_ids_before']),
                ','.join(row['record_ids_after']),str(row['rank_before']),str(row['rank_after']),row['change']])+' |')
    lines.extend(['',f"decision={result['decision']}；regressions={regressions}；gold_goal_passed={goals}",''])
    (out/'comparison.md').write_text('\n'.join(lines),encoding='utf-8',newline='\n')
    print(json.dumps({'decision':result['decision'],'regressions':regressions,'gold_goal':goals,
        'gold':gold,'independent':independent,'changes':result['change_counts']},ensure_ascii=False))

def main():
    p=argparse.ArgumentParser();p.add_argument('--after',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--mode',default='prior_law');a=p.parse_args()
    base=ROOT/'docs/reports/evidence/W33'
    if not a.after.resolve().is_relative_to(base) or not a.out.resolve().is_relative_to(base):p.error('W33 paths required')
    compare(a.after.resolve(),a.out.resolve(),a.mode)

if __name__=='__main__':main()
