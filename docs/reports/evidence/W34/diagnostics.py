"""Post-selection W34 reporting only. Its outputs never feed admission."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w29_citation_map as old
from scripts import w34_narrow_ingest as ingest
from scripts.w30_independent_eval import load_frozen
from scripts import w31_ranking_bench as bench
from src.rag import index as rag
from src.rag.citation import CITATION, family_key, load_citation_map, noise_reason

BASE = Path(__file__).resolve().parent

def aliases(path):
    mapping, _ = gate.load_aliases(path)
    cmap, _ = load_citation_map(bench.CMAP)
    return cmap.article_aliases(mapping)

def all_pairs(laws, mapping, key_function=None):
    key_function = key_function or (lambda title, number: gate.legal_key(title, number, mapping))
    found = set()
    for _, row in gate.jsonl(laws):
        for ref in row['law_ref']:
            found.add(key_function(ref['law_title'], ref['article_number']))
    return found

def cover(expected, available, mapping, key_function=None):
    key_function = key_function or (lambda title, number: gate.legal_key(title, number, mapping))
    present = sum(key_function(row['law_title'], row['article_number']) in available for row in expected)
    return {'expected_articles_total': len(expected), 'expected_articles_in_corpus': present,
            'expected_articles_missing': len(expected)-present, 'coverage_rate': present/len(expected)}

def diagnostic_name(title):
    # Used only to LIST possible explanations after freezing. Never an alias.
    title = family_key(title).removeprefix('中华人民共和国')
    return re.sub(r'[（(]\d{4}[^）)]*[）)]$', '', title)

def main():
    freeze = gate.json_file(BASE / 'selection_frozen.json')
    alias_freeze = gate.json_file(BASE / 'aliases_frozen.json')
    if gate.digest(ingest.WORK / 'data/processed/laws.jsonl') != freeze['candidate']['sha256']:
        raise ValueError('selected corpus drift')
    if gate.digest(BASE / 'alias_map_w34.json') != alias_freeze['alias_sha256']:
        raise ValueError('frozen alias drift')
    if (BASE / 'diagnostics.json').exists():
        raise ValueError('fresh diagnostics required')
    before, after = ingest.PRIOR, ingest.WORK / 'data/processed/laws.jsonl'
    maps = {'strict': aliases(gate.EVIDENCE / 'alias_map.json'), 'bracket': aliases(BASE / 'alias_map_w34.json')}
    gold = gate.validated_gold(gate.EVIDENCE / 'gold.json')
    gold_rows = [row for sample in gold['samples'] for row in sample['expected']]
    _, independent = load_frozen(bench.FREEZE)
    independent_rows = [row['expected'] for row in independent]
    matrix = {}
    for corpus_name, laws in (('before', before), ('after', after)):
        for policy, mapping in maps.items():
            available = all_pairs(laws, mapping)
            matrix[corpus_name+'_'+policy] = {
                'gold': cover(gold_rows, available, mapping),
                'independent': cover(independent_rows, available, mapping)}
    mapping = maps['strict']
    def loose(title, number):
        key = gate.name_key(title).removeprefix('中华人民共和国')
        return mapping.get(key, key), gate.article_key(number)
    loose_available = all_pairs(before, mapping, loose)
    loose_result = cover(gold_rows, loose_available, mapping, loose)
    strict_available = all_pairs(before, mapping)
    lost = [row for row in gold_rows
            if gate.legal_key(row['law_title'], row['article_number'], mapping) in strict_available
            and loose(row['law_title'], row['article_number']) not in loose_available]
    loose_evidence = {'method': 'Strip only the leading 中华人民共和国 before looking up the otherwise unchanged W28/citation alias map.',
                      'strict': matrix['before_strict']['gold'], 'loose': loose_result, 'lost': lost,
                      'applied_to_production': False, 'applied_to_W34_aliases': False}
    books, _ = old.title_counters(ROOT / 'data/processed/cases.jsonl')
    cmap, _ = load_citation_map(bench.CMAP)
    sanity, title_coverage = {}, {}
    for corpus_name, laws, policy in (('before', before, 'strict'), ('after', after, 'bracket')):
        mapping = maps[policy]
        available = all_pairs(laws, mapping)
        citations, raw, excluded, case_count = Counter(), 0, 0, 0
        for _, row in gate.jsonl(ROOT / 'data/processed/cases.jsonl'):
            case_count += 1
            for match in CITATION.finditer(row['text']):
                raw += 1
                if noise_reason(match['title']):
                    excluded += 1
                    continue
                citations[gate.legal_key(match['title'], match['number'], mapping)] += 1
        hits = sum(count for pair,count in citations.items() if pair in available)
        pair_hits = sum(pair in available for pair in citations)
        sanity[corpus_name] = {'cases': case_count, 'raw_citation_occurrences': raw, 'noise_excluded': excluded,
                               'eligible_reference_occurrences': citations.total(), 'covered_occurrences': hits,
                               'occurrence_coverage': hits/citations.total(), 'unique_pairs': len(citations),
                               'covered_unique_pairs': pair_hits, 'pair_coverage': pair_hits/len(citations),
                               'method': CITATION.pattern, 'not_a_blind_evaluation': True}
        present, eligible, count = old.processed_catalog(laws)
        title_coverage[corpus_name] = old.coverage(books, present, eligible, cmap)
    # Only metadata is indexed here. This diagnostic never changes the selected rows.
    upstream = defaultdict(list)
    for _, row in gate.jsonl(ingest.POOL):
        title = row['law_ref'][0]['law_title']
        allowed, reason = rag.eligible_law(row, gate.AS_OF)
        upstream[title].append((gate.article_key(row['law_ref'][0]['article_number']), allowed, reason,
                                row.get('law_metadata', {}).get('status'), row.get('law_metadata', {}).get('document_kind')))
    missing = {}
    for corpus_name, laws, policy in (('before', before, 'strict'), ('after', after, 'bracket')):
        mapping = maps[policy]
        available = all_pairs(laws, mapping)
        details = []
        for source in independent:
            row = source['expected']
            key = gate.legal_key(row['law_title'], row['article_number'], mapping)
            if key in available:
                continue
            possible = []
            exact = []
            for title, versions in upstream.items():
                same = gate.legal_key(title, row['article_number'], mapping)[0] == key[0]
                if same or diagnostic_name(title) == diagnostic_name(row['law_title']):
                    v = {'title': title, 'same_alias_entity': same,
                         'statuses': sorted({str(x[3]) for x in versions}),
                         'document_kinds': sorted({str(x[4]) for x in versions}),
                         'has_current_row': any(x[1] for x in versions),
                         'has_current_requested_article': any(x[0] == key[1] and x[1] for x in versions),
                         'ineligibility_reasons': sorted({str(x[2]) for x in versions if not x[1]})}
                    possible.append(v)
                    if same:
                        exact.append(v)
            if exact and not any(v['has_current_row'] for v in exact):
                category = '上游同名仅有非现行或日期不合格版本'
            elif any(v['has_current_requested_article'] for v in exact):
                category = '同实体目标条文存在但域规则未纳入'
            elif any(v['has_current_requested_article'] for v in possible):
                category = '简称或标题写法差异，未获授权新增别名'
            elif exact and any(v['has_current_row'] for v in exact):
                category = '上游有同名现行版本但缺少目标条文'
            else:
                category = '上游采集缺口或非同名标题，离线证据不足'
            details.append({'id': source['id'], **row, 'category': category, 'upstream_candidates': possible,
                            'qualification': '仅按已缓存的版本元数据分类，不等于联网核定法律效力。'})
        missing[corpus_name] = {'count': len(details), 'categories': dict(Counter(r['category'] for r in details)), 'details': details}
    result = {'coverage_matrix': matrix, 'loose_experiment': loose_evidence,
              'S1_non_evaluation_sanity': sanity, 'legacy_title_coverage': title_coverage,
              'independent_missing': missing, 'selection_sha256_before': freeze['selection_sha256'],
              'alias_sha256_before': alias_freeze['alias_sha256'],
              'selection_sha256_after': gate.digest(BASE / 'selection.json'),
              'alias_sha256_after': gate.digest(BASE / 'alias_map_w34.json'),
              'diagnostic_did_not_change_selection': gate.digest(BASE / 'selection.json') == freeze['selection_sha256'],
              'diagnostic_did_not_change_aliases': gate.digest(BASE / 'alias_map_w34.json') == alias_freeze['alias_sha256'],
              'external_requests': 0, 'provider_response_calls': 0, 'human_reviewed': 0, 'actual_model': None}
    gate.atomic_json(BASE / 'diagnostics.json', result)
    gate.atomic_json(BASE / 'independent_missing_before.json', missing['before'])
    gate.atomic_json(BASE / 'independent_missing_after.json', missing['after'])
    gate.atomic_json(BASE / 'coverage_matrix.json', matrix)
    gate.atomic_json(BASE / 'loose_experiment.json', loose_evidence)
    print(json.dumps({'coverage_matrix': matrix, 'loose_gold': loose_result,
                      'missing_categories': missing['after']['categories'], 'S1': sanity}, ensure_ascii=False))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
