from copy import deepcopy
from pathlib import Path
import pytest
from scripts.w30_candidate_promotion import plan, validate_admission


def valid():
    return ({"status":"candidate_ready","activated":False,"admission":{"coverage":True}},
        {"coverage":{"expected_articles_in_corpus":46,"expected_articles_total":55},
         "recall":{"hit_at_1":6,"hit_at_3":8,"hit_at_5":8,"hit_at_10":9,
                   "production_hit_at_3":8,"recall_at_3":8/46,"mrr":0.151268115942029},
         "self_retrieval":{"self_hit_at_1":6},"baseline":{"passed":True}})


def test_exact_candidate_is_eligible_for_plan_not_activation():
    receipt,retrieval=valid()
    original=deepcopy((receipt,retrieval))
    validate_admission(receipt,retrieval)
    assert (receipt,retrieval)==original and receipt['activated'] is False


@pytest.mark.parametrize('fault',['active','coverage','hit','mrr','self','regression'])
def test_promotion_plan_rejects_each_failed_gate(fault):
    receipt,retrieval=valid()
    if fault=='active':receipt['activated']=True
    if fault=='coverage':retrieval['coverage']['expected_articles_in_corpus']=45
    if fault=='hit':retrieval['recall']['hit_at_3']=7
    if fault=='mrr':retrieval['recall']['mrr']=0.15
    if fault=='self':retrieval['self_retrieval']['self_hit_at_1']=5
    if fault=='regression':retrieval['baseline']['passed']=False
    with pytest.raises(ValueError):validate_admission(receipt,retrieval)


def test_plan_cannot_target_formal_files_or_existing_paths(tmp_path):
    with pytest.raises(ValueError,match='新计划文件'):
        plan(Path('data/processed/laws.jsonl'),tmp_path/'absent')
    with pytest.raises(ValueError,match='新计划文件'):
        plan(tmp_path/'outside.json',tmp_path/'absent')
