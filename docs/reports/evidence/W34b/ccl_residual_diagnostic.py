"""Explain CCL residuals from actual receipts and original queries; no tuning."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w35_ccl_bench as public
from scripts.w34b_metrics import compare
from src.rag.domain_tier import DomainTier
from src.rag.law_names import LiteralLawNames

BASE = Path(__file__).resolve().parent


def main():
    old_laws = ROOT / '.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl'
    new_laws = ROOT / '.runtime/w34/narrow-20261114-v1/data/processed/laws.jsonl'
    policy = DomainTier.from_corpora(old_laws, new_laws, gate.AS_OF)
    old_names = LiteralLawNames({policy.records[ident][0] for ident in policy.baseline_ids})
    details = []
    for split in ('test', 'dev'):
        before = gate.json_file(ROOT / f'docs/reports/evidence/W35/benchmarks/r5/{split}/prior_law/checks.json')
        after = gate.json_file(BASE / f'after/w34/{split}/prior_law/checks.json')
        comparison = compare(before, after)
        source = gate.json_file(public.DATA / (split + '.json'))
        by_id = {case['id']: case for case in after['cases']}
        for change in comparison['rank_changes']['changes']:
            case = by_id[change['id']]
            query = source[case['source_row'] - 1]['contract_clause']
            audit = policy.names.extract(query)
            returned = []
            for row in case['returned']:
                family = policy.records[row['record_id']][0]
                returned.append({**row, 'new_record_from_corpus_difference': row['record_id'] in policy.new_ids,
                                 'family_present_in_query_audit': family in audit['families']})
            details.append({**change, 'split': split, 'query_sha256': public.text_digest(query),
                            'baseline_law_audit': old_names.extract(query), 'expanded_law_audit': audit,
                            'returned': returned})
    gate.atomic_json(BASE / 'ccl_residual_diagnostic.json', {'details': details,
                     'post_measurement_only': True, 'policy_changed': False,
                     'membership_from_corpora_only': True, 'external_requests': 0, 'provider_response_calls': 0})
    print({'observed_residual_pairs': len(details), 'policy_changed': False})


if __name__ == '__main__':
    main()
