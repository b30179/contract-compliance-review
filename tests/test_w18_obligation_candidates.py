"""Exact source candidates, date uncertainty, scoped writes and real-PDF controls."""
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from src.agents.obligation_candidates import extract_obligation_candidates as extract


@pytest.mark.parametrize('text,expected', [
    ('甲方应于2026年12月1日付款。', '2026-12-01'),
    ('交付日期为12月1日。', None),
    ('自2026年1月1日起30天内付款。', '2026-01-31'),
    ('交付期限为自2026年1月31日起1个月。', '2026-02-28'),
    ('质保自2024年2月29日起1年。', '2025-02-28'),
    ('合同签订日期：2026年1月1日。合同签订之日起三十日内付款。', '2026-01-31'),
    ('合同签订之日起30日内付款。', None),
    ('验收后30日付款。', None),
    ('付款日期另行约定。', None),
    ('甲方应支付费用。', None),
    ('付款日为2026年2月30日。', None),
    ('若验收完成，于2026年12月1日付款。', None),
    ('合同于2026年1月1日签订，付款事项由甲方负责。', None),
    ('自2026年1月1日起30天内付款，2026年3月1日交付。', None),
    ('2026年1月1日付款，2026年2月1日交付到指定场所。', None),
])
def test_supported_dates_and_unknowns(text, expected):
    item = next(row for row in extract(text)['items'] if row['obligation_type'] in {'payment', 'delivery', 'warranty'})
    assert item['suggested_due_date'] == expected
    assert item['needs_date'] is (expected is None)
    assert text[item['evidence_start']:item['evidence_end']] == item['evidence']


def test_order_exact_spans_distinct_types_and_stable_ids():
    text = ' 付款后交付。\n验收后结算；保修期限待填。'
    result = extract(text)
    assert result == extract(text)
    assert [row['obligation_type'] for row in result['items']] == ['payment', 'delivery', 'acceptance', 'settlement', 'warranty', 'other']
    assert len({row['id'] for row in result['items']}) == result['count']
    for row in result['items']:
        assert text[row['evidence_start']:row['evidence_end']] == row['evidence']
        assert '触发词' in row['basis'] and '[' in row['basis']
        assert not any(word in row['basis'] for word in ('违法', '无效', '应当承担'))
    assert extract('双方联系方式及签章。')['count'] == 0


def test_multiple_or_missing_signature_anchors_never_use_clock():
    text = '合同签订日期：2026年1月1日。合同签订日期：2026年2月1日。合同签订之日起30日内付款。'
    assert all(row['needs_date'] for row in extract(text)['items'])


@pytest.mark.parametrize('filename,blank', [
    ('67c0297b41ecec12898c8e99.pdf', True),
    ('67c02aff41ecec12898c8ed3.pdf', True),
    ('67e646e941ecec12898cad9e.pdf', False),
])
def test_real_pdf_candidates_have_exact_evidence_and_no_invented_template_dates(filename, blank):
    from tests.test_w17_template_blank_types import real_text
    text = real_text(filename)
    result = extract(text)
    expected_counts = {'67c0297b41ecec12898c8e99.pdf': 8, '67c02aff41ecec12898c8ed3.pdf': 11,
                       '67e646e941ecec12898cad9e.pdf': 73}
    assert result['count'] == expected_counts[filename]
    from src.agents.clause_extractor import clause_extractor
    clauses = clause_extractor({'mode': 'rule_based', 'text': text})['clauses']
    for item in result['items']:
        # Use boolean assertions to avoid dumping third-party source into logs.
        assert bool(text[item['evidence_start']:item['evidence_end']] == item['evidence'])
        assert item['trigger_word'] in item['evidence']
        assert any(item['evidence'] in clause['text'] for clause in clauses)
    assert all(row['needs_date'] for row in result['items'])
    if blank:
        assert sum(row['needs_date'] for row in result['items']) / result['count'] >= .9
        assert all(row['suggested_due_date'] is None for row in result['items'])


def candidate_api(tmp_path):
    from tests.test_w17_adoption_log import api_fixture
    return api_fixture(tmp_path)


def seeded(fixture, *, input_text_source='text_layer'):
    from tests.test_w4_persistence import fixture_result
    result = fixture_result('合成履约测试。2026年12月1日付款。验收后返还保证金。'.encode())
    result['rule_result']['input_text_source'] = input_text_source
    result['review_id'] = str(uuid4())
    fixture['app'].state.workspace._record(result, fixture['actor'])
    return result


def test_only_selected_candidates_are_saved_idempotently_via_existing_api(tmp_path):
    with candidate_api(tmp_path) as f:
        result = seeded(f); facade = f['app'].state.workspace; client = f['client']
        # The exact current request/cookies are taken from the authenticated TestClient.
        from types import SimpleNamespace
        request = SimpleNamespace(cookies=dict(client.cookies))
        candidates = facade.obligation_candidates(request, result['review_id'])
        assert not facade.repository.list_obligations(f['actor'])
        empty = client.post('/api/obligations', json={'review_id': result['review_id'], 'selections': []})
        assert empty.status_code == 200 and empty.json()['created'] == 0
        item = candidates['items'][0]
        body = {'review_id': result['review_id'], 'selections': [{'id': item['id'], 'due_date': '2026-12-02'}]}
        saved = client.post('/api/obligations', json=body)
        assert saved.status_code == 200 and saved.json()['created'] == 1
        assert client.post('/api/obligations', json=body).json()['created'] == 0
        rows = facade.repository.list_obligations(f['actor'])
        assert len(rows) == 1 and rows[0]['content'] == item['evidence']
        assert rows[0]['due_date'] == '2026-12-02' and rows[0]['revision'] == 1
        assert facade.obligation_candidates(request, result['review_id'])['items'][0]['saved']


def test_missing_date_and_forged_candidate_and_other_owner_rejected(tmp_path):
    from fastapi.testclient import TestClient
    with candidate_api(tmp_path) as f:
        result = seeded(f); client = f['client']; rid = result['review_id']
        item = extract(result['rule_result']['text'])['items'][0]
        for selection in ({'id': item['id'], 'due_date': ''}, {'id': 'forged', 'due_date': '2026-12-02'}):
            assert client.post('/api/obligations', json={'review_id': rid, 'selections': [selection]}).status_code == 422
        with TestClient(f['app']) as other:
            assert other.post('/api/obligations', json={'review_id': rid, 'selections': []}).status_code == 404
        assert not f['app'].state.workspace.repository.list_obligations(f['actor'])


def test_scan_candidates_keep_ocr_evidence_and_require_manual_entry(tmp_path):
    with candidate_api(tmp_path) as f:
        result = seeded(f, input_text_source='ocr_only')
        client = f['client']
        review_id = result['review_id']
        response = client.get('/api/review/' + review_id)
        assert response.status_code == 200, response.text
        candidates = response.json()['obligation_candidates']
        assert candidates['requires_image_review']
        assert all(item['suggested_due_date'] is None and item['needs_date'] for item in candidates['items'])
        item = candidates['items'][0]
        text = result['rule_result']['text']
        assert item['evidence'] == text[item['evidence_start']:item['evidence_end']]
        saved = client.post('/api/obligations', json={
            'review_id': review_id, 'selections': [{'id': item['id'], 'due_date': '2026-12-02'}],
        })
        assert saved.status_code == 422, saved.text
        assert saved.json()['detail']['code'] == 'ocr_candidate_needs_manual_entry'
        assert not f['app'].state.workspace.repository.list_obligations(f['actor'])


def test_concurrent_duplicate_selection_keeps_one_obligation_and_one_audit(tmp_path):
    from types import SimpleNamespace
    from sqlalchemy import func, select
    from src.persistence.models import ObligationAudit
    with candidate_api(tmp_path) as f:
        result = seeded(f); facade = f['app'].state.workspace
        request = SimpleNamespace(cookies=dict(f['client'].cookies))
        item = facade.obligation_candidates(request, result['review_id'])['items'][0]
        with ThreadPoolExecutor(max_workers=4) as executor:
            list(executor.map(lambda _: facade.add_obligation_candidates(request, result['review_id'],
                [{'id': item['id'], 'due_date': '2026-12-02'}]), range(4)))
        assert len(facade.repository.list_obligations(f['actor'])) == 1
        with f['database'].session() as session:
            assert session.scalar(select(func.count()).select_from(ObligationAudit)) == 1
