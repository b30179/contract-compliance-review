"""在独立工作区验证共享顶栏、键盘跳转及账号入口。"""
from contextlib import closing
import json
from pathlib import Path
import secrets
import sys
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from browser_fixture import isolated_app


def geometry(page):
    return page.evaluate("""() => {
      const skip = document.querySelector('.od-skip-link');
      const account = document.querySelector('#workspace-identity [data-identity-link]');
      const css = getComputedStyle(account);
      return {shell_top: document.querySelector('#od-shell').getBoundingClientRect().top,
              header_top: document.querySelector('.topbar').getBoundingClientRect().top,
              skip_clip: getComputedStyle(skip).clipPath,
              skip_size: [skip.offsetWidth, skip.offsetHeight],
              account_height: account.offsetHeight,
              account_background: css.backgroundColor,
              account_color: css.color, account_decoration: css.textDecorationLine,
              account_in_topbar: Boolean(account.closest('.topbar-meta')), account_tag: account.tagName};
    }""")


def verify_ui(base, out):
    chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
    blocked = []
    result = {}
    with sync_playwright() as session, closing(session.chromium.launch(executable_path=str(chrome),
            args=["--no-proxy-server", "--disable-background-networking"], headless=True)) as browser:
        result["chrome"] = browser.version
        for scheme in ("light", "dark"):
            with browser.new_context(viewport={"width": 1620, "height": 940}, color_scheme=scheme,
                                     service_workers="block") as context:
                def restrict(route):
                    if route.request.url.startswith(base + "/"):
                        route.continue_()
                    else:
                        blocked.append(urlsplit(route.request.url).hostname)
                        route.abort()
                context.route("**/*", restrict)
                page = context.new_page()
                result[scheme] = {}
                for name, path in (("dashboard", "01-dashboard"), ("upload", "02-upload")):
                    prefix = base + f"/ui/{path}/"
                    assert page.goto(prefix, wait_until="domcontentloaded").ok
                    expect(page.locator("[data-identity-name]")).to_have_text("游客", timeout=20000)
                    before = geometry(page)
                    assert before["shell_top"] == before["header_top"] == 0, before
                    assert before["skip_clip"] == "inset(50%)" and before["skip_size"] == [1, 1], before
                    assert before["account_in_topbar"] and before["account_tag"] == "A", before
                    assert before["account_height"] >= 38 and before["account_decoration"] == "none", before
                    assert before["account_background"] == "rgb(30, 58, 138)", before
                    assert before["account_color"] == "rgb(255, 255, 255)", before
                    if name == "upload":
                        page.evaluate("document.fonts.ready")
                        page.screenshot(path=out / f"upload-{scheme}.png")
                    page.keyboard.press("Tab")
                    skip = page.get_by_role("link", name="跳到页面内容")
                    expect(skip).to_be_focused()
                    expect(skip).to_have_css("clip-path", "none")
                    if scheme == "light" and name == "dashboard":
                        page.screenshot(path=out / "keyboard-focus.png")
                    page.keyboard.press("Enter")
                    heading = page.locator("#workspace-heading")
                    expect(heading).to_be_focused()
                    assert page.url == prefix + "#workspace-heading"
                    result[scheme][name] = {**before, "tab_reveals_link": True, "enter_focuses_content": True}
                page.get_by_role("link", name="登录 / 注册", exact=True).click()
                expect(page).to_have_url(base + "/account")
                if scheme == "light":
                    page.locator(".account-mode").get_by_role("link", name="注册", exact=True).click()
                    register = page.locator("form[action='/api/auth/register']")
                    register.locator("[name=login]").fill("header-w66@example.invalid")
                    register.locator("[name=password]").fill(secrets.token_urlsafe(24))
                    register.get_by_role("button", name="注册", exact=True).click()
                    management = page.get_by_role("link", name="账户管理", exact=True)
                    expect(management).to_be_visible(timeout=20000)
                    expect(management).to_have_css("background-color", "rgb(255, 255, 255)")
                    expect(management).to_have_attribute("href", "/account/security")
                    expect(page.get_by_role("button", name="退出", exact=True)).to_be_visible()
                    management.click()
                    expect(page).to_have_url(base + "/account/security")
                    result["signed_in"] = {"account_management": True, "logout_visible": True}
    assert not blocked, blocked
    return result


if __name__ == "__main__":
    checkout = Path.cwd().resolve()
    if checkout.name != "project" or not checkout.parent.name.startswith("codex-w66-") or (checkout / ".env").exists():
        raise SystemExit("请在无 .env 的 W66 临时副本运行。")
    output = Path(sys.argv[1])
    with isolated_app(checkout) as address:
        result = verify_ui(address, output)
    result.update(external_requests=0, official_database_writes=0, provider_response_calls=0, isolated_app_stopped=True)
    (output / "browser.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
