"""MySQL lifecycle guards never contact a server; archived export uses SQLite."""
from pathlib import Path
import tempfile
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError

from src.api.workspace import create_workspace_app
from src.persistence.database import Database, StoreError
from src.runtime import ROOT
from src.services.review import ReviewService
from src.services.workspace import ANON_COOKIE
from tests.test_w4_persistence import fixture_result


NAME = 'contract_review_e2e_' + 'a' * 32


def test_e2e_runtime_guard_rejects_formal_indexes_and_external_connections():
    from scripts.w15_mysql_e2e import runtime_auditor
    proof, guard = runtime_auditor()
    with pytest.raises(AssertionError, match='Formal index'):
        guard('open', (str(ROOT / 'data/indexes/laws-chroma/forbidden'), 'r', 0))
    with pytest.raises(AssertionError, match='External network'):
        guard('socket.connect', (None, ('example.invalid', 443)))
    guard('open', (str(ROOT / '.runtime/w15/fixture'), 'r', 0))
    guard('socket.connect', (None, ('127.0.0.1', 3306)))
    assert proof == {'formal_index_attempts': 1, 'external_socket_attempts': 1}


@pytest.mark.parametrize('name', ['contract_review', 'employee_db', 'contract_review_e2e',
                                 'contract_review_e2e_' + 'x' * 32, 'contract_review_e2e_;DROP DATABASE contract_review'])
def test_isolated_factory_refuses_main_arbitrary_and_nonrandom_names_before_connect(name):
    with patch('src.persistence.database.create_engine') as connect:
        with pytest.raises(StoreError):
            Database.for_mysql_isolated(URL.create('mysql+pymysql', host='127.0.0.1', database=name))
    connect.assert_not_called()


def test_remote_mysql_is_not_allowed_for_disposable_scope():
    with pytest.raises(StoreError):
        Database.for_mysql_isolated(URL.create('mysql+pymysql', host='example.invalid', database=NAME))


def test_drop_requires_successful_creation_and_rechecks_scope_before_sql():
    db = Database.for_mysql_isolated(URL.create('mysql+pymysql', host='127.0.0.1', database=NAME))
    with patch('src.persistence.database.create_engine') as connect:
        with pytest.raises(StoreError) as caught: db.drop_owned_isolated_database()
        assert caught.value.code == 'isolated_database_not_owned'
        db._owns_isolated_database = True
        db._url = db._url.set(database='contract_review')
        with pytest.raises(StoreError) as caught: db.drop_owned_isolated_database()
        assert caught.value.code == 'isolated_database_required'
    connect.assert_not_called()


def test_failed_strict_create_never_adopts_or_drops_an_existing_database():
    db = Database.for_mysql_isolated(URL.create('mysql+pymysql', host='127.0.0.1', database=NAME))
    engine = MagicMock()
    engine.connect.return_value.__enter__.return_value.execute.side_effect = SQLAlchemyError('existing fixture database')
    with patch('src.persistence.database.create_engine', return_value=engine):
        with pytest.raises(StoreError): db.create_database()
        assert db._owns_isolated_database is False
        with pytest.raises(StoreError): db.drop_owned_isolated_database()
    sql = str(engine.connect.return_value.__enter__.return_value.execute.call_args.args[0])
    assert 'IF NOT EXISTS' not in sql and NAME in sql


def test_owned_archive_export_still_needs_confirmation_and_other_identities_get_404():
    parent = ROOT / '.runtime/tests'
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='w15-archive-export-', dir=parent) as directory:
        db = Database.for_sqlite_fixture(':memory:')
        db.migrate()
        try:
            app = create_workspace_app(ReviewService(Path(directory)), database=db, with_ui=False, prepare=False)
            with TestClient(app) as owner, TestClient(app) as other:
                owner.get('/api/auth/me')
                facade = app.state.workspace
                principal = facade.auth.anonymous_principal(owner.cookies.get(ANON_COOKIE))
                result = fixture_result()
                saved = facade.repository.save_review(result, principal)
                contract_id = saved['id']
                assert owner.delete('/api/contracts/' + contract_id + '?confirmed=true').status_code == 200
                assert owner.get('/api/contracts/' + contract_id).status_code == 404
                assert owner.get('/api/review/' + result['review_id']).status_code == 404
                assert owner.get('/api/contracts/' + contract_id + '/export').status_code == 422
                response = owner.get('/api/contracts/' + contract_id + '/export?confirmed=true')
                assert response.status_code == 200
                assert response.json()['contract']['archived_at_utc']
                assert response.json()['reviews'][0]['review_id'] == result['review_id']
                denied = other.get('/api/contracts/' + contract_id + '/export?confirmed=true')
                assert denied.status_code == 404
                assert result['report_markdown'] not in denied.text
        finally:
            db.dispose()
