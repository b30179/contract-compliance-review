"""The account entry shares existing cookie authentication and security actions."""
from pathlib import Path
import secrets
import tempfile

from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
import pytest

from src.api.workspace import create_workspace_app
from src.auth.security import migrate_auth_v2
from src.persistence.database import Database
from src.runtime import ROOT
from src.services.review import ReviewService


@pytest.fixture
def client(monkeypatch):
    parent=ROOT/'.runtime/tests'
    parent.mkdir(parents=True,exist_ok=True)
    monkeypatch.setenv('CONTRACT_REVIEW_JWT_SECRET',secrets.token_urlsafe(48))
    with tempfile.TemporaryDirectory(prefix='w40-account-',dir=parent) as directory:
        database=Database.for_sqlite_fixture(':memory:')
        database.migrate()
        migrate_auth_v2(database)
        application=create_workspace_app(ReviewService(root=Path(directory)),database=database,with_ui=False,prepare=False)
        try:
            with TestClient(application) as value:yield value
        finally:database.dispose()


def test_account_and_security_alias_share_native_auth_and_existing_maintenance(client):
    entry=client.get('/account')
    alias=client.get('/account/security')
    assert entry.status_code==alias.status_code==200
    assert entry.text==alias.text
    assert entry.headers['cache-control']=='no-store'
    soup=BeautifulSoup(entry.text,'html.parser')
    for action in ('login','register'):
        form=soup.find('form',action='/api/auth/'+action)
        assert form is not None and form.get('method')=='post'
        assert form.find('input',attrs={'name':'login'})['autocomplete']=='username'
        assert form.find('input',attrs={'name':'password'})['type']=='password'
        assert form.find('input',attrs={'name':'next'})['value']=='/ui/08-auth-library/'
    assert soup.find('a',href='/ui/08-auth-library/') is not None
    assert all(soup.find(id=name) is not None for name in ('verify','request-reset','reset','refresh'))
    assert 'history.replaceState' in entry.text
    assert '<!--ACCOUNT_' not in entry.text


def test_native_registration_logout_and_login_keep_existing_cookie_session(client):
    values={'login':'w40-owned-fixture@example.invalid','password':secrets.token_urlsafe(24),'next':'/ui/08-auth-library/'}
    response=client.post('/api/auth/register',data=values,follow_redirects=False)
    assert response.status_code==303
    assert response.headers['location']=='/ui/08-auth-library/'
    assert 'httponly' in response.headers['set-cookie'].lower()
    assert client.get('/api/auth/me').json()['kind']=='user'
    assert client.post('/api/auth/logout',follow_redirects=False).status_code==303
    assert client.get('/api/auth/me').json()['kind']=='anonymous'
    response=client.post('/api/auth/login',data=values,follow_redirects=False)
    assert response.status_code==303
    identity=client.get('/api/auth/me').json()
    assert identity['kind']=='user' and identity['email']==values['login']
    assert client.get('/account').status_code==200


def test_new_account_entry_does_not_make_security_operations_public(client):
    assert client.get('/account').status_code==200
    assert client.post('/api/auth/verification/request').status_code==401
    assert client.post('/api/auth/refresh').status_code==401
    response=client.post('/api/auth/login',data={'login':'missing@example.invalid','password':secrets.token_urlsafe(24)})
    assert response.status_code==401


def test_native_workspace_separates_auth_from_claim_and_has_identity_components():
    from src.ui.workspace import build_workspace,PAGE_PATHS
    from tests.test_w4_readiness_ui import FixtureFacade
    pages=build_workspace(FixtureFacade(),include_human_review=True)
    for page in pages.values():
        components=page.config['components']
        assert any(item['props'].get('elem_id')=='workspace-identity' for item in components)
    components=pages[PAGE_PATHS['auth-library']].config['components']
    labels={item['props'].get('label') for item in components if item['type']=='tabitem'}
    assert {'登录/注册','认领匿名记录'}<=labels
    assert '账户与认领' not in labels
