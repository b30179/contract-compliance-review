"""Read-only source, split overlap, parser and original-query audits for W35."""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from scripts import w35_ccl_bench as bench
from scripts import w28_retrieval_gate as gate
from src.rag.citation import CITATION

BASE=Path(__file__).resolve().parent

def main():
    files={}
    splits={}
    hashes={}
    for split in ('train','dev','test'):
        path=bench.DATA/(split+'.json')
        rows=gate.json_file(path)
        counter=Counter(bench.text_digest(row['contract_clause']) for row in rows)
        hashes[split]=set(counter)
        parsed=sum(bench.parse_reference(row.get('law_reference')) is not None for row in rows)
        files[path.relative_to(ROOT).as_posix()]=gate.digest(path)
        splits[split]={'rows':len(rows),'unique_clauses':len(counter),
            'duplicate_occurrences':len(rows)-len(counter),
            'reference_parsed_rows':parsed,'unparsed_rows':len(rows)-parsed,
            'parse_success_rate':parsed/len(rows),
            'original_queries_with_adjacent_book_article':sum(CITATION.search(row['contract_clause']) is not None for row in rows),
            'query_policy':'exact original clause; no law_reference appended',
            'source_sha256':gate.digest(path)}
    for name in ('candidate_law_4327.json','README.md','LICENSE'):
        path=bench.DATA/name
        files[path.relative_to(ROOT).as_posix()]=gate.digest(path)
    manifests=gate.json_file(ROOT/'data/processed/ccl_split_manifest.json')
    result={'dataset':'CCL-DRR','upstream':'https://github.com/im1129/CCL-DRR','license':'MIT',
        'local_path':bench.DATA.relative_to(ROOT).as_posix(),'source_files_sha256':files,
        'splits':splits,'exact_original_text_hash_intersections':{
            'train_dev':len(hashes['train']&hashes['dev']),
            'train_test':len(hashes['train']&hashes['test']),
            'dev_test':len(hashes['dev']&hashes['test'])},
        'union_unique_clauses':len(set.union(*hashes.values())),
        'processed_manifest':{'path':'data/processed/ccl_split_manifest.json',
            'sha256':gate.digest(ROOT/'data/processed/ccl_split_manifest.json'),
            'source_records':manifests['source_records'],'unique_groups':manifests['unique_groups'],
            'duplicate_groups':len(manifests['duplicate_groups']),
            'cross_split_groups':sum(row['cross_split'] for row in manifests['duplicate_groups']),
            'within_split_duplicate_groups':sum(not row['cross_split'] for row in manifests['duplicate_groups']),
            'reprocessed':False},
        'corpora':{},'parser_source_sha256':gate.digest(ROOT/'scripts/w35_ccl_bench.py'),
        'network_access':False,'external_requests':0,'provider_response_calls':0}
    for name,laws in (('r5',ROOT/'.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl'),
                      ('w34',bench.DEFAULT_LAWS)):
        rows=0
        titles=set()
        for _,row in gate.jsonl(laws):
            rows+=1
            titles.update(ref['law_title'] for ref in row['law_ref'])
        result['corpora'][name]={'path':laws.relative_to(ROOT).as_posix(),'rows':rows,
                                'raw_law_titles':len(titles),'sha256':gate.digest(laws),
                                'index_root':(laws.parents[2]/'indexes').relative_to(ROOT).as_posix()}
    gate.atomic_json(BASE/'data_inventory.json',result)
    print(json.dumps({key:result[key] for key in ('splits','exact_original_text_hash_intersections',
                   'union_unique_clauses','processed_manifest','corpora')},ensure_ascii=False))
    return 0

if __name__=='__main__':
    raise SystemExit(main())
