"""Typed forms and dictionary-independent fallback; originals are read-only."""
from functools import lru_cache
from pathlib import Path

import pytest

from src.agents import template_blank
from src.agents.template_blank import TYPE_FIELDS, TEMPLATE_BLANK_NOTICE, analyze_template_blank
from src.runtime import ROOT

PDF_CASES = [
    ('67c0297b41ecec12898c8e99.pdf', True),
    ('67e646e941ecec12898cad9e.pdf', False),
    ('67c02aff41ecec12898c8ed3.pdf', True),
]


@lru_cache(maxsize=3)
def real_text(filename):
    from pypdf import PdfReader
    path = ROOT / 'data/raw/chinese_contracts/beijing-official-contracts/originals' / filename
    if not path.is_file():
        pytest.skip('requires local original PDF; skipped is not a passed real-sample check')
    return '\n'.join(page.extract_text() or '' for page in PdfReader(path).pages)


@pytest.mark.parametrize('filename,expected', PDF_CASES)
def test_three_real_pdf_regressions(filename, expected):
    result = analyze_template_blank(real_text(filename))
    assert result['is_mostly_blank'] is expected
    assert 'v2/types_and_document_labels' in result['method']
    assert result['criterion'] in {'critical_fields_unfilled', 'blank_density_mostly'} if expected else result['criterion'] == 'not_mostly_blank'


@pytest.mark.parametrize('kind', tuple(TYPE_FIELDS))
def test_all_requested_types_define_parties_amount_and_term_and_detect_blank(kind):
    profile = TYPE_FIELDS[kind]
    assert all(profile[key] for key in ('parties', 'amounts', 'terms'))
    fields = (*profile['parties'][:2], profile['amounts'][0], profile['terms'][0], '合同编号')
    text = kind + '合同\n' + '\n'.join(name + '：' + ' ' * 12 for name in fields)
    result = analyze_template_blank(text)
    assert result['is_mostly_blank'] is True
    assert kind in result['contract_field_profiles']
    assert len(result['matched_core_blank_fields'][kind]) >= 3
    filled = kind + '合同\n' + '\n'.join(name + '：' + ' ' * 12 + '合成已填值' for name in fields)
    assert analyze_template_blank(filled)['is_mostly_blank'] is False


def test_unknown_labels_trigger_density_even_without_dictionary_matches(monkeypatch):
    import re
    monkeypatch.setattr(template_blank, '_LABEL', re.compile(r'(?!)'))
    text = '\n'.join(name + '：' + ' ' * 12 for name in
                     ('登记主体', '接收主体', '识别代号', '履行窗口', '结算基准', '交割范围'))
    result = analyze_template_blank(text)
    assert result['is_mostly_blank'] is True
    assert result['criterion'] == 'blank_density_mostly'
    assert result['document_label_check']['identified_fields'] == 6
    assert result['document_label_check']['blank_labeled_ratio'] == 1


def test_sparse_unknown_fields_and_long_boilerplate_are_not_enough():
    few = '自定义模板\n登记主体：            \n接收主体：            '
    assert analyze_template_blank(few)['is_mostly_blank'] is False
    many = '\n'.join(name + '：' + ' ' * 8 for name in
                     ('登记主体', '接收主体', '识别代号', '履行窗口', '结算基准', '交割范围'))
    assert analyze_template_blank(many + '\n' + '这是已提供的连续约定正文。' * 100)['is_mostly_blank'] is False


def test_filled_unknown_labels_are_not_blank_despite_large_indentation():
    value = '\n'.join(name + '：' + ' ' * 50 + '合成已填值' for name in
                      ('登记主体', '接收主体', '识别代号', '履行窗口', '结算基准', '交割范围'))
    assert analyze_template_blank(value)['is_mostly_blank'] is False


def test_rental_uses_existing_report_skip_and_ui_notice(monkeypatch):
    from src.agents.supervisor import build_graph
    from src.ui.workspace import template_blank_notice
    def forbidden(*args, **kwargs):
        pytest.fail('空白租赁模板不得执行实体校验／检索')
    monkeypatch.setattr('src.agents.supervisor.compliance_checker', forbidden)
    state = build_graph('rule_based').invoke({'mode': 'rule_based', 'text': real_text(PDF_CASES[2][0]),
                                  'title': '公开租赁模板', 'events': [], 'errors': []})
    assert state['compliance_result']['status'] == 'skipped'
    assert state['compliance_result']['risk_score'] is None
    assert TEMPLATE_BLANK_NOTICE in state['report_result']['markdown']
    html = template_blank_notice({'rule_result': state})
    assert '未填写模板，已跳过实质审查' in html
