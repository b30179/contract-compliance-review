"""Inspect unchanged lexical ANN tail variation; never changes evaluation labels."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts import w31_ranking_bench as bench
from scripts import w28_retrieval_gate as gate
from src.rag.index import ranking_policy

def main():
    bench.block_network();base=ROOT/'docs/reports/evidence/W33'
    before=gate.json_file(base/'before/ranking/lexical/independent/checks.json')
    after=gate.json_file(base/'after/ranking/lexical/independent/checks.json')
    selected=[(left,right) for left,right in zip(before['cases'],after['cases']) if left!=right]
    _,frozen=bench.load_frozen(bench.FREEZE);queries={row['id']:row['query'] for row in frozen}
    out=base/'controls/lexical_repeats'
    if out.exists():raise ValueError('new diagnostic directory required')
    out.mkdir(parents=True);repeats=[]
    for iteration in range(3):
        rows=[]
        with ranking_policy('lexical'):
            with gate.read_only_retriever(bench.LAWS,bench.INDEXES,gate.AS_OF) as (retriever,_):
                for left,right in selected:
                    rows.append({'id':left['id'],'returned':gate.ranked(retriever,queries[left['id']],10),
                        'production_returned':gate.ranked(retriever,queries[left['id']],3)})
        repeats.append({'iteration':iteration+1,'cases':rows})
    varied=[]
    for left,right in selected:
        observations=[left['returned'],right['returned']]+[next(row for row in r['cases'] if row['id']==left['id'])['returned'] for r in repeats]
        signatures={tuple(row['record_id'] for row in observed) for observed in observations}
        varied.append({'id':left['id'],'unique_top10_lists_including_before_after':len(signatures),
            'all_production_top3_equal':all(next(row for row in r['cases'] if row['id']==left['id'])['production_returned']==left['production_returned'] for r in repeats),
            'before_expected':left['expected'],'after_expected':right['expected']})
    gate.atomic_json(out/'checks.json',{'selection':'only pre-existing lexical control rows with raw candidate differences; original 108-pair evaluation unchanged',
        'index_code_sha256':gate.digest(ROOT/'src/rag/index.py'),'input_freeze_sha256':gate.digest(bench.FREEZE),
        'before_sha256':gate.digest(base/'before/ranking/lexical/independent/checks.json'),
        'after_sha256':gate.digest(base/'after/ranking/lexical/independent/checks.json'),
        'observations':varied,'repeats':repeats,'external_requests':0,'provider_response_calls':0,
        'limits':'tail-candidate variation is preserved; no assertion that all raw control JSON is byte-identical'})
    print(json.dumps({'observations':varied,'external_requests':0},ensure_ascii=False))

if __name__=='__main__':main()
