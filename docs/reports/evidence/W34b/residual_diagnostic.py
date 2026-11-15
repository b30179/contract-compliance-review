"""Explain observed residuals only; no result is consumed by domain priority."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w31_ranking_bench as bench
from scripts.w30_independent_eval import load_frozen
from scripts.w34b_metrics import rank_changes, fixed_keys
from src.rag.domain_tier import DomainTier, domain_priority
from src.rag.index import ranking_policy
from src.rag.law_names import LiteralLawNames

BASE = Path(__file__).resolve().parent


def main():
    bench.block_network()
    before = gate.json_file(BASE / 'before/r5/independent.json')
    after = gate.json_file(BASE / 'prototype/internal/independent.json')
    changes = rank_changes(before, after, fixed_keys(before))['changes']
    _, rows = load_frozen(bench.FREEZE)
    queries = {row['id']: row for row in rows}
    laws = ROOT / '.runtime/w34/narrow-20261114-v1/data/processed/laws.jsonl'
    policy = DomainTier.from_corpora(bench.LAWS, laws, gate.AS_OF)
    old_names = LiteralLawNames({policy.records[ident][0] for ident in policy.baseline_ids})
    details = []
    with domain_priority(policy, enabled=True), ranking_policy('prior_law'):
        with gate.read_only_retriever(laws, laws.parents[2] / 'indexes', gate.AS_OF) as (retriever, _):
            for change in changes:
                query = queries[change['id']]['query']
                returned = retriever.search(query, top_k=3)
                details.append({**change, 'query_sha256': gate.text_digest(query),
                                'baseline_law_audit': old_names.extract(query),
                                'expanded_law_audit': policy.names.extract(query),
                                'returned': [{k:row[k] for k in ('record_id', 'law_title', 'article_number', 'ranking')}
                                             for row in returned]})
    gate.atomic_json(BASE / 'residual_diagnostic.json', {
        'purpose': 'post-measurement explanation only; not an input to ranking or aliases',
        'details': details, 'policy_changed_after_measurement': False,
        'external_requests': 0, 'provider_response_calls': 0, 'actual_model': None})
    print({'observed_residuals': len(details), 'policy_changed': False})


if __name__ == '__main__':
    main()
