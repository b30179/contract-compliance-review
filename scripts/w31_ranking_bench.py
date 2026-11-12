"""W31 offline, frozen-data three-way comparison. Never selects ingestion records."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / 'src').is_dir():
    ROOT = Path.cwd().resolve()
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts.w30_independent_eval import load_frozen
from scripts.w30_ranking_bench import block_network
from src.rag.citation import load_citation_map
from src.rag.index import ranking_policy, VECTOR_CONFIG, SIMILARITY_THRESHOLD, MIN_BIGRAM_OVERLAP
from src.rag.resources import peak_memory

LAWS = ROOT / '.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl'
INDEXES = LAWS.parents[2] / 'indexes'
CMAP = ROOT / 'docs/reports/evidence/W29/citation_map_20261111_v3_r5/citation_map.json'
FREEZE = ROOT / 'docs/reports/evidence/W30/independent_20261112/freeze.json'
SOURCE_NAMES = ('src/rag/index.py', 'src/rag/ranking.py', 'src/rag/law_names.py',
                'scripts/w31_ranking_bench.py', 'scripts/w30_independent_eval.py',
                'scripts/w28_retrieval_gate.py', 'src/rag/citation.py')
GOLD_FLOORS = {'hit_at_1': 8, 'hit_at_3': 10, 'hit_at_5': 10, 'hit_at_10': 12,
               'recall_at_3': 10 / 46, 'mrr': 0.1983695652173913, 'production_hit_at_3': 10}
INDEPENDENT_FLOORS = {'hit_at_1': 28, 'hit_at_3': 36, 'hit_at_5': 38, 'hit_at_10': 40,
                      'mrr': 0.49179292929292934, 'production_hit_at_3': 36}


def parameters(mode):
    from src.rag.law_names import LAW_PRIORITY_PARAMETERS
    return {'vector': VECTOR_CONFIG, 'similarity_threshold': SIMILARITY_THRESHOLD,
            'min_bigram_overlap': MIN_BIGRAM_OVERLAP, 'as_of': gate.AS_OF,
            'production_top_k': 3, 'evaluation_top_k': 10, 'batch_size': 64,
            'score_shard_rows': 20000 if mode == 'prior_law' else None,
            'B_weights': {'topic': 0.16, 'heading': 0.08, 'domain': 0.12, 'title': 0.18},
            'law_priority': LAW_PRIORITY_PARAMETERS if mode == 'prior_law' else None,
            'default_mode': 'lexical', 'parameter_changes': [] if mode != 'prior_law' else
            [{'parameter': 'explicit_single_law_tier', 'before': None, 'after': LAW_PRIORITY_PARAMETERS}]}


def hard_checks(result, independent=False):
    floors = INDEPENDENT_FLOORS if independent else GOLD_FLOORS
    total, present = (108, 66) if independent else (55, 46)
    coverage = result['coverage']
    checks = {key: result['recall'][key] >= value for key, value in floors.items()}
    checks.update(coverage=coverage['expected_articles_total'] == total and
                  coverage['expected_articles_in_corpus'] * total >= present * coverage['expected_articles_total'],
                  self_retrieval=result['self_retrieval']['self_hit_at_1'] == 6,
                  frozen_baseline=result['frozen_gate_exit_code'] == 0,
                  peak_working_set=result['peak_memory']['peak_working_set_bytes'] <= 1_300_000_000)
    return checks


def evaluate_gold(mode, out, formal=False):
    laws, indexes, cmap = LAWS, INDEXES, CMAP
    if formal:
        from src.rag.citation import DEFAULT_CITATION_MAP
        laws, indexes, cmap = ROOT / 'data/processed/laws.jsonl', ROOT / 'data/indexes/laws-chroma', DEFAULT_CITATION_MAP
    with ranking_policy(mode) as workers:
        exit_code = gate.main(['--laws', str(laws), '--index-root', str(indexes), '--citation-map', str(cmap),
                              '--probe-laws', str(ROOT / 'data/processed/laws.jsonl'),
                              '--out', str(out / 'retrieval_checks.json')])
    raw = gate.json_file(out / 'retrieval_checks.json')
    if 'recall' not in raw:
        raise ValueError('frozen retrieval gate failed before producing results')
    return {**raw, 'frozen_gate_exit_code': exit_code, 'worker_profiles': workers}


def evaluate_independent(mode, gold_receipt):
    _, rows = load_frozen(FREEZE)
    cmap, _ = load_citation_map(CMAP)
    aliases, _ = gate.load_aliases(gate.EVIDENCE / 'alias_map.json')
    aliases = cmap.article_aliases(aliases)
    probes = gate.validated_gold(gate.EVIDENCE / 'gold.json')['probes']
    normalized, _, _, corpus = gate.load_corpus(LAWS, aliases, [])
    _, _, probe_texts, _ = gate.load_corpus(ROOT / 'data/processed/laws.jsonl', aliases, probes)
    results, self_results = [], []
    with ranking_policy(mode) as workers:
        with gate.read_only_retriever(LAWS, INDEXES, gate.AS_OF) as (retriever, index):
            for row in rows:
                expected = row['expected']
                available = sorted(normalized.get(gate.legal_key(expected['law_title'], expected['article_number'], aliases), ()))
                returned = gate.ranked(retriever, row['query'], 10) if available else []
                production = gate.ranked(retriever, row['query'], 3) if available else []
                results.append({'id': row['id'], 'source_id': row['source_id'], 'query_sha256': row['query_sha256'],
                                'returned': returned, 'production_returned': production,
                                'expected': [gate.expectation(expected, available, returned, production, aliases)]})
            for probe in probes:
                returned = gate.ranked(retriever, probe_texts[(probe['law_title'], probe['article_number'], probe['query_sha256'])], 3)
                self_results.append({**probe, 'rank': gate.find_rank(probe, returned, aliases),
                                     'exact_title_rank': gate.find_rank(probe, returned, {}), 'returned': returned})
    coverage, recall = gate.summarize(results)
    comparison = gate.json_file(gold_receipt)
    if comparison['mode'] != mode or comparison['sources'] != sources():
        raise ValueError('independent evaluation requires the same-mode, same-code frozen gold gate')
    return {'coverage': coverage, 'recall': recall, 'cases': results, 'corpus': corpus, 'index': index,
            'self_retrieval': gate.self_summary(self_results), 'worker_profiles': workers,
            'frozen_gate_exit_code': comparison['frozen_gate_exit_code'], 'frozen_gate_source': str(gold_receipt),
            'freeze_sha256': gate.digest(FREEZE), 'human_reviewed': 0, 'human_agreement': None,
            'limits': ['108 pairs retained, 42 missing expectations retained and never ingested; corpus SHA checked separately.',
                       'Automatic source localization only; human review remains zero.',
                       'Citations remain in independent court excerpts: self-supervised retrieval, not uncited-contract legal accuracy.']}


def sources():
    return {name: gate.digest(ROOT / name) for name in SOURCE_NAMES}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', choices=['gold', 'independent'], required=True)
    parser.add_argument('--mode', choices=['lexical', 'prior', 'prior_law'], required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--gold-receipt', type=Path)
    parser.add_argument('--formal', action='store_true')
    args = parser.parse_args(argv)
    out = args.out.resolve()
    if out.exists() or not out.is_relative_to(ROOT / 'docs/reports/evidence/W31'):
        parser.error('use a new evidence directory under W31')
    if args.formal and (args.mode != 'lexical' or args.dataset != 'gold'):
        parser.error('formal read-only verification is limited to unchanged lexical')
    if args.dataset == 'independent' and not args.gold_receipt:
        parser.error('--gold-receipt required')
    block_network()
    out.mkdir(parents=True)
    began = time.perf_counter()
    result = evaluate_gold(args.mode, out, args.formal) if args.dataset == 'gold' else evaluate_independent(args.mode, args.gold_receipt)
    result.update(as_of=gate.AS_OF, mode=args.mode, dataset=args.dataset, formal=args.formal,
                  activated=False, formal_writes=0, seconds=round(time.perf_counter() - began, 3),
                  peak_memory=peak_memory(), parameters=parameters(args.mode), sources=sources(), network_access=False)
    checks = {'frozen_baseline': result['frozen_gate_exit_code'] == 0} if args.formal else hard_checks(result, args.dataset == 'independent')
    result.update(hard_checks=checks, regressions=[key for key, passed in checks.items() if not passed], accepted=all(checks.values()))
    gate.atomic_json(out / 'checks.json', result)
    print(json.dumps({key: result[key] for key in ('mode', 'dataset', 'coverage', 'recall', 'seconds', 'peak_memory', 'regressions', 'accepted')}, ensure_ascii=False))
    # Lexical is a control, deliberately below B adoption floors; retain the failed checks.
    return result['frozen_gate_exit_code'] if args.mode == 'lexical' else 0 if result['accepted'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
