"""Post-run CCL gap list using cached metadata only, never an admission input."""
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts.w34b_aliases import load_aliases
from scripts import w34_narrow_ingest as ingest
from src.rag.index import eligible_law
from src.rag.citation import family_key

BASE = Path(__file__).resolve().parent


def main():
    aliases, _ = load_aliases(ROOT / 'docs/reports/evidence/W34b/alias_map_w34b.json')
    pending = {}
    for split in ('test', 'dev'):
        receipt = gate.json_file(BASE / f'runs/w34/v2/{split}/prior_law/checks.json')
        pending[split] = [{'id': case['id'], 'source_row': case['source_row'], **row}
                          for case in receipt['cases'] for row in case['expected'] if row['status'] == 'not_in_corpus']
    names = {family_key(row['law_title']) for rows in pending.values() for row in rows}
    upstream = defaultdict(list)
    for _, row in gate.jsonl(ingest.POOL):
        reference = row['law_ref'][0]
        family = family_key(reference['law_title'])
        if family not in names:
            continue
        allowed, reason = eligible_law(row, gate.AS_OF)
        upstream[family].append({'title': reference['law_title'], 'key': gate.legal_key(reference['law_title'], reference['article_number'], aliases),
                                 'allowed': allowed, 'reason': reason, 'status': row.get('law_metadata', {}).get('status')})
    results = {}
    for split, rows in pending.items():
        details = []
        for row in rows:
            versions = upstream[family_key(row['law_title'])]
            key = gate.legal_key(row['law_title'], row['article_number'], aliases)
            same = [r for r in versions if r['key'][0] == key[0]]
            if any(r['allowed'] and r['key'] == key for r in same):
                category = '同名实体目标条文未纳入域规则'
            elif same and all(r['status'] == '已废止' for r in same):
                category = '期望指向已废止法（缓存元数据）'
            elif same and not any(r['allowed'] for r in same):
                category = '上游只有非现行或日期不合格版本'
            elif any(r['allowed'] and r['key'][1] == key[1] for r in versions):
                category = '简称或版本标题写法差异，未授权新别名'
            else:
                category = '采集缺口或缓存未含目标条文'
            details.append({**row, 'category': category,
                            'cached_titles': sorted({r['title'] for r in versions}),
                            'cached_statuses': sorted({str(r['status']) for r in versions}),
                            'qualification': 'family_key仅用于列出可能的缓存解释；不是附加别名，不据此改变覆盖、语料或排序'})
        results[split] = {'count': len(details), 'categories': dict(Counter(r['category'] for r in details)), 'details': details}
    gate.atomic_json(BASE / 'ccl_remaining_gaps.json', {
        'split': results, 'upstream_sha256': gate.digest(ingest.POOL),
        'legal_currentness_verified_online': False, 'network_access': False,
        'external_requests': 0, 'provider_response_calls': 0})
    print({split: row['categories'] for split, row in results.items()})


if __name__ == '__main__':
    main()
