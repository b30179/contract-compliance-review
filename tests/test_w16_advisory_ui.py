from urllib.parse import parse_qs, urlsplit

from src.ui.advisory import advice_items, render_advisory, render_original


def synthetic_result():
    prefix = '合成界面夹具😀，不是模型结果\n'
    fragment = '第一条 责任\n乙方不承担任何责任。<b>仅合成标记</b>'
    original = prefix + fragment
    clause = {'text': fragment, 'start_offset': len(prefix), 'end_offset': len(original)}
    return {'review_id': 'w16-synthetic-advisory', 'filename': 'synthetic.txt',
            'rule_result': {'text': original, 'clauses': [clause], 'extraction_result': {'clauses': [clause]}},
            'llm_result': {'status': 'success', 'suggestions': [
                {'clause_index': 0, 'evidence': '乙方不承担任何责任。', 'opinion': '建议人工核对免责范围。',
                 'suggested_type': '违约责任', 'risk_level': '未判定', 'law_record_ids': []}]}}


def test_contract_has_exact_unicode_source_position_and_session_only_decision():
    result = synthetic_result()
    item = advice_items(result)[0]
    assert result['rule_result']['text'][item['evidence_start']:item['evidence_end']] == item['evidence']
    assert item['confirmation'] == '待人工确认'
    assert item['decision'] is None and item['persisted'] is False
    assert item['decision_storage'] == 'browser_session_only'
    query = {key: values[0] for key, values in parse_qs(urlsplit(item['source_href']).query).items()}
    html = render_original(result, query)
    assert '<mark data-evidence-target tabindex="-1">乙方不承担任何责任。</mark>' in html
    assert '&lt;b&gt;仅合成标记&lt;/b&gt;' in html


def test_closed_slot_and_clickable_choices_do_not_invent_confidence():
    html = render_advisory(synthetic_result())
    assert '未启用（作者未开启）' in html
    assert '待人工确认' in html and '证据原文片段' in html
    assert 'data-advisory-action="adopted"' in html and 'data-advisory-action="rejected"' in html
    assert '跳回原文位置' in html and '未写入业务库或人工金标准' in html
    assert '置信度：' not in html


def test_failed_advice_is_not_presented_as_a_valid_suggestion():
    result = synthetic_result()
    result['llm_result']['status'] = 'failed'
    assert advice_items(result) == []
    assert 'data-advisory-action' not in render_advisory(result)


def test_unverified_evidence_is_discarded_and_missing_offsets_disable_jump():
    result = synthetic_result()
    result['llm_result']['suggestions'][0]['evidence'] = '原文中不存在'
    assert advice_items(result) == []
    result = synthetic_result()
    result['rule_result']['clauses'][0].pop('start_offset')
    assert advice_items(result)[0]['source_href'] is None
    assert '原文偏移尚未核验' in render_advisory(result)


def test_bad_or_outside_query_never_highlights_and_markup_is_escaped():
    result = synthetic_result()
    for query in ({}, {'clause_index': '-1', 'evidence_start': '0', 'evidence_end': '3'},
                  {'clause_index': '0', 'evidence_start': '0', 'evidence_end': '999999'}):
        assert '<mark ' not in render_original(result, query)
    result['llm_result']['suggestions'][0]['opinion'] = '<script>bad()</script>'
    html = render_advisory(result)
    assert '<script>' not in html and '&lt;script&gt;' in html
