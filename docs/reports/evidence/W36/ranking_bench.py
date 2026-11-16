"""Run unchanged W31 evaluators; keep every new receipt under W36, never W31."""
from pathlib import Path
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w31_ranking_bench as bench
from scripts import w28_retrieval_gate as gate

BASE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists() or not out.is_relative_to(BASE):
        parser.error('fresh W36 evidence path required')
    out.mkdir(parents=True)
    bench.block_network()
    gold = bench.evaluate_gold('prior_law',out)
    gold.update(mode='prior_law',sources=bench.sources())
    gate.atomic_json(out/'gold.json',gold)
    independent = bench.evaluate_independent('prior_law',out/'gold.json')
    gate.atomic_json(out/'independent.json',independent)
    row = {name:{key:value[key] for key in ('coverage','recall','frozen_gate_exit_code')}
           for name,value in (('gold',gold),('independent',independent))}
    row.update(laws_sha256=gate.digest(bench.LAWS),sources=bench.sources(),
               mode='prior_law',evaluation_entry='scripts/w31_ranking_bench.py::evaluate_gold/evaluate_independent',
               destination_exception='W31 CLI restricts --out to W31; call its unchanged functions to preserve the read-only W31 directory',
               gold_sha256=gate.digest(gate.EVIDENCE/'gold.json'),independent_freeze_sha256=gate.digest(bench.FREEZE),
               domain_priority_enabled=False,new_index_builds=0,formal_writes=0,
               external_requests=0,provider_response_calls=0,actual_model=None)
    gate.atomic_json(out/'checks.json',row)
    print(json.dumps(row,ensure_ascii=False))


if __name__=='__main__':
    main()
