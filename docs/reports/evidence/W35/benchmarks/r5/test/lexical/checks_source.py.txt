"""Offline public CCL-DRR retrieval benchmark; never admits evaluation targets.

Queries are exact contract_clause strings. law_reference is used only for
evaluation. Original rows, including duplicate queries, retain their weight.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts.w30_ranking_bench import block_network
from src.rag import index as rag
from src.rag.citation import load_citation_map
from src.rag.resources import peak_memory

DATA=ROOT/'data/raw/chinese_contracts/CCL-DRR/CCL-DRR-main'
EVIDENCE=ROOT/'docs/reports/evidence/W35'
DEFAULT_LAWS=ROOT/'.runtime/w34/narrow-20261114-v1/data/processed/laws.jsonl'
ALIASES=gate.EVIDENCE/'alias_map.json'
CMAP=ROOT/'docs/reports/evidence/W29/citation_map_20261111_v3_r5/citation_map.json'
SOURCE_NAMES=('scripts/w35_ccl_bench.py','scripts/w28_retrieval_gate.py',
    'scripts/w30_ranking_bench.py','src/rag/index.py','src/rag/ranking.py',
    'src/rag/article_priority.py','src/rag/law_names.py','src/rag/citation.py','src/rag/resources.py')
REFERENCE=re.compile(r'《(?P<title>(?:[^《》\r\n]|《[^《》\r\n]+》){1,160})》'
                     r'[\s:：〈〉《》]*(?P<number>[^\s:：〈〉《》]+)')

def display(path):
    path=Path(path).resolve()
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.as_posix()

def text_digest(text):
    return sha256(text.encode('utf-8')).hexdigest()

def parse_reference(value):
    """First bracketed title and adjacent token only; no semantic guessing."""
    if not isinstance(value,str) or not value.strip():
        return None
    match=REFERENCE.search(value)
    if match is None or not match['title'].strip():
        return None
    number=match['number']
    normalized=gate.article_key(number)
    if not isinstance(normalized,tuple) or normalized[0]<=0:
        return None
    return {'law_title':match['title'].strip(),'article_number':number}

def create_parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--split',choices=['test','dev'],required=True)
    p.add_argument('--mode',choices=['lexical','prior','prior_law'],required=True)
    p.add_argument('--limit',type=int,default=0,help='0 means all rows, otherwise first N rows without filtering')
    p.add_argument('--laws',type=Path,default=DEFAULT_LAWS)
    p.add_argument('--index-root',type=Path,help='default: the selected laws workspace/indexes')
    p.add_argument('--data-root',type=Path,default=DATA)
    p.add_argument('--out',type=Path,required=True)
    return p

def prepare_rows(rows,split,limit):
    if not isinstance(rows,list):
        raise ValueError('CCL split must be a JSON array')
    selected=rows[:limit] if limit else rows
    prepared=[]
    for index,row in enumerate(selected,1):
        if not isinstance(row,dict):
            raise ValueError(f'CCL row {index} must be an object')
        query=row.get('contract_clause')
        if not isinstance(query,str) or not query.strip():
            raise ValueError(f'CCL row {index} has no nonempty contract_clause')
        prepared.append({'id':f'ccl:{split}:row-{index:06d}', 'source_row':index,
            'source_id':row.get('id'),'variation_id':row.get('variation_id'),
            'query':query,'query_sha256':text_digest(query),
            'reference_sha256':text_digest(row['law_reference']) if isinstance(row.get('law_reference'),str) else None,
            'expected':parse_reference(row.get('law_reference'))})
    return prepared

def evaluate_cases(prepared,retriever,normalized,aliases,progress=None):
    cases=[]
    for index,row in enumerate(prepared,1):
        common={key:row[key] for key in ('id','source_row','source_id','variation_id','query_sha256','reference_sha256')}
        common['query_characters']=len(row['query'])
        if row['expected'] is None:
            cases.append({**common,'parse_status':'unparsed','reason':'law_reference has no valid first title/article token',
                          'returned':[],'production_returned':[],'expected':[]})
        else:
            target=row['expected']
            available=sorted(normalized.get(gate.legal_key(target['law_title'],target['article_number'],aliases),()))
            returned=gate.ranked(retriever,row['query'],10) if available else []
            production=gate.ranked(retriever,row['query'],3) if available else []
            cases.append({**common,'parse_status':'parsed','returned':returned,'production_returned':production,
                          'expected':[gate.expectation(target,available,returned,production,aliases)]})
        if progress and (index%50==0 or index==len(prepared)):
            progress(index,len(prepared))
    return cases

def make_receipt(*,mode,split,rows,source_rows,cases,corpus,index,seconds,memory):
    if rows!=len(cases):
        raise ValueError('receipt row count does not match retained cases')
    parsed=sum(case['parse_status']=='parsed' for case in cases)
    coverage,recall=gate.summarize(cases) if parsed else (None,None)
    status='no_parseable_references' if not parsed else 'no_judged_pairs' if not recall['judged_pairs'] else 'measured'
    return {'version':'w35-ccl-bench-v1','status':status,
            'mode':mode,'split':split,'rows':rows,'source_rows':source_rows,
            'parsed_rows':parsed,'unparsed_rows':rows-parsed,
            'parse_success_rate':parsed/rows if rows else None,
            'unparsed':[{'id':case['id'],'source_row':case['source_row'],'reference_sha256':case['reference_sha256'],
                         'reason':case['reason']} for case in cases if case['parse_status']=='unparsed'],
            'coverage':coverage,'recall':recall,'corpus':corpus,'index':index,'cases':cases,
            'seconds':seconds,'peak_memory':memory,'as_of':gate.AS_OF,'network_access':False,
            'external_requests':0,'provider_response_calls':0,'actual_model':None,'human_reviewed':0,
            'new_index_builds':0,'formal_writes':0,'activated':False,
            'query_policy':'exact original contract_clause; no reference, label, analysis or summary appended',
            'duplicate_policy':'original split rows retained with original weight; no preprocessing or deduplication',
            'judged_policy':'unparsed excluded; parsed but absent expectations retained in coverage and excluded from judged_pairs'}

def run(args):
    began=time.perf_counter()
    data_file=args.data_root/(args.split+'.json')
    data=gate.json_file(data_file)
    prepared=prepare_rows(data,args.split,args.limit)
    sources={name:gate.digest(ROOT/name) for name in SOURCE_NAMES}
    aliases,alias_info=gate.load_aliases(ALIASES)
    cmap,cmap_info=load_citation_map(CMAP)
    aliases=cmap.article_aliases(aliases)
    parsed=sum(row['expected'] is not None for row in prepared)
    corpus,index,workers=None,None,[]
    if parsed:
        normalized,_,_,summary=gate.load_corpus(args.laws,aliases,[])
        corpus={**summary,'path':display(args.laws)}
        def progress(done,total):
            value={'mode':args.mode,'split':args.split,'processed_rows':done,'rows':total,
                   'seconds':round(time.perf_counter()-began,3),'completed':False}
            gate.atomic_json(args.out.with_name(args.out.stem+'.progress.json'),value)
            print(json.dumps(value,ensure_ascii=False),flush=True)
        with rag.ranking_policy(args.mode) as workers:
            with gate.read_only_retriever(args.laws,args.index_root,gate.AS_OF) as (retriever,index):
                cases=evaluate_cases(prepared,retriever,normalized,aliases,progress)
    else:
        # No retrieval attempt and no zero-hit quality claim when parsing fails.
        cases=evaluate_cases(prepared,None,{},aliases)
    result=make_receipt(mode=args.mode,split=args.split,rows=len(prepared),source_rows=len(data),
        cases=cases,corpus=corpus,index=index,seconds=round(time.perf_counter()-began,6),memory=peak_memory())
    result.update(limit_requested=args.limit,full_split=len(prepared)==len(data),
        dataset={'name':'CCL-DRR','path':display(data_file),'sha256':gate.digest(data_file),
                 'upstream':'https://github.com/im1129/CCL-DRR','license':'MIT',
                 'source_columns_used':['contract_clause','law_reference','id','variation_id']},
        alias_table={**alias_info,'path':display(ALIASES)},citation_map={**cmap_info,'path':display(CMAP)},
        index_root=display(args.index_root),worker_profiles=workers,code_sha256=sources,
        code_unchanged=all(gate.digest(ROOT/name)==digest for name,digest in sources.items()))
    if not result['code_unchanged']:
        result['status']='source_changed'
    gate.atomic_json(args.out,result)
    gate.atomic_json(args.out.with_name(args.out.stem+'.progress.json'),
                     {'mode':args.mode,'split':args.split,'processed_rows':len(prepared),'rows':len(prepared),
                      'completed':True,'status':result['status'],'receipt_sha256':gate.digest(args.out)})
    print(json.dumps({key:result[key] for key in ('status','mode','split','rows','parsed_rows','unparsed_rows',
        'coverage','recall','seconds','peak_memory','network_access')},ensure_ascii=False),flush=True)
    return 0 if result['status']=='measured' else 2

def main(argv=None):
    parser=create_parser()
    args=parser.parse_args(argv)
    if args.limit<0:
        parser.error('--limit must be nonnegative')
    args.out=args.out.resolve()
    args.laws=args.laws.resolve()
    args.data_root=args.data_root.resolve()
    args.index_root=args.index_root.resolve() if args.index_root else args.laws.parents[2]/'indexes'
    if not args.out.is_relative_to(EVIDENCE) or args.out.exists():
        parser.error('--out must be a fresh file under docs/reports/evidence/W35')
    snapshot=args.out.with_name(args.out.stem+'_source.py.txt')
    if snapshot.exists():
        parser.error('source snapshot already exists; use a new output label')
    args.out.parent.mkdir(parents=True,exist_ok=True)
    snapshot.write_bytes(Path(__file__).read_bytes())
    block_network()
    try:
        return run(args)
    except Exception as error:
        result={'status':'input_error','reason':str(error),'mode':args.mode,'split':args.split,
                'rows':None,'coverage':None,'recall':None,'corpus':None,'index':None,'cases':[],
                'network_access':False,'as_of':gate.AS_OF,'external_requests':0,'provider_response_calls':0,
                'code_sha256':gate.digest(Path(__file__))}
        gate.atomic_json(args.out,result)
        print(json.dumps(result,ensure_ascii=False),file=sys.stderr)
        return 2

if __name__=='__main__':
    raise SystemExit(main())
