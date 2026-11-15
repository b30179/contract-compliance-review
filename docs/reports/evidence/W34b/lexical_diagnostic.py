"""Separate lexical candidate variation from alias scoring, without tuning."""
from collections import defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w35_ccl_bench as public
from scripts.w34b_aliases import load_aliases
from src.rag.domain_tier import DomainTier, domain_priority
from src.rag.index import ranking_policy

BASE = Path(__file__).resolve().parent


def main():
    old_aliases, _ = load_aliases()
    extra_aliases, _ = load_aliases(BASE / 'alias_map_w34b.json')
    summaries, probes = [], defaultdict(list)
    data = {split: gate.json_file(public.DATA / (split + '.json')) for split in ('test', 'dev')}
    for corpus in ('r5', 'w34'):
        for split in ('test', 'dev'):
            before = gate.json_file(ROOT / f'docs/reports/evidence/W35/benchmarks/{corpus}/{split}/lexical/checks.json')
            after = gate.json_file(BASE / f'after/{corpus}/{split}/lexical/checks.json')
            changed, alias_effects = [], []
            for left, right in zip(before['cases'], after['cases']):
                if left['id'] != right['id'] or left['query_sha256'] != right['query_sha256']:
                    raise ValueError('diagnostic source identity drift')
                target = left['expected'][0]
                ranks = {key: gate.find_rank(target, case['returned'], aliases)
                         for key, case, aliases in (
                             ('old_candidates_old_aliases', left, old_aliases),
                             ('old_candidates_extra_aliases', left, extra_aliases),
                             ('new_candidates_old_aliases', right, old_aliases),
                             ('new_candidates_extra_aliases', right, extra_aliases))}
                if ranks['old_candidates_old_aliases'] != ranks['old_candidates_extra_aliases'] or ranks['new_candidates_old_aliases'] != ranks['new_candidates_extra_aliases']:
                    alias_effects.append({'id': left['id'], 'ranks': ranks})
                old_ids, new_ids = [[r['record_id'] for r in case['returned']] for case in (left, right)]
                if old_ids != new_ids:
                    changed.append({'id': left['id'], 'old_ids': old_ids, 'new_ids': new_ids, 'ranks': ranks})
                    if len(probes[corpus]) < 6:
                        query = data[split][left['source_row']-1]['contract_clause']
                        if gate.text_digest(query) != left['query_sha256']:
                            raise ValueError('diagnostic query changed')
                        probes[corpus].append({'id': left['id'], 'query': query, 'query_sha256': left['query_sha256']})
            summaries.append({'corpus': corpus, 'split': split, 'raw_return_id_list_changes': len(changed),
                              'alias_only_position_changes': alias_effects, 'details': changed,
                              'same_index_fingerprint': before['index']['fingerprint'] == after['index']['fingerprint']})
    repeated = []
    baseline_laws = ROOT / '.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl'
    for corpus, items in probes.items():
        laws = baseline_laws if corpus == 'r5' else ROOT / '.runtime/w34/narrow-20261114-v1/data/processed/laws.jsonl'
        policy = DomainTier.from_corpora(baseline_laws, laws, gate.AS_OF)
        for opening in range(2):
            with ranking_policy('lexical'):
                with gate.read_only_retriever(laws, laws.parents[2] / 'indexes', gate.AS_OF) as (retriever, _):
                    if retriever._ranking is not None:
                        raise ValueError('lexical unexpectedly entered ranking hook')
                    for item in items:
                        samples = []
                        for enabled in (False, True, False):
                            with domain_priority(policy, enabled=enabled):
                                top10 = gate.ranked(retriever, item['query'], 10)
                                top3 = gate.ranked(retriever, item['query'], 3)
                            samples.append({'context_enabled': enabled, 'top10_ids': [r['record_id'] for r in top10],
                                            'top3_ids': [r['record_id'] for r in top3]})
                        repeated.append({'corpus': corpus, 'opening': opening, 'id': item['id'],
                                         'query_sha256': item['query_sha256'], 'samples': samples})
    gate.atomic_json(BASE / 'lexical_diagnostic.json', {'before_after': summaries, 'read_only_repeats': repeated,
        'ranking_hook_reached': False, 'policy_or_parameters_changed': False,
        'root_cause': 'raw lexical candidate variation observed; no confirmed native-library cause claimed',
        'external_requests': 0, 'provider_response_calls': 0, 'actual_model': None})
    print([{'corpus': r['corpus'], 'split': r['split'], 'raw_id_changes': r['raw_return_id_list_changes'],
            'alias_effects': len(r['alias_only_position_changes'])} for r in summaries])


if __name__ == '__main__':
    main()
