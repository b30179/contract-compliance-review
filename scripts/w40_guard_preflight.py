"""W41 actual-corpus preflight: stop before mkdir, never build a native index."""
from __future__ import annotations
import argparse
import inspect
import json
import os
from pathlib import Path
import secrets
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.rag import index as rag
from src.rag.resources import peak_memory

AS_OF='2026-11-17'


class AcceptedBeforeWrites(RuntimeError):pass


def check(name,laws,indexes,expected_count):
    target,spec=rag._snapshot(laws,indexes,AS_OF)
    count=len(spec['record_hashes'])
    if count!=expected_count:raise ValueError(f'{name}: measured eligible size {count} differs from task fixture {expected_count}')
    def stop_mkdir(path,*args,**kwargs):
        assert path==target,'unexpected directory write'
        raise AcceptedBeforeWrites('preflight passed; stopped before first native-directory write')
    admitted=False;error=None
    with patch.object(Path,'mkdir',autospec=True,side_effect=stop_mkdir) as mkdir, \
         patch.object(rag,'_client',side_effect=AssertionError('native client forbidden')) as native, \
         patch.object(rag,'_seed_incremental',side_effect=AssertionError('native seeding forbidden')) as seed:
        try:rag.build_index(laws,indexes,AS_OF)
        except AcceptedBeforeWrites:admitted=True
        except ValueError as failure:error=str(failure)
    assert native.call_count==seed.call_count==0 and not indexes.exists()
    return {'name':name,'laws_path':str(laws),'source_sha256':spec['source_sha256'],'fingerprint':spec['fingerprint'],
        'eligible_sha256':spec['eligible_sha256'],'input_count':spec['input_count'],'eligible_count':count,'excluded_count':spec['excluded_count'],
        'admitted':admitted,'error':error,'mkdir_intercepts':mkdir.call_count,'native_client_calls':native.call_count,
        'native_seed_calls':seed.call_count,'index_directory_created':indexes.exists(),'native_index_rebuilt':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--phase',choices=['before','after'],required=True);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();out=args.out.resolve();original=Path(os.environ.get('W40_ORIGINAL_ROOT',str(ROOT))).resolve()
    if ROOT==original or not out.is_relative_to(original/'docs/reports/evidence/W41') or out.exists():parser.error('external copy and fresh W41 receipt required')
    work=ROOT/'.runtime'/('w41-preflight-'+secrets.token_hex(6));work.mkdir(parents=True)
    synthetic=work/'explicit-synthetic-25001.jsonl'
    with synthetic.open('x',encoding='utf-8',newline='\n') as stream:
        for number in range(25001):
            row={'record_id':'w41-synthetic-'+str(number),'record_kind':'law','text':'W41合成阈值测试；不是真实法规或业务结论。',
                'source':{'dataset':'china-law-mcp','path':'W41-explicit-synthetic-guard-fixture','record_id':str(number)},
                'raw_fields':{'status':'现行有效'},'law_metadata':{'law_name':'W41合成夹具法','status':'现行有效',
                    'publish_date':'2020-01-01','effective_date':'2020-01-01','version_date':'2020-01-01'},
                'law_ref':[{'law_title':'W41合成夹具法','article_number':'第一条'}]}
            stream.write(json.dumps(row,ensure_ascii=False)+'\n')
    default=inspect.signature(rag.build_index).parameters['max_documents'].default
    expected_default=20000 if args.phase=='before' else 25000
    assert default==expected_default,(default,expected_default)
    cases=[check('default',ROOT/'data/processed/laws.jsonl',work/'default-index',23160),
        check('r5',ROOT/'.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl',work/'r5-index',23784),
        check('synthetic_25001',synthetic,work/'oversize-index',25001)]
    assert [x['admitted'] for x in cases]==([False,False,False] if args.phase=='before' else [True,True,False])
    assert cases[-1]['mkdir_intercepts']==0 and cases[-1]['error']
    result={'phase':args.phase,'as_of':AS_OF,'filter_policy':rag.FILTER_POLICY,'default_max_documents':default,'cases':cases,
        'source_code_sha256':rag._hash_file(ROOT/'src/rag/index.py'),'peak_memory':peak_memory(),
        'method':'Actual JSONL and original _snapshot/eligible_law; build_index executes against a new empty target. Accepted cases stop by sentinel at its first mkdir, before mkdir executes, seeding or native client.',
        'scope':'preflight admission only; no claim that 23k native construction has been resource-validated',
        'native_client_calls':sum(c['native_client_calls'] for c in cases),'native_indexes_rebuilt':0,
        'verification_succeeded':True,'external_requests':0,'provider_response_calls':0,'actual_model':None}
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'phase':args.phase,'default_max_documents':default,'cases':[{k:x[k] for k in ('name','input_count','eligible_count','admitted','error','mkdir_intercepts','native_client_calls')} for x in cases]},ensure_ascii=False))


if __name__=='__main__':main()
