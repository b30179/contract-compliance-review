"""Native-write preflight, safe batch bounds and existing-snapshot compatibility."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

from src.rag import index as rag


def fixture_law(ident):
    return {'record_id':ident,'record_kind':'law','text':'测试夹具：义务人应按照合同约定履行义务。本条不是真实法条。',
        'source':{'dataset':'china-law-mcp','path':'W40-explicit-synthetic-fixture','record_id':ident},
        'raw_fields':{'status':'现行有效'},
        'law_metadata':{'law_name':'W40测试夹具法','status':'现行有效','publish_date':'2020-01-01',
                        'effective_date':'2020-01-01','version_date':'2020-01-01'},
        'law_ref':[{'law_title':'W40测试夹具法','article_number':'第一条'}]}


def fixture(tmp_path,monkeypatch,records=3):
    monkeypatch.setattr(rag,'ROOT',tmp_path)
    monkeypatch.chdir(tmp_path)
    path=tmp_path/'laws.jsonl'
    rows=[fixture_law('w40-synthetic-'+str(i)) for i in range(records)]
    path.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
    return path,tmp_path/'indexes'


def test_oversize_refuses_before_native_open_or_directory_creation(tmp_path,monkeypatch):
    laws,indexes=fixture(tmp_path,monkeypatch)
    with patch.object(rag,'_client',side_effect=AssertionError('native client must not open')):
        with pytest.raises(ValueError,match='合格记录 3 条超过总量上限 2 条'):
            rag.build_index(laws,indexes,'2026-11-17',max_documents=2)
    assert not indexes.exists()


def test_limit_counts_eligible_records_and_inclusive_boundary(tmp_path,monkeypatch):
    laws,indexes=fixture(tmp_path,monkeypatch,2)
    rejected=fixture_law('w40-explicit-unsupported');rejected['source']['dataset']='CCL-DRR'
    with laws.open('a',encoding='utf-8') as stream:stream.write(json.dumps(rejected,ensure_ascii=False)+'\n')
    manifest=rag.build_index(laws,indexes,'2026-11-17',max_documents=2,batch_size=1)
    assert manifest['input_count']==3 and manifest['indexed_count']==2 and manifest['excluded_count']==1
    assert manifest['max_embedding_batch_count']==1


@pytest.mark.parametrize('option,value', [('max_documents',0),('max_documents',-1),('max_documents',True),
    ('max_documents',2.0),('max_documents','2'),('batch_size',65),('batch_size',128),('batch_size',True)])
def test_invalid_limits_reject_before_reading_inputs(tmp_path,option,value):
    with patch.object(rag,'_snapshot',side_effect=AssertionError('preflight must precede source reads')):
        with pytest.raises(ValueError):rag.build_index(tmp_path/'absent',tmp_path/'absent-index','2026-11-17',**{option:value})


def test_default_batch_and_verified_existing_snapshot_above_cap(tmp_path,monkeypatch):
    laws,indexes=fixture(tmp_path,monkeypatch)
    built=rag.build_index(laws,indexes,'2026-11-17',max_documents=3)
    assert built['embedding_batch_size']==64
    with patch.object(rag,'_seed_incremental',side_effect=AssertionError('existing index must not rebuild')):
        reused=rag.build_index(laws,indexes,'2026-11-17',max_documents=2)
    assert reused['build_mode']=='reused' and reused['indexed_count']==3 and reused['updated_record_count']==0


def test_partial_target_is_subject_to_total_cap(tmp_path,monkeypatch):
    laws,indexes=fixture(tmp_path,monkeypatch)
    directory,_=rag._snapshot(laws,indexes,'2026-11-17');(directory/'chroma').mkdir(parents=True)
    sentinel=directory/'chroma/partial.marker';sentinel.write_bytes(b'task-owned synthetic partial build')
    with patch.object(rag,'_client',side_effect=AssertionError('partial native client must not open')):
        with pytest.raises(ValueError,match='索引构建拒绝'):rag.build_index(laws,indexes,'2026-11-17',max_documents=2)
    assert sentinel.read_bytes()==b'task-owned synthetic partial build'


def test_explicit_disable_only_uses_a_tiny_synthetic_fixture(tmp_path,monkeypatch):
    laws,indexes=fixture(tmp_path,monkeypatch)
    assert rag.build_index(laws,indexes,'2026-11-17',max_documents=None)['indexed_count']==3


def test_incremental_growth_cannot_bypass_cap(tmp_path,monkeypatch):
    laws,indexes=fixture(tmp_path,monkeypatch,2)
    original=rag.build_index(laws,indexes,'2026-11-17',max_documents=2)
    with laws.open('a',encoding='utf-8') as stream:stream.write(json.dumps(fixture_law('w40-added'))+'\n')
    before={p.relative_to(indexes).as_posix():p.read_bytes() for p in indexes.rglob('*') if p.is_file()}
    with patch.object(rag,'_client',side_effect=AssertionError('oversize increment must not open native client')):
        with pytest.raises(ValueError,match='合格记录 3 条超过总量上限 2 条'):
            rag.build_index(laws,indexes,'2026-11-17',max_documents=2)
    assert before=={p.relative_to(indexes).as_posix():p.read_bytes() for p in indexes.rglob('*') if p.is_file()}
    assert original['indexed_count']==2


@pytest.mark.parametrize('snapshot', ['default','r5'])
def test_w41_measured_real_size_preflight(snapshot,tmp_path,monkeypatch):
    """Replay independently measured sizes; real JSONL execution has its own receipt."""
    receipt=Path(__file__).resolve().parents[1]/'docs/reports/evidence/W41/preflight_after.json'
    proof=json.loads(receipt.read_text('utf-8'))
    measured=next(r for r in proof['cases'] if r['name']==snapshot)
    assert measured['admitted'] and measured['native_client_calls']==0
    assert proof['filter_policy']==rag.FILTER_POLICY and proof['as_of']=='2026-11-17'
    laws,indexes=fixture(tmp_path,monkeypatch,1);directory=indexes/'cached-size-only'
    # This is a unit replay, not a substitute for the recorded actual JSONL
    # _snapshot/eligible_law/build_index preflight executed outside the repo.
    spec={'record_hashes':dict.fromkeys(range(measured['eligible_count']))}
    class BeforeWrites(RuntimeError):pass
    with patch.object(rag,'_snapshot',return_value=(directory,spec)), \
         patch.object(rag,'_legacy_equivalent',return_value=None), \
         patch.object(Path,'mkdir',side_effect=BeforeWrites) as mkdir, \
         patch.object(rag,'_client',side_effect=AssertionError('native forbidden')) as native, \
         patch.object(rag,'_seed_incremental',side_effect=AssertionError('seeding forbidden')) as seed:
        with pytest.raises(BeforeWrites):rag.build_index(laws,indexes,'2026-11-17')
    assert mkdir.call_count==1 and native.call_count==seed.call_count==0 and not indexes.exists()


def test_w41_default_rejects_25001_actual_synthetic_records(tmp_path,monkeypatch):
    laws,indexes=fixture(tmp_path,monkeypatch,25001)
    with patch.object(Path,'mkdir',side_effect=AssertionError('oversize mkdir forbidden')) as mkdir, \
         patch.object(rag,'_client',side_effect=AssertionError('native forbidden')) as native, \
         patch.object(rag,'_seed_incremental',side_effect=AssertionError('seeding forbidden')) as seed:
        with pytest.raises(ValueError,match='合格记录 25001 条超过总量上限 25000 条'):
            rag.build_index(laws,indexes,'2026-11-17')
    assert mkdir.call_count==native.call_count==seed.call_count==0 and not indexes.exists()


def test_w41_retriever_passes_explicit_limit(tmp_path,monkeypatch):
    laws,indexes=fixture(tmp_path,monkeypatch,1)
    with patch.object(rag,'build_index',side_effect=ValueError('unit stop before build')) as build:
        with pytest.raises(ValueError,match='unit stop'):rag.LawRetriever(laws,indexes,'2026-11-17')
    assert build.call_args.kwargs['max_documents']==25000


def test_w41_cli_passes_explicit_limit(tmp_path,monkeypatch):
    laws,indexes=fixture(tmp_path,monkeypatch,1)
    monkeypatch.setattr(sys,'argv',['index','--laws',str(laws),'--index-root',str(indexes),'--as-of','2026-11-17'])
    with patch.object(rag,'build_index',side_effect=ValueError('unit stop before build')) as build:
        with pytest.raises(ValueError,match='unit stop'):rag.main()
    assert build.call_args.kwargs['max_documents']==25000


def test_w41_service_passes_explicit_limit():
    from src.services import review
    service=review.ReviewService()
    with patch.object(review,'build_index',side_effect=ValueError('unit stop before build')) as build, \
         patch.object(service,'readiness',return_value={'status':'unit-only-stop'}):
        service.prepare_index()
    assert build.call_args.kwargs['max_documents']==25000


def test_w41_worker_passes_explicit_limit(tmp_path,monkeypatch):
    from src.services import index_worker
    laws,indexes=fixture(tmp_path,monkeypatch,1)
    result=Path(index_worker.__file__).resolve().parents[2]/'.runtime/w41-unit-only/status.json'
    monkeypatch.setattr(sys,'argv',['worker','--laws',str(laws),'--index-root',str(indexes),'--as-of','2026-11-17','--result',str(result)])
    with patch.object(index_worker,'constrain_resources',return_value={}), \
         patch.object(index_worker,'publish'), \
         patch.object(rag,'build_index',side_effect=ValueError('unit stop before build')) as build:
        assert index_worker.main()==1
    assert build.call_args.kwargs['max_documents']==25000
