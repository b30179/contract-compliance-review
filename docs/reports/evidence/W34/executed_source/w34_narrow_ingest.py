"""Preserve frozen W29 S0/S1/S2/S3 bytes and append rule-selected S4 rows.

S0 全留；新增只收 S1±邻条、S2、S3 新法直接引文与所供废止依据；不跨继受法平移条号。
The historic scopes above are retained verbatim by retaining the complete r5
corpus and its original admission receipt. S4 reads only upstream rows, domain
rule fields and the unchanged eligibility predicate. Rule entries are compared
AFTER selection; they never determine admission. No evaluation file is opened.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w29_narrow_ingest as old
from src.rag import index as rag
from src.rag.citation import load_citation_map

VERSION = 'w34-narrow-20261114-v1'
WORK = ROOT / '.runtime/w34/narrow-20261114-v1'
EVIDENCE = ROOT / 'docs/reports/evidence/W34'
PRIOR = ROOT / '.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl'
POOL = ROOT / '.runtime/w29/ingest-20261111-r4/data/processed/laws.jsonl'
RULE = ROOT / 'docs/plans/w34_s4_domain_rule_20261114.json'
SELECTION = ROOT / 'docs/reports/evidence/W29/narrow_ingest_20261111_r5/selection.json'
CMAP = ROOT / 'docs/reports/evidence/W29/citation_map_20261111_v3_r5/citation_map.json'
RULE_FIELDS = ('rule_version', 'as_of', 'tier_a_markers', 'tier_b_markers',
               'contract_subdomain_markers', 'topic_domains', 'blacklist')
INPUT_HASHES = {
    'prior': '648b74321051b37a48a621bee6afbcc6dacde64c3c377d7ad1d9eb6a4cc7a151',
    'pool': '14ec79f6d96384665db82c5c8b6e1d72b9cde631dfc3d71ea84df986dcd1b05d',
    'rule': '195cfc161206229e2059306fe6a80f39384935bed6976753f432d6ab686885ed',
}
LIMIT_CHANGES = [
    {'location': 'prepare candidate_rows upper bound', 'old': 30000, 'new': 50000,
     'predicate': 'candidate_rows >= limit rejects', 'reason': 'Owner-approved domain S4 expansion; no silent sampling.',
     'approval': 'docs/plans/毕设-W34-Codex-开工指令-2026-11-14.md §3.3'},
    {'location': 'admission index_below_30000 -> index_below_50000', 'old': 30000, 'new': 50000,
     'predicate': 'indexed_count < limit', 'reason': 'Same owner-approved S4 corpus size limit only.',
     'approval': 'docs/plans/毕设-W34-Codex-开工指令-2026-11-14.md §3.3'},
]

def source(path):
    return {'path': path.relative_to(ROOT).as_posix(), 'sha256': gate.digest(path)}

def selector(title, rule):
    """Literal title markers only; document currentness is checked separately."""
    if any(word in title for word in rule['blacklist']):
        return None
    domains = sorted(name for name, words in rule['topic_domains'].items() if any(word in title for word in words))
    if not domains:
        return None
    if any(word in title for word in rule['tier_a_markers']):
        return 'A', domains
    if (any(word in title for word in rule['tier_b_markers'])
            and any(word in title for word in rule['contract_subdomain_markers'])):
        return 'B', domains
    return None

def pairs(row, aliases):
    return [gate.legal_key(ref['law_title'], ref['article_number'], aliases) for ref in row['law_ref']]

def entry_tuple(title, row):
    return title, tuple(row['article']), row['tier'], tuple(row['domains'])

def prepare():
    if WORK.exists() or (EVIDENCE / 'selection.json').exists():
        raise ValueError('fresh fixed W34 workspace required; no existing data is overwritten')
    inputs = {'prior': PRIOR, 'pool': POOL, 'rule': RULE}
    for name, path in inputs.items():
        if gate.digest(path) != INPUT_HASHES[name]:
            raise ValueError('input hash drift: ' + name)
    document = gate.json_file(RULE)
    rule = {name: document[name] for name in RULE_FIELDS}
    if rule['as_of'] != gate.AS_OF or rule['rule_version'] != 'S4-domain-v4':
        raise ValueError('unapproved domain rule version/date')
    previous = gate.json_file(SELECTION)
    if previous['scope_policy'] != 'S0 全留；新增只收 S1±邻条、S2、S3 新法直接引文与所供废止依据；不跨继受法平移条号。':
        raise ValueError('historic S0-S3 policy drift')
    s0_manifest = gate.json_file(Path(previous['baseline_directory']) / 'manifest.json')
    frozen_s0 = s0_manifest['record_hashes']
    aliases, _ = gate.load_aliases(gate.EVIDENCE / 'alias_map.json')
    cmap, _ = load_citation_map(CMAP)
    aliases = cmap.article_aliases(aliases)
    target = WORK / 'data/processed/laws.jsonl'
    target.parent.mkdir(parents=True)
    parts = target.parent / 'parts'
    parts.mkdir()
    seen_ids, seen_pairs, s0_seen = set(), set(), {}
    original_ids, additions = [], []
    counts, exclusion, tier_rows, domain_rows = Counter(), Counter(), Counter(), Counter()
    entries = defaultdict(list)
    part = None
    rows = 0
    try:
        with target.open('xb') as output:
            def write(line):
                nonlocal part, rows
                if rows % 20000 == 0:
                    if part:
                        part.close()
                    part = (parts / f'part-{rows//20000+1:04d}.jsonl').open('xb')
                if not line.endswith(b'\n'):
                    raise ValueError('source line lacks newline; refuse byte changes')
                output.write(line)
                part.write(line)
                rows += 1

            with PRIOR.open('rb') as stream:
                for line in stream:
                    row = json.loads(line)
                    identity = row['record_id']
                    if identity in seen_ids:
                        raise ValueError('duplicate frozen row')
                    if not rag.eligible_law(row, gate.AS_OF)[0]:
                        raise ValueError('frozen S0-S3 eligibility changed')
                    seen_ids.add(identity)
                    original_ids.append(identity)
                    seen_pairs.update(pairs(row, aliases))
                    if identity in frozen_s0:
                        s0_seen[identity] = hashlib.sha256(rag._json(row).encode('utf-8')).hexdigest()
                    write(line)
            if rows != previous['candidate_rows'] or s0_seen != frozen_s0:
                raise ValueError('frozen S0-S3 rows or S0 identities changed')
            prior_rows = rows
            with POOL.open('rb') as stream:
                for line in stream:
                    row = json.loads(line)
                    counts['pool_rows'] += 1
                    if row['record_id'] in seen_ids:
                        exclusion['existing_record_id'] += 1
                        continue
                    allowed, reason = rag.eligible_law(row, gate.AS_OF)
                    if not allowed:
                        exclusion['ineligible:' + reason] += 1
                        continue
                    ref = row['law_ref'][0]
                    title = ref['law_title']
                    selected = selector(title, rule)
                    if selected is None:
                        exclusion['outside_domain_rule'] += 1
                        continue
                    key = pairs(row, aliases)[0]
                    if key in seen_pairs:
                        exclusion['existing_entity_article'] += 1
                        continue
                    tier, domains = selected
                    seen_ids.add(row['record_id'])
                    seen_pairs.add(key)
                    entries[title].append({'article': list(gate.article_key(ref['article_number'])),
                                           'tier': tier, 'domains': domains})
                    tier_rows[tier] += 1
                    domain_rows.update(domains)
                    additions.append({'record_id': row['record_id'], 'law_title': title,
                                      'article_number': ref['article_number'], 'tier': tier, 'domains': domains,
                                      'scopes': ['S4'], 'record_sha256': hashlib.sha256(rag._json(row).encode('utf-8')).hexdigest(),
                                      'source': row['source'], 'law_metadata': row['law_metadata']})
                    write(line)
    finally:
        if part:
            part.close()
    if rows >= 50000:
        raise ValueError('S0-S4 corpus not below authorized 50000; no silent sampling')
    if counts['pool_rows'] != sum(exclusion.values()) + len(additions):
        raise ValueError('upstream row accounting mismatch')
    # The admission decision and corpus bytes are now complete. Only now is the
    # owner's descriptive entries list read for a separate cross-check.
    calculated = Counter(entry_tuple(title, row) for title, values in entries.items() for row in values)
    supplied = Counter(entry_tuple(title, row) for title, values in document['entries'].items() for row in values)
    differences = {'missing_from_recomputed': [list(value) for value in sorted((supplied-calculated).elements())],
                   'additional_recomputed': [list(value) for value in sorted((calculated-supplied).elements())]}
    titles = sorted({ref['law_title'] for _, row in gate.jsonl(target) for ref in row['law_ref']})
    tier_titles = {tier: sum(any(v['tier'] == tier for v in values) for values in entries.values()) for tier in ('A', 'B')}
    result = {'version': VERSION, 'as_of': gate.AS_OF, 'candidate': source(target),
              'workspace': WORK.relative_to(ROOT).as_posix(), 'candidate_rows': rows, 'law_titles': len(titles),
              'prior_rows': prior_rows, 'S0_rows': len(s0_seen), 'S0_hashes_preserved': s0_seen == frozen_s0,
              'S0_S3_original_rows_preserved_verbatim': True, 'S0_S3_original_id_sha256':
                  hashlib.sha256('\n'.join(original_ids).encode('utf-8')).hexdigest(),
              'S0_S3_scope_policy_verbatim': previous['scope_policy'],
              'S0_S3_scope_memberships_unchanged': previous['scope_memberships_nonexclusive'],
              'S4_added_titles': len(entries), 'S4_added_rows': len(additions),
              'S4_titles_by_tier': tier_titles, 'S4_rows_by_tier': dict(tier_rows),
              'S4_rows_by_domain_nonexclusive': dict(domain_rows),
              'pool_rows': counts['pool_rows'], 'exclusions': dict(exclusion),
              'S4_rule_fields_used': rule, 'rule_entries_used_for_selection': False,
              'rule_manifest_sha256_descriptive_only': document['manifest_sha256'],
              'rule_entries_comparison': differences, 'rule_entries_equal': calculated == supplied,
              'parts': (rows+19999)//20000, 'max_part_rows': min(rows, 20000),
              'threshold_changes': LIMIT_CHANGES, 'original_30000_would_reject': rows >= 30000,
              'inputs': {name: source(path) for name, path in inputs.items()},
              'historic_selection': source(SELECTION), 'generator': source(Path(__file__)),
              'evaluation_inputs_read_for_S4': 0, 'independent_inputs_read_for_admission': 0,
              'external_requests': 0, 'provider_response_calls': 0,
              'admitted_additions': additions, 'controller_memory': old.peak_memory()}
    gate.atomic_json(EVIDENCE / 'selection.json', result)
    gate.atomic_json(EVIDENCE / 's4_recomputed_entries.json', {k: sorted(v, key=lambda r: tuple(r['article'])) for k,v in sorted(entries.items())})
    gate.atomic_json(EVIDENCE / 'selection_frozen.json', {
        'candidate': result['candidate'], 'selection_sha256': gate.digest(EVIDENCE / 'selection.json'),
        'entries_sha256': gate.digest(EVIDENCE / 's4_recomputed_entries.json'),
        'generator_sha256': gate.digest(Path(__file__)), 'no_evaluation_input': True})
    print(json.dumps({k: result[k] for k in ('candidate_rows', 'law_titles', 'S4_added_titles', 'S4_added_rows',
                                            'S4_titles_by_tier', 'S4_rows_by_tier', 'rule_entries_equal',
                                            'original_30000_would_reject')}, ensure_ascii=False))
    return 0

def build(phase):
    selection = gate.json_file(EVIDENCE / 'selection.json')
    laws = ROOT / selection['candidate']['path']
    if gate.digest(laws) != selection['candidate']['sha256']:
        raise ValueError('selected corpus changed')
    indexes = WORK / ('pilot/indexes' if phase == 'pilot' else 'indexes')
    profile = EVIDENCE / (phase + '_build.json')
    if indexes.exists() or profile.exists():
        raise ValueError('fresh index output required')
    rows = selection['candidate_rows']
    if phase == 'pilot':
        pilot = WORK / 'pilot/laws.jsonl'
        pilot.parent.mkdir(parents=True)
        rows = 0
        with laws.open('rb') as stream, pilot.open('xb') as output:
            for line in stream:
                row = json.loads(line)
                if int(hashlib.sha256(row['record_id'].encode()).hexdigest()[:8], 16) % 4 == 0:
                    output.write(line)
                    rows += 1
        laws = pilot
    else:
        pilot = gate.json_file(EVIDENCE / 'pilot_build.json')
        if not pilot['accepted']:
            raise ValueError('pilot must pass before full build')
    began = perf_counter()
    built = rag.build_index(laws, indexes, gate.AS_OF, batch_size=64)
    memory = old.peak_memory()
    result = {'version': VERSION, 'phase': phase, 'rows': rows, 'laws': source(laws),
              'index_root': indexes.relative_to(ROOT).as_posix(), 'wall_seconds': round(perf_counter()-began, 3),
              'index': {k: built[k] for k in ('fingerprint', 'indexed_count', 'build_mode', 'incremental_from',
                       'updated_record_count', 'removed_record_count', 'embedding_batch_size', 'max_embedding_batch_count')},
              'memory': memory, 'batch_size': 64, 'shard_limit': 20000,
              'threshold_changes': LIMIT_CHANGES, 'external_requests': 0, 'provider_response_calls': 0,
              'generator': source(Path(__file__)), 'accepted': built['indexed_count'] == rows
                  and built['max_embedding_batch_count'] <= 64 and memory['peak_working_set_bytes'] <= 1300000000}
    gate.atomic_json(profile, result)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return 0 if result['accepted'] else 1

def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['prepare', 'pilot', 'full'])
    a = p.parse_args()
    return prepare() if a.action == 'prepare' else build(a.action)

if __name__ == '__main__':
    raise SystemExit(main())
