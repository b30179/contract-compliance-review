"""Focused W34 tests kept outside the protected original tests directory."""
from copy import deepcopy
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w34_narrow_ingest as ingest
from scripts import w34_alias_variants as aliases

RULE = {key: ingest.gate.json_file(ingest.RULE)[key] for key in ingest.RULE_FIELDS}

@pytest.mark.parametrize('title,domain,tier', [
    ('买卖合同条例', 'contract', 'A'),
    ('民事诉讼证据解释', 'procedure', 'A'),
    ('劳动者权益保护法', 'labor', 'A'),
    ('行政强制条例', 'admin', 'A'),
    ('合同操作规定', 'contract', 'B'),
    ('知识产权合同细则', 'contract', 'B'),
])
def test_four_domains_and_two_tiers(title, domain, tier):
    result = ingest.selector(title, RULE)
    assert result is not None and result[0] == tier and domain in result[1]

@pytest.mark.parametrize('title', [
    '政府采购合同法', '烟草租赁条例', '行政管理规则', '天文观测法', '买卖合同通知',
])
def test_blacklist_and_tier_exclusions(title):
    assert ingest.selector(title, RULE) is None

def test_multiple_domains_retained():
    assert ingest.selector('劳动合同诉讼法', RULE) == ('A', ['contract', 'labor', 'procedure'])

def test_descriptive_entries_do_not_select():
    extra = {**deepcopy(RULE), 'entries': {'不应入库': ['任意条号']}, 'coverage_after': {}}
    assert ingest.selector('合同法', extra) == ingest.selector('合同法', RULE)
    assert ingest.selector('不应入库', extra) is None

def generate(titles, original=None):
    original = original or {'version': 'test', 'policy': 'fixture', 'entities': {}}
    mapping = {aliases.gate.name_key(name): entity
               for entity, values in original['entities'].items() for name in (entity, *values)}
    rows = [(i, {'law_ref': [{'law_title': title}]}) for i, title in enumerate(titles)]
    with patch.object(aliases.gate, 'load_aliases', return_value=(mapping, {})), patch.object(aliases.gate, 'jsonl', return_value=rows):
        return aliases.generate(Path('synthetic-in-memory-only'), original)

def test_brackets_only_and_old_payload_retained():
    original = {'version': 'test', 'policy': 'fixture', 'entities': {'示例《合同法》解释': ['原有显式简称']}}
    before = deepcopy(original)
    payload, receipt = generate(['示例《合同法》解释'], original)
    assert original == before
    assert payload['version'] == original['version'] and payload['policy'] == original['policy']
    assert set(payload['entities']['示例《合同法》解释']) == {'原有显式简称', '示例〈合同法〉解释'}
    assert receipt['new_alias_count'] == 1

def test_single_and_double_titles_merge_without_duplicate_entity():
    original = {'version': 'test', 'policy': 'fixture', 'entities': {'示例《合同法》解释': []}}
    payload, _ = generate(['示例〈合同法〉解释', '示例《合同法》解释'], original)
    assert list(payload['entities']) == ['示例《合同法》解释']
    assert payload['entities']['示例《合同法》解释'] == ['示例〈合同法〉解释']

def test_all_titles_processed_and_deterministic():
    titles = ['乙〈合同法〉解释', '甲《合同法》解释', '中华人民共和国示例法']
    first = generate(titles)
    assert first == generate(list(reversed(titles)))
    assert first[1]['new_alias_count'] == 2

def test_no_prefix_or_non_bracket_normalization():
    payload, receipt = generate(['中华人民共和国示例法', 'Ａ合同条例(2026)'])
    assert payload['entities'] == {} and receipt['new_alias_count'] == 0

def test_conflicting_frozen_bracket_alias_fails_closed():
    original = {'version': 'test', 'policy': 'fixture',
                'entities': {'实体甲': ['示例《合同法》解释'], '实体乙': ['示例〈合同法〉解释']}}
    with pytest.raises(ValueError, match='conflicts'):
        generate(['示例《合同法》解释'], original)
