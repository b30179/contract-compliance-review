"""Synthetic fixed-denominator and bracket-overlay checks."""
import pytest

from scripts import w34b_metrics as metrics
from scripts.w34b_aliases import bracket_key


def receipt(ranks, present):
    return {'cases': [{'id': 'synthetic', 'expected': [
        {'law_title': '合成法', 'article_number': f'第{i + 1}条', 'hit_position': rank,
         'production_hit_position': rank if rank is not None and rank <= 3 else None,
         'status': 'not_in_corpus' if not available else 'hit' if rank else 'miss'}
        for i, (rank, available) in enumerate(zip(ranks, present))]}]}


def test_fixed_denominator_and_new_coverage_are_separate():
    before, after = receipt([2, None], [True, False]), receipt([4, 1], [True, True])
    result = metrics.compare(before, after)
    assert result['before']['judged_pairs'] == result['after']['judged_pairs'] == 1
    assert result['before']['hit_at_3'] == 1 and result['after']['hit_at_3'] == 0
    assert result['newly_covered']['count'] == 1 and result['newly_covered']['bins']['1_3'] == 1


def test_ordinal_keeps_multiple_expectations_and_original_weight():
    result = metrics.compare(receipt([1, 1], [True, True]), receipt([1, 1], [True, True]))
    assert result['before']['judged_pairs'] == 2
    assert result['fixed_pair_keys'] == [['synthetic', 0], ['synthetic', 1]]


def test_censored_ranks_are_not_invented():
    result = metrics.rank_changes(receipt([2, None], [True, True]), receipt([None, None], [True, True]),
                                  [('synthetic', 0), ('synthetic', 1)])
    assert result['max_absolute_delta_both_observed'] == 0
    assert result['max_absolute_delta_lower_bound_censored'] == 9
    assert result['both_outside_observation'] == 1 and result['top3_losses'] == 1
    assert result['changes'][0]['signed_delta_when_observed'] is None


def test_lost_availability_and_pair_changes_are_errors():
    with pytest.raises(ValueError, match='lost corpus'):
        metrics.compare(receipt([1], [True]), receipt([None], [False]))
    with pytest.raises(ValueError, match='membership'):
        metrics.compare(receipt([1], [True]), receipt([1, 2], [True, True]))


def test_bracket_conversion_preserves_country_prefix_and_identity_words():
    assert bracket_key('解释〈合成法〉') == bracket_key('解释《合成法》')
    assert bracket_key('中华人民共和国合成法') != bracket_key('合成法')
    assert bracket_key('合成法解释(二)') != bracket_key('合成法解释(三)')


def test_overlay_loader_default_and_bracket_only_validation(tmp_path, monkeypatch):
    from scripts import w34b_aliases as aliases
    from types import SimpleNamespace

    frozen = {'中华人民共和国合成法': '中华人民共和国合成法', '简称': '中华人民共和国合成法'}
    overlay = {**frozen, '解释〈合成法〉': '解释《合成法》', '解释《合成法》': '解释《合成法》'}
    monkeypatch.setattr(aliases, 'ROOT', tmp_path)
    monkeypatch.setattr(aliases.gate, 'load_aliases', lambda path: (dict(frozen if path == aliases.OLD else overlay), {'version': 'synthetic'}))
    monkeypatch.setattr(aliases, 'load_citation_map', lambda path: (SimpleNamespace(article_aliases=lambda value: value), {}))
    default, info = aliases.load_aliases()
    assert default == frozen and info['extra'] is None and info['default_behavior_unchanged']
    result, info = aliases.load_aliases(tmp_path / 'extra.json')
    assert result['解释〈合成法〉'] == '解释《合成法》' and not info['country_prefix_stripped']
    overlay['合成法'] = '中华人民共和国合成法'
    with pytest.raises(ValueError, match='bracket typography only'):
        aliases.load_aliases(tmp_path / 'extra.json')


def test_overlay_rejects_frozen_identity_replacement(tmp_path, monkeypatch):
    from scripts import w34b_aliases as aliases
    frozen = {'合成法': '合成法'}
    monkeypatch.setattr(aliases.gate, 'load_aliases', lambda path: (frozen if path == aliases.OLD else {'合成法': '另一实体'}, {}))
    with pytest.raises(ValueError, match='retain the frozen'):
        aliases.load_aliases(tmp_path / 'extra.json')
