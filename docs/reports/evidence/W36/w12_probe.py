"""Measure W12 only after the public-text map is frozen; never changes that map."""
from collections import Counter
from pathlib import Path
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate

BASE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase',choices=('before','after'),required=True)
    args = parser.parse_args()
    freeze = gate.json_file(BASE/'map_freeze.json')
    if gate.digest(BASE/'rule_basis_map.json')!=freeze['map_sha256']:
        raise ValueError('frozen rule map changed')
    from scripts.w12_risk_clause_bench import A_SAMPLES,B_SAMPLES
    samples = list(A_SAMPLES)+list(B_SAMPLES)
    from src.agents.compliance_checker import RULES,evaluate_rules
    from src.agents.rule_basis import _RULE_BASIS
    if args.phase=='after':
        from src.agents.rule_statute_basis import attach_statute_basis
    aliases,_ = gate.load_aliases(gate.EVIDENCE/'alias_map.json')
    laws = ROOT/'.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl'
    normalized,_,_,_ = gate.load_corpus(laws,aliases,[])
    gold = gate.json_file(BASE/'before/ranking/gold.json')
    baseline = {case['id']:case for case in gold['cases']}
    counts,occurrences,rows,expectations,source_keys = Counter(),Counter(),[],[],{}
    for sample in samples:
        hits = evaluate_rules(sample['clause_quote'])
        identifiers = list(dict.fromkeys(hit['rule_id'] for hit in hits))
        counts.update(identifiers)
        occurrences.update(hit['rule_id'] for hit in hits)
        case = baseline[sample['id']]
        finding = {'text':sample['clause_quote'],'matched_rules':hits,'candidates':case['returned']}
        before = gate.text_digest(json.dumps(finding['candidates'],sort_keys=True,ensure_ascii=False))
        if args.phase=='after':
            finding['statute_basis'] = attach_statute_basis(finding)
        attached = finding.get('statute_basis') or {}
        groups = attached.get('entries',[])
        keys = {gate.legal_key(item['law_title'],item['article_number'],aliases)
                for entry in groups for item in entry['statutes']}
        parsed,unresolved = gate.parse_basis(sample['basis'])
        for item in parsed:
            key = gate.legal_key(item['law_title'],item['article_number'],aliases)
            source_keys[key] = {'law_title':item['law_title'],'article_number':item['article_number'],
                                'corpus_key':key,'in_corpus':key in normalized}
        expectations.extend(case['expected'])
        rows.append({'id':sample['id'],'clause_quote':sample['clause_quote'],'matched_rule_ids':identifiers,
                     'rule_match_count':len(hits),'rule_statute_counts':{entry['rule_id']:len(entry['statutes']) for entry in groups},
                     'statute_count':sum(len(entry['statutes']) for entry in groups),'unique_statute_count':len(keys),
                     'statute_basis':attached,'retrieval_candidate_count':len(finding['candidates']),
                     'candidates_unchanged':before==gate.text_digest(json.dumps(finding['candidates'],sort_keys=True,ensure_ascii=False)),
                     'w12_unresolved_basis_segments':unresolved})
    result = {'phase':args.phase,'samples':rows,'sample_count':len(samples),
        'sample_group_counts':{'A':len(A_SAMPLES),'B':len(B_SAMPLES)},
        'scope':'all existing W12 A and B rows, no new or modified sample',
        'rule_sample_hit_counts':{r['rule_id']:counts[r['rule_id']] for r in RULES},
        'rule_occurrence_counts':{r['rule_id']:occurrences[r['rule_id']] for r in RULES},
        'expected_pairs':len(expectations),'expected_in_corpus':sum(r['status']!='not_in_corpus' for r in expectations),
        'expected_missing':sum(r['status']=='not_in_corpus' for r in expectations),
        'top10_hits':sum(r['hit_position'] is not None for r in expectations),
        'production_top3_hits':sum(r['production_hit_position'] is not None for r in expectations),
        'w12_public_basis_unique_keys':len(source_keys),
        'w12_public_basis_keys_in_corpus':sum(r['in_corpus'] for r in source_keys.values()),
        'w12_public_basis_inventory':list(source_keys.values()),'legacy_rule_basis_count':len(_RULE_BASIS),
        'map_sha256':freeze['map_sha256'],'map_selected_before_reading_W12':True,
        'all_candidates_unchanged':all(row['candidates_unchanged'] for row in rows),
        'actual_model':None,'external_requests':0,'provider_response_calls':0}
    target = BASE/('w12_all_before.json' if args.phase=='before' else 'rule_basis_attach.json')
    gate.atomic_json(target,result)
    print(json.dumps({k:v for k,v in result.items() if k not in ('samples','w12_public_basis_inventory')},ensure_ascii=False))


if __name__=='__main__':
    main()
