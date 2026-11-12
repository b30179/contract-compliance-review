import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from src.rag import index as rag
from src.rag.ranking import PriorRanking,topics,topic_similarity,candidate
from src.rag.semantic import rrf,OfflineEncoder
from tests.test_w29_narrow_ingest import record,write


def test_rrf_rewards_two_route_agreement_without_double_counting():
    ids,scores=rrf(['letter','both','both'],['semantic','both'])
    assert ids[0]=='both' and scores['both']==2/62
    assert scores['letter']==scores['semantic']==1/61


def test_policy_is_scoped_and_missing_local_model_fails_closed(tmp_path):
    assert rag._ranking_policy.get() is None
    with rag.ranking_policy('prior'):
        assert rag._ranking_policy.get()[0]=='prior'
    assert rag._ranking_policy.get() is None
    with pytest.raises(ValueError,match='显式'):
        with rag.ranking_policy('rrf'):pass
    with pytest.raises(FileNotFoundError):OfflineEncoder(tmp_path)


def test_topic_profile_uses_actual_headings_and_cannot_bypass_lexical_gates(tmp_path):
    rows=[record('insurance','中华人民共和国保险法',17),record('civil','中华人民共和国民法典',1)]
    rows[0]['text']='保险合同保险人的责任免除条款应当向投保人明确说明。'
    rows[0]['raw_fields'].update(chapter='第二章 保险合同',section='第一节 告知义务')
    rows[1]['text']='自然人从事民事活动应遵守法律，社会公德。'
    path=tmp_path/'laws.jsonl';write(path,rows)
    fake=SimpleNamespace(vectorizer=rag._vectorizer(),manifest={'as_of':'2026-11-01','indexed_count':2,'fingerprint':'f'*64})
    by_id={r['record_id']:r for r in rows}
    fake.collection=SimpleNamespace(get=lambda ids,include:{'ids':ids,'documents':[by_id[i]['text'] for i in ids],
        'metadatas':[{'provenance_json':json.dumps({k:by_id[i][k] for k in ('source','raw_fields','law_metadata','law_ref')})} for i in ids]})
    ranker=PriorRanking(fake,path)
    result=ranker.search(fake,'保险合同责任免除条款是否明确说明',3)
    assert result[0]['record_id']=='insurance'
    assert result[0]['raw_fields']['section']=='第一节 告知义务'
    assert all(r['candidate_only'] and r['similarity']>=rag.SIMILARITY_THRESHOLD and r['bigram_overlap_count']>=3 for r in result)
    assert ranker.search(fake,'xyz',3)==[]
    assert ranker.search(fake,rows[1]['text'],1)[0]['record_id']=='civil'
    directory=Path(ranker._temporary.name)
    assert directory.exists() and ranker.matrix is not None
    ranker.close()
    assert not directory.exists()


def test_semantic_model_digest_is_checked_before_native_session(tmp_path):
    (tmp_path/'weights.bin').write_bytes(b'changed')
    (tmp_path/'manifest.json').write_bytes(json.dumps({'files':[{'path':'weights.bin','sha256':'0'*64}]}).encode())
    with pytest.raises(ValueError,match='摘要'):OfflineEncoder(tmp_path)


def test_sparse_cosine_roundoff_is_clamped_like_existing_chroma_path():
    row=record('roundoff','测试法',1)
    fake=SimpleNamespace(manifest={'as_of':'2026-11-01','fingerprint':'f'*64})
    result=candidate(row,1.0000012,rag._bigrams(row['text']),fake,{'backend':'test'})
    assert result['similarity']==1.0 and result['candidate_only']


def test_worker_observation_is_recorded_once_before_close():
    observations=[];closed=[]
    retriever=object.__new__(rag.LawRetriever)
    retriever.client=None;retriever._ranking_audit=observations
    retriever._ranking=SimpleNamespace(metrics=lambda:{'child_peak':123},close=lambda:closed.append(True))
    retriever.close();retriever.close()
    assert observations==[{'child_peak':123}] and closed==[True]


def test_mismatched_semantic_ids_close_owned_encoder(monkeypatch):
    import src.rag.semantic as semantic
    from src.rag.ranking import FusionRanking
    closed=[]
    monkeypatch.setattr(semantic,'WorkerEncoder',lambda *a:SimpleNamespace(close=lambda:closed.append(True)))
    monkeypatch.setattr(semantic,'SemanticIndex',lambda *a:SimpleNamespace(ids=['wrong']))
    fake=SimpleNamespace(manifest={'source_sha256':'x','indexed_count':1,'record_hashes':{'correct':'y'}})
    with pytest.raises(ValueError,match='身份'):FusionRanking(fake,'index','model')
    assert closed==[True]
