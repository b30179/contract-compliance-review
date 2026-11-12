"""Measure the actual topic CSR cache in fresh pilot/shard processes; no native index build."""
from __future__ import annotations
import argparse
from datetime import datetime
import json
from pathlib import Path
import secrets
import subprocess
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts.w30_ranking_bench import block_network
from scripts.w31_ranking_bench import LAWS
from src.rag.index import eligible_law, _vectorizer
from src.rag.ranking import PriorRanking
from src.rag.resources import peak_memory


def worker(path, out):
    if not path.resolve().is_relative_to(ROOT / '.runtime/w31'):
        raise ValueError('profile input must be an owned W31 temporary shard')
    count = sum(1 for _, row in gate.jsonl(path) if eligible_law(row, gate.AS_OF)[0])
    if not 0 < count <= 20000:
        raise ValueError('invalid profile shard size')
    fake = SimpleNamespace(manifest={'indexed_count': count, 'as_of': gate.AS_OF}, vectorizer=_vectorizer())
    ranker = PriorRanking(fake, path, law_priority=True)
    try:
        # Traverse actual mapped values, not an empty allocation.
        product = ranker.matrix @ fake.vectorizer.transform(['合同违约责任']).T
        checksum = float(product.sum())
        result = {'rows': count, 'input_sha256': gate.digest(path), 'batch_size': 64,
                  'matrix_shape': list(ranker.matrix.shape), 'nonzero_values': int(ranker.matrix.nnz),
                  'cosine_checksum': checksum, 'peak_memory': peak_memory(), 'native_index_built': False,
                  'scope': 'actual newly built topic CSR cache; existing native snapshots not rebuilt',
                  'sources': {p: gate.digest(ROOT / p) for p in ('src/rag/ranking.py', 'src/rag/law_names.py', 'scripts/w31_memory_profile.py')}}
    finally:
        ranker.close()
    result['accepted'] = result['peak_memory']['peak_working_set_bytes'] <= 1_300_000_000
    gate.atomic_json(out, result)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result['accepted'] else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--worker-input', type=Path)
    args = parser.parse_args(argv)
    block_network()
    if args.worker_input:
        return worker(args.worker_input, args.out)
    out = args.out.resolve()
    if out.exists() or not out.is_relative_to(ROOT / 'docs/reports/evidence/W31'):
        parser.error('use a fresh W31 directory')
    out.mkdir(parents=True)
    stamp = datetime.now().strftime('%Y%m%dT%H%M%S') + '-' + secrets.token_hex(4)
    scratch = ROOT / '.runtime/w31' / ('profiles-' + stamp)
    scratch.mkdir(parents=True, exist_ok=False)
    total = sum(1 for _, row in gate.jsonl(LAWS) if eligible_law(row, gate.AS_OF)[0])
    targets = [('pilot', 0, total // 4), *[(f'shard-{i // 20000 + 1}', i, min(total, i + 20000)) for i in range(0, total, 20000)]]
    results = []
    for label, start, end in targets:
        path = scratch / (label + '.jsonl')
        with path.open('x', encoding='utf-8', newline='\n') as stream:
            pos = 0
            for _, row in gate.jsonl(LAWS):
                if not eligible_law(row, gate.AS_OF)[0]:
                    continue
                if start <= pos < end:
                    stream.write(json.dumps(row, ensure_ascii=False) + '\n')
                pos += 1
        command = [sys.executable, '-B', __file__, '--worker-input', str(path), '--out', str(out / (label + '.json'))]
        with (out / (label + '.txt')).open('xb') as log:
            done = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        if done.returncode:
            raise RuntimeError(f'profile {label} failed: see retained raw output')
        result = gate.json_file(out / (label + '.json'))
        results.append({'label': label, 'slice': [start, end], **result})
    gate.atomic_json(out / 'checks.json', {'source_sha256': gate.digest(LAWS), 'eligible_rows': total,
        'max_shard_rows': 20000, 'batch_size': 64, 'pilot_before_full': True, 'profiles': results,
        'accepted': all(r['accepted'] for r in results),
        'limits': ['Each worker is a fresh process; the OS lifetime peak is measured separately per actual cache shard.',
                   'No semantic model or native index construction was repeated. Retrieval later uses the same full fixed candidate set.']})
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
