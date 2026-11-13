"""Recheck W31 prior_law floors using its unchanged production retrieval path."""
import argparse
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w31_ranking_bench as bench
from src.rag.resources import peak_memory


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);a=p.parse_args(argv)
    out=a.out.resolve()
    if out.exists() or not out.is_relative_to(ROOT/'docs/reports/evidence/W32'):p.error('new W32 path required')
    out.mkdir(parents=True);bench.block_network()
    for dataset in ('gold','independent'):
        target=out/dataset;target.mkdir();began=time.perf_counter()
        result=bench.evaluate_gold('prior_law',target) if dataset=='gold' else bench.evaluate_independent('prior_law',out/'gold/checks.json')
        result.update(mode='prior_law',as_of=gate.AS_OF,sources=bench.sources(),parameters=bench.parameters('prior_law'),
            seconds=round(time.perf_counter()-began,6),peak_memory=peak_memory(),dataset=dataset,
            provider_response_calls=0,external_requests=0,new_index_builds=0)
        floor={'hit_at_1':8,'hit_at_3':11,'hit_at_5':11,'hit_at_10':14,'mrr':0.21141304347826087,'production_hit_at_3':11} if dataset=='gold' else {
            'hit_at_1':30,'hit_at_3':38,'hit_at_5':39,'hit_at_10':41,'mrr':0.5200757575757576,'production_hit_at_3':38}
        total,present=(55,46) if dataset=='gold' else (108,66)
        cov=result['coverage'];checks={k:result['recall'][k]>=v for k,v in floor.items()}
        checks.update(coverage=cov['expected_articles_total']==total and cov['expected_articles_in_corpus']*total>=present*cov['expected_articles_total'],
            self_retrieval=result['self_retrieval']['self_hit_at_1']==6,frozen_gate=result['frozen_gate_exit_code']==0,
            working_set=result['peak_memory']['peak_working_set_bytes']<=1_300_000_000)
        result.update(hard_checks=checks,regressions=[k for k,v in checks.items() if not v],accepted=all(checks.values()),
            w32_sources={s:gate.digest(ROOT/s) for s in ('scripts/w32_retrieval_gate.py','src/services/direction.py')})
        gate.atomic_json(target/'checks.json',result)
        print(__import__('json').dumps({k:result[k] for k in ('dataset','coverage','recall','accepted','regressions')},ensure_ascii=False),flush=True)
        if not result['accepted']:return 1
    return 0
if __name__=='__main__':raise SystemExit(main())
