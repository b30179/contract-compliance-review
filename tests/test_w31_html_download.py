"""Real HTTP ownership and export boundary; SQLite here is only an isolated unit fixture."""
from pathlib import Path
import tempfile

from fastapi.testclient import TestClient
import pytest

from src.api.workspace import create_workspace_app
from src.persistence import Database
from src.runtime import ROOT
from src.services.review import ReviewService
from src.services.workspace import ANON_COOKIE
from tests.test_w4_persistence import fixture_result


@pytest.fixture
def export_context():
    parent = ROOT / '.runtime/tests'
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='w31-html-', dir=parent) as temp:
        database = Database.for_sqlite_fixture(':memory:')
        database.migrate()
        service = ReviewService(Path(temp))
        app = create_workspace_app(service, database=database, with_ui=False, prepare=False)
        with TestClient(app) as owner, TestClient(app) as other:
            owner.get('/api/auth/me').raise_for_status()
            principal = app.state.workspace.auth.anonymous_principal(owner.cookies.get(ANON_COOKIE))
            payload = fixture_result('隔离导出夹具，候选需人工复核。'.encode())
            app.state.workspace.repository.save_review(payload, principal)
            yield owner, other, payload
        database.dispose()


def test_html_download_requires_actual_owner_and_stays_offline(export_context):
    owner, other, payload = export_context
    url = '/api/review/' + payload['review_id'] + '/report.html'
    response = owner.get(url)
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('text/html')
    assert response.headers['cache-control'] == 'no-store'
    assert response.headers['x-content-type-options'] == 'nosniff'
    assert response.headers['content-disposition'].endswith('.html"')
    assert "default-src 'none'" in response.headers['content-security-policy']
    assert '<script' not in response.text and 'https://' not in response.text
    assert '隔离' in response.text and '人工' in response.text
    denied = other.get(url)
    assert denied.status_code == 404
    assert payload['review_id'] not in denied.text


def test_missing_review_and_private_file_channel_remain_closed(export_context):
    owner, _, _ = export_context
    assert owner.get('/api/review/00000000-0000-0000-0000-000000000000/report.html').status_code == 404
    assert owner.get('/ui/05-report/gradio_api/file=private.html').status_code == 403
