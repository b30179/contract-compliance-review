"""Build one entire real eligible corpus in a new W42 runtime namespace.

Instrumentation delegates every call to the original native client; no mocks,
prebuilt snapshots, sampling, or replacement retrieval path are used.
"""
from __future__ import annotations
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import sys
import time
import traceback
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.w42_runtime_config import load_rag_without_dotenv
rag,settings_scope=load_rag_without_dotenv(ROOT)
from src.rag.resources import peak_memory
from scripts.w42_protection import digest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset',choices=['default','r5'],required=True)
    parser.add_argument('--as-of',default='2026-11-17')
    parser.add_argument('--run-name',required=True)
    args=parser.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',args.run_name):parser.error('ASCII run-name required')
    if Path.cwd().resolve()!=ROOT:parser.error('run from original project root for ASCII relative Chroma persistence')
    work=ROOT/'.runtime/w42/native'/args.run_name;index_root=work/'index'
    if index_root.exists() or (work/'native_result.json').exists():parser.error('fresh native index target required')
    work.mkdir(parents=True,exist_ok=True)
    laws=ROOT/('data/processed/laws.jsonl' if args.dataset=='default' else '.runtime/w29/narrow-20261111-r5/data/processed/laws.jsonl')
    counters={'native_client_calls':0,'seed_function_calls':0,'seed_snapshot_copies':0,'upsert_calls_started':0,
        'upsert_calls_confirmed':0,'rows_confirmed':0,'max_actual_upsert_batch':0,'last_started_batch_rows':0}
    began=time.perf_counter();build_started=None;phase='preflight';result={'dataset':args.dataset,'as_of':args.as_of,
        'laws_path':str(laws),'index_root':str(index_root),'run_name':args.run_name,'completed':False,
        'source_code_sha256':digest(ROOT/'src/rag/index.py'),'instrumentation':'counting proxies delegate unchanged original client/seed/upsert calls','settings_scope':settings_scope,
        'external_requests':0,'provider_response_calls':0,'actual_model':None}
    def event(name,**extra):
        nonlocal phase
        phase=name
        row={'at_utc':datetime.now(timezone.utc).isoformat(),'phase':name,**counters,
            'worker_elapsed_seconds':round(time.perf_counter()-began,6),**extra}
        with (work/'progress.jsonl').open('a',encoding='utf-8',newline='\n') as stream:stream.write(json.dumps(row,ensure_ascii=False)+'\n')
        if name!='upsert_confirmed' or counters['upsert_calls_confirmed']%25==0:
            if name!='upsert_started' or counters['upsert_calls_started']%25==0:print(json.dumps(row,ensure_ascii=False),flush=True)
    native=rag._client;seed=rag._seed_incremental
    class Collection:
        def __init__(self,value):self.value=value
        def __getattr__(self,name):return getattr(self.value,name)
        def upsert(self,*values,**kwargs):
            rows=len(kwargs['ids']);counters['upsert_calls_started']+=1;counters['last_started_batch_rows']=rows
            counters['max_actual_upsert_batch']=max(counters['max_actual_upsert_batch'],rows);event('upsert_started')
            answer=self.value.upsert(*values,**kwargs)
            counters['upsert_calls_confirmed']+=1;counters['rows_confirmed']+=rows;event('upsert_confirmed')
            return answer
    class Client:
        def __init__(self,value):self.value=value
        def __getattr__(self,name):return getattr(self.value,name)
        def get_or_create_collection(self,*values,**kwargs):return Collection(self.value.get_or_create_collection(*values,**kwargs))
    def open_native(path):
        assert Path(path).resolve().is_relative_to(index_root.resolve()),'native writes outside fresh W42 index root'
        counters['native_client_calls']+=1;event('native_client_open')
        return Client(native(path))
    def counted_seed(directory,parent,spec):
        assert Path(directory).resolve().is_relative_to(index_root.resolve())
        counters['seed_function_calls']+=1;event('seed_start')
        answer=seed(directory,parent,spec)
        if answer[1] is not None:counters['seed_snapshot_copies']+=1
        event('seed_done');return answer
    exit_code=0
    try:
        _,spec=rag._snapshot(laws,index_root,args.as_of)
        count=len(spec['record_hashes'])
        result.update(input_count=spec['input_count'],eligible_count=count,excluded_count=spec['excluded_count'],
            source_sha256=spec['source_sha256'],eligible_sha256=spec['eligible_sha256'],fingerprint=spec['fingerprint'],filter_policy=spec['filter_policy'])
        event('build_start',eligible_count=count);build_started=time.perf_counter()
        with patch.object(rag,'_client',side_effect=open_native),patch.object(rag,'_seed_incremental',side_effect=counted_seed):
            manifest=rag.build_index(laws,index_root,args.as_of,batch_size=64,max_documents=25_000)
            build_seconds=time.perf_counter()-build_started
            assert manifest['build_mode']=='fresh' and manifest['incremental_from'] is None
            assert manifest['indexed_count']==manifest['updated_record_count']==count
            assert counters['rows_confirmed']==count and counters['seed_snapshot_copies']==0
            assert manifest['embedding_batch_size']==64 and manifest['max_embedding_batch_count']<=64
            event('build_complete',indexed_count=count)
            query=next(row['text'] for _,row in _jsonl(laws) if rag.eligible_law(row,args.as_of)[0])
            with rag.prepared_snapshot(manifest,laws,index_root),rag.LawRetriever(laws,index_root,args.as_of) as retriever:
                persisted_count=retriever.collection.count();returned=retriever.search(query,top_k=3)
                assert persisted_count==count and returned and all(r['candidate_only'] for r in returned)
            event('reopen_query_verified',persisted_count=persisted_count)
        directory=Path(manifest['index_directory'])
        result.update(completed=True,build_seconds=round(build_seconds,6),build_mode=manifest['build_mode'],
            indexed_count=count,updated_record_count=manifest['updated_record_count'],batch_size=manifest['embedding_batch_size'],
            max_embedding_batch_count=manifest['max_embedding_batch_count'],build_query_verified=manifest['build_query_verified'],
            reopened_persisted_count=persisted_count,reopened_query_returned_count=len(returned),query_sha256=__import__('hashlib').sha256(query.encode()).hexdigest(),
            manifest_path=str(directory/'manifest.json'),manifest_sha256=digest(directory/'manifest.json'),
            native_files=[{'path':str(p.relative_to(work)),'bytes':p.stat().st_size} for p in (directory/'chroma').rglob('*') if p.is_file()])
    except Exception as failure:
        exit_code=1;result.update(error_type=type(failure).__name__,error=str(failure),failed_phase=phase);traceback.print_exc()
    finally:
        result.update(counters=counters,last_phase=phase,worker_seconds=round(time.perf_counter()-began,6),
            peak_memory=peak_memory(),worker_exit_code=exit_code)
        (work/'native_result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
        print(json.dumps({k:result.get(k) for k in ('dataset','completed','eligible_count','indexed_count','build_seconds','worker_seconds','peak_memory','counters','error')},ensure_ascii=False),flush=True)
    return exit_code


def _jsonl(path):
    with path.open(encoding='utf-8') as stream:
        for number,line in enumerate(stream,1):
            if line.strip():yield number,json.loads(line)


if __name__=='__main__':raise SystemExit(main())
