import json
from types import SimpleNamespace
import pytest
from src.rag import index as rag
from src.rag.article_priority import article_key,literal_article_references
from src.rag.law_names import LiteralLawNames
from src.rag.ranking import PriorRanking
from tests.test_w29_narrow_ingest import record,write

@pytest.mark.parametrize('surface,key',[
    ('第十三条',(13,0)),('第１３条',(13,0)),('第一千零二条',(1002,0)),
    ('第一百二十一条之三',(121,3)),('第一〇二条',(102,0)),('第两百条',(200,0)),
    ('第三条第二款',None),('第三条之一二款',None),('某第3条',None),
    ('第十十条',None),('第一百百条',None),('第十万万条',None),
])
def test_article_identity_is_numeric_and_bounded(surface,key):
    assert article_key(surface)==key

def test_titles_articles_and_enumerations_stay_associated():
    names=LiteralLawNames(['中华人民共和国示例甲法','示例乙法'])
    rows=literal_article_references('依《示例甲法》第十三条、第14条及示例乙法第十三条办理',names)
    assert {(row['family'],tuple(row['article_key'])) for row in rows}=={
        ('示例甲法',(13,0)),('示例甲法',(14,0)),('示例乙法',(13,0))}
    assert literal_article_references('《示例甲法》仅作为背景。本合同第十三条约定',names)==[]
    assert literal_article_references('《不存在法》第十三条',names)==[]

def test_nested_title_is_outer_identity_and_ambiguous_short_form_is_ignored():
    title='最高人民法院关于适用《中华人民共和国示例甲法》若干问题的解释（二）'
    names=LiteralLawNames([title,'中华人民共和国示例甲法'])
    rows=literal_article_references('《'+title+'》第十三条',names)
    assert len(rows)==1 and rows[0]['family']!= '示例甲法'
    ambiguous=LiteralLawNames([title,'示例甲法解释（二）'])
    assert literal_article_references('《示例甲法解释（二）》第十三条',ambiguous)==[]

def test_literal_article_priority_preserves_exact_lookup_gates_and_prior_mode(tmp_path):
    rows=[record('a-first','示例法',1),record('z-cited','示例法',13),record('irrelevant','示例法',14),record('exact','其他法',2)]
    common='依据示例法处理合同履行与争议，双方应按约履行。'
    rows[0]['text']=rows[1]['text']=common
    rows[2]['text']='植物观察与海底地质勘探。'
    rows[3]['text']='依据《示例法》第十三条处理合同履行与争议，双方按约履行。'
    path=tmp_path/'laws.jsonl';write(path,rows);by_id={row['record_id']:row for row in rows}
    fake=SimpleNamespace(vectorizer=rag._vectorizer(),manifest={'as_of':'2026-11-01','indexed_count':len(rows),'fingerprint':'f'*64})
    fake.collection=SimpleNamespace(get=lambda ids,include:{'ids':ids,'documents':[by_id[i]['text'] for i in ids],
        'metadatas':[{'provenance_json':json.dumps({k:by_id[i][k] for k in ('source','raw_fields','law_metadata','law_ref')})} for i in ids]})
    prior=PriorRanking(fake,path);hard=PriorRanking(fake,path,law_priority=True)
    try:
        query='依据《示例法》第１３条处理合同争议和履行'
        assert hard.search(fake,query,3)[0]['record_id']=='z-cited'
        assert prior.article_keys is None
        assert all('article_tier' not in row['ranking'] for row in prior.search(fake,query,3))
        assert hard.search(fake,rows[3]['text'],1)[0]['record_id']=='exact'
        returned=hard.search(fake,'依据《示例法》第十四条处理合同争议',10)
        assert 'irrelevant' not in {row['record_id'] for row in returned}
        assert all(row['similarity']>=0.12 and row['bigram_overlap_count']>=3 and row['candidate_only'] for row in returned)
        assert hard.search(fake,'xyz',3)==[]
    finally:prior.close();hard.close()
