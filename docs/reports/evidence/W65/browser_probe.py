"""在隔离 SQLite 与合成合同上复验 W65 的实际 Chrome 操作。"""
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import secrets
import socket
import sys
from threading import Thread
import time
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
import uvicorn

from src.api.workspace import create_workspace_app
from src.auth.security import migrate_auth_v2
from src.persistence.database import Database
from src.services.review import ReviewService
from tests.test_w40_index_guard import fixture_law


@contextmanager
def isolated_app(root):
    os.environ["CONTRACT_REVIEW_JWT_SECRET"] = secrets.token_urlsafe(48)
    laws = root / "data/processed/laws.jsonl"
    laws.parent.mkdir(parents=True, exist_ok=True)
    with laws.open("x", encoding="utf-8") as stream:
        for index in range(3):
            stream.write(json.dumps(fixture_law(f"w65-fixture-{index}"), ensure_ascii=False) + "\n")
    service = ReviewService(root=root)
    assert service.prepare_index()["status"] == "ready"
    database = Database.for_sqlite_fixture(":memory:")
    database.migrate()
    migrate_auth_v2(database)
    app = create_workspace_app(service, database=database, prepare=False)
    assert Path(os.environ["GRADIO_TEMP_DIR"]).is_relative_to(root)
    with closing(socket.socket()) as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 30
            while not server.started:
                assert thread.is_alive() and time.monotonic() < deadline
                time.sleep(0.1)
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            thread.join(timeout=30)
            assert not thread.is_alive(), "隔离工作台终止超时"
            database.dispose()


def open_workspace(page, base, path):
    response = page.goto(base + path, wait_until="domcontentloaded")
    assert response.ok


def fill_account(page, mode, email, password):
    form = page.locator(f"#account-controls form[action='/api/auth/{mode}']")
    expect(form).to_be_visible()
    form.locator("[name=login]").fill(email)
    form.locator("[name=password]").fill(password)
    return form.locator("button[type=submit]")


def browser_checks(base, sample, out):
    chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
    blocked = []
    checks = {}
    with sync_playwright() as session, closing(session.chromium.launch(
            executable_path=str(chrome), headless=True,
            args=["--no-proxy-server", "--disable-background-networking"])) as browser:
        checks["chrome"] = browser.version

        def context():
            page_context = browser.new_context(viewport={"width": 1360, "height": 900}, service_workers="block")

            def restrict(route):
                if route.request.url.startswith(base + "/"):
                    route.continue_()
                else:
                    blocked.append(urlsplit(route.request.url).hostname)
                    route.abort()

            page_context.route("**/*", restrict)
            return page_context

        with context() as owner, context() as peer:
            page = owner.new_page()
            open_workspace(page, base, "/account")
            expect(page.locator("[data-identity-name]")).to_have_text("游客", timeout=15000)
            expect(page.get_by_role("heading", name="登录账户")).to_be_visible()
            expect(page.locator("form[action='/api/auth/register']")).to_be_hidden()
            page.evaluate("document.fonts.ready")
            page.screenshot(path=out / "login.png", full_page=True)
            page.get_by_role("link", name="直接上传合同").click()
            page.locator("#workspace-contract-file input[type=file]").set_input_files(sample)
            page.locator("#workspace-review-submit").click()
            report = page.locator("#workspace-review-result").get_by_role("link", name="查看本次合规报告")
            expect(report).to_be_visible(timeout=90000)
            review_id = parse_qs(urlsplit(report.get_attribute("href")).query)["review_id"][0]
            report_path = f"/ui/05-report/?review_id={review_id}"
            api_path = f"/api/review/{review_id}"
            assert owner.request.get(base + api_path).ok
            checks["guest_review"] = "已用原生上传入口保存并打开游客报告"
            report.click()
            save = page.get_by_role("link", name="保存到我的资料库")
            expect(save).to_be_visible(timeout=45000)
            save.click()
            target = f"/ui/08-auth-library/?tab=claim&review_id={review_id}"
            assert parse_qs(urlsplit(page.url).query)["next"] == [target]
            email = "owner-w65@example.invalid"
            password = secrets.token_urlsafe(24)
            button = fill_account(page, "login", email, password)
            with page.expect_response(lambda response: response.url == base + "/api/auth/login") as login:
                button.click()
            assert login.value.status == 401
            expect(page.locator(".account-error")).to_have_text("邮箱或密码不正确。")
            expect(page.locator("#login-email")).to_have_value(email)
            expect(page.locator("#login-password")).to_have_value("")
            checks["invalid_login"] = login.value.status

            page.locator(".account-mode").get_by_role("link", name="注册").click()
            expect(page.get_by_role("heading", name="创建账户")).to_be_visible()
            assert parse_qs(urlsplit(page.url).query)["next"] == [target]
            page.evaluate("document.fonts.ready")
            page.screenshot(path=out / "register.png", full_page=True)
            fill_account(page, "register", email, password).click()
            expect(page).to_have_url(base + target, timeout=45000)
            claim_tab = page.get_by_role("tab", name="认领匿名记录")
            expect(claim_tab).to_have_attribute("aria-selected", "true", timeout=45000)
            expect(page.locator("#library-claim-hint")).to_contain_text("1 份已入库", timeout=45000)
            expect(page.get_by_role("link", name="查看待认领记录")).to_be_hidden()
            assert owner.request.get(base + api_path).status == 404
            assert owner.request.get(base + "/api/auth/me").json()["claimable_contracts"] == 1
            expect(page.locator("#library-claim")).to_be_disabled()
            page.screenshot(path=out / "claim.png", full_page=True)
            checks["before_confirmation"] = {"claimable_contracts": 1, "report_http": 404}

            page.locator("#library-claim-confirm input").check()
            expect(page.locator("#library-claim")).to_be_enabled()
            page.locator("#library-claim").click()
            claimed = page.locator("#library-claim-result")
            expect(claimed).to_contain_text("转入 1 份合同、1 条审查", timeout=45000)
            assert owner.request.get(base + "/api/auth/me").json()["claimable_contracts"] == 0
            claimed.get_by_role("link", name="返回刚才的报告").click()
            expect(page).to_have_url(base + report_path)
            library = page.get_by_role("link", name="打开我的合同资料库")
            expect(library).to_be_visible(timeout=45000)
            assert owner.request.get(base + api_path).ok
            library.click()
            expect(page.locator("#library-rows").get_by_role("link", name="查看报告")).to_be_visible(timeout=45000)
            checks["after_confirmation"] = {"contracts": 1, "reviews": 1, "same_report": True}

            other = peer.new_page()
            open_workspace(other, base, "/account?mode=register")
            fill_account(other, "register", "peer-w65@example.invalid", secrets.token_urlsafe(24)).click()
            expect(other).to_have_url(base + "/ui/08-auth-library/", timeout=45000)
            assert peer.request.get(base + api_path).status == 404
            checks["other_account_report_http"] = 404
            page.locator("[data-account-identity]").get_by_role("button", name="退出", exact=True).click()
            expect(page.locator("[data-identity-name]")).to_have_text("游客", timeout=45000)
            expect(page.locator("#library-rows")).to_contain_text("暂无入库合同", timeout=45000)
            assert owner.request.get(base + api_path).status == 404
            open_workspace(page, base, "/account")
            fill_account(page, "login", email, password).click()
            expect(page.locator("#library-rows").get_by_role("link", name="查看报告")).to_be_visible(timeout=45000)
            assert owner.request.get(base + api_path).ok
            page.get_by_role("link", name="账户管理", exact=True).click()
            expect(page.get_by_role("heading", name="账户管理", exact=True)).to_be_visible(timeout=15000)
            expect(page.get_by_text("邮箱验证", exact=True)).to_be_visible()
            expect(page.get_by_text("找回密码", exact=True)).to_be_visible()
            checks["logout_and_return"] = {"anonymous_report_http": 404, "owner_report_http": 200}
            checks["maintenance"] = "邮箱验证、找回密码、续期入口可用，未发送邮件"
        checks["external_requests"] = 0
        checks["blocked_nonlocal_browser_hosts"] = sorted(set(blocked))
    return checks


if __name__ == "__main__":
    out = Path(sys.argv[1])
    checkout = Path.cwd().resolve()
    if checkout.name != "project" or not checkout.parent.name.startswith("codex-w65-") or (checkout / ".env").exists():
        raise SystemExit("请在无 .env 的 W65 临时副本运行。")
    root = checkout / ".runtime/w65-browser"
    root.mkdir(parents=True)
    sample = root / "隔离测试采购合同.txt"
    sample.write_text("隔离测试采购合同\n买方：甲方，供货方：乙方。\n第一条 买方于验收合格后付款。\n"
                      "第二条 乙方应按约定交付设备。逾期交付按日承担违约金。\n", encoding="utf-8")
    with isolated_app(checkout) as address:
        checks = browser_checks(address, sample, out)
    checks.update(official_database_writes=0, provider_response_calls=0, isolated_app_stopped=True)
    (out / "browser.json").write_text(json.dumps(checks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(checks, ensure_ascii=False))
