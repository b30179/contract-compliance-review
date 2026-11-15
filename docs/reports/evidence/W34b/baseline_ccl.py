"""Recompute fixed denominators from the just-run W35 raw receipts, read-only."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts.w34b_metrics import compare

BASE = Path(__file__).resolve().parent


def main():
    before = gate.json_file(BASE / 'start.json')
    results = {}
    for split in ('test', 'dev'):
        for mode in ('lexical', 'prior', 'prior_law'):
            source = [ROOT / f'docs/reports/evidence/W35/benchmarks/{corpus}/{split}/{mode}/checks.json'
                      for corpus in ('r5', 'w34')]
            old, expanded = [gate.json_file(p) for p in source]
            for path, receipt in zip(source, (old, expanded)):
                if not receipt['full_split'] or not receipt['code_unchanged'] or receipt['status'] != 'measured':
                    raise ValueError('W35 source is not a completed full measurement')
                for name, sha in receipt['code_sha256'].items():
                    if before['frozen'].get(name) != sha:
                        raise ValueError('W35 source-code identity differs from W34b start: ' + name)
                if gate.digest(ROOT / receipt['corpus']['path']) != receipt['corpus']['sha256']:
                    raise ValueError('W35 source corpus drift')
                if gate.digest(ROOT / receipt['dataset']['path']) != receipt['dataset']['sha256']:
                    raise ValueError('W35 public dataset drift')
            result = compare(old, expanded)
            result['sources'] = [{'path': p.relative_to(ROOT).as_posix(), 'sha256': gate.digest(p)} for p in source]
            result['source_policy'] = 'reuse freshly completed W35 retrieval; recompute every fixed pair; no new retrieval claimed'
            results[split + '/' + mode] = result
    gate.atomic_json(BASE / 'before/ccl_fixed.json', results)
    print(json.dumps({name: {'before': row['before'], 'after': row['after'],
                             'changes': {k:v for k,v in row['rank_changes'].items() if k != 'changes'}}
                      for name, row in results.items()}, ensure_ascii=False))


if __name__ == '__main__':
    main()
