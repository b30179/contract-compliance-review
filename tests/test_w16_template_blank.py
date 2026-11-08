"""Input sufficiency tests; contract originals remain read-only."""
import json
from pathlib import Path

import pytest

from src.agents.clause_extractor import clause_extractor
from src.agents.template_blank import FIELD_NAMES, analyze_template_blank
from src.runtime import ROOT


def blank_form():
    return '\n'.join(name + '：' + ' ' * 12 for name in FIELD_NAMES) + '\n第一条 交付\n双方应按约履行。'


def test_unfilled_form_with_standard_terms_is_mostly_blank():
    result = analyze_template_blank(blank_form())
    assert result['is_mostly_blank'] is True
    assert result['blank_labeled_fields'] >= 12


def test_filled_chinese_form_and_indented_values_are_not_mostly_blank():
    text = '\n'.join(name + '：        合成验收值' + str(i) for i, name in enumerate(FIELD_NAMES))
    assert analyze_template_blank(text)['is_mostly_blank'] is False
    wrapped = '\n'.join(name + '：\n        合成验收值' + str(i) for i, name in enumerate(FIELD_NAMES))
    assert analyze_template_blank(wrapped)['is_mostly_blank'] is False


def test_placeholder_ratio_uses_union_of_original_character_intervals():
    result = analyze_template_blank('a___b□□c')
    assert result['blank_ratio'] == 5 / 8
    assert result['substantive_characters'] == 3
    assert result['blank_fields'] == 2


@pytest.mark.parametrize('placeholder', [' ' * 8, '\u3000' * 4, '__', '＿＿', '□□', '（   ）', '(\t)'])
def test_every_required_filler_notation_is_counted(placeholder):
    result = analyze_template_blank('金额：' + placeholder)
    assert result['blank_fields'] >= 1 and result['blank_ratio'] > 0
    assert result['substantive_characters'] == 3


def test_named_fields_followed_by_blank_lines_and_spaces_are_identified():
    result = analyze_template_blank('出卖人：\n买受人：\n合同编号        \n金额：\n期限：\n')
    assert result['is_mostly_blank'] is True
    assert {'出卖人', '买受人', '合同编号', '金额', '期限'} <= set(result['blank_field_names'])


def test_no_blanks_preserves_substantive_count_and_is_not_blank():
    value = '甲方按约支付价款。乙方交付货物。'
    assert analyze_template_blank(value)['blank_ratio'] == 0
    assert analyze_template_blank(value)['substantive_characters'] == len(value)
    assert analyze_template_blank(value)['is_mostly_blank'] is False


def test_extraction_returns_marker_without_modifying_original_offsets():
    value = blank_form()
    result = clause_extractor({'mode': 'rule_based', 'text': value})
    assert result['extraction_result']['template_blank']['is_mostly_blank'] is True
    assert all(value[c['start_offset']:c['end_offset']] == c['text'] for c in result['clauses'])


def test_real_public_pdf_template_is_detected():
    from pypdf import PdfReader
    path = ROOT / 'data/raw/chinese_contracts/beijing-official-contracts/originals/67c0297b41ecec12898c8e99.pdf'
    if not path.exists(): pytest.skip('requires local public PDF corpus; not a passed real-sample check')
    text = '\n'.join(page.extract_text() or '' for page in PdfReader(path).pages)
    assert analyze_template_blank(text)['is_mostly_blank'] is True


def test_real_filled_cuad_contract_is_not_mostly_blank():
    path = ROOT / 'data/processed/contracts.jsonl'
    if not path.exists(): pytest.skip('requires local CUAD corpus; not a passed real-sample check')
    with path.open(encoding='utf-8') as stream:
        sample = next((json.loads(line) for line in stream if json.loads(line).get('source', {}).get('dataset') == 'CUAD'), None)
    if not sample: pytest.skip('no local filled CUAD source available')
    assert len(sample['text']) > 10000
    assert analyze_template_blank(sample['text'])['is_mostly_blank'] is False
