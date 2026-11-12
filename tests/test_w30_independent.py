import hashlib,json
from pathlib import Path
import pytest
from scripts.w30_independent_eval import load_frozen


def make_frozen(tmp_path,count=100):
    def dump(p,value):p.write_bytes(json.dumps(value,ensure_ascii=False).encode('utf-8'))
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    body=[];rows=[];position=0
    for i in range(count):
        query=f'法院认为，本测试夹具引用《示例法》第{i+1}条，检查原文定位，不代表真实案件。'
        rows.append({'id':str(i),'source_id':'fixture','query':query,'query_sha256':hashlib.sha256(query.encode()).hexdigest(),
            'expected':{'law_title':'示例法','article_number':f'第{i+1}条'},'start':position,'end':position+len(query)})
        body.append(query);position+=len(query)+1
    text=tmp_path/'source.txt';text.write_bytes('\n'.join(body).encode('utf-8'))
    data=tmp_path/'pairs.jsonl';data.write_bytes(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows).encode('utf-8'))
    manifest=tmp_path/'manifest.json';dump(manifest,{'status':'frozen','selected_pairs':count,'pairs_sha256':sha(data),
        'sources':[{'id':'fixture','text_path':str(text),'text_sha256':sha(text)}]})
    freeze=tmp_path/'freeze.json';dump(freeze,{'manifest':{'path':str(manifest),'sha256':sha(manifest)},
        'pairs':[{k:v for k,v in r.items() if k!='query'} for r in rows]})
    return freeze,text,data,manifest


def test_frozen_pairs_recover_exact_public_paragraph_positions(tmp_path):
    freeze,_,_,_=make_frozen(tmp_path)
    descriptor,rows=load_frozen(freeze)
    assert len(rows)==100 and rows[-1]['expected']['article_number']=='第100条'


def test_changed_manifest_is_rejected_before_evaluation(tmp_path):
    freeze,_,_,manifest=make_frozen(tmp_path)
    manifest.write_bytes(manifest.read_bytes()+b' ')
    with pytest.raises(ValueError,match='manifest已变化'):load_frozen(freeze)


def test_changed_source_cannot_silently_keep_frozen_labels(tmp_path):
    freeze,text,_,_=make_frozen(tmp_path)
    text.write_bytes(b'changed')
    with pytest.raises(ValueError,match='公开文书快照变化'):load_frozen(freeze)


def test_short_holdout_is_not_reported_as_hundred_pairs(tmp_path):
    freeze,_,_,_=make_frozen(tmp_path,99)
    with pytest.raises(ValueError,match='不足100'):load_frozen(freeze)
