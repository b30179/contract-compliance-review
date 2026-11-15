"""Fresh existing-gate measurements, separating r5 from W34's failed candidate."""
from pathlib import Path
import argparse
import importlib.util
import json
import sys

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w31_ranking_bench as bench
from scripts import w28_retrieval_gate as gate
from src.rag.resources import peak_memory

BASE=Path(__file__).resolve().parent

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--corpus',choices=['r5','w34'],required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    out=a.out.resolve()
    if out.exists() or not out.is_relative_to(BASE):
        p.error('fresh W34b output required')
    out.mkdir(parents=True)
    bench.block_network()
    mode='prior_law'
    if a.corpus=='r5':
        gold=bench.evaluate_gold(mode,out)
        gold.update(mode=mode,sources=bench.sources())
        gate.atomic_json(out/'gold.json',gold)
        independent=bench.evaluate_independent(mode,out/'gold.json')
        laws,aliases=bench.LAWS,gate.EVIDENCE/'alias_map.json'
    else:
        file=ROOT/'docs/reports/evidence/W34/evaluate.py'
        spec=importlib.util.spec_from_file_location('w34_unchanged_evaluator',file)
        old=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
        laws=ROOT/'.runtime/w34/narrow-20261114-v1/data/processed/laws.jsonl'
        indexes=laws.parents[2]/'indexes'
        aliases=ROOT/'docs/reports/evidence/W34/alias_map_w34.json'
        gold=old.gold_result(mode,laws,indexes,aliases,bench.CMAP)
        gold.update(mode=mode,sources=bench.sources())
        gate.atomic_json(out/'gold.json',gold)
        independent=old.independent_result(mode,laws,indexes,aliases,bench.CMAP,gold)
    for name,row in (('gold',gold),('independent',independent)):
        row.update(mode=mode,dataset=name,corpus_path=laws.relative_to(ROOT).as_posix(),
                   alias_path=aliases.relative_to(ROOT).as_posix(),peak_memory=peak_memory(),
                   network_access=False,external_requests=0,provider_response_calls=0)
        gate.atomic_json(out/(name+'.json'),row)
    checks={'gold_hit_at_3':gold['recall']['hit_at_3']>=22,
            'gold_mrr':gold['recall']['mrr']>=0.4157608695652173,
            'independent_hit_at_3':independent['recall']['hit_at_3']>=62,
            'independent_mrr':independent['recall']['mrr']>=0.8868686868686869}
    result={'corpus':a.corpus,'hard_gates':checks,'accepted':all(checks.values()),
        'gold':{key:gold[key] for key in ('coverage','recall')},
        'independent':{key:independent[key] for key in ('coverage','recall')},
        'laws_sha256':gate.digest(laws),'aliases_sha256':gate.digest(aliases),
        'network_access':False,'external_requests':0,'provider_response_calls':0,
        'evaluation_source_sha256':gate.digest(Path(__file__))}
    gate.atomic_json(out/'checks.json',result)
    print(json.dumps(result,ensure_ascii=False))
    # Measurement completion is separate from the actual pass/fail decision.
    return 0

if __name__=='__main__':
    raise SystemExit(main())
