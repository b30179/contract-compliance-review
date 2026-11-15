"""W35 unit tests: synthetic in-memory rows only, no local CCL corpus needed."""
from types import SimpleNamespace
import json

import pytest

from scripts import w35_ccl_bench as bench


@pytest.mark.parametrize('value,title,number,key',[
    ('《测试法》第一条：内容','测试法','第一条',(1,0)),
    ('《测试法》第12条: 内容','测试法','第12条',(12,0)),
    ('《测试法》第１２条：内容','测试法','第１２条',(12,0)),
    ('《测试法》第三条之二：内容','测试法','第三条之二',(3,2)),
    ('  《测试法》\n 第四十四条：【标题】内容','测试法','第四十四条',(44,0)),
    ('《测试法(2026修正)》第八条：内容','测试法(2026修正)','第八条',(8,0)),
    ('《关于适用〈测试法〉的解释》第十条：内容','关于适用〈测试法〉的解释','第十条',(10,0)),
    ('《关于适用《测试法》的解释》第十条：内容','关于适用《测试法》的解释','第十条',(10,0)),
])
def test_reference_parser_and_repository_number_identity(value,title,number,key):
    assert bench.parse_reference(value)=={'law_title':title,'article_number':number}
    assert bench.gate.article_key(number)==key


@pytest.mark.parametrize('value',[
    None,{},'', '测试法第一条', '《》第一条：内容', '《测试法》没有条号',
    '《测试法》第零条：内容', '《测试法》Article1:content',
    '《测试法》第一条正文未用分隔符', '《甲法》不是条号；《乙法》第二条：内容',
])
def test_unparsed_references_are_not_guessed(value):
    assert bench.parse_reference(value) is None


@pytest.mark.parametrize('mode',['lexical','prior','prior_law'])
def test_cli_modes_and_defaults_do_not_read_data(mode):
    args=bench.create_parser().parse_args(['--split','test','--mode',mode,'--out','unused.json'])
    assert args.mode==mode and args.limit==0 and args.laws==bench.DEFAULT_LAWS
    assert '.runtime/w34/narrow-20261114-v1' in args.laws.as_posix()


@pytest.mark.parametrize('flag,value',[('--mode','rrf'),('--split','train'),('--limit','not-an-integer')])
def test_cli_rejects_unsupported_values(flag,value):
    with pytest.raises(SystemExit):
        bench.create_parser().parse_args(['--split','test','--mode','lexical','--out','unused.json',flag,value])


def test_negative_limit_fails_before_network_or_files(tmp_path,monkeypatch):
    monkeypatch.setattr(bench,'block_network',lambda:pytest.fail('network setup must not run'))
    with pytest.raises(SystemExit):
        bench.main(['--split','test','--mode','lexical','--limit','-1','--out',str(tmp_path/'out.json')])
    assert not (tmp_path/'out.json').exists()


def source_row(query='  合成条款\n',reference='《测试法》第二条：合成依据'):
    return {'id':7,'variation_id':1,'contract_clause':query,'law_reference':reference,
            'label':'synthetic-not-used','analysis':{'never':'used'},'summary':'must not enter query'}


def candidate(title,number,identity):
    return {'record_id':identity,'law_title':title,'article_number':number,'similarity':0.8,
            'bigram_overlap_count':3,'candidate_only':True,'as_of':bench.gate.AS_OF,'source_fingerprint':'0'*64}


class Retriever:
    def __init__(self):
        self.calls=[]

    def search(self,query,top_k):
        self.calls.append((query,top_k))
        other=candidate('其他测试法','第一条','synthetic:other')
        expected=candidate('测试法','第二条','synthetic:expected')
        return [other,expected] if top_k==10 else [other]


def test_query_is_exact_clause_and_production_is_separately_measured():
    raw=source_row()
    prepared=bench.prepare_rows([raw],'test',0)
    retriever=Retriever()
    normalized={bench.gate.legal_key('测试法','第二条',{}):{'测试法'}}
    cases=bench.evaluate_cases(prepared,retriever,normalized,{})
    assert retriever.calls==[(raw['contract_clause'],10),(raw['contract_clause'],3)]
    assert prepared[0]['query_sha256']==bench.text_digest(raw['contract_clause'])
    coverage,recall=bench.gate.summarize(cases)
    assert coverage['expected_articles_in_corpus']==1
    assert recall['hit_at_3']==1 and recall['production_hit_at_3']==0
    assert recall['mrr']==0.5


def test_limit_keeps_original_order_duplicates_and_raw_hash():
    first=source_row(' 重复条款 ')
    rows=[first,dict(first),source_row('第三条款')]
    prepared=bench.prepare_rows(rows,'dev',2)
    assert len(prepared)==2 and prepared[0]['query']==prepared[1]['query']==' 重复条款 '
    assert [row['source_row'] for row in prepared]==[1,2]
    assert len(bench.prepare_rows(rows,'dev',0))==3


@pytest.mark.parametrize('rows',[{},[None],[{'contract_clause':''}],[{'contract_clause':7}]])
def test_invalid_source_schema_is_an_input_error(rows):
    with pytest.raises(ValueError):
        bench.prepare_rows(rows,'test',0)


def receipt(cases):
    return bench.make_receipt(mode='lexical',split='test',rows=len(cases),source_rows=len(cases),cases=cases,
        corpus={'path':'synthetic-only','sha256':'0'*64},index={'indexed_count':1},seconds=0.01,memory={'supported':False})


def test_unparsed_is_excluded_without_dropping_original_case():
    prepared=bench.prepare_rows([source_row(),source_row(reference='无法解析'),
                                source_row(reference='《缺失测试法》第三条：内容')],'test',0)
    normalized={bench.gate.legal_key('测试法','第二条',{}):{'测试法'}}
    result=receipt(bench.evaluate_cases(prepared,Retriever(),normalized,{}))
    assert result['rows']==3 and len(result['cases'])==3
    assert result['parsed_rows']==2 and result['unparsed_rows']==1
    assert result['coverage']['expected_articles_total']==2
    assert result['coverage']['expected_articles_in_corpus']==1
    assert result['recall']['judged_pairs']==1
    assert result['network_access'] is False and result['new_index_builds']==0
    assert all(name in result for name in ('mode','split','rows','coverage','recall','corpus','index','cases',
                                         'seconds','peak_memory','as_of','network_access'))


def test_all_unparsed_has_no_zero_hit_quality_claim():
    prepared=bench.prepare_rows([source_row(reference='坏引用')],'test',0)
    result=receipt(bench.evaluate_cases(prepared,None,{},{}))
    assert result['status']=='no_parseable_references'
    assert result['coverage'] is None and result['recall'] is None
    assert result['unparsed_rows']==1


def test_absent_expectation_is_distinct_from_parse_failure():
    prepared=bench.prepare_rows([source_row()],'test',0)
    result=receipt(bench.evaluate_cases(prepared,None,{},{}))
    assert result['status']=='no_judged_pairs'
    assert result['parsed_rows']==1 and result['unparsed_rows']==0
    assert result['recall']['judged_pairs']==0 and result['recall']['mrr'] is None


def test_receipt_row_count_cannot_be_fabricated():
    with pytest.raises(ValueError,match='row count'):
        bench.make_receipt(mode='prior',split='dev',rows=9,source_rows=9,cases=[],corpus={},index={},seconds=0,memory={})


def test_missing_dataset_records_error_instead_of_zero_hits(tmp_path,monkeypatch):
    monkeypatch.setattr(bench,'EVIDENCE',tmp_path)
    monkeypatch.setattr(bench,'block_network',lambda:None)
    output=tmp_path/'out.json'
    code=bench.main(['--split','test','--mode','lexical','--data-root',str(tmp_path/'missing'),
                     '--out',str(output)])
    result=json.loads(output.read_text(encoding='utf-8'))
    assert code==2 and result['status']=='input_error'
    assert result['recall'] is None and result['coverage'] is None
    assert result['network_access'] is False


def test_all_unparsed_cli_never_opens_an_index(tmp_path,monkeypatch):
    monkeypatch.setattr(bench,'EVIDENCE',tmp_path)
    monkeypatch.setattr(bench,'block_network',lambda:None)
    monkeypatch.setattr(bench.gate,'load_aliases',lambda _:({},{}))
    monkeypatch.setattr(bench,'load_citation_map',lambda _:(SimpleNamespace(article_aliases=lambda x:x),{}))
    monkeypatch.setattr(bench.gate,'load_corpus',lambda *args:pytest.fail('unparsed rows must not open corpus'))
    data=tmp_path/'data'
    data.mkdir()
    (data/'test.json').write_text(json.dumps([source_row(reference='坏引用')]),encoding='utf-8')
    output=tmp_path/'out.json'
    code=bench.main(['--split','test','--mode','lexical','--data-root',str(data),'--out',str(output)])
    result=json.loads(output.read_text(encoding='utf-8'))
    assert code==2 and result['status']=='no_parseable_references'
    assert result['coverage'] is None and result['recall'] is None and result['corpus'] is None
