"""Write observation-only corpus identity statistics; never supplies priorities."""
from __future__ import annotations

from collections import Counter
import json

from scripts import w28_retrieval_gate as gate


class Collector:
    def __init__(self, laws, out):
        self.references = {row['record_id']: row['law_ref'][0] for _, row in gate.jsonl(laws)}
        self.queries = {}
        self.calls = Counter()
        self.union_v1, self.union_v2 = set(), set()
        self.tightened_union = set()
        self.sum_v1 = self.sum_v2 = self.sum_tightened = 0
        self.effects = (out / 'query_effects.jsonl').open('x', encoding='utf-8', newline='\n')
        self.records = (out / 'tightened_records.jsonl').open('x', encoding='utf-8', newline='\n')

    def __call__(self, observation):
        key = observation.query_sha256
        self.calls[key] += 1
        if key in self.queries:
            return
        self.queries[key] = len(observation.tightened)
        v1, v2 = observation.exempt_v1, observation.exempt_v2
        self.union_v1.update(v1)
        self.union_v2.update(v2)
        self.sum_v1 += len(v1)
        self.sum_v2 += len(v2)
        self.sum_tightened += len(observation.tightened)
        self.effects.write(json.dumps({
            'query_sha256': key, 'executed_version': observation.version,
            'exempt_v1': len(v1), 'exempt_v2': len(v2), 'tightened_count': len(observation.tightened),
            'exempt_ids_v1': v1, 'exempt_ids_v2': v2,
            'law_audit': json.loads(observation.law_audit_json),
            'literal_articles': json.loads(observation.articles_json),
        }, ensure_ascii=False) + '\n')
        for item in observation.tightened:
            self.tightened_union.add(item.record_id)
            reference = self.references[item.record_id]
            self.records.write(json.dumps({
                'query_sha256': key, 'record_id': item.record_id,
                'law_title': reference['law_title'], 'article_number': reference['article_number'],
                'family_article_named': item.family_article_named,
                'sort_key_rank_v1': item.rank_v1, 'sort_key_rank_v2': item.rank_v2,
                'passes_similarity_gate': item.passes_similarity_gate,
                'rank_scope': 'complete sort-key order BEFORE lexical and bigram filtering; not a returned rank',
            }, ensure_ascii=False) + '\n')
        self.effects.flush()
        self.records.flush()

    def close(self):
        self.effects.close()
        self.records.close()

    def summary(self):
        return {'unique_observed_queries_including_probes': len(self.queries),
                'actual_search_callbacks': sum(self.calls.values()),
                'unweighted_query_record_exemptions_v1': self.sum_v1,
                'unweighted_query_record_exemptions_v2': self.sum_v2,
                'tightened_query_record_pairs': self.sum_tightened,
                'union_exempt_new_record_ids_v1': len(self.union_v1),
                'union_exempt_new_record_ids_v2': len(self.union_v2),
                'union_tightened_new_record_ids': len(self.tightened_union),
                'calls_by_query_sha256': dict(self.calls),
                'scope': 'observation only, deduplicated query SHA; row-weighted dataset counts computed separately',
                'observer_return_values_used_for_ranking': False}
