"""Replay the exact original S1 canonicalizer and citation extraction."""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts import w29_narrow_ingest as prior
from scripts import w34_narrow_ingest as ingest
from src.rag.citation import CITATION,noise_reason

BASE=Path(__file__).resolve().parent

def main():
    old_selection=gate.json_file(ingest.SELECTION)
    source=old_selection['sources']['alias']
    location=Path(source['path'])
    if gate.digest(location)!=source['sha256']:
        raise ValueError('historic S1 alias input drift')
    archived=BASE/'legacy_S1_alias_input.json'
    if archived.exists():
        raise ValueError('fresh S1 receipt required')
    archived.write_bytes(location.read_bytes())
    legacy,_=gate.load_aliases(gate.EVIDENCE/'alias_map.json')
    canonical,blocked=prior.canonicalizer(legacy,gate.json_file(archived))
    # This invokes unchanged reference_targets with no evaluation expectations
    # and no S3 rows, so only the original S1 scopes can be emitted.
    scopes,stats=prior.reference_targets(ROOT/'data/processed/cases.jsonl',
        {'samples':[],'probes':[]},canonical,{'rows':[]},{'legal_basis_additions':{}})
    occurrences=Counter()
    for _,row in gate.jsonl(ROOT/'data/processed/cases.jsonl'):
        for match in CITATION.finditer(row['text']):
            if not noise_reason(match['title']):
                occurrences[(canonical(match['title']),gate.article_key(match['number']))]+=1
    if set(occurrences)!=set(scopes):
        raise ValueError('S1 occurrence extraction differs from reference_targets')
    result={}
    for name,laws in (('before',ingest.PRIOR),('after',ingest.WORK/'data/processed/laws.jsonl')):
        available={prior.row_pair(row,canonical) for _,row in gate.jsonl(laws)}
        hits=sum(count for pair,count in occurrences.items() if pair in available)
        pairs=sum(pair in available for pair in occurrences)
        result[name]={'cases':stats['cases'],'raw_citation_occurrences':stats['citation_occurrences'],
            'noise_excluded':stats['noise_occurrences_excluded'],
            'eligible_reference_occurrences':occurrences.total(),'covered_occurrences':hits,
            'occurrence_coverage':hits/occurrences.total(),'unique_pairs':len(occurrences),
            'covered_unique_pairs':pairs,'pair_coverage':pairs/len(occurrences),
            'laws_sha256':gate.digest(laws),'not_a_blind_evaluation':True}
    receipt={'before':result['before'],'after':result['after'],'original_S1_stats':stats,
        'canonicalizer_source_sha256':gate.digest(ROOT/'scripts/w29_narrow_ingest.py'),
        'historic_alias_input':{'original_path':source['path'],'sha256':source['sha256'],
                               'archived_path':archived.relative_to(ROOT).as_posix()},
        'blocked_predecessor_aliases':blocked,'same_canonicalizer_before_after':True,
        'scope':'Original S1 extraction/canonicalizer, no neighbor expansion in the coverage denominator.',
        'strict_gate_identity_comparison':'diagnostics.json/S1_non_evaluation_sanity is separate; it uses strict legal_key.',
        'external_requests':0,'provider_response_calls':0,'no_admission_change':True}
    gate.atomic_json(BASE/'S1_sanity.json',receipt)
    print(json.dumps(result,ensure_ascii=False))
    return 0

if __name__=='__main__':
    raise SystemExit(main())
