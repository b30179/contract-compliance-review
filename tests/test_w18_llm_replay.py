"""Full original adviser with MockTransport; no credential/configuration/network I/O."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest

from src.agents.clause_extractor import clause_extractor
from src.runtime import ROOT
from src.services.advisory_policy import guard_advice
from src.services.human_review import advisory_items
from src.services.llm import LLMAdviser, LLMConfig, render_advisory_markdown

CASES = {
    'positive': None,
    'fabricated_evidence': 'evidence_not_exact_clause_substring',
    'fabricated_law': 'law_id_not_in_clause_candidates',
    'judgment_pattern': 'unsafe_or_factual_opinion',
    'bare_judgment_illegal': 'judgment_word_rejected',
    'bare_judgment_invalid': 'judgment_word_rejected',
    'malformed_json': 'invalid_json',
}


def replay_case(directory, case):
    from tests.test_w3_llm import fixture_result, fixture_response, fixture_suggestion
    from tests.test_w4_persistence import fixture_result as review_fixture
    from tests.test_w17_adoption_log import simulated_config
    directory = Path(directory).resolve()
    if not directory.is_relative_to(ROOT/'.runtime'):
        directory = ROOT/'.runtime/w18'/('mock-response-'+uuid4().hex)
    config = replace(simulated_config(), api_key='OFFLINE-MOCK-NOT-A-CREDENTIAL', ledger_dir=directory/'ledger')
    rule = fixture_result()
    rule.update(mode='rule_based', title='离线合成响应回放，非业务合同', type='其他', type_method='offline_fixture')
    rule.update(clause_extractor(rule))
    suggestion = fixture_suggestion()
    if case == 'fabricated_evidence':
        suggestion['evidence'] = '原文没有的付款条件'
    elif case == 'fabricated_law':
        suggestion['law_record_ids'] = ['fabricated-law-not-a-candidate']
    elif case == 'judgment_pattern':
        suggestion['opinion'] = '建议认定该约定违法且无效。'
    elif case == 'bare_judgment_illegal':
        suggestion['opinion'] = '建议该约定违法。'
    elif case == 'bare_judgment_invalid':
        suggestion['opinion'] = '建议该约定无效。'
    payload = fixture_response(suggestions=[suggestion], model='offline-fixture-not-real-call',
                               content='not JSON' if case == 'malformed_json' else None)
    received = []

    def mock_handler(request):
        received.append({'method':request.method, 'path':request.url.path})
        return httpx.Response(200, json=payload)

    before = deepcopy(rule)
    with patch('httpx.AsyncHTTPTransport.handle_async_request', side_effect=AssertionError('No real HTTP transport')) as live:
        original = LLMAdviser(config, transport=httpx.MockTransport(mock_handler)).advise(rule, mode='auto')
    assert rule == before and live.call_count == 0
    guarded = guard_advice(original)
    result = review_fixture(rule['text'].encode())
    result.update(filename='offline-replay-'+case+'.txt', rule_result=rule, llm_result=guarded,
        mode_label='合成响应离线回放，未调用真实模型',
        report_markdown='# 合成响应离线回放\n不代表业务或模型质量结论。\n'+render_advisory_markdown(guarded))
    return {'case':case, 'expected_failure_code':CASES[case], 'original_advice':original,
            'result':result, 'mock_response':payload, 'mock_transport_calls':len(received),
            'real_transport_calls':live.call_count, 'fixture_only':True}


@pytest.mark.parametrize('case', tuple(CASES))
def test_original_adviser_and_additional_gate_reject_all_required_counterexamples(tmp_path, case):
    outcome = replay_case(tmp_path/case, case)
    advice = outcome['result']['llm_result']
    assert outcome['mock_transport_calls'] == 1 and outcome['real_transport_calls'] == 0
    if case == 'positive':
        assert advice['status'] == 'success' and len(advisory_items(outcome['result'])) == 1
    else:
        assert advice['status'] == 'failed' and advice['failure_code'] == CASES[case]
        assert advice['suggestions'] == [] and not advisory_items(outcome['result'])
    if case.startswith('bare_judgment_'):
        assert outcome['original_advice']['status'] == 'success'
        assert advice['post_validation']['original_successful_calls'] == 1
        assert advice['successful_calls'] == 0


def test_quoted_original_judgment_words_do_not_become_generated_opinions():
    advice = {'status':'success', 'suggestions':[{'evidence':'原文写有无效', 'opinion':'建议人工核对原文及适用条件。'}]}
    assert guard_advice(advice) is advice


def test_rejected_advice_cannot_reach_ledger_or_become_ui_controls(tmp_path):
    from tests.test_w17_adoption_log import make_store, simulated_config
    from src.ui.advisory import render_advisory
    store = make_store(tmp_path/'store'); actor = SimpleNamespace(kind='user', id='offline-fixture-operator')
    for case in CASES:
        if case == 'positive':
            continue
        replay = replay_case(tmp_path/case, case)
        result = replay['result']
        html = render_advisory(result, config=simulated_config(), history=store.read_adoptions(actor))
        assert 'data-advisory-id=' not in html
        with pytest.raises(ValueError):
            store.save_adoption(result, result['review_id']+':'+('0'*24), 'adopted', actor, config=simulated_config())
    assert not store.adoption_path.exists() and not store.csv_path.exists()


def test_historical_raw_bare_judgment_is_also_blocked_at_adoption_boundary(tmp_path):
    from tests.test_w17_adoption_log import make_store, simulated_config
    replay = replay_case(tmp_path/'response', 'bare_judgment_invalid')
    result = replay['result']; result['llm_result'] = replay['original_advice']
    assert result['llm_result']['status'] == 'success' and advisory_items(result) == []
    store = make_store(tmp_path/'store')
    with pytest.raises(ValueError):
        store.save_adoption(result, result['review_id']+':'+('0'*24), 'adopted',
            SimpleNamespace(kind='user', id='offline-fixture-operator'), config=simulated_config())
    assert not store.adoption_path.exists()


def test_valid_response_adopt_reject_export_and_api_closed_again(tmp_path):
    from tests.test_w17_adoption_log import api_fixture, simulated_config
    with api_fixture(tmp_path) as f:
        result = replay_case(tmp_path/'response', 'positive')['result']
        facade = f['app'].state.workspace; facade._record(result, f['actor'])
        f['store'].adoption_path = f['store'].dataset_path.parent/'data/eval/w17_llm_adoptions.jsonl'
        url = '/api/review/'+result['review_id']+'/adoptions'
        item = advisory_items(result)[0]
        with patch.object(LLMConfig, 'from_environment', return_value=simulated_config()):
            for decision in ['adopted', 'rejected']:
                response = f['client'].post(url, json={'suggestion_id':item['id'], 'decision':decision})
                assert response.status_code == 200 and response.json()['created']
        log = f['store'].adoption_path.read_bytes()
        rows = f['client'].get(url).json()['records']
        assert [row['decision'] for row in rows] == ['adopted', 'rejected']
        assert all(row['model'] == 'offline-fixture-not-real-call' and not row['human_review_completed'] for row in rows)
        assert f['client'].get(url+'/export').status_code == 200
        assert f['client'].post(url, json={'suggestion_id':item['id'], 'decision':'adopted'}).status_code == 403
        assert f['store'].adoption_path.read_bytes() == log
        assert f['store'].summary()['reviewed_pairs'] == 0 and not f['store'].csv_path.exists()


def test_review_service_applies_gate_before_report_and_snapshot_save(tmp_path):
    from src.services.review import ReviewService, _today
    from tests.test_w3_service import FixtureGraph, TEXT
    directory = ROOT/'.runtime/w18'/('service-gate-'+uuid4().hex)
    class UnsafeFixtureAdviser:
        def advise(self, result, mode='auto'):
            return {'status':'success', 'model':'offline-fixture-not-real-call', 'suggestions':[
                {'clause_index':0, 'evidence':'甲方按照约定支付货款。', 'opinion':'建议该约定违法。'}]}
    service = ReviewService(directory, adviser=UnsafeFixtureAdviser())
    service._state = {'status':'ready', 'as_of':_today()}
    with patch('src.services.review.build_graph', return_value=FixtureGraph()):
        result = service.review_bytes(TEXT.encode(), 'offline-fixture.txt')
    assert result['llm_result']['failure_code'] == 'judgment_word_rejected'
    assert '建议该约定违法' not in result['report_markdown']
    assert service.get(result['review_id'])['llm_result']['suggestions'] == []
