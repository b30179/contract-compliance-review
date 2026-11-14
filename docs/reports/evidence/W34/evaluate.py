"""W34-only evaluation adapter. Never selects corpus rows or generates aliases.

Uses the original W28 receipt validator, ranking context and frozen metrics.
The authorized alias extension has a different identity; baseline metric floors
are compared verbatim, while both alias identities are retained explicitly.
"""
from pathlib import Path
import argparse
import json
import sys
import time

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w31_ranking_bench as bench
from scripts.w30_independent_eval import load_frozen
from src.rag.citation import load_citation_map
from src.rag.index import ranking_policy
from src.rag.resources import peak_memory

BASE = Path(__file__).resolve().parent

def gold_result(mode, laws, indexes, aliases_path, cmap_path):
    gold = gate.validated_gold(gate.EVIDENCE / 'gold.json')
    aliases, alias_info = gate.load_aliases(aliases_path)
    cmap, cmap_info = load_citation_map(cmap_path)
    aliases = cmap.article_aliases(aliases)
    identity = {'gold_sha256': gate.digest(gate.EVIDENCE / 'gold.json'),
                'alias_table': alias_info, 'as_of': gate.AS_OF}
    with ranking_policy(mode) as workers:
        row = gate.run_gate(gold, aliases, laws, indexes, ROOT / 'data/processed/cases.jsonl',
                            probe_laws=ROOT / 'data/processed/laws.jsonl')
    row.update(identity, code_sha256=gate.code_identity(), citation_map=cmap_info,
               version=cmap_info['version'], sources=bench.sources())
    gate.validate_receipt(row, gold, aliases, identity, gate.code_identity(), cmap_info)
    baseline = gate.json_file(gate.EVIDENCE / 'baseline.json')
    if baseline['identity']['gold_sha256'] != identity['gold_sha256'] or baseline['identity']['as_of'] != gate.AS_OF:
        raise ValueError('frozen source or review date changed')
    # Reuse the exact original numerical comparator with the current alias identity.
    comparison = gate.compare(row, {**baseline, 'identity': identity}, identity,
                              gate.digest(gate.EVIDENCE / 'baseline.json'))
    row.update(baseline=comparison, worker_profiles=workers,
               original_baseline_identity=baseline['identity'],
               alias_identity_changed=baseline['identity']['alias_table'] != alias_info,
               baseline_metric_values_unchanged=comparison['frozen']['metrics'] == baseline['metrics'],
               frozen_gate_exit_code=0 if comparison['passed'] else 1)
    return row

def independent_result(mode, laws, indexes, aliases_path, cmap_path, gold):
    _, rows = load_frozen(bench.FREEZE)
    cmap, _ = load_citation_map(cmap_path)
    aliases, alias_info = gate.load_aliases(aliases_path)
    aliases = cmap.article_aliases(aliases)
    probes = gate.validated_gold(gate.EVIDENCE / 'gold.json')['probes']
    normalized, _, _, corpus = gate.load_corpus(laws, aliases, [])
    _, _, texts, _ = gate.load_corpus(ROOT / 'data/processed/laws.jsonl', aliases, probes)
    results, self_results = [], []
    with ranking_policy(mode) as workers:
        with gate.read_only_retriever(laws, indexes, gate.AS_OF) as (retriever, index):
            for source in rows:
                expected = source['expected']
                available = sorted(normalized.get(gate.legal_key(expected['law_title'], expected['article_number'], aliases), ()))
                returned = gate.ranked(retriever, source['query'], 10) if available else []
                production = gate.ranked(retriever, source['query'], 3) if available else []
                results.append({'id': source['id'], 'source_id': source['source_id'], 'query_sha256': source['query_sha256'],
                                'returned': returned, 'production_returned': production,
                                'expected': [gate.expectation(expected, available, returned, production, aliases)]})
            for probe in probes:
                returned = gate.ranked(retriever, texts[(probe['law_title'], probe['article_number'], probe['query_sha256'])], 3)
                self_results.append({**probe, 'rank': gate.find_rank(probe, returned, aliases),
                                     'exact_title_rank': gate.find_rank(probe, returned, {}), 'returned': returned})
    coverage, recall = gate.summarize(results)
    return {'coverage': coverage, 'recall': recall, 'cases': results, 'corpus': corpus, 'index': index,
            'self_retrieval': gate.self_summary(self_results), 'worker_profiles': workers,
            'frozen_gate_exit_code': gold['frozen_gate_exit_code'], 'freeze_sha256': gate.digest(bench.FREEZE),
            'alias_table': alias_info, 'sources': bench.sources(), 'human_reviewed': 0,
            'human_agreement': None, 'limitations': [
                'Post-freeze measurement only; never an admission input.',
                'Coverage measures completeness after gap-informed domain design, not generalization.',
                'Court excerpts retain citations; this is not uncited-contract legal accuracy.']}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--laws', type=Path, default=bench.LAWS)
    p.add_argument('--index-root', type=Path, default=bench.INDEXES)
    p.add_argument('--aliases', type=Path, default=gate.EVIDENCE / 'alias_map.json')
    p.add_argument('--modes', nargs='+', choices=['lexical', 'prior_law'], default=['lexical', 'prior_law'])
    a = p.parse_args()
    out = a.out.resolve()
    if out.exists() or not out.is_relative_to(BASE):
        p.error('fresh W34 evidence path required')
    out.mkdir(parents=True)
    bench.block_network()
    receipts = []
    for mode in a.modes:
        folder = out / mode
        folder.mkdir()
        gold = None
        for dataset in ('gold', 'independent'):
            began = time.perf_counter()
            row = gold_result(mode, a.laws, a.index_root, a.aliases, bench.CMAP) if dataset == 'gold' else independent_result(mode, a.laws, a.index_root, a.aliases, bench.CMAP, gold)
            row.update(mode=mode, dataset=dataset, as_of=gate.AS_OF, seconds=round(time.perf_counter()-began, 6),
                       peak_memory=peak_memory(), parameters=bench.parameters(mode),
                       corpus_path=a.laws.as_posix(), alias_path=a.aliases.as_posix(),
                       external_requests=0, provider_response_calls=0, actual_model=None,
                       human_reviewed=0, activated=False, formal_writes=0,
                       adapter_source_sha256=gate.digest(Path(__file__)))
            target = folder / (dataset + '.json')
            gate.atomic_json(target, row)
            if dataset == 'gold':
                gold = row
            receipts.append({'mode': mode, 'dataset': dataset, 'path': target.relative_to(ROOT).as_posix(),
                             'sha256': gate.digest(target), 'coverage': row['coverage'], 'recall': row['recall'],
                             'self_hit_at_1': row['self_retrieval']['self_hit_at_1'],
                             'frozen_gate_exit_code': row['frozen_gate_exit_code']})
            print(json.dumps(receipts[-1], ensure_ascii=False), flush=True)
    gate.atomic_json(out / 'receipts.json', {'receipts': receipts, 'external_requests': 0, 'provider_response_calls': 0})
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
