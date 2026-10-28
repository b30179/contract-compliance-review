"""W4 repair regressions using isolated databases and no production index writes."""
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import event
from sqlalchemy.exc import OperationalError

from src.api.workspace import create_workspace_app
from src.persistence import Database, Principal, Repository, StoreError
from src.services.review import ReviewService
from src.services.workspace import WorkspaceFacade
from test_w4_persistence import fixture_result


def test_real_nine_page_factory_mounts_upload_info_without_preparing_index():
    service = ReviewService()
    with patch.object(service, "start_preparation") as start:
        app = create_workspace_app(service, database=Database(), with_ui=True, prepare=False)
        expected = {
            "/ui/01-dashboard", "/ui/02-upload", "/ui/03-review", "/ui/04-collaboration",
            "/ui/05-report", "/ui/06-version-diff", "/ui/07-analytics",
            "/ui/08-auth-library", "/ui/09-obligation",
        }
        assert expected.issubset({route.path for route in app.routes})
        with TestClient(app) as client:
            response = client.get("/ui/02-upload/gradio_api/info")
            assert response.status_code == 200
            assert "named_endpoints" in response.json()
        start.assert_not_called()


def test_large_review_payload_is_not_selected_during_ordered_query():
    db = Database.for_sqlite_fixture(":memory:")
    db.migrate()
    repo = Repository(db)
    owner = Principal("anonymous", "a" * 64)
    result = fixture_result()
    result["report_markdown"] = "isolated payload " * 50_000
    repo.save_review(result, owner)
    statements = []
    def capture(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)
    event.listen(db.engine, "before_cursor_execute", capture)
    try:
        rows = repo.list_reviews(owner)
        assert rows[0]["report_markdown"] == result["report_markdown"]
        sorted_queries = [sql for sql in statements if "ORDER BY" in sql.upper()]
        assert sorted_queries
        assert all("result_json" not in sql for sql in sorted_queries)
        assert any("result_json" in sql for sql in statements)
    finally:
        event.remove(db.engine, "before_cursor_execute", capture)
        db.dispose()


def test_latest_review_does_not_report_database_failure_as_empty():
    facade = WorkspaceFacade(ReviewService(), Database())
    owner = Principal("anonymous", "a" * 64)
    with patch.object(facade, "principal", return_value=owner), \
         patch.object(facade.repository, "list_reviews", side_effect=StoreError(503, "database_unavailable", "读取失败")):
        with pytest.raises(StoreError, match="读取失败"):
            facade.latest_review(SimpleNamespace())


def test_database_logs_driver_cause_without_url_password_or_parameters(caplog, monkeypatch):
    db = Database.for_sqlite_fixture(":memory:")
    secret = "fictional-database-password"
    monkeypatch.setenv("CONTRACT_REVIEW_DB_PASSWORD", secret)
    original = RuntimeError("1038 Out of sort memory; mysql+pymysql://user:" + secret + "@localhost/private")
    error = OperationalError("SECRET SQL PARAMETER", {"password": secret}, original)
    try:
        with caplog.at_level("ERROR", logger="src.persistence.database"), pytest.raises(StoreError):
            with db.session():
                raise error
        assert "1038 Out of sort memory" in caplog.text
        assert secret not in caplog.text
        assert "SECRET SQL PARAMETER" not in caplog.text
        assert "user:" not in caplog.text
    finally:
        db.dispose()
