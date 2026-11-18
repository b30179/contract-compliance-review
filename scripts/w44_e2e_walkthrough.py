"""Run the W44 browser walkthrough in an isolated copy using the W31 lifecycle."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import w16_delivery_walkthrough as shared
from scripts.w31_delivery_walkthrough import SAMPLE, W31Walkthrough
from scripts.w31_e2e_server import local_network_only
from scripts.w42_protection import digest

ORIGINAL = Path(os.environ.get("W40_ORIGINAL_ROOT", str(ROOT))).resolve()
LIBRARY = "/ui/08-auth-library/"
REPORT = "/ui/05-report/"
AUTH_ME = "/api/auth/me"


class W44Walkthrough(W31Walkthrough):
    def __init__(self, output, base):
        super().__init__(output, base, timeout=300)
        tag = secrets.token_hex(8)
        self.db_name = "contract_review_e2e_" + tag
        self.login = "w44-" + tag + "@example.invalid"
        self.state.update(
            scope="new isolated MySQL data directory and schema; real local uvicorn and Chrome",
            project=str(ROOT), database=self.db_name, external_requests=0,
            provider_response_calls=0, actual_model=None, no_original_env=True,
            index_provenance="existing r5 2026-11-01 snapshot, physical verification copy, no index build",
        )
        for name in ("src/ui/app.py", "src/ui/account_bar.py", "src/api/account.py",
                     "src/services/direction.py", "scripts/w44_e2e_walkthrough.py", "scripts/w44_e2e_server.py"):
            self.state["source_hashes"][name] = digest(ROOT / name)
        self.save()

    def prepare(self):
        from pymysql.err import OperationalError
        from sqlalchemy import URL
        from src.auth.security import auth_security_health, migrate_auth_v2
        from src.persistence import Database

        with self.step("初始化本轮独占 MySQL 数据目录", ["mysqld --no-defaults --initialize-insecure"]) as row:
            row["result"] = self.run_command([
                str(shared.MYSQL), "--no-defaults", "--initialize-insecure",
                "--basedir=" + str(shared.MYSQL.parents[1]), "--datadir=" + str(self.datadir), "--console",
            ])
        with self.step("启动 MySQL 并验证端口、数据目录和进程归属", ["mysqld --no-defaults; verify owned listener"]) as row:
            command = [
                str(shared.MYSQL), "--no-defaults", "--basedir=" + str(shared.MYSQL.parents[1]),
                "--datadir=" + str(self.datadir), "--bind-address=127.0.0.1", f"--port={self.db_port}",
                "--mysqlx=OFF", "--pid-file=" + str(self.base / "mysql.pid"), "--console",
            ]
            with (self.logs / "mysql.txt").open("xb") as log:
                self.mysql = subprocess.Popen(
                    command, env=self.environment, stdout=log, stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            deadline = time.monotonic() + 60
            while self.mysql.poll() is None:
                try:
                    connection = self.connection(password="")
                    break
                except (OSError, OperationalError):
                    if time.monotonic() >= deadline:
                        raise TimeoutError("本轮独占 MySQL 监听未就绪") from None
                    time.sleep(0.3)
            else:
                raise RuntimeError("本轮独占 MySQL 提前退出")
            with connection:
                row["identity"] = self.identity(connection)
                with connection.cursor() as cursor:
                    cursor.execute("ALTER USER 'root'@'localhost' IDENTIFIED BY %s", (self.db_password,))
            row.update(command=command, pid=self.mysql.pid)

        self.environment.update(
            CONTRACT_REVIEW_DB_HOST="127.0.0.1", CONTRACT_REVIEW_DB_PORT=str(self.db_port),
            CONTRACT_REVIEW_DB_USER="root", CONTRACT_REVIEW_DB_NAME=self.db_name,
            CONTRACT_REVIEW_DB_PASSWORD=self.db_password, CONTRACT_REVIEW_JWT_SECRET=self.private[1],
            W44_OWNED_MYSQL_DATADIR=str(self.datadir),
            CONTRACT_REVIEW_LLM_ENABLED="0", CONTRACT_REVIEW_LLM_APPROVED="0",
            CONTRACT_REVIEW_SMTP_ENABLED="0", CONTRACT_REVIEW_SMTP_APPROVED="0",
            CONTRACT_REVIEW_OCR_ENABLED="0", CONTRACT_REVIEW_VERIFY_NUMBERS="0",
        )
        for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "RAYON_NUM_THREADS"):
            self.environment[name] = "1"
        with self.step("用已授权的隔离库工厂执行现有迁移", [
            "Database.for_mysql_isolated -> create_database -> migrate -> migrate_auth_v2",
        ]) as row:
            assert not (ROOT / ".env").exists()
            with self.connection() as connection:
                row["identity"] = self.identity(connection)
            database = Database.for_mysql_isolated(URL.create(
                "mysql+pymysql", username="root", password=self.db_password, host="127.0.0.1",
                port=self.db_port, database=self.db_name,
            ))
            try:
                database.create_database()
                database.migrate()
                migrate_auth_v2(database)
                assert database.health()["status"] == auth_security_health(database)["status"] == "ready"
            finally:
                database.dispose()
            with self.connection() as connection:
                self.identity(connection)
                with connection.cursor() as cursor:
                    cursor.execute("SELECT @@version")
                    self.state["mysql_version"] = cursor.fetchone()[0]
                    cursor.execute(f"SELECT version FROM {self.db_name}.schema_migrations ORDER BY version")
                    versions = [entry[0] for entry in cursor.fetchall()]
                    cursor.execute(f"SELECT COUNT(*) FROM {self.db_name}.reviews")
                    initial_reviews = cursor.fetchone()[0]
                    cursor.execute(f"SELECT COUNT(*) FROM {self.db_name}.users")
                    initial_users = cursor.fetchone()[0]
            assert initial_reviews == initial_users == 0 and {1, 2}.issubset(versions)
            row.update(database=self.db_name, migration_versions=versions,
                       initial_reviews=initial_reviews, initial_users=initial_users)

    def start(self):
        command = [
            sys.executable, "-B", "scripts/w44_e2e_server.py", "--workspace", str(self.workspace),
            "--port", str(self.app_port), "--evidence", str(self.output),
        ]
        with self.step("启动真实 uvicorn 与 Gradio", command) as row:
            assert not self.listeners(self.app_port)
            self.mysql_listener()
            with (self.logs / "service.txt").open("xb") as log:
                self.app = subprocess.Popen(
                    command, cwd=ROOT, env=self.environment, stdout=log, stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            deadline = time.monotonic() + 120
            while self.app.poll() is None:
                try:
                    health = self.request_health()
                    if health.get("status") == "ready":
                        break
                except OSError:
                    pass
                if time.monotonic() >= deadline:
                    raise TimeoutError("本轮 uvicorn 未就绪")
                time.sleep(0.5)
            else:
                raise RuntimeError("本轮 uvicorn 启动失败，见 service.txt")
            listeners = self.listeners(self.app_port)
            startup = (self.logs / "service.txt").read_text("utf-8", errors="replace")
            pids = {int(pid) for pid in re.findall(r"Started server process \[(\d+)\]", startup)}
            assert len(listeners) == 1 and listeners[0]["pid"] in pids
            config = json.loads((self.output / "server_configuration.json").read_text("utf-8"))
            assert config["db"]["name"] == self.db_name and config["db"]["port"] == self.db_port
            assert health["database"]["status"] == "ready" and health["build_mode"] == "reused"
            row.update(health=health, listeners=listeners, service_pid=listeners[0]["pid"],
                       database=config["db"], index=config["index"])

    def shot(self, page, name, expected, actual, *, full_page=False):
        path = self.output / (name + ".png")
        page.screenshot(path=str(path), full_page=full_page, timeout=30000)
        record = {"step": name, "path": path.name, "sha256": digest(path)}
        self.state["shots"].append(record)
        self.state["expected_actual"].append({"step": name, "expected": expected,
                                              "actual": actual, "screenshot": path.name})
        self.save()

    def review_owner(self, review_id):
        with self.connection() as connection:
            self.identity(connection)
            with connection.cursor() as cursor:
                cursor.execute(
                    f"SELECT c.owner_kind FROM {self.db_name}.contracts c "
                    f"JOIN {self.db_name}.reviews r ON c.id=r.contract_id WHERE r.id=%s",
                    (review_id,),
                )
                result = cursor.fetchone()
        return result[0] if result else None

    def browser(self):
        from bs4 import BeautifulSoup
        from playwright._impl._driver import compute_driver_executable
        from playwright.sync_api import expect, sync_playwright
        from src.agents.report_generator import CANDIDATE_LAW_NOTICE, LAW_CURRENCY_NOTICE

        node, cli = compute_driver_executable()
        self.state["chrome_executable"] = str(shared.CHROME)
        self.state["chrome_executable_sha256"] = digest(shared.CHROME)
        self.state["chrome_driver_sha256"] = digest(node)
        self.state["playwright_cli_sha256"] = digest(cli)
        self.state["walkthrough_sha256"] = digest(__file__)
        blocked, page_errors = set(), []
        html_path = self.workspace / "downloaded-report.html"
        markdown_path = self.workspace / "downloaded-report.md"
        requests_path = self.output / "browser-requests.txt"
        navigation_path = self.output / "browser-navigation.txt"

        def route_handler(route):
            url = urlsplit(route.request.url)
            if url.scheme in {"file", "data", "about", "blob"} or (
                url.scheme == "http" and url.netloc == f"127.0.0.1:{self.app_port}"
            ):
                route.continue_()
            else:
                blocked.add(url.hostname or url.scheme)
                route.abort()

        def log_response(response):
            url = urlsplit(response.url)
            if url.netloc == f"127.0.0.1:{self.app_port}":
                with requests_path.open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps({"method": response.request.method, "path": url.path,
                                             "status": response.status, "time": shared.now()}) + "\n")

        def go(page, path):
            page.goto(self.origin + path, wait_until="domcontentloaded", timeout=60000)

        def auth_action(page, form_selector, action, expected_identity):
            marker = page.evaluate("window.w44DocumentMarker")
            url = page.url
            form = page.locator(form_selector)
            if action in {"register", "login"}:
                form.locator("input[name=login]").fill(self.login)
                form.locator("input[name=password]").fill(self.login_password)
            label = {"register": "注册", "login": "登录", "logout": "退出"}[action]
            if action == "logout":
                log = self.logs / "service.txt"
                start = log.stat().st_size
                with page.expect_request(
                    lambda request: request.method == "POST" and urlsplit(request.url).path == "/api/auth/logout",
                    timeout=30000,
                ):
                    form.get_by_role("button", name=label, exact=True).click()
                # Fetch's manual redirect is opaque to the page. Confirm the
                # response status with the real server's access log.
                expect(page.locator("[data-identity-name]")).to_have_text(expected_identity, timeout=30000)
                with log.open("rb") as stream:
                    stream.seek(start)
                    assert b'"POST /api/auth/logout HTTP/1.1" 303' in stream.read()
                status = 303
            else:
                with page.expect_response(
                    lambda response: urlsplit(response.url).path == "/api/auth/" + action, timeout=30000,
                ) as event:
                    form.get_by_role("button", name=label, exact=True).click()
                status = event.value.status
                assert status == 200
            expect(page.locator("[data-identity-name]")).to_have_text(expected_identity, timeout=30000)
            assert page.url == url and page.evaluate("window.w44DocumentMarker") == marker
            return {"post_status": status, "identity_label": expected_identity,
                    "document_preserved": True, "page": urlsplit(url).path}

        chrome_flags = [
            "--disable-background-networking", "--disable-component-update", "--disable-sync",
            "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost",
            "--proxy-server=http://127.0.0.1:9", "--proxy-bypass-list=127.0.0.1;localhost",
        ]
        if self.listeners(9):
            raise RuntimeError("Chrome 拦截代理的本机端口不是空闲状态")
        with sync_playwright() as engine:
            browser = engine.chromium.launch(executable_path=str(shared.CHROME), headless=True, args=chrome_flags)
            self.state["browser_version"] = browser.version
            context = browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True,
                                          service_workers="block")
            context.route("**/*", route_handler)
            context.add_init_script("window.w44DocumentMarker = Math.random().toString(36);")
            page = context.new_page()
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            page.on("response", log_response)

            def log_navigation(frame):
                if frame == page.main_frame:
                    with navigation_path.open("a", encoding="utf-8") as stream:
                        stream.write(json.dumps({"path": urlsplit(frame.url).path, "time": shared.now()}) + "\n")
            page.on("framenavigated", log_navigation)
            try:
                with self.step("游客顶部入口", ["Chrome goto upload; read visible identity and link"]) as row:
                    go(page, "/ui/02-upload/")
                    nav = page.locator(".topbar-meta [data-account-identity]")
                    expect(nav.locator("[data-identity-name]")).to_have_text("游客", timeout=60000)
                    expect(nav.get_by_role("link", name="登录 / 注册")).to_be_visible()
                    row["identity_label"] = "游客"
                    self.shot(page, "00-guest-upload", "顶部右侧游客和登录入口", "游客 · 登录 / 注册")

                with self.step("上传、解析、审查并打开报告", ["Chrome file chooser and Gradio review buttons"]) as row:
                    page.locator("#workspace-contract-file input[type=file]").set_input_files(str(SAMPLE))
                    expect(page.get_by_text(SAMPLE.name, exact=False).first).to_be_visible(timeout=30000)
                    entered = time.perf_counter()
                    page.locator("#workspace-review-submit").click()
                    link = page.locator("#workspace-review-result a[href*='/ui/05-report/?review_id=']")
                    expect(link).to_be_visible(timeout=180000)
                    rid = parse_qs(urlsplit(link.get_attribute("href")).query)["review_id"][0]
                    self.shot(page, "01-parsed-reviewed", "原始合同已解析并生成可打开的报告", "实际出现本次报告入口")
                    link.click()
                    page.wait_for_url("**/ui/05-report/**", wait_until="domcontentloaded", timeout=60000)
                    expect(page.locator("#workspace-report-summary")).to_contain_text(SAMPLE.name, timeout=60000)
                    payload = page.evaluate("id => fetch('/api/review/' + id).then(r => r.json())", rid)
                    rule = payload["rule_result"]
                    candidates = [c for f in rule["compliance_result"]["findings"] for c in f.get("candidates", [])]
                    assert rule["text"].strip() and rule["clauses"] and candidates
                    assert payload["llm_result"]["attempted_calls"] == 0
                    assert all(c.get("ranking", {}).get("backend") == "topic-prior-law-article-v1" for c in candidates)
                    owner = self.review_owner(rid)
                    assert owner == "anonymous"
                    row.update(review_id=rid, clauses=len(rule["clauses"]), candidate_occurrences=len(candidates),
                               input_sha256=digest(SAMPLE), owner_kind=owner, llm_attempted_calls=0,
                               seconds_to_report=round(time.perf_counter() - entered, 3))
                    self.state["review"] = {k: row[k] for k in ("review_id", "clauses", "candidate_occurrences",
                                                              "input_sha256", "owner_kind", "llm_attempted_calls")}
                    page.get_by_role("tab", name="报告正文", exact=True).click()
                    expect(page.locator("#workspace-report-body")).to_be_visible(timeout=30000)
                    self.shot(page, "02-report", "真实审查报告正文", "报告包含当前上传样本")

                with self.step("读取方向标注的离线回退", ["Chrome click existing direction tab and read button"]) as row:
                    page.get_by_role("tab", name="方向标注", exact=True).click()
                    page.locator("#direction-read").click()
                    panel = page.locator("#workspace-direction")
                    expect(panel).to_contain_text("全部不确定", timeout=30000)
                    value = page.evaluate("id => fetch('/api/review/' + id + '/direction').then(r => r.json())", rid)
                    items = value["items"]
                    unknown = sum(all(item[k] == "不确定" for k in ("obligor", "direction", "condition")) for item in items)
                    assert items and unknown == len(items)
                    assert value["provider_response_calls"] == value["external_requests"] == 0
                    row.update(direction_pairs=len(items), all_unknown=unknown, real_model_responses=0)
                    self.state["direction"] = {"pairs": len(items), "all_unknown": unknown,
                                               "scope": "isolated offline cache absent; W43 prompt changed"}
                    self.shot(page, "03-direction-fallback", "真实页面显示方向标注回退", panel.locator("p").nth(1).inner_text())

                with self.step("真实下载 Markdown 和带溯源 HTML", ["Chrome click both generated download links"]) as row:
                    page.locator("#report-export-confirm input").check()
                    page.locator("#report-export").click()
                    downloads = {}
                    for label, destination in (("下载真实 Markdown 报告", markdown_path),
                                               ("下载离线 HTML 报告", html_path)):
                        link = page.locator("#workspace-report-download").get_by_role("link", name=label, exact=True)
                        expect(link).to_be_visible(timeout=30000)
                        with page.expect_download(timeout=30000) as action:
                            link.click()
                        item = action.value
                        assert item.failure() is None
                        item.save_as(str(destination))
                        assert destination.stat().st_size
                        downloads[destination.suffix] = {"file": str(destination), "bytes": destination.stat().st_size,
                                                         "sha256": digest(destination)}
                    assert "审查" in markdown_path.read_text("utf-8-sig")
                    self.state["downloads"] = downloads
                    row["downloads"] = downloads
                    self.shot(page, "04-download-links", "两个真实下载均完成", "Markdown 和 HTML 均保存并校验")

                with self.step("独立页注册并即时显示登录名", ["Chrome guest link /account -> register form submit"]) as row:
                    page.locator("[data-identity-link]").click()
                    page.wait_for_url("**/account", wait_until="domcontentloaded")
                    expect(page.get_by_role("heading", name="登录注册与账户维护", exact=True)).to_be_visible()
                    self.shot(page, "05-account-entry", "独立账户页包含登录注册及维护入口", "/account")
                    row.update(auth_action(page, "#account-controls form[action='/api/auth/register']", "register", self.login))
                    assert self.review_owner(rid) == "anonymous"
                    self.shot(page, "06-registered", "注册成功后原页显示登录名", self.login)

                with self.step("独立页退出后明确登录，身份在原页恢复", ["Chrome topbar logout and login form"]) as row:
                    row["logout"] = auth_action(page, "[data-identity-logout]", "logout", "游客")
                    self.shot(page, "07-account-logged-out", "退出后原页恢复游客身份", "游客")
                    row["login"] = auth_action(page, "#account-controls form[action='/api/auth/login']", "login", self.login)
                    expect(page.get_by_text("已登录。", exact=True)).to_be_visible()
                    self.shot(page, "08-account-logged-in", "登录后原页显示账号和退出", self.login)

                with self.step("资料库账户页签与手动认领", ["Chrome account link, tabs, claim checkbox and button"]) as row:
                    page.get_by_role("link", name="返回个人合同库", exact=True).click()
                    page.wait_for_url("**/ui/08-auth-library/**", wait_until="domcontentloaded", timeout=60000)
                    expect(page.locator(".topbar-meta [data-identity-name]")).to_have_text(self.login, timeout=60000)
                    page.get_by_role("tab", name="账户", exact=True).click()
                    expect(page.locator("#workspace-auth-forms")).to_be_visible()
                    expect(page.get_by_text("邮箱验证", exact=True)).to_be_visible()
                    expect(page.get_by_text("找回密码", exact=True)).to_be_visible()
                    self.shot(page, "09-library-account", "独立账户页签，包含维护操作", "账户页签和登录名可见")
                    page.get_by_role("tab", name="认领匿名记录", exact=True).click()
                    expect(page.locator("#workspace-auth-forms")).to_be_hidden()
                    page.locator("#library-claim-confirm input").check()
                    page.locator("#library-claim").click()
                    expect(page.locator("#library-claim-result")).to_contain_text("认领", timeout=30000)
                    assert self.review_owner(rid) == "user"
                    row["owner_kind_after_claim"] = "user"
                    self.shot(page, "10-claimed", "确认后迁移本浏览器的匿名记录", page.locator("#library-claim-result").inner_text())
                    page.get_by_role("tab", name="合同列表", exact=True).click()
                    page.locator("#library-search").click()
                    entry = page.locator(f"#library-rows a[href$='?review_id={rid}']")
                    expect(entry).to_be_visible(timeout=30000)
                    row["library_review_link"] = entry.get_attribute("href")
                    self.shot(page, "11-private-library", "个人合同库显示已认领记录", "链接对应本次 review_id")

                with self.step("资料库内无导航退出与登录，并同步列表", ["Chrome toolbar logout and inline login"]) as row:
                    row["logout"] = auth_action(page, "[data-identity-logout]", "logout", "游客")
                    expect(entry).to_have_count(0, timeout=30000)
                    self.shot(page, "12-library-logged-out", "退出后原页为游客且移除个人记录", "游客，原个人记录不可见")
                    page.get_by_role("tab", name="账户", exact=True).click()
                    row["login"] = auth_action(page, "#workspace-auth-forms form[action='/api/auth/login']", "login", self.login)
                    page.get_by_role("tab", name="合同列表", exact=True).click()
                    expect(entry).to_be_visible(timeout=30000)
                    self.shot(page, "13-library-logged-in", "登录后原页同步个人资料", self.login)

                with self.step("旧账户安全入口仍兼容", ["Chrome open /account/security"]) as row:
                    go(page, "/account/security")
                    expect(page.locator("[data-identity-name]")).to_have_text(self.login, timeout=30000)
                    page.locator("#session-renewal summary").click()
                    with page.expect_response(lambda response: urlsplit(response.url).path == "/api/auth/refresh") as event:
                        page.locator("#refresh").click()
                    assert event.value.status == 200
                    row["renew_status"] = event.value.status
                    self.shot(page, "14-account-alias", "旧路径正常显示账户维护，续期成功", "HTTP 200")

                with self.step("离线 Chrome 打开下载原件并核对溯源", ["Chrome offline file://; verify trace and resource markup"]) as row:
                    dom = BeautifulSoup(html_path.read_text("utf-8"), "html.parser")
                    active = {"script", "link", "img", "iframe", "object", "embed", "form", "video", "audio", "source"}
                    resource_attrs = {"src", "srcset", "href", "action", "poster"}
                    assert not any(tag.name in active or any(
                        name in resource_attrs or name.startswith("on") for name in tag.attrs
                    ) for tag in dom.find_all())
                    offline = browser.new_context(offline=True, viewport={"width": 1440, "height": 1000})
                    offline.route("**/*", route_handler)
                    external = []
                    offline.on("request", lambda request: external.append(urlsplit(request.url).scheme)
                               if urlsplit(request.url).scheme in {"http", "https", "ws", "wss"} else None)
                    try:
                        viewer = offline.new_page()
                        viewer.goto(html_path.as_uri(), wait_until="load")
                        online = viewer.evaluate("navigator.onLine")
                        resources = viewer.evaluate("performance.getEntriesByType('resource').length")
                        traces = viewer.locator(".trace").count()
                        content = viewer.locator("body").inner_text()
                        assert CANDIDATE_LAW_NOTICE in content and LAW_CURRENCY_NOTICE in content
                        assert online is False and not external and resources == 0 and traces == len(candidates)
                        row.update(navigator_online=online, external_requests=len(external),
                                   resource_entries=resources, active_resource_markup=0, trace_panels=traces)
                        self.shot(viewer, "15-offline-html", "下载原件在断网浏览器打开", "navigator.onLine=false")
                    finally:
                        offline.close()
                    self.state["offline"] = dict(row)
                assert not blocked and not page_errors, {"blocked": sorted(blocked), "page_errors": page_errors}
            finally:
                self.state["browser_blocked_external"] = sorted(blocked)
                self.state["browser_page_errors"] = page_errors
                if self.state["errors"]:
                    self.shot(page, "failure", "失败时视口", "见步骤错误")
                context.close()
                browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--out-root", type=Path, required=True)
    parser.add_argument("--base-root", type=Path, required=True)
    args = parser.parse_args()
    out, base = args.out_root.resolve(), args.base_root.resolve()
    if ROOT == ORIGINAL or ROOT.is_relative_to(ORIGINAL) or (ROOT / ".env").exists():
        parser.error("run from the external verification copy without an .env file")
    if not out.is_relative_to(ORIGINAL / "docs/reports/evidence/W44") or base.is_relative_to(ORIGINAL):
        parser.error("use W44 evidence and an external MySQL root")
    if not args.run:
        return 0
    local_network_only()
    suffix = datetime.now().strftime("%Y%m%dT%H%M%S") + "-" + secrets.token_hex(4)
    run = W44Walkthrough(out / ("e2e_" + suffix), base / ("mysql-" + suffix))
    exit_code = run.execute()
    print(json.dumps({"evidence": str(run.output), "exit_code": exit_code}, ensure_ascii=False), flush=True)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
