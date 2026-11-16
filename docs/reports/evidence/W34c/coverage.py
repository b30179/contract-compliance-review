"""Read-only coverage and cached gap explanations, never a policy input."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w31_ranking_bench as bench
from scripts import w34_narrow_ingest as ingest
from scripts.w30_independent_eval import load_frozen
from scripts.w34b_aliases import load_aliases, bracket_key
from src.rag.domain_tier import DomainTier
from src.rag.index import eligible_law

BASE = Path(__file__).resolve().parent


def main():
    bench.block_network()
    gold = gate.validated_gold(gate.EVIDENCE / 'gold.json')
    _, independent = load_frozen(bench.FREEZE)
    targets = {
        'gold': [{'id': sample['id'], 'expectation_ordinal': ordinal, **row}
                 for sample in gold['samples'] for ordinal, row in enumerate(sample['expected'])],
        'independent': [{'id': row['id'], 'expectation_ordinal': 0, **row['expected']} for row in independent],
    }
    matrices, missing = {}, {}
    corpora = {'r5': bench.LAWS, 'w34': ingest.WORK / 'data/processed/laws.jsonl'}
    for corpus_name, laws in corpora.items():
        for alias_name, path in (('default', None), ('extra', ROOT / 'docs/reports/evidence/W34b/alias_map_w34b.json')):
            aliases, alias_info = load_aliases(path)
            normalized, _, _, summary = gate.load_corpus(laws, aliases, [])
            result = {'corpus': summary, 'alias_table': alias_info}
            for dataset, rows in targets.items():
                absent = [row for row in rows if gate.legal_key(row['law_title'], row['article_number'], aliases) not in normalized]
                result[dataset] = {'expected_articles_total': len(rows), 'expected_articles_in_corpus': len(rows)-len(absent),
                                   'expected_articles_missing': len(absent), 'coverage_rate': (len(rows)-len(absent))/len(rows)}
                if corpus_name == 'w34' and alias_name == 'extra':
                    missing[dataset] = absent
            matrices[corpus_name + '/' + alias_name] = result
    # Store only lightweight upstream metadata, scoped to absent titles. This is
    # explanatory evidence after corpus/policy freeze; it does not select rows.
    aliases, _ = load_aliases(ROOT / 'docs/reports/evidence/W34b/alias_map_w34b.json')
    needed = {bracket_key(row['law_title']) for rows in missing.values() for row in rows}
    upstream = defaultdict(list)
    for _, row in gate.jsonl(ingest.POOL):
        title = row['law_ref'][0]['law_title']
        if bracket_key(title) not in needed:
            continue
        allowed, reason = eligible_law(row, gate.AS_OF)
        upstream[bracket_key(title)].append({'title': title, 'article_key': gate.article_key(row['law_ref'][0]['article_number']),
            'allowed': allowed, 'reason': reason, 'status': row.get('law_metadata', {}).get('status'),
            'document_kind': row.get('law_metadata', {}).get('document_kind')})
    prior_proof = gate.json_file(ROOT / 'docs/reports/evidence/W34/independent_missing_after.json')
    old_proof = {row['id']: row for row in prior_proof['details']}
    details = {}
    for dataset, rows in missing.items():
        collected = []
        for row in rows:
            versions = upstream.get(bracket_key(row['law_title']), [])
            target_key = gate.article_key(row['article_number'])
            current_target = [v for v in versions if v['allowed'] and v['article_key'] == target_key]
            if current_target:
                category = '同名实体目标条文未纳入域规则'
            elif versions and all(v['status'] == '已废止' for v in versions):
                category = '期望指向已废止法（缓存元数据）'
            elif versions and not any(v['allowed'] for v in versions):
                category = '上游只有非现行或日期不合格版本'
            elif versions and any(v['allowed'] for v in versions):
                category = '上游同名现行版本缺少目标条文'
            elif dataset == 'independent' and row['id'] in old_proof and '简称' in old_proof[row['id']]['category']:
                category = '简称写法差异（既有缓存证据）'
            else:
                category = '采集缺口或不同名标题，离线证据不足'
            collected.append({**row, 'category': category,
                              'upstream_titles': sorted({v['title'] for v in versions}),
                              'statuses': sorted({str(v['status']) for v in versions}),
                              'ineligibility_reasons': sorted({str(v['reason']) for v in versions if not v['allowed']}),
                              'cached_target_rows': sum(v['article_key'] == target_key for v in versions),
                              'qualification': '缓存元数据解释；未联网核定法律效力，未据此改语料或排序'})
        details[dataset] = {'count': len(collected), 'categories': dict(Counter(r['category'] for r in collected)),
                            'details': collected}
    policy = DomainTier.from_corpora(corpora['r5'], corpora['w34'], gate.AS_OF)
    result = {'coverage_matrix': matrices, 'membership': policy.describe(), 'remaining_gaps': details,
              'upstream_source': {'path': ingest.POOL.relative_to(ROOT).as_posix(), 'sha256': gate.digest(ingest.POOL)},
              'prior_cached_explanations_sha256': gate.digest(ROOT / 'docs/reports/evidence/W34/independent_missing_after.json'),
              'gold_sha256': gate.digest(gate.EVIDENCE / 'gold.json'), 'independent_freeze_sha256': gate.digest(bench.FREEZE),
              'network_access': False, 'external_requests': 0, 'provider_response_calls': 0, 'actual_model': None}
    gate.atomic_json(BASE / 'coverage.json', result)
    print(json.dumps({k: result[k] for k in ('coverage_matrix', 'membership')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
