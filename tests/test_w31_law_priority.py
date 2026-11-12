import json
from types import SimpleNamespace

import pytest

from src.rag import index as rag
from src.rag.law_names import LiteralLawNames
from src.rag.citation import family_key
from src.rag.ranking import PriorRanking
from tests.test_w29_narrow_ingest import record, write


@pytest.mark.parametrize('query', ['依照《测试甲法》第三条办理', '依照中华人民共和国测试甲法第三条办理',
                                  '依照《中华人民共和国测试甲法》办理', '测试甲法 第３条'])
def test_literal_names_use_only_corpus_identity(query):
    names = LiteralLawNames(['中华人民共和国测试甲法', '测试乙法'])
    assert names.extract(query)['selected_family'] == '测试甲法'


@pytest.mark.parametrize('query', ['甲类交易有违约责任', '参照《不存在法》第三条',
                                  '《测试甲法》与测试乙法第三条同时出现'])
def test_no_inferred_law_or_multi_law_preference(query):
    assert LiteralLawNames(['测试甲法', '测试乙法']).extract(query)['selected_family'] is None


def test_nested_judicial_title_and_mechanical_short_form_do_not_select_inner_law():
    full = '最高人民法院关于适用《中华人民共和国测试甲法》若干问题的解释（二）'
    names = LiteralLawNames([full, '中华人民共和国测试甲法'])
    assert names.extract('参见《' + full + '》第三条')['selected_family'] == family_key(full)
    assert names.extract('参见《测试甲法解释（二）》')['selected_family'] == names.extract('《' + full + '》')['selected_family']
    ambiguous = LiteralLawNames([full, '测试甲法解释（二）'])
    assert ambiguous.extract('《测试甲法解释（二）》')['fallback'] == 'ambiguous'


def test_same_law_priority_retains_exact_lookup_and_lexical_rejection(tmp_path):
    rows = [record('same', '测试甲法', 1), record('other', '测试乙法', 3), record('irrelevant', '测试甲法', 2)]
    rows[0]['text'] = '合同违约责任由双方依法承担；争议向人民法院提起诉讼。'
    rows[1]['text'] = '依照测试甲法第三条合同违约责任由双方依法承担；争议向人民法院提起诉讼。'
    rows[2]['text'] = '植物生长观察、宇宙射线摄影、远洋海底地质勘探。'
    path = tmp_path / 'laws.jsonl'
    write(path, rows)
    by_id = {row['record_id']: row for row in rows}
    fake = SimpleNamespace(vectorizer=rag._vectorizer(), manifest={'as_of': '2026-11-01', 'indexed_count': 3, 'fingerprint': 'f' * 64})
    fake.collection = SimpleNamespace(get=lambda ids, include: {'ids': ids, 'documents': [by_id[i]['text'] for i in ids],
        'metadatas': [{'provenance_json': json.dumps({k: by_id[i][k] for k in ('source', 'raw_fields', 'law_metadata', 'law_ref')})} for i in ids]})
    prior, hard = PriorRanking(fake, path), PriorRanking(fake, path, law_priority=True)
    try:
        query = rows[1]['text'] + '请审查'
        assert prior.search(fake, query, 3)[0]['record_id'] == 'other'
        result = hard.search(fake, query, 3)
        assert result[0]['record_id'] == 'same'
        assert 'irrelevant' not in {row['record_id'] for row in result}
        assert all(row['similarity'] >= 0.12 and row['bigram_overlap_count'] >= 3 and row['candidate_only'] for row in result)
        assert hard.search(fake, rows[1]['text'], 1)[0]['record_id'] == 'other'
        multi = query + '及《测试乙法》'
        assert [r['record_id'] for r in hard.search(fake, multi, 3)] == [r['record_id'] for r in prior.search(fake, multi, 3)]
        assert hard.search(fake, 'xyz', 3) == []
    finally:
        prior.close()
        hard.close()


def test_mode_is_explicit_and_cannot_leak_to_default():
    assert rag._ranking_policy.get() is None
    with rag.ranking_policy('prior_law'):
        assert rag._ranking_policy.get()[0] == 'prior_law'
    with rag.ranking_policy():
        assert rag._ranking_policy.get()[0] == 'lexical'
    assert rag._ranking_policy.get() is None
