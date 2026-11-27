"""Offline checks for the HTML and existing session endpoints used by W44."""

import secrets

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


def test_library_uses_separate_claim_panel_and_shared_account_entry():
    library = build_workspace(FixtureFacade())[PAGE_PATHS["auth-library"]]
    components = library.config["components"]
    tabs = {item["props"]["id"]: item["props"]["label"] for item in components
            if item["type"] == "tabitem" and item["props"].get("id")}
    assert tabs == {"contracts": "合同列表", "archive": "已归档", "claim": "认领匿名记录",
                    "archive-report": "审查报告", "archive-source": "原文证据", "archive-findings": "人工复核记录"}
    props = {item["props"].get("elem_id"): item["props"] for item in components}
    assert "workspace-auth-forms" not in props
    assert BeautifulSoup(props["workspace-identity"]["value"], "html.parser").select_one("[data-identity-link]")["href"] == "/account"
    assert props["library-claim"]["interactive"] is False


def test_mode_switch_and_native_error_keep_claim_context(client):
    target = "/ui/08-auth-library/?tab=claim&review_id=fixture-review"
    login = BeautifulSoup(client.get("/account", params={"next": target}).text, "html.parser")
    assert login.select_one(".account-mode [aria-current]").text == "登录"
    assert login.select_one("form[action='/api/auth/register']").has_attr("hidden")
    register_url = login.select_one(".account-mode a:last-child")["href"]
    page = BeautifulSoup(client.get(register_url).text, "html.parser")
    assert page.select_one(".account-mode [aria-current]").text == "注册"
    assert page.select_one("form[action='/api/auth/register'] [name=next]")["value"] == target
    values = {"from_account": "1", "login": "missing@example.invalid", "password": secrets.token_urlsafe(24), "next": target}
    response = client.post("/api/auth/login", data=values)
    assert response.status_code == 401
    error = BeautifulSoup(response.text, "html.parser")
    assert error.select_one("[role=alert]").text == "邮箱或密码不正确。"
    assert error.select_one("#login-email")["value"] == values["login"]
    assert error.select_one("#login-password").get("value") is None
    assert values["password"] not in response.text
    assert error.select_one("form[action='/api/auth/login'] [name=next]")["value"] == target


def test_native_success_and_signed_in_account_keep_claim_destination(client):
    target = "/ui/08-auth-library/?tab=claim&review_id=fixture-review"
    response = client.post("/api/auth/register", data={"from_account": "1", "login": "w65@example.invalid",
        "password": secrets.token_urlsafe(24), "next": target}, follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == target
    page = BeautifulSoup(client.get("/account", params={"next": target}).text, "html.parser")
    assert page.select_one("[data-guest-forms]").has_attr("hidden")
    assert page.select_one("[data-member-panel] a")["href"] == target


def test_native_account_continue_stays_within_workspace_pages():
    from src.api.account import account_target

    for invalid in ("https://example.invalid/ui/", "//example.invalid/", "/ui/../account",
                    "/ui/08-auth-library/\\other", "/ui/08-auth-library/\r\n"):
        assert account_target(invalid) == "/ui/08-auth-library/"
    assert account_target("/ui/05-report?review_id=fixture-review&unused=ignored") == "/ui/05-report/?review_id=fixture-review"
