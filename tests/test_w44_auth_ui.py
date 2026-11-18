"""Offline checks for the HTML and existing session endpoints used by W44."""

from bs4 import BeautifulSoup

from src.ui.workspace import PAGE_PATHS, build_workspace
from tests.test_w4_readiness_ui import FixtureFacade
from tests.test_w40_auth_ui import client  # Reuse the existing isolated API fixture.


def test_account_alias_exposes_same_page_forms_and_maintenance(client):
    response = client.get("/account")
    assert response.status_code == 200
    assert client.get("/account/security").text == response.text
    assert response.headers["cache-control"] == "no-store"
    page = BeautifulSoup(response.text, "html.parser")
    assert page.select_one("[data-identity-link]").get_text(strip=True) == "登录 / 注册"
    controls = page.select_one("#account-controls")
    assert controls is not None
    assert {form["action"] for form in controls.select("form[data-session-form]")} == {
        "/api/auth/login", "/api/auth/register", "/api/auth/logout",
    }
    assert all(controls.select_one(f"#{name}") for name in ("email-verification", "password-recovery", "refresh"))
    assert page.select_one("#account-controls form[action='/api/auth/register'] input[type=password]")["autocomplete"] == "new-password"


def test_browser_json_registration_and_login_keep_the_existing_cookie_contract(client):
    import secrets

    credentials = {"login": "w44-fixture@example.invalid", "password": secrets.token_urlsafe(24)}
    assert client.get("/api/auth/me").json()["kind"] == "anonymous"

    response = client.post("/api/auth/register", json=credentials)
    assert response.status_code == 200
    assert set(response.json()) == {"user", "expires_in"}
    assert "httponly" in response.headers["set-cookie"].lower()
    assert client.get("/api/auth/me").json()["email"] == credentials["login"]

    response = client.post("/api/auth/logout", json={}, follow_redirects=False)
    assert response.status_code == 303
    assert client.get("/api/auth/me").json()["kind"] == "anonymous"

    response = client.post("/api/auth/login", json=credentials)
    assert response.status_code == 200
    assert client.get("/api/auth/me").json()["email"] == credentials["login"]


def test_library_keeps_account_and_claim_ids_separate_and_mounts_shared_panel():
    library = build_workspace(FixtureFacade())[PAGE_PATHS["auth-library"]]
    components = library.config["components"]
    tabs = {item["props"]["id"]: item["props"]["label"] for item in components if item["type"] == "tabitem"}
    assert tabs == {"contracts": "合同列表", "account": "登录/注册", "claim": "认领匿名记录"}

    panel = next(item["props"] for item in components if item["props"].get("elem_id") == "workspace-auth-forms")
    page = BeautifulSoup(panel["value"], "html.parser")
    assert page.select_one("[data-account-status]")
    assert page.select_one("#email-verification")
    assert page.select_one("#password-recovery")
    assert panel["js_on_load"]
    assert any(item["props"].get("elem_id") == "library-session-refresh" for item in components)
