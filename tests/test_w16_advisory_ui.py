from urllib.parse import parse_qs, urlsplit

from src.ui.advisory import advice_items, render_advisory, render_original
from src.ui.pdf_evidence import render_pdf_evidence
from src.ui.finding_review import render_finding_evidence
from src.ui.workspace import priority_review_panel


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


def test_priority_panel_orders_saved_signals_and_only_links_verified_spans():
    from bs4 import BeautifulSoup

    result = synthetic_result()
    rule = result["rule_result"]
    expected = rule["clauses"][0]["text"]
    rule["scenario"] = "采购"
    rule["compliance_result"] = {"status": "success", "findings": [
        {"clause_index": 0, "clause_type": "违约责任", "text": expected, "risk_level": "中",
         "matched_rules": [{"rule_id": "R-DAILY-PENALTY"}]},
        {"clause_index": 0, "clause_type": "免责", "text": "与原文不一致", "risk_level": "高",
         "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION"}]},
        {"clause_index": 1, "clause_type": "其他", "text": "未判定内容", "risk_level": "未判定"},
    ]}
    panel = BeautifulSoup(priority_review_panel(result), "html.parser")
    high, medium = panel.select("li")
    assert "高级规则信号" in high.text
    assert "免责主体与限定语境" in high.text
    assert "evidence_start" not in high.select_one("a")["href"]
    assert "中级规则信号" in medium.text
    link = medium.select_one("a")["href"]
    query = {key: values[0] for key, values in parse_qs(urlsplit(link).query).items()}
    marked = BeautifulSoup(render_original(result, query), "html.parser").select_one("mark")
    assert marked.text == expected
    assert not medium.select("b")


def test_priority_panel_explains_unfinished_review_without_promoting_unknown():
    result = synthetic_result()
    html = priority_review_panel(result)
    assert "审查未完成" in html
    assert "未判定条款仍需核对" in html
    assert "<li>" not in html


def test_pdf_review_links_cross_page_findings_and_highlights_only_the_current_page():
    from bs4 import BeautifulSoup

    first, second = '第一条 责任😀\n乙方承诺', '继续履行；<span>保留原字符</span>'
    original = first + '\n\n' + second
    clause = {'text': original, 'start_offset': 0, 'end_offset': len(original)}
    result = {'review_id': 'isolated-pdf-fixture', 'filename': 'fixture.pdf', 'rule_result': {
        'text': original, 'input_format': 'pdf', 'clauses': [clause],
        'compliance_result': {'findings': [{'clause_index': 0, 'risk_level': '高', 'text': original}]},
        'input_ocr_pages': [
            {'page': 1, 'source': 'text_layer', 'text_start_offset': 0, 'text_end_offset': len(first)},
            {'page': 2, 'source': 'ocr', 'text_start_offset': len(first) + 2, 'text_end_offset': len(original),
             'structure_lost': True},
        ],
    }}
    panel = BeautifulSoup(priority_review_panel(result), 'html.parser')
    link = panel.select_one('li a')
    assert link.text == '核对原页 · 第 1–2 页'
    query = dict((key, values[0]) for key, values in parse_qs(urlsplit(link['href']).query).items())
    first_view = BeautifulSoup(render_pdf_evidence(result, query, '/ui/03-review/'), 'html.parser')
    assert first_view.select_one('mark').text == first
    assert first_view.select_one('[data-source-preview]')['src'].endswith('/original-page/1')
    assert '本页 PDF 文字层' in first_view.text
    next_page = parse_qs(urlsplit(first_view.select_one('a[rel=next]')['href']).query)
    assert next_page['evidence_end'] == [str(len(original))] and next_page['pdf_page'] == ['2']

    archive_view = BeautifulSoup(render_pdf_evidence(result, {**query, 'pdf_page': '2'},
                                                   '/ui/08-auth-library/', archived=True), 'html.parser')
    assert archive_view.select_one('mark').text == second
    assert not archive_view.select('mark span')
    assert archive_view.select_one('[data-source-preview]')['src'].endswith('/2?archived=true')
    assert '本页 OCR 识别文本' in archive_view.text and '丢失了表格结构' in archive_view.text
    assert 'tab=archive' in archive_view.select_one('a[rel=prev]')['href']


def test_missing_or_unreliable_pdf_mapping_keeps_exact_full_text_highlight():
    from bs4 import BeautifulSoup

    result = synthetic_result()
    result.update(filename='fixture.pdf')
    item = advice_items(result)[0]
    query = dict((key, values[0]) for key, values in parse_qs(urlsplit(item['source_href']).query).items())
    for pages in ([], [{'page': 1, 'text_start_offset': 1, 'text_end_offset': 2}]):
        result['rule_result']['input_ocr_pages'] = pages
        view = BeautifulSoup(render_pdf_evidence(result, query, '/ui/03-review/'), 'html.parser')
        assert '页码待核' in view.select_one('[data-page-map-unavailable]').text
        assert view.select_one('pre').text == result['rule_result']['text']
        assert view.select_one('mark').text == item['evidence']
        assert not view.select('[data-source-preview]')


def test_finding_review_marks_verified_evidence_but_keeps_ambiguous_excerpt_readable():
    from bs4 import BeautifulSoup

    result = synthetic_result()
    rule = result['rule_result']
    result['filename'] = 'fixture.pdf'
    rule['input_ocr_pages'] = [{'page': 1, 'source': 'ocr',
                                'text_start_offset': 0, 'text_end_offset': len(rule['text'])}]
    item = {'clause_index': 0, 'text': '乙方不承担任何责任。'}
    rendered = BeautifulSoup(render_finding_evidence(result, item, '/ui/03-review/'), 'html.parser')
    assert rendered.select_one('[data-source-preview]')['src'].endswith('/original-page/1')
    assert rendered.select_one('mark').text == item['text']
    repeated = render_finding_evidence(result, {**item, 'text': 'b'}, '/ui/03-review/')
    assert '证据位置待核' in repeated and '<mark ' not in repeated
