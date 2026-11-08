"""Blank input is visibly unassessed; no rules, retrieval or cloud calls are faked."""
from contextlib import nullcontext
from datetime import date
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
import pytest

from src.agents.report_generator import report_generator
from src.agents.supervisor import build_graph
from src.agents.template_blank import FIELD_NAMES, TEMPLATE_BLANK_NOTICE
from src.api.workspace import create_workspace_app
from src.persistence.database import Database
from src.runtime import ROOT
from src.services.review import ReviewService
from src.ui.app import report_view
from src.ui.workspace import template_blank_notice
from tests.test_w15_defects import FixtureRetriever


def blank_text():
    return '\n'.join(name + '：________' for name in FIELD_NAMES) + '\n第一条 责任\n具体约定待填写。'


@pytest.mark.parametrize('orchestration', ['sequential', 'parallel'])
def test_blank_graph_skips_entity_rules_and_retrieval_keeps_null_risk(orchestration):
    state = {'mode': 'rule_based', 'text': blank_text(), 'events': [], 'errors': [], 'timings': []}
    with patch('src.agents.supervisor.compliance_checker', side_effect=AssertionError('No substantive checking')) as check:
        result = build_graph('rule_based', orchestration=orchestration).invoke(state)
    check.assert_not_called()
    assert result['risk_score'] is result['compliance_result']['risk_score'] is None
    assert result['compliance_result']['status'] == 'skipped'
    assert result['review_summary']['checked_clauses'] == 0
    assert result['extraction_result']['template_blank']['is_mostly_blank'] is True
    assert not result.get('errors')


def test_warning_appears_after_first_paragraph_before_summary_and_conclusion():
    result = build_graph('rule_based').invoke({'text': blank_text()})
    markdown = result['report_result']['markdown']
    assert markdown.index('当前为规则实现') < markdown.index(TEMPLATE_BLANK_NOTICE) < markdown.index('## 汇总')
    assert '实体校验' in markdown and '未判定（null）' in markdown
    assert '本次规则未检出风险信号，不代表' not in markdown


def test_filled_contract_still_runs_existing_rules_without_template_warning():
    with patch('src.agents.compliance_checker.LawRetriever', FixtureRetriever):
        result = build_graph('rule_based').invoke({'text': '第一条 责任\n甲方不承担任何责任。'})
    assert result['risk_score'] == 80
    assert result['compliance_result']['status'] == 'success'
    assert TEMPLATE_BLANK_NOTICE not in result['report_result']['markdown']


def test_false_flag_preserves_normal_report_text():
    state = {'mode': 'rule_based', 'text': '正常约定', 'extraction_result': {'status': 'success', 'clauses': []},
             'compliance_result': {'status': 'empty', 'risk_score': None}}
    before = report_generator(state)
    after = report_generator({**state, 'extraction_result': {**state['extraction_result'],
                              'template_blank': {'is_mostly_blank': False}}})
    assert before == after


@pytest.fixture
def api_result():
    parent = ROOT / '.runtime/tests'; parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='w16-blank-report-', dir=parent) as temporary:
        adviser = SimpleNamespace(advise=Mock(side_effect=AssertionError('Never call a model for a blank template')))
        service = ReviewService(Path(temporary), adviser=adviser)
        service._state = {'status': 'ready', 'as_of': date.today().isoformat(), 'indexed_count': 0, 'message': 'fixture'}
        app = create_workspace_app(service, database=Database(), with_ui=False, prepare=False)
        with patch('src.services.review.prepared_snapshot', side_effect=lambda *_a, **_k: nullcontext()), \
                patch('src.agents.compliance_checker.LawRetriever', side_effect=AssertionError('No retrieval')), \
                TestClient(app) as client:
            response = client.post('/api/review', files={'file': ('synthetic-blank.txt', blank_text().encode(), 'text/plain')},
                                   data={'mode': 'auto'})
            assert response.status_code == 200, response.text
            result = response.json()
            yield result, client, adviser


def test_api_and_saved_snapshot_both_expose_marker_and_no_model_request(api_result):
    result, client, adviser = api_result
    assert result['template_blank']['is_mostly_blank'] is True
    assert result['assessment_status'] == 'skipped_template_blank'
    assert result['rule_result']['compliance_result']['risk_score'] is None
    assert result['llm_result']['attempted_calls'] == 0
    assert client.get('/api/review/' + result['review_id']).json() == result
    adviser.advise.assert_not_called()


def test_live_ui_notice_and_report_summary_explicitly_state_skipped_assessment(api_result):
    result, _, _ = api_result
    html = template_blank_notice(result)
    assert 'role="status"' in html and '未填写模板，已跳过实质审查' in html
    assert TEMPLATE_BLANK_NOTICE in html
    assert '未填写模板' in report_view(result).mode
    assert template_blank_notice({'template_blank': {'is_mostly_blank': False}}) == ''


@pytest.mark.parametrize('orchestration', ['sequential', 'parallel'])
def test_progress_does_not_claim_skipped_rules_or_retrieval_completed(monkeypatch, api_result, orchestration):
    result, _, _ = api_result
    monkeypatch.setenv('CONTRACT_REVIEW_AGENT_ORCHESTRATION', orchestration)
    # Exercise the actual service event adapter in both graph forms.
    service = ReviewService(ROOT / '.runtime/w16/progress-fixture')
    state = {'mode': 'rule_based', 'text': blank_text(), 'orchestration': orchestration}
    messages = []
    with patch('src.services.review.prepared_snapshot', side_effect=lambda *_a: nullcontext()):
        service._run_rules(state, messages.append)
    assert any('已跳过实质审查' in message for message in messages)
    assert '规则校验与候选法条检索阶段完成' not in messages
