"""Offline W32 pair preparation, deterministic cache replay, and fault evidence."""
from __future__ import annotations
import argparse
from collections import Counter
from contextlib import contextmanager
import csv
import importlib.metadata
import json
from pathlib import Path
import socket
import sys
import time

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts import w28_retrieval_gate as gate
from scripts.w31_ranking_bench import LAWS,INDEXES
from src.rag.index import ranking_policy
from src.rag.resources import peak_memory
from src.agents.compliance_checker import evaluate_rules
from src.agents.obligation_candidates import extract_obligation_candidates
from src.services.direction import (DirectionAnnotator,DirectionConfig,DirectionCache,Pair,canonical,digest,
    SYSTEM_PROMPT,PROMPT_VERSION,ITEM_SCHEMA,FIELDS,request_body)

SPOTCHECK_COLUMNS='sample_id,dataset,clause_index,clause_text,candidate_record_id,law_title,article_number,model_obligor,model_direction,model_condition,model_evidence,human_obligor,human_direction,human_condition,human_evidence,agree_obligor,agree_direction,agree_condition,adjudicated_obligor,adjudicated_direction,adjudicated_condition,notes'.split(',')


@contextmanager
def no_network():
    import os
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',ANONYMIZED_TELEMETRY='False')
    counters={'external_requests':0,'blocked_external_attempts':0}
    old=(socket.socket.connect,socket.create_connection,socket.getaddrinfo)
    def blocked(*args,**kwargs):
        counters['blocked_external_attempts']+=1
        raise RuntimeError('W32 evaluation network disabled')
    socket.socket.connect=blocked;socket.create_connection=blocked;socket.getaddrinfo=blocked
    try:yield counters
    finally:socket.socket.connect,socket.create_connection,socket.getaddrinfo=old


def save(path,value):
    with path.open('xb') as stream:stream.write(canonical(value))


def load(path):return json.loads(Path(path).read_text('utf-8'))


def retrieve(samples,out,limit):
    rows=load(samples);selected=rows[:limit] if limit else rows
    result=[];began=time.perf_counter()
    with no_network() as network,ranking_policy('prior_law') as workers:
        with gate.read_only_retriever(LAWS,INDEXES,gate.AS_OF) as (retriever,index):
            for row in selected:
                text=row['clause_text'];candidates=retriever.search(text,top_k=3)
                finding={'clause_index':0,'text':text,'start_offset':0,'end_offset':len(text),'candidates':candidates}
                payload={'review_id':'w32:'+row['id'],'rule_result':{'text':text,
                    'clauses':[{'text':text,'start_offset':0,'end_offset':len(text)}],
                    'compliance_result':{'findings':[finding]}}}
                result.append({'id':row['id'],'dataset':row['dataset'],'unit':row['unit'],'source':row['source'],
                    'review':payload,'rules_before':evaluate_rules(text),'location_before':extract_obligation_candidates(text)})
    if network['blocked_external_attempts']:raise ValueError('external network attempt during retrieval')
    save(out/'paired_inputs.json',result)
    # Pilot also exercises schema/fallback before the full existing-candidate pass.
    from jsonschema import Draft202012Validator
    validator=Draft202012Validator(ITEM_SCHEMA)
    annotator=DirectionAnnotator(DirectionConfig(cache_root=ROOT/'.runtime/w32/recorded-direction-cache'))
    pairs=0
    for row in result:
        value=annotator.annotate(row['review'])
        for item in value['items']:validator.validate(item);pairs+=1
    save(out/'checks.json',{'phase':'existing_retriever_pairs','mode':'prior_law','as_of':gate.AS_OF,
        'sample_count':len(selected),'full_sample_count':len(rows),'pilot':bool(limit),'pair_count':pairs,
        'samples_sha256':gate.digest(samples),'paired_inputs_sha256':gate.digest(out/'paired_inputs.json'),'index':index,
        'seconds':round(time.perf_counter()-began,6),'peak_memory':peak_memory(),'worker_profiles':workers,
        'provider_response_calls':0,**network,'new_native_index_builds':0,'schema_errors':0,
        'input_scope':'real existing LawRetriever.search top3 on frozen corpus copy; minimal finding pairs, not a full review benchmark'})


def evaluate_rows(rows,config):
    from jsonschema import Draft202012Validator
    validator=Draft202012Validator(ITEM_SCHEMA)
    ann=DirectionAnnotator(config);results=[];schema_errors=[]
    for row in rows:
        value=ann.annotate(row['review'])
        for pos,item in enumerate(value['items']):
            schema_errors.extend({'id':row['id'],'pair':pos,'error':error.message} for error in validator.iter_errors(item))
        if row['rules_before']!=evaluate_rules(row['review']['rule_result']['text']):raise ValueError('rules changed')
        if row['location_before']!=extract_obligation_candidates(row['review']['rule_result']['text']):raise ValueError('location output changed')
        results.append({'id':row['id'],'dataset':row['dataset'],'unit':row['unit'],'source':row['source'],**value})
    groups={}
    for name,subset in [('A_blocks',[r for r in results if r['dataset']=='A' and r['unit']=='exemption_block']),
                        ('A_sections',[r for r in results if r['dataset']=='A' and r['unit']=='control_section']),
                        *[(g,[r for r in results if r['dataset']==g]) for g in ('B','C','D')]]:
        items=[item for row in subset for item in row['items']]
        groups[name]={'units':len(subset),'pairs':len(items),'units_with_candidates':sum(bool(row['items']) for row in subset),
            'no_candidate_units':[row['id'] for row in subset if row['uncovered_clauses']],
            'fields':{field:{'accuracy':None,'accuracy_status':'pending_human_labels',
                'determinate_count':sum(item[field]!='不确定' for item in items),'uncertain_count':sum(item[field]=='不确定' for item in items),
                'coverage_rate':sum(item[field]!='不确定' for item in items)/len(items) if items else None,
                'uncertain_rate':sum(item[field]=='不确定' for item in items)/len(items) if items else None,
                'confusion_matrix':None} for field in FIELDS}}
    cache_files=sorted(Path(config.cache_root).glob('*.json'))
    inventory={p.name:gate.digest(p) for p in cache_files}
    return {'version':1,'as_of':gate.AS_OF,'prompt_version':PROMPT_VERSION,'prompt_sha256':digest(SYSTEM_PROMPT),
        'system_sha256':digest(SYSTEM_PROMPT),'model':None,'models_observed':sorted({p['model'] for r in results for p in r['provenance'] if p.get('model')}),
        'model_alias_is_mutable':True,'cache_key_definition':['prompt_sha256','clause_sha256','record_id','actual_model','temperature'],
        'cache_inventory':inventory,'cache_inventory_sha256':digest(canonical(inventory)),
        'status':'pending_recorded_direction_responses_and_human_labels','human_reviewed':0,'groups':groups,'cases':results,
        'schema_errors':schema_errors,'schema_compliance_rate':1.0 if not schema_errors else None,
        'fallback_count':sum(r['fallback_count'] for r in results),'failed_calls':sum(r['failed_calls'] for r in results),
        'failed_calls_meaning':'failed pair decisions, including unavailable recorded responses; not provider request attempts',
        'provider_response_calls':0,'external_requests':0,'location_outputs_unchanged':True,'rule_outputs_unchanged':True}


def spotchecks(result,inputs,out):
    by_id={r['id']:r for r in inputs};ordered=[]
    # Include all three pins, then rotate existing-source groups; never more than20.
    for group,cap in [('C',3),('A',7),('B',5),('D',5)]:
        ordered.extend([r for r in result['cases'] if r['dataset']==group and r['items']][:cap])
    for name in ('direction_spotcheck.csv','direction_rater1.csv','direction_rater2.csv'):
        with (out/name).open('x',encoding='utf-8-sig',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=SPOTCHECK_COLUMNS);writer.writeheader()
            for row in ordered:
                item=row['items'][0]
                value=dict.fromkeys(SPOTCHECK_COLUMNS,'')
                value.update(sample_id=row['id'],dataset=row['dataset'],clause_index=item['clause_index'],
                    clause_text=by_id[row['id']]['review']['rule_result']['text'],candidate_record_id=item['record_id'],
                    law_title=item['law_title'],article_number=item['article_number'],
                    model_obligor=item['obligor'],model_direction=item['direction'],model_condition=item['condition'],
                    model_evidence=item['evidence'],notes='待双人独立标注；冲突待仲裁。')
                writer.writerow(value)
    return len(ordered)


def replay(inputs,out):
    rows=load(inputs);config=DirectionConfig(cache_root=ROOT/'.runtime/w32/recorded-direction-cache')
    began=time.perf_counter()
    with no_network() as network:
        one=evaluate_rows(rows,config);two=evaluate_rows(rows,config)
    if network['blocked_external_attempts']:raise ValueError('external request during replay')
    save(out/'directions_pass1.json',one);save(out/'directions_pass2.json',two)
    if (out/'directions_pass1.json').read_bytes()!=(out/'directions_pass2.json').read_bytes():raise ValueError('replay bytes differ')
    count=spotchecks(one,rows,out)
    save(out/'direction_item.schema.json',ITEM_SCHEMA)
    (out/'system_prompt.txt').write_bytes(SYSTEM_PROMPT.encode('utf-8'))
    save(out/'checks.json',{'replay_bytes_equal':True,'first_sha256':gate.digest(out/'directions_pass1.json'),
        'second_sha256':gate.digest(out/'directions_pass2.json'),'groups':one['groups'],'model':None,
        'real_model_cache_status':'pending; user confirmed no recordings','cache_records':len(one['cache_inventory']),
        'schema_errors':len(one['schema_errors']),'schema_compliance_rate':one['schema_compliance_rate'],
        'fallback_count':one['fallback_count'],'failed_calls':one['failed_calls'],'provider_response_calls':0,**network,
        'human_reviewed':0,'human_spotcheck_rows':count,'human_fields_empty':True,
        'seconds':round(time.perf_counter()-began,6),'peak_memory':peak_memory(),
        'verification_dependencies':{'jsonschema':importlib.metadata.version('jsonschema')},
        'source_inputs_sha256':gate.digest(inputs),'prompt_sha256':digest(SYSTEM_PROMPT),'prompt_version':PROMPT_VERSION})


def faults(inputs,out):
    import httpx
    rows=load(inputs);row=next(r for r in rows if r['review']['rule_result']['compliance_result']['findings'][0]['candidates'])
    state=row['review']['rule_result'];finding=state['compliance_result']['findings'][0]
    pair=Pair(0,state['text'],0,len(state['text']),finding['candidates'][0])
    config=DirectionConfig(model='synthetic-protocol-fixture',cache_root=ROOT/'.runtime/w32/fault-empty-cache')
    def payload(content,refusal=None):
        return {'model':'synthetic-protocol-fixture','choices':[{'finish_reason':'stop','message':{'content':content,'refusal':refusal}}]}
    valid={'record_id':pair.candidate['record_id'],'obligor':'不确定','direction':'不确定','condition':'不确定','evidence':''}
    def timeout(request):raise httpx.ReadTimeout('injected fixture timeout',request=request)
    handlers={'timeout':timeout,
        'schema_error':lambda request:httpx.Response(200,json=payload(json.dumps({**valid,'risk_level':'高'},ensure_ascii=False))),
        'refusal':lambda request:httpx.Response(200,json=payload('',refusal='injected refusal')),
        'non_json':lambda request:httpx.Response(200,json=payload('not JSON'))}
    with no_network() as network:
        values={name:DirectionAnnotator(config,transport=httpx.MockTransport(handler),testing=True).judge(pair) for name,handler in handlers.items()}
    checks={name:all(v['annotation'][f]=='不确定' for f in FIELDS) and
            v['provenance']['fallback_count']==v['provenance']['failed_calls']==1 for name,v in values.items()}
    save(out/'faults.json',{'kind':'synthetic protocol tests; not provider or semantic evidence','cases':values,'passed':checks,
        'fallback_count':sum(v['provenance']['fallback_count'] for v in values.values()),
        'failed_calls':sum(v['provenance']['failed_calls'] for v in values.values()),
        'provider_response_calls':0,'model_observed_real':None,**network,'peak_memory':peak_memory()})
    if not all(checks.values()):raise ValueError('fault fallback failed')
    # A non-empty synthetic cache proves the cache protocol, never semantics or
    # a provider observation. Production explicitly refuses this record origin.
    fixture_config=DirectionConfig(model='synthetic-protocol-fixture',cache_root=ROOT/'.runtime/w32/protocol-fixture-cache')
    cache=DirectionCache(fixture_config.cache_root)
    path=cache.import_response(pair,fixture_config,payload(json.dumps(valid,ensure_ascii=False)),
        request_sha256=digest(canonical(request_body(pair,fixture_config))),origin='synthetic_test_fixture')
    fixture=DirectionAnnotator(fixture_config,testing=True)
    one=fixture.judge(pair);two=fixture.judge(pair)
    save(out/'protocol_cache_pass1.json',one);save(out/'protocol_cache_pass2.json',two)
    if canonical(one)!=canonical(two):raise ValueError('synthetic cache replay differs')
    save(out/'protocol_cache_checks.json',{'origin':'synthetic_test_fixture','is_real_model_response':False,
        'first_sha256':gate.digest(out/'protocol_cache_pass1.json'),'second_sha256':gate.digest(out/'protocol_cache_pass2.json'),
        'cache_record_sha256':gate.digest(path),'provider_response_calls':0,'external_requests':0,
        'bytes_equal':True,'production_rejects_fixture':DirectionAnnotator(fixture_config).judge(pair)['provenance']['reason']=='non_recorded_cache_rejected'})


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--phase',choices=['retrieve','replay','faults','slice'],required=True)
    p.add_argument('--samples',type=Path);p.add_argument('--inputs',type=Path);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--limit',type=int,default=0);p.add_argument('--offset',type=int,default=0)
    a=p.parse_args(argv);out=a.out.resolve()
    if out.exists() or not out.is_relative_to(ROOT/'docs/reports/evidence/W32'):p.error('fresh W32 directory required')
    out.mkdir(parents=True)
    with no_network() as outer_network:
        if a.phase=='retrieve':retrieve(a.samples,out,a.limit)
        elif a.phase=='replay':replay(a.inputs,out)
        elif a.phase=='faults':faults(a.inputs,out)
        else:
            rows=load(a.inputs)[a.offset:a.offset+a.limit]
            if not 0<len(rows)<=64:p.error('independent cache replay slices must have 1..64 rows')
            value=evaluate_rows(rows,DirectionConfig(cache_root=ROOT/'.runtime/w32/recorded-direction-cache'))
            save(out/'checks.json',{'rows':len(rows),'offset':a.offset,'schema_errors':len(value['schema_errors']),
                'pair_count':sum(row['pair_count'] for row in value['cases']),'request_batch_size':1,
                'provider_response_calls':0,**outer_network,'peak_memory':peak_memory()})
    if outer_network['blocked_external_attempts']:raise ValueError('external request in evaluation')
    print(json.dumps({'phase':a.phase,'out':str(out.relative_to(ROOT))},ensure_ascii=False))
    return 0


if __name__=='__main__':raise SystemExit(main())
