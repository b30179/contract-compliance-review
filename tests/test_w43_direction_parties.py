from dataclasses import replace
import json

import httpx
import pytest

from src.services.direction import (
    CONDITIONS,
    DIRECTIONS,
    OBLIGORS,
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    DirectionAnnotator,
    DirectionCache,
    DirectionConfig,
    DirectionError,
    Pair,
    cache_key,
    canonical,
    digest,
    request_body,
    validate_raw,
)
from src.services.parties import extract_parties


@pytest.mark.parametrize(
    ('definition', 'expected'),
    [
        pytest.param(
            '在本条款中，“您”指投保人，“我们”、“本公司”均指财信吉祥人寿保险股份有限公司，',
            {'您': '投保人', '我们': '保险公司', '本公司': '保险公司'}, id='caixin',
        ),
        pytest.param(
            '在本条款中，“您”指投保人，“我们”、“本公司”均指阳光人寿保险股份有限公司。',
            {'您': '投保人', '我们': '保险公司', '本公司': '保险公司'}, id='sunshine',
        ),
        pytest.param(
            '在本条款中，“您”指投保人，“我们”指同方全球人寿保险有限公司，',
            {'您': '投保人', '我们': '保险公司'}, id='tongfang',
        ),
        pytest.param(
            '在本保险条款中，“您”指投保人，“我',
            {'您': '投保人'}, id='cpic-truncated',
        ),
        pytest.param(
            '在本保险条款中，“您”指投保人，“我\n们”、“本公司”均指中国太平洋人寿保险股份有限公司，',
            {'您': '投保人', '本公司': '保险公司'}, id='cpic-extracted-lines',
        ),
    ],
)
def test_explicit_definitions_in_policy_source(definition, expected):
    assert extract_parties(definition) == expected


def test_no_mapping_from_titles_instructions_or_nonspecific_definitions():
    document = (
        '投保人：张三。\n您应按本公司的指引投保。受益人指定为乙方。'
        '“我们”指相关人员。“您”指投保人或被保险人。“其他被保险人”指投保人。'
    )
    assert extract_parties(document) == {}
    assert extract_parties('') == {}


def test_roles_normalize_without_matching_a_suffix_as_a_second_role():
    document = '“您”指被保险人，“我们”指保险人，“受益人”指保险金受益人。甲方指经营者。'
    assert extract_parties(document) == {
        '您': '被保险人', '我们': '保险人', '受益人': '保险金受益人', '甲方': '经营者',
    }


def test_conflicting_definitions_do_not_supply_an_identity():
    assert extract_parties('“您”指投保人。“您”指被保险人。') == {}


def test_first_2000_characters_take_priority_with_full_text_fallback():
    padding = '正文。' * 700
    assert extract_parties(padding + '“您”指投保人。') == {'您': '投保人'}
    assert extract_parties('“您”指投保人。' + padding + '“您”指被保险人。') == {'您': '投保人'}


def _pair() -> Pair:
    clause = '我们不承担保险责任。'
    candidate = {
        'record_id': 'direction-w43-fixture', 'law_title': '测试法', 'article_number': '第一条',
        'text': '测试候选条文。', 'candidate_only': True, 'as_of': '2026-11-18',
        'source_fingerprint': 'f' * 64,
    }
    return Pair(0, clause, 0, len(clause), candidate)


def _response(pair, evidence):
    return {
        'record_id': pair.candidate['record_id'],
        'obligor': '保险公司', 'direction': '免除', 'condition': '不确定',
        'evidence': evidence,
    }


def _fixture_payload(pair):
    return {
        'model': 'w43-synthetic-fixture',
        'choices': [{
            'finish_reason': 'stop',
            'message': {'content': json.dumps(_response(pair, pair.text), ensure_ascii=False)},
        }],
    }


def test_request_includes_only_nonempty_parties():
    pair = _pair()
    config = DirectionConfig()
    legacy = {
        'clause': {'text': pair.text},
        'candidate': {
            key: pair.candidate[key]
            for key in ('record_id', 'law_title', 'article_number', 'text', 'as_of', 'source_fingerprint')
        },
    }
    assert request_body(pair, config)['messages'][1]['content'].encode() == canonical(legacy)

    with_parties = replace(pair, parties={'您': '投保人', '我们': '保险公司'})
    user = request_body(with_parties, config)['messages'][1]
    assert json.loads(user['content']) == {**legacy, 'parties': with_parties.parties}
    assert user['role'] == 'user'
    reordered = replace(with_parties, parties={'我们': '保险公司', '您': '投保人'})
    assert canonical(request_body(reordered, config)) == canonical(request_body(with_parties, config))
    assert pair.parties is not _pair().parties


def test_annotate_uses_definitions_from_full_document_in_the_request(tmp_path):
    pair = _pair()
    definition = '在本条款中，“我们”指财信吉祥人寿保险股份有限公司。\n'
    start = len(definition)
    clause = {'text': pair.text, 'start_offset': start, 'end_offset': start + len(pair.text)}
    payload = {
        'rule_result': {
            'text': definition + pair.text,
            'clauses': [clause],
            'compliance_result': {'findings': [
                {**clause, 'clause_index': 0, 'candidates': [pair.candidate]},
            ]},
        },
    }
    observed = []

    def mocked_response(request):
        observed.append(json.loads(json.loads(request.content)['messages'][1]['content']))
        return httpx.Response(200, json=_fixture_payload(pair))

    annotator = DirectionAnnotator(
        DirectionConfig(cache_root=tmp_path), transport=httpx.MockTransport(mocked_response), testing=True,
    )
    before = canonical(payload)
    result = annotator.annotate(payload)
    assert len(observed) == 1
    assert observed[0]['parties'] == {'我们': '保险公司'}
    assert observed[0]['clause'] == {'text': pair.text}
    assert set(observed[0]) == {'clause', 'candidate', 'parties'}
    assert result['items'][0]['evidence'] == pair.text
    assert result['provider_response_calls'] == result['external_requests'] == 0
    assert canonical(payload) == before


def test_prompt_and_output_contract():
    assert PROMPT_VERSION == 'W43-direction-2'
    assert SYSTEM_PROMPT.splitlines()[-1] == (
        '本条可能附带 parties 字段，形如 {"您": "投保人", "我们": "保险公司"}，它是从合同原文中抽出的指代定义。'
        '规则：若代词出现在 parties 中，按其定义判断 obligor；未出现在 parties 中的代词，按本条原文判断，仍无法确定则填不确定。'
        'parties 只提供指代身份，不得据此改变条款含义，也不得凭合同类型推断未给出的身份。'
    )
    assert OBLIGORS == (
        '保险公司', '保险人', '承保人', '投保人', '被保险人', '保险金受益人',
        '消费者', '经营者', '甲方', '乙方', '双方', '其他', '不确定',
    )
    assert DIRECTIONS == ('限制', '免除', '加重', '中性', '不确定')
    assert CONDITIONS == ('成立', '不成立', '不确定')


def test_definition_is_not_evidence_and_empty_evidence_requires_uncertainty():
    pair = replace(_pair(), parties={'我们': '保险公司'})
    literal = _response(pair, '不承担保险责任')
    assert validate_raw(literal, pair) == literal
    with pytest.raises(DirectionError, match='evidence_not_exact_clause_substring'):
        validate_raw(_response(pair, '我们指保险公司'), pair)
    with pytest.raises(DirectionError, match='determinate_value_without_evidence'):
        validate_raw(_response(pair, ''), pair)
    unknown = {**_response(pair, ''), 'obligor': '不确定', 'direction': '不确定'}
    assert validate_raw(unknown, pair) == unknown


def test_same_cache_key_cannot_reuse_response_for_different_parties(tmp_path):
    pair = replace(_pair(), parties={'我们': '保险公司'})
    config = DirectionConfig(model='w43-synthetic-fixture', cache_root=tmp_path)
    cache = DirectionCache(tmp_path)
    cache.import_response(
        pair, config, _fixture_payload(pair),
        request_sha256=digest(canonical(request_body(pair, config))), origin='synthetic_test_fixture',
    )
    cache.read(pair, config, testing=True)
    other_contract = replace(pair, parties={'我们': '保险人'})
    assert cache_key(pair, config) == cache_key(other_contract, config)
    with pytest.raises(DirectionError, match='cache_binding_mismatch'):
        cache.read(other_contract, config, testing=True)
