import json

import pytest

from src.services.direction import (
    DirectionAnnotator,
    DirectionCache,
    DirectionConfig,
    DirectionError,
    EvidenceRejection,
    Pair,
    cache_key,
    canonical,
    digest,
    match_evidence,
    request_body,
    validate_raw,
)


def _pair(text):
    candidate = {
        'record_id': 'test-law:1',
        'law_title': '测试候选法条',
        'article_number': '第一条',
        'text': '订立合同时应当如实告知．',
        'candidate_only': True,
    }
    return Pair(0, text, 100, 100 + len(text), candidate)


def _raw(pair, evidence, **overrides):
    return {'record_id': pair.candidate['record_id'], 'obligor': '甲方',
            'direction': '加重', 'condition': '不确定', 'evidence': evidence, **overrides}


def _response(raw, model):
    return {'model': model, 'choices': [
        {'finish_reason': 'stop', 'message': {'content': canonical(raw).decode('utf-8')}},
    ]}


def _classify(pair, quote):
    return match_evidence(quote, pair.text, pair.candidate['text'])


def test_literal_substring_takes_precedence_over_prefix_truncation():
    pair = _pair('甲方承担全部维修费用。乙方负责告知。')
    quote = '甲方承担全部维修费用'
    match = _classify(pair, quote)
    assert (match.kind, match.evidence, match.offset) == ('strict', quote, 0)
    assert validate_raw(_raw(pair, quote), pair)['evidence'] == quote


def test_full_width_space_collapses_to_one_space():
    pair = _pair('甲方　　承担全部维修费用。')
    match = _classify(pair, '甲方 承担全部维修费用')
    assert (match.kind, match.evidence) == ('normalized', pair.text[:-1])


def test_newlines_collapse_without_losing_exact_source_offsets():
    pair = _pair('责任范围：甲方\r\n\t承担全部维修费用。')
    quote = '　甲方 承担全部维修费用  '
    match = _classify(pair, quote)
    assert (match.kind, match.evidence, match.offset) == ('normalized', pair.text[5:-1], 5)
    assert validate_raw(_raw(pair, quote), pair)['evidence'] == pair.text[5:-1]


def test_punctuation_width_changes_are_normalized():
    pair = _pair('例外：甲方（含承继人），承担维修费用。')
    quote = '甲方(含承继人),承担维修费用'
    match = _classify(pair, quote)
    assert (match.kind, match.evidence) == ('normalized', pair.text[3:-1])


def test_explicit_prefix_truncation_matches_only_this_clause():
    pair = _pair('甲方承担全部维修费用。乙方负责告知。')
    prefix = '甲方承担全部维修费用'
    match = _classify(pair, f'{prefix}……')
    assert (match.kind, match.evidence, match.offset) == ('truncated', prefix, 0)
    assert validate_raw(_raw(pair, f'{prefix}……'), pair)['evidence'] == prefix


def test_suffix_truncation_points_to_the_final_repeated_occurrence(tmp_path):
    suffix = '甲方承担全部维修费用'
    pair = _pair(f'{suffix}；本节再次说明：{suffix}')
    config = DirectionConfig(model='w47-fixture', cache_root=tmp_path)
    request_sha = digest(canonical(request_body(pair, config)))
    path = DirectionCache(tmp_path).import_response(
        pair, config, _response(_raw(pair, f'...{suffix}'), config.model),
        request_sha256=request_sha, origin='synthetic_test_fixture',
    )
    offset = len(pair.text) - len(suffix)
    replay = DirectionAnnotator(config, testing=True).judge(pair)
    assert json.loads(path.read_bytes())['evidence_offset'] == offset
    assert replay['provenance']['evidence_match'] == 'truncated'
    assert replay['provenance']['evidence_offset'] == offset
    assert replay['annotation']['basis'].endswith(f'evidence[{pair.start + offset},{pair.end})')


def test_cross_clause_reference_is_rejected():
    pair = _pair('甲方承担全部维修费用。')
    with pytest.raises(EvidenceRejection, match='evidence_not_exact_clause_substring') as exc:
        validate_raw(_raw(pair, '相邻条款由乙方承担维修费用。'), pair)
    assert exc.value.match.rejection_reason == 'not_substring'


def test_invalid_enum_is_rejected_even_with_strict_quote():
    pair = _pair('甲方承担全部维修费用。')
    with pytest.raises(DirectionError, match='enum_out_of_range'):
        validate_raw(_raw(pair, pair.text, obligor='承包方'), pair)


def test_empty_evidence_requires_every_field_to_be_uncertain():
    pair = _pair('甲方承担全部维修费用。')
    raw = _raw(pair, '', obligor='不确定', direction='不确定')
    assert validate_raw(raw, pair) == raw
    with pytest.raises(EvidenceRejection, match='determinate_value_without_evidence') as exc:
        validate_raw({**raw, 'condition': '成立'}, pair)
    assert exc.value.match.rejection_reason == 'empty'


@pytest.mark.parametrize(
    ('quote', 'reason'),
    [
        ('订立合同时应当如实告知.', 'from_candidate_law'),
        ('甲方承担全部维修费用', 'whitespace_variant'),
        ('甲方 承担…', 'truncated_prefix'),
        ('……承担全部维修费用。', 'truncated_suffix'),
        ('甲方 承担Ａ类费用', 'not_substring'),
        (42, 'other'),
    ],
)
def test_rejection_reasons_do_not_loosen_the_match(quote, reason):
    pair = _pair('甲方 承担全部维修费用。另有A类费用。')
    match = _classify(pair, quote)
    assert (match.kind, match.evidence, match.rejection_reason) == ('rejected', '', reason)


def test_candidate_rejection_is_distinct_from_cache_miss(tmp_path):
    pair = _pair('甲方承担全部维修费用。')
    config = DirectionConfig(model='w47-fixture', cache_root=tmp_path)
    payload = _response(_raw(pair, pair.candidate['text']), config.model)
    key = cache_key(pair, config)
    entry = {'version': 1, 'cache_key': key, 'origin': 'synthetic_test_fixture',
             'provider_response': payload, 'response_sha256': digest(canonical(payload)),
             'request_body_sha256': digest(canonical(request_body(pair, config)))}
    annotator = DirectionAnnotator(config, testing=True)
    assert annotator.judge(pair)['provenance']['evidence_match'] is None
    (tmp_path / f'{key}.json').write_bytes(canonical(entry))
    outcome = annotator.judge(pair)
    assert outcome['provenance']['evidence_match'] == 'rejected'
    assert outcome['provenance']['rejection_reason'] == 'from_candidate_law'
    assert outcome['annotation']['evidence'] == ''


def test_cache_metadata_preserves_old_bytes_and_raw_provider_message(tmp_path):
    pair = _pair('甲方，承担全部维修费用。')
    raw = _raw(pair, '甲方,承担全部维修费用')
    config = DirectionConfig(model='w47-fixture', cache_root=tmp_path)
    payload = _response(raw, config.model)
    cache = DirectionCache(tmp_path)
    binding = {'request_sha256': digest(canonical(request_body(pair, config))),
               'origin': 'synthetic_test_fixture'}
    path = cache.import_response(pair, config, payload, **binding)
    entry = json.loads(path.read_bytes())
    assert entry['evidence_match'] == 'normalized'
    assert entry['rejection_reason'] is None
    assert entry['provider_response'] == payload

    old_entry = {key: value for key, value in entry.items()
                 if key not in {'evidence_match', 'evidence_offset', 'rejection_reason'}}
    old_bytes = canonical(old_entry)
    path.write_bytes(old_bytes)
    assert cache.import_response(pair, config, payload, **binding) == path
    checked, proof = cache.read(pair, config, testing=True)
    assert proof['evidence_match'] == 'normalized'
    assert checked['evidence'] == pair.text[:-1]
    assert path.read_bytes() == old_bytes
