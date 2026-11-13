"""Audit known alias expansion against source maps and query text, without labels."""
from collections import Counter
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts import w31_ranking_bench as bench
from scripts import w28_retrieval_gate as gate
from src.rag.citation import family_key,title_key,noise_reason
from src.rag.law_names import LiteralLawNames

def main():
    bench.block_network();out=ROOT/'docs/reports/evidence/W33/rechecks/alias_audit'
    if out.exists():raise ValueError('new output required')
    out.mkdir(parents=True)
    payload=gate.json_file(bench.CMAP);rows=payload['rules']['alias'];counts=Counter();effective=[]
    for row in rows:
        kind='raw_equal' if row['citation']==row['canonical'] else 'family_folded' if family_key(row['citation'])==family_key(row['canonical']) else 'distinct_family'
        counts[kind]+=1
        if kind=='distinct_family':effective.append(row)
    titles=set()
    with bench.LAWS.open(encoding='utf-8') as stream:
        for line in stream:titles.add(json.loads(line)['law_ref'][0]['law_title'])
    names=LiteralLawNames(titles)
    _,queries=gate.bench_gold()
    gold=gate.validated_gold(gate.EVIDENCE/'gold.json');gold_queries,_,_=gate.materialize_gold(gold,ROOT/'data/processed/cases.jsonl')
    _,independent=bench.load_frozen(bench.FREEZE)
    added=[]
    for row in effective:
        target=family_key(row['canonical'])
        if target in {family_key(t) for t in titles} and not noise_reason(row['citation']):added.append(row)
    result={'alias_rows':len(rows),'all_rule_rows':sum(len(v) for v in payload['rules'].values()),'counts':dict(counts),
        'distinct_family_refs_recovered':sum(row['refs_recovered'] for row in effective),'distinct_rows':effective,
        'eligible_distinct_aliases':added,'query_counts':{'gold':len(gold_queries),'independent':len(independent)},
        'source_sha256':gate.digest(bench.CMAP),'external_requests':0,'provider_response_calls':0}
    gate.atomic_json(out/'checks.json',result)
    print(json.dumps({k:result[k] for k in ('alias_rows','all_rule_rows','counts','distinct_family_refs_recovered','query_counts')},ensure_ascii=False))

if __name__=='__main__':main()
