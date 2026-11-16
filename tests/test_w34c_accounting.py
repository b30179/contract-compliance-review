"""Synthetic observation accounting; no benchmark files or labels."""
from scripts import w34c_analysis as analysis


def test_query_weights_union_counts_and_local_tightening_are_distinct(monkeypatch):
    first, second = '合成查询甲', '合成查询乙'
    a, b = analysis.gate.text_digest(first), analysis.gate.text_digest(second)
    observed = {a:{'exempt_v1':3,'exempt_v2':1,'exempt_ids_v1':['a','b','c'],'exempt_ids_v2':['c']},
                b:{'exempt_v1':1,'exempt_v2':1,'exempt_ids_v1':['b'],'exempt_ids_v2':['b']}}
    monkeypatch.setattr(analysis,'effects',lambda path:observed)
    cases = [{'id':key,'expected':[{'status':'hit'},{'status':'hit'}]}
             for key in ('row-a','row-b','row-c')]
    cases.append({'id':'absent','expected':[{'status':'not_in_corpus'}]})
    result = analysis.exemption_statistics(None,cases,{'row-a':first,'row-b':first,'row-c':second,'absent':'不检索'})
    assert result['retrieved_case_row_weight'] == 3
    assert result['unique_query_sha'] == 2
    assert result['weighted_query_record_exemptions_v1'] == 7
    assert result['weighted_query_record_exemptions_v2'] == 3
    assert result['union_exempt_new_records_v1'] == 3
    assert result['union_exempt_new_records_v2'] == 2
    assert result['union_difference'] == 1
    assert result['union_records_tightened_in_at_least_one_query'] == 2


def test_missing_observation_is_reported_instead_of_claimed_zero(monkeypatch):
    monkeypatch.setattr(analysis,'effects',lambda path:{})
    cases = [{'id':'synthetic','expected':[{'status':'hit'}]}]
    result = analysis.exemption_statistics(None,cases,{'synthetic':'合成查询'})
    assert result['queries_without_hook_observation'] == [analysis.gate.text_digest('合成查询')]
    assert result['retrieved_case_row_weight'] == 1
