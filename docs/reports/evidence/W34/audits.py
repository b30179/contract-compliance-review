"""W34 post-freeze audit receipts; never supplies records to the generators."""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w34_narrow_ingest as ingest
from src.rag import index as rag
from src.rag.citation import title_key, load_citation_map

BASE = Path(__file__).resolve().parent

def normalized_entry(title, row):
    return gate.name_key(title), tuple(row['article']), row['tier'], tuple(sorted(row['domains']))

def main():
    selection = gate.json_file(BASE / 'selection.json')
    fixed = gate.json_file(BASE / 'selection_frozen.json')
    if gate.digest(BASE / 'selection.json') != fixed['selection_sha256']:
        raise ValueError('selection changed after freeze')
    rule = gate.json_file(ingest.RULE)
    supplied = Counter(normalized_entry(title, row) for title, rows in rule['entries'].items() for row in rows)
    recomputed = gate.json_file(BASE / 's4_recomputed_entries.json')
    observed = Counter(normalized_entry(title, row) for title, rows in recomputed.items() for row in rows)
    added_ids = {row['record_id'] for row in selection['admitted_additions']}
    indexed = defaultdict(list)
    for _, row in gate.jsonl(ingest.POOL):
        if row['record_id'] not in added_ids:
            continue
        ref = row['law_ref'][0]
        result = ingest.selector(ref['law_title'], rule)
        allowed, reason = rag.eligible_law(row, gate.AS_OF)
        if result is None or not allowed:
            raise ValueError('admitted S4 row violates domain/currentness rule')
        tier, domains = result
        key = (gate.name_key(ref['law_title']), gate.article_key(ref['article_number']), tier, tuple(sorted(domains)))
        indexed[key].append({'record_id': row['record_id'], 'eligible': allowed, 'eligibility_reason': reason,
                             'status': row['law_metadata']['status'],
                             'title_domain_hits': {domain: [word for word in rule['topic_domains'][domain] if word in ref['law_title']] for domain in domains},
                             'tier_hits': [word for word in rule['tier_a_markers' if tier == 'A' else 'tier_b_markers'] if word in ref['law_title']],
                             'blacklist_hits': [], 'source': row['source']})
    extra, missing = set(observed)-set(supplied), set(supplied)-set(observed)
    differences = {
        'normalization': 'Comparison only: NFKC+strip titles, domain list order ignored. No alias or corpus change.',
        'supplied_rows': sum(supplied.values()), 'supplied_unique_rows': len(supplied),
        'supplied_duplicate_occurrences': sum(n-1 for n in supplied.values()),
        'recomputed_rows': sum(observed.values()), 'recomputed_unique_rows': len(observed),
        'missing_unique_rows': len(missing), 'extra_unique_rows': len(extra),
        'duplicate_descriptive_entries': [{'entry': list(key), 'occurrences': count} for key,count in sorted(supplied.items()) if count > 1],
        'missing': [list(key) for key in sorted(missing)],
        'extra': [{'entry': list(key), 'reason': '符合规则字段和现行性，描述性 entries 未列出；未按 entries 裁掉。',
                   'source_proofs': indexed[key]} for key in sorted(extra)],
        'all_admitted_rows_pass_same_rule_fields': sum(map(len,indexed.values())) == len(added_ids),
        'selection_sha256_unchanged': gate.digest(BASE / 'selection.json') == fixed['selection_sha256'],
    }
    gate.atomic_json(BASE / 's4_entries_diff.json', differences)
    prefix_hash = hashlib.sha256()
    with (ingest.WORK / 'data/processed/laws.jsonl').open('rb') as stream:
        remaining = ingest.PRIOR.stat().st_size
        while remaining:
            data = stream.read(min(1048576, remaining))
            if not data:
                raise ValueError('new corpus lost old prefix')
            prefix_hash.update(data)
            remaining -= len(data)
    if prefix_hash.hexdigest() != gate.digest(ingest.PRIOR):
        raise ValueError('old S0-S3 bytes were changed')
    gate.atomic_json(BASE / 'S0_S3_preservation.json', {
        'old_sha256': gate.digest(ingest.PRIOR), 'new_prefix_sha256': prefix_hash.hexdigest(),
        'prefix_bytes': ingest.PRIOR.stat().st_size, 'old_rows': selection['prior_rows'],
        'S0_rows': selection['S0_rows'], 'same_original_bytes': True,
        'policy_verbatim': selection['S0_S3_scope_policy_verbatim'],
        'scope_memberships_unchanged': selection['S0_S3_scope_memberships_unchanged']})
    pattern = r'gold\.json|freeze\.json|[\x22\x27]expected[\x22\x27]'
    names = ['scripts/w34_narrow_ingest.py', 'scripts/w34_alias_variants.py',
             'docs/plans/w34_s4_domain_rule_20261114.json']
    command = ['rg', '-n', '--no-heading', '-e', pattern, *names]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    if result.returncode not in (0, 1):
        raise ValueError('grep audit did not execute: ' + result.stderr)
    (BASE / 'leak_grep_stdout.txt').write_text(result.stdout, encoding='utf-8', newline='\n')
    (BASE / 'leak_grep_stderr.txt').write_text(result.stderr, encoding='utf-8', newline='\n')
    audit = {'command': command, 'exit_code': result.returncode, 'reference_count': len(result.stdout.splitlines()),
             'inputs': {name: gate.digest(ROOT/name) for name in names},
             'selector_inputs': ['candidate title', 'approved rule fields', 'eligible_law(row, AS_OF)'],
             'historic_scope_input': 'Frozen r5 bytes; historic S2 used W28 expectations and remains disclosed.',
             'independent_expected_used_for_admission': False, 'rule_entries_used_for_selection': False,
             'admission_frozen_before_posthoc_diagnostics': True,
             'aliases_frozen_sha256': gate.digest(BASE/'alias_map_w34.json')}
    gate.atomic_json(BASE / 'leak_audit.json', audit)
    if audit['reference_count']:
        raise ValueError('evaluation-reference grep matched an admission input')
    mapping, _ = gate.load_aliases(gate.EVIDENCE / 'alias_map.json')
    cmap, _ = load_citation_map(ingest.CMAP)
    mapping = cmap.article_aliases(mapping)
    gold = gate.validated_gold(gate.EVIDENCE / 'gold.json')
    expectations = [row for sample in gold['samples'] for row in sample['expected']]
    functions = {
        'strict': gate.name_key,
        'prefix_only': lambda t: gate.name_key(t).removeprefix('中华人民共和国'),
        'remove_brackets_only': lambda t: re.sub(r'[《》〈〉<>\s]', '', gate.name_key(t)),
        'citation_title_key_loose': title_key,
    }
    probes = {}
    strict_present = None
    for name, normalize in functions.items():
        def key(title, number):
            k = normalize(title)
            return mapping.get(k, k), gate.article_key(number)
        present = {key(ref['law_title'], ref['article_number']) for _,row in gate.jsonl(ingest.PRIOR) for ref in row['law_ref']}
        hits = [key(row['law_title'], row['article_number']) in present for row in expectations]
        if name == 'strict':
            strict_present = hits
        probes[name] = {'total': len(hits), 'in_corpus': sum(hits),
                        'lost_from_strict': [row for row,old_hit,hit in zip(expectations,strict_present,hits) if old_hit and not hit]}
    gate.atomic_json(BASE / 'normalization_probes.json', {
        'experiments': probes, 'fixed_alias_sha256': gate.digest(gate.EVIDENCE/'alias_map.json'),
        'citation_map_sha256': gate.digest(ingest.CMAP),
        'loose_definition': 'Existing citation.title_key removes book marks/whitespace AND the leading national prefix before lookup in the unchanged alias table.',
        'no_production_change': True, 'no_W34_alias_change': True,
        'warning': 'Do not attribute the composite loose result to prefix stripping alone; both experiments are separately measured.'})
    print(json.dumps({'entry_counts': {k:differences[k] for k in ('supplied_rows','supplied_unique_rows','supplied_duplicate_occurrences','recomputed_rows','missing_unique_rows','extra_unique_rows')},
                      'leak_references': audit['reference_count'],
                      'normalization': {k:v['in_corpus'] for k,v in probes.items()}}, ensure_ascii=False))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
