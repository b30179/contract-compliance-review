"""New external <=20k real-law shard; reject 20,001 before opening Chroma."""
from __future__ import annotations
import argparse
import inspect
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.rag import index as rag
from src.rag.resources import peak_memory


def digest(path):
    h=sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();out=args.out.resolve()
    original=Path(os.environ.get('W40_ORIGINAL_ROOT',str(ROOT))).resolve()
    if ROOT==original or not out.is_relative_to(original/'docs/reports/evidence/W40') or out.exists():
        parser.error('external verification copy and fresh W40 receipt required')
    work=ROOT/'.runtime'/('w40-index-'+secrets.token_hex(6));work.mkdir(parents=True)
    source=ROOT/'data/processed/laws.jsonl';shard=work/'first-20000-eligible.jsonl';oversize=work/'first-20001-eligible.jsonl'
    count=0;first=None;as_of='2026-11-17'
    with source.open(encoding='utf-8') as stream,shard.open('x',encoding='utf-8',newline='\n') as accepted,oversize.open('x',encoding='utf-8',newline='\n') as too_many:
        for line in stream:
            if not line.strip():continue
            row=json.loads(line)
            if not rag.eligible_law(row,as_of)[0]:continue
            count+=1
            if first is None:first=row
            encoded=json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n'
            if count<=20000:accepted.write(encoded)
            too_many.write(encoded)
            if count==20001:break
    if count!=20001:raise ValueError('source has fewer than 20,001 eligible records')
    denied=work/'oversize-index';native_calls=[];message=None
    def reject_native(*args,**kwargs):
        native_calls.append(True);raise AssertionError('oversize must not open Chroma')
    with patch.object(rag,'_client',side_effect=reject_native):
        try:rag.build_index(oversize,denied,as_of,max_documents=20_000)
        except ValueError as error:message=str(error)
    assert message and '合格记录 20001 条超过总量上限 20000 条' in message
    assert not denied.exists() and not native_calls
    began=time.perf_counter();manifest=rag.build_index(shard,work/'new-index',as_of,max_documents=20_000)
    seconds=time.perf_counter()-began
    assert manifest['indexed_count']==20000 and manifest['embedding_batch_size']==64 and manifest['max_embedding_batch_count']<=64
    assert manifest['build_mode']=='fresh' and manifest['build_query_verified'] is True
    with rag.prepared_snapshot(manifest,shard,work/'new-index'),rag.LawRetriever(shard,work/'new-index',as_of) as retriever:
        returned=retriever.search(first['text'],top_k=3)
        assert returned and all(r['candidate_only'] and r['source_fingerprint']==manifest['fingerprint'] for r in returned)
    memory=peak_memory();assert memory['supported'] and memory['peak_working_set_bytes']<=1_300_000_000
    directory=Path(manifest['index_directory'])
    result={'as_of':as_of,'source_sha256':digest(source),'filter_policy':rag.FILTER_POLICY,
        'selection':'first 20,000 eligible rows in original default-file order, using unmodified eligible_law; no benchmark queries/answers',
        'shard_rows':20000,'batch_size':64,'max_embedding_batch_count':manifest['max_embedding_batch_count'],
        'default_max_documents':inspect.signature(rag.build_index).parameters['max_documents'].default,
        'resource_shard_max_documents':20000,'disable_api':'max_documents=None; exercised only on three synthetic records, not this real build',
        'oversize_rows':20001,'oversize_error':message,'oversize_native_client_calls':len(native_calls),'oversize_directory_created':denied.exists(),
        'shard_sha256':digest(shard),'oversize_input_sha256':digest(oversize),'shard_path':str(shard),
        'new_index_directory':str(directory),'index_fingerprint':manifest['fingerprint'],'indexed_count':manifest['indexed_count'],
        'build_mode':manifest['build_mode'],'build_seconds':round(seconds,3),'build_query_verified':manifest['build_query_verified'],
        'lexical_query_returned_count':len(returned),'query_sha256':sha256(first['text'].encode()).hexdigest(),
        'manifest_sha256':digest(directory/'manifest.json'),
        'native_sha256':{str(p.relative_to(directory)):digest(p) for p in sorted((directory/'chroma').rglob('*')) if p.is_file()},
        'peak_memory':memory,'source_code_sha256':digest(ROOT/'src/rag/index.py'),'existing_narrow_indexes_rebuilt':False,
        'original_data_written':False,'original_runtime_written':False,'external_requests':0,'provider_response_calls':0,'actual_model':None,
        'accepted':True,'limits':['只验证本机本批次20,000行与64批量；不推断更大索引安全。','禁止重现历史16万条崩溃；未修改法律筛选、向量参数或检索排序。']}
    result['documentation_summary']=f"生产索引闸门默认{result['default_max_documents']:,}条；本资源实验显式设20,000条分片上限、写入batch≤64。旧完整已验快照允许只读复用，部分/增量目标仍按完整目标计数。实际20,001条因实验分片上限在原生客户端打开与目录创建前拒绝；新建外部真实20,000条分片用时{seconds:.3f}秒，Windows GetProcessMemoryInfo峰值工作集{memory['peak_working_set_bytes']}字节（≤1,300,000,000），batch实际最大{manifest['max_embedding_batch_count']}。未重建既有窄库；本机更大索引仍未验证安全。"
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({k:result[k] for k in ('accepted','shard_rows','batch_size','build_seconds','peak_memory','oversize_error')},ensure_ascii=False))


if __name__=='__main__':main()
