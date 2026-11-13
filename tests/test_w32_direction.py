from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import jsonschema
import pytest

from src.services.direction import (DirectionAnnotator, DirectionCache, DirectionConfig, DirectionError,
    Pair, ITEM_SCHEMA, SYSTEM_PROMPT, FIELDS, cache_key, request_body, canonical, digest)


def pair(start=10, index=0, text='甲方承担设备维修费用。'):
    return Pair(index, text, start, start+len(text), {'record_id':'law-fixture-1', 'law_title':'测试法',
        'article_number':'第一条', 'text':'测试条文：设备维修责任按约定由甲方承担。', 'candidate_only':True,
        'as_of':'2026-11-01','source_fingerprint':'f'*64})


def raw(p):
    return {'record_id':p.candidate['record_id'],'obligor':'甲方','direction':'加重',
            'condition':'不确定','evidence':'甲方承担设备维修费用。'}


def response(value, model='synthetic-protocol-fixture'):
    return {'model':model,'choices':[{'finish_reason':'stop','message':{'content':json.dumps(value,ensure_ascii=False)}}]}


def config(tmp_path):
    return DirectionConfig(model='synthetic-protocol-fixture',cache_root=tmp_path/'cache')


def judge(tmp_path, value, *, payload=None):
    p=pair()
    transport=httpx.MockTransport(lambda req:httpx.Response(200,json=payload if payload is not None else response(value)))
    return DirectionAnnotator(config(tmp_path),transport=transport,testing=True).judge(p)


def test_no_configuration_creates_no_client_reads_no_key_and_does_not_create_cache(tmp_path,monkeypatch):
    def forbidden(*args,**kwargs):raise AssertionError('no provider client in production')
    monkeypatch.setattr(httpx,'Client',forbidden)
    result=DirectionAnnotator(DirectionConfig(cache_root=tmp_path/'absent')).judge(pair())
    assert all(result['annotation'][key]=='不确定' for key in FIELDS)
    assert result['provenance']['model'] is None
    assert result['provenance']['provider_response_calls']==0
    assert result['provenance']['fallback_count']==result['provenance']['failed_calls']==1
    assert not (tmp_path/'absent').exists()
    jsonschema.Draft202012Validator(ITEM_SCHEMA).validate(result['annotation'])


@pytest.mark.parametrize('bad',[
    {'obligor':'任意第三人'}, {'direction':'高风险'}, {'condition':'无效'}, {'risk_level':'高'},
    {'record_id':'another-law'}, {'evidence':'甲方承担一百元费用'}, {'evidence':''},
    {'direction':False}, {'condition':['成立']}, {'obligor':'保\u200b险公司'},
])
def test_invalid_or_judgment_payload_is_rejected_as_a_whole(tmp_path,bad):
    value=raw(pair());value.update(bad)
    result=judge(tmp_path,value)
    assert all(result['annotation'][key]=='不确定' for key in FIELDS)
    assert result['annotation']['evidence']==''
    assert set(result['annotation'])==set(ITEM_SCHEMA['required'])
    assert result['provenance']['fallback_count']==result['provenance']['failed_calls']==1


def test_quoted_original_judgment_word_is_not_a_generated_judgment(tmp_path):
    p=pair(text='甲方应将无效通知退回。')
    value={'record_id':p.candidate['record_id'],'obligor':'甲方','direction':'不确定','condition':'不确定','evidence':'无效通知'}
    transport=httpx.MockTransport(lambda req:httpx.Response(200,json=response(value)))
    result=DirectionAnnotator(config(tmp_path),transport=transport,testing=True).judge(p)
    assert result['annotation']['evidence']=='无效通知'
    assert result['provenance']['fallback_count']==0
    assert result['provenance']['is_real_model_response'] is False


@pytest.mark.parametrize('content',['{"record_id":"x","record_id":"x"}', '{"obligor": NaN}', 'not JSON'])
def test_duplicate_keys_nonfinite_and_non_json_fail_closed(tmp_path,content):
    payload=response({});payload['choices'][0]['message']['content']=content
    result=judge(tmp_path,{},payload=payload)
    assert result['provenance']['fallback_count']==1
    assert all(result['annotation'][key]=='不确定' for key in FIELDS)


def test_refusal_timeout_and_missing_actual_model_cannot_be_a_success(tmp_path):
    refusal=response(raw(pair()));refusal['choices'][0]['message']['refusal']='declined'
    missing=response(raw(pair()));missing.pop('model')
    for payload in (refusal,missing):
        assert judge(tmp_path,{},payload=payload)['provenance']['fallback_count']==1
    def timeout(request):raise httpx.ReadTimeout('private transport detail',request=request)
    result=DirectionAnnotator(config(tmp_path),transport=httpx.MockTransport(timeout),testing=True).judge(pair())
    assert result['provenance']['reason']=='timeout'
    assert 'private transport detail' not in json.dumps(result)
    assert result['provenance']['fallback_count']==result['provenance']['failed_calls']==1


def test_cache_binds_candidate_text_and_rebuilds_locations_without_cross_document_leak(tmp_path):
    p=pair();cfg=config(tmp_path);cache=DirectionCache(cfg.cache_root)
    cache.import_response(p,cfg,response(raw(p)),request_sha256=digest(canonical(request_body(p,cfg))),origin='synthetic_test_fixture')
    annotated=DirectionAnnotator(cfg,testing=True)
    one=annotated.judge(p);two=annotated.judge(p)
    assert canonical(one)==canonical(two)
    relocated=replace(p,clause_index=12,start=200,end=200+len(p.text))
    reused=annotated.judge(relocated)
    assert reused['provenance']['status']=='cached'
    assert reused['annotation']['clause_index']==12 and 'clause[200,' in reused['annotation']['basis']
    assert cache_key(p,cfg)==cache_key(relocated,cfg)
    changed=replace(p,candidate={**p.candidate,'text':'已经变化的候选文本。'})
    assert annotated.judge(changed)['provenance']['reason']=='cache_binding_mismatch'
    production=DirectionAnnotator(cfg).judge(p)
    assert production['provenance']['reason']=='non_recorded_cache_rejected'
    assert all(production['annotation'][k]=='不确定' for k in FIELDS)


def test_cache_key_changes_for_every_semantic_key_and_cannot_overwrite_record(tmp_path):
    p=pair();cfg=config(tmp_path)
    base=cache_key(p,cfg)
    variants=[cache_key(replace(p,text=p.text+'请核对',end=p.end+3),cfg),
              cache_key(replace(p,candidate={**p.candidate,'record_id':'law-other'}),cfg),
              cache_key(p,replace(cfg,model='another-model')),cache_key(p,replace(cfg,temperature=0.2))]
    assert len(set([base,*variants]))==5
    cache=DirectionCache(cfg.cache_root)
    request_sha=digest(canonical(request_body(p,cfg)))
    path=cache.import_response(p,cfg,response(raw(p)),request_sha256=request_sha,origin='synthetic_test_fixture')
    assert cache.import_response(p,cfg,response(raw(p)),request_sha256=request_sha,origin='synthetic_test_fixture')==path
    changed={**raw(p),'condition':'成立'}
    with pytest.raises(DirectionError,match='immutable'):
        cache.import_response(p,cfg,response(changed),request_sha256=request_sha,origin='synthetic_test_fixture')


def test_non_test_network_transport_and_boolean_temperature_are_rejected(tmp_path):
    with pytest.raises(DirectionError):DirectionAnnotator(config(tmp_path),transport=httpx.HTTPTransport())
    with pytest.raises(DirectionError):DirectionConfig(temperature=True)
    with pytest.raises(DirectionError):DirectionConfig(temperature=float('nan'))


def test_no_candidates_are_uncovered_not_neutral_and_saved_fields_are_unchanged(tmp_path):
    p=pair(start=0);source={'review_id':'fixture','rule_result':{'text':p.text,'clauses':[
        {'text':p.text,'start_offset':0,'end_offset':len(p.text)}], 'compliance_result':{'risk_score':80,
        'risk_distribution':{'高':1},'findings':[{'clause_index':0,'text':p.text,'start_offset':0,'end_offset':len(p.text),
        'risk_level':'高','candidates':[]}]}}}
    before=canonical(source)
    result=DirectionAnnotator(DirectionConfig(cache_root=tmp_path)).annotate(source)
    assert result['items']==[] and result['uncovered_clauses'][0]['reason']=='no_retrieved_candidate'
    assert canonical(source)==before


def test_partial_uncertainty_is_preserved_without_filling_other_fields(tmp_path):
    value=raw(pair());value['condition']='不确定'
    result=judge(tmp_path,value)
    assert result['annotation']['obligor']=='甲方' and result['annotation']['condition']=='不确定'
    assert result['provenance']['provider_response_calls']==0


@pytest.mark.parametrize('extra',['is_illegal','risk_level','compliance','conclusion','severity'])
def test_all_named_conclusion_fields_are_rejected(tmp_path,extra):
    value=raw(pair());value[extra]='forbidden fixture output'
    result=judge(tmp_path,value)
    assert all(result['annotation'][field]=='不确定' for field in FIELDS)
    assert extra not in result['annotation']


def test_legacy_budget_directories_cannot_be_used_as_a_cache():
    from src.services.direction import ROOT
    for name in ('.runtime/llm','.runtime/llm-w3.1-deepseek'):
        with pytest.raises(DirectionError,match='legacy_ledger'):
            DirectionCache(ROOT/name)


def test_request_hash_is_the_exact_mock_transport_request_bytes(tmp_path):
    captured=[]
    def handler(request):
        captured.append(digest(request.content))
        return httpx.Response(200,json=response(raw(pair())))
    result=DirectionAnnotator(config(tmp_path),transport=httpx.MockTransport(handler),testing=True).judge(pair())
    assert captured==[result['provenance']['request_body_sha256']]
    assert result['provenance']['is_real_model_response'] is False
