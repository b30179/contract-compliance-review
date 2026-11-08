"""A candidate may appear in a response/file, never in saved database facts."""
from copy import deepcopy

from sqlalchemy import func, select

from src.agents.obligation_candidates import extract_obligation_candidates
from src.persistence import Database, Principal, Repository
from src.persistence.models import Review, Obligation
from tests.test_w4_persistence import fixture_result


def candidate_result():
    result = fixture_result('合成文本，不是业务事实。甲方于2026年12月1日付款。'.encode())
    result['obligation_candidates'] = extract_obligation_candidates(result['rule_result']['text'])
    return result


def test_repository_excludes_candidates_without_mutating_caller_or_breaking_idempotency():
    db = Database.for_sqlite_fixture(':memory:'); db.migrate()
    repo = Repository(db); owner = Principal('anonymous', 'e'*64)
    result = candidate_result(); before = deepcopy(result)
    try:
        repo.save_review(result, owner)
        assert repo.save_review(result, owner)['already_saved']
        assert result == before and result['obligation_candidates']['count'] > 0
        with db.session() as session:
            raw = session.get(Review, result['review_id']).result_json
            assert 'obligation_candidates' not in raw
            assert session.scalar(select(func.count()).select_from(Obligation)) == 0
        assert 'obligation_candidates' not in repo.get_review(result['review_id'], owner)
    finally:
        db.dispose()


def test_owned_api_rebuilds_candidates_without_saving_them_or_unselected_obligations(tmp_path):
    from tests.test_w17_adoption_log import api_fixture
    with api_fixture(tmp_path) as f:
        result = candidate_result()
        f['app'].state.workspace._record(result, f['actor'])
        for _ in range(2):
            response = f['client'].get('/api/review/'+result['review_id'])
            assert response.status_code == 200
            assert response.json()['obligation_candidates'] == result['obligation_candidates']
        with f['database'].session() as session:
            assert 'obligation_candidates' not in session.get(Review, result['review_id']).result_json
            assert session.scalar(select(func.count()).select_from(Obligation)) == 0
