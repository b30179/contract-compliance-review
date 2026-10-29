"""W5 bounded, real-browser acceptance. No server startup or API write fallback.

One ephemeral browser, one acceptance account, at most two UI reviews and one
soft archive of this run's contract. Passwords/cookies/storage are never saved.
Existing evidence is retained; a partial run must be reviewed before any rerun.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sys
import time
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:17865"
EVIDENCE = ROOT / "docs/reports/evidence/W5"
RESULT = EVIDENCE / "interaction_check_20261029.json"
IMAGES = EVIDENCE / "interaction"
TEMP = ROOT / ".runtime/w5-browser-20261029"
SAMPLES = (
    ROOT / "data/raw/chinese_contracts/beijing-market-contracts/texts/t20221017_2837494.txt",
    ROOT / "data/raw/chinese_contracts/beijing-market-contracts/originals/P020221017541265260286.docx",
)
PAGES = {"upload": "/ui/02-upload/", "library": "/ui/08-auth-library/",
         "diff": "/ui/06-version-diff/", "obligation": "/ui/09-obligation/"}


class StopFlow(Exception):
    pass


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Acceptance:
    def __init__(self, page, context):
        self.page, self.context = page, context
        self.password = secrets.token_urlsafe(30) + "A9!"
        self.login = "w5-acceptance-20261029-" + secrets.token_hex(5) + "@example.invalid"
        self.state = {"review_ids": [], "contract_id": None, "user_id": None}
        self.upload_attempts = 0
        self.register_attempts = 0
        self.steps = []
        self.external = []
        self.page_errors = []

    def safe_error(self, error):
        message = str(error).replace(self.password, "[REDACTED]")
        return {"error_type": type(error).__name__, "message": message[:1800]}

    def get(self, path, *, expected=200):
        if not path.startswith("/api/") or "//" in path:
            raise ValueError("Read-only API verification must remain same-origin")
        response = self.context.request.get(BASE + path, timeout=30000)
        if response.status != expected:
            raise AssertionError(f"GET {path.split('?')[0]} returned {response.status}, expected {expected}")
        return response.json()

    def goto(self, key):
        self.page.goto(BASE + PAGES[key], wait_until="domcontentloaded")
        self.page.locator("#" + {"upload": "workspace-review-submit", "library": "library-search",
                                  "diff": "diff-compare", "obligation": "obligation-refresh"}[key]).wait_for(timeout=30000)

    def input(self, identifier):
        return self.page.locator(f"#{identifier} textarea, #{identifier} input:not([type=checkbox])").first

    def fill(self, identifier, value):
        self.input(identifier).fill(value)

    def wait_text(self, selector, text, timeout=30000):
        self.page.locator(selector).filter(has_text=text).first.wait_for(state="visible", timeout=timeout)

    def dropdown(self, identifier, matching):
        box = self.page.locator("#" + identifier)
        box.locator("input").first.click()
        option = self.page.get_by_role("option").filter(has_text=matching)
        option.first.wait_for(timeout=30000)
        if option.count() != 1:
            raise AssertionError("Dropdown identity must select exactly one current-run item")
        option.click()

    def poll(self, predicate, timeout=45):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            value = predicate()
            if value:
                return value
            self.page.wait_for_timeout(250)
        raise TimeoutError("Read-only state did not reach the expected UI operation result")

    def step(self, key, action, expected, function, *, critical=False):
        began = time.perf_counter()
        record = {"id": key, "action": action, "expected": expected, "status": "未执行"}
        self.steps.append(record)
        failure = None
        try:
            actual = function()
            record.update(status="通过", actual=actual)
        except Exception as error:
            failure = error
            record.update(status="失败", actual=self.safe_error(error))
        record["elapsed_seconds"] = round(time.perf_counter() - began, 6)
        screenshot = IMAGES / f"{len(self.steps):02d}-{key}.png"
        try:
            self.page.screenshot(path=str(screenshot), full_page=True,
                                 mask=[self.page.locator('input[type="password"]')])
            record["screenshot"] = screenshot.relative_to(ROOT).as_posix()
        except Exception as error:
            record["screenshot_error"] = self.safe_error(error)
        print(json.dumps({"step": key, "status": record["status"],
                          "elapsed_seconds": record["elapsed_seconds"]}, ensure_ascii=False), flush=True)
        if failure and critical:
            raise StopFlow(key) from None

    def initial(self):
        self.goto("upload")
        health = self.get("/api/health")
        assert health.get("status") == "ready", "Service must already be ready"
        identity = self.get("/api/auth/me")
        assert identity.get("kind") == "anonymous"
        assert self.get("/api/contracts").get("items") == [], "New browser must not own any existing contracts"
        return {"service_status": health.get("status"), "database": health.get("database"),
                "identity_kind": identity["kind"], "existing_visible_contracts": 0}

    def upload(self, index):
        if self.upload_attempts >= 2 or index != self.upload_attempts:
            raise AssertionError("At most the two authorized uploads, in order; never retry")
        self.goto("upload")
        if index:
            self.dropdown("upload-contract-id", self.state["contract_id"])
        self.dropdown("workspace-review-mode", "仅离线规则")
        source = SAMPLES[index]
        self.page.locator("#workspace-contract-file input[type=file]").set_input_files(str(source))
        self.page.locator("#workspace-contract-file").get_by_text(source.name, exact=False).first.wait_for(timeout=20000)
        self.upload_attempts += 1
        started = time.perf_counter()
        self.page.locator("#workspace-review-submit").click()
        anchor = self.page.locator('#workspace-review-result a[href*="review_id="]')
        anchor.wait_for(timeout=120000)
        href = anchor.get_attribute("href")
        match = re.search(r"review_id=([0-9a-f-]{36})", href or "")
        assert match, "UI must return a real UUID review identity"
        review_id = match.group(1)
        assert review_id not in self.state["review_ids"]
        self.state["review_ids"].append(review_id)
        result = self.get("/api/review/" + review_id)
        assert result["input_sha256"] == digest(source.read_bytes())
        assert result.get("mode") == "rule_based" and result.get("llm_result", {}).get("attempted_calls") == 0
        library = self.get("/api/contracts")
        current = [r for r in library["items"] if r.get("latest_review_id") == review_id]
        assert len(current) == 1
        contract = current[0]
        if index:
            assert contract["id"] == self.state["contract_id"]
            assert contract["review_count"] == 2 and contract["distinct_input_count"] == 2
        else:
            assert len(library["items"]) == 1
            self.state["contract_id"] = contract["id"]
        self.state["contract"] = contract
        return {"source_path": source.relative_to(ROOT).as_posix(), "input_sha256": result["input_sha256"],
                "review_id": review_id, "contract_id": contract["id"], "review_count": contract["review_count"],
                "click_to_result_seconds": round(time.perf_counter() - started, 6),
                "mode": result["mode"], "llm_attempted_calls": 0,
                "sample_meaning": "现有同一公开采购模板的TXT/DOCX载体，不推定已签署修订事实"}

    def register(self):
        assert self.register_attempts == 0
        self.goto("library")
        form = self.page.locator('form[action="/api/auth/register"]')
        form.locator('input[name="login"]').fill(self.login)
        form.locator('input[name="password"]').fill(self.password)
        self.register_attempts += 1
        with self.page.expect_navigation(wait_until="domcontentloaded", timeout=30000), self.page.expect_response(
                lambda r: r.url == BASE + "/api/auth/register" and r.request.method == "POST") as response:
            form.get_by_role("button", name="注册", exact=True).click()
        assert response.value.status == 303
        self.page.wait_for_url(BASE + PAGES["library"], timeout=30000)
        identity = self.get("/api/auth/me")
        assert identity["kind"] == "user" and identity["email"] == self.login
        self.state["user_id"] = identity["id"]
        assert self.get("/api/contracts")["items"] == [], "Register must not implicitly claim anonymous records"
        assert identity["claimable_contracts"] == 1
        return {"http_status": 303, "identity_kind": "user", "acceptance_login": self.login,
                "user_id": identity["id"], "implicit_claim": False, "password_saved": False, "mail_sent_by_test": False}

    def claim(self):
        assert self.get("/api/auth/me")["claimable_contracts"] == 1
        self.page.locator("#library-claim-confirm input[type=checkbox]").check()
        self.page.locator("#library-claim").click()
        library = self.poll(lambda: (lambda x: x if len(x.get("items", [])) == 1 else None)(self.get("/api/contracts")))
        assert library["items"][0]["id"] == self.state["contract_id"]
        assert library["items"][0]["ownership_kind"] == "user"
        assert self.get("/api/auth/me")["claimable_contracts"] == 0
        return {"explicit_checkbox": True, "claimed_contract_id": self.state["contract_id"], "claimed_contracts": 1}

    def logout(self):
        self.goto("library")
        with self.page.expect_navigation(wait_until="domcontentloaded", timeout=30000), self.page.expect_response(
                lambda r: r.url == BASE + "/api/auth/logout" and r.request.method == "POST") as response:
            self.page.locator('form[action="/api/auth/logout"]').get_by_role("button").click()
        assert response.value.status == 303
        self.page.wait_for_url(BASE + PAGES["library"], timeout=30000)
        identity = self.get("/api/auth/me")
        assert identity["kind"] == "anonymous" and self.get("/api/contracts")["items"] == []
        return {"http_status": 303, "identity_kind": "anonymous", "claimed_contract_visible_anonymously": False}

    def login_action(self, correct):
        self.goto("library")
        form = self.page.locator('form[action="/api/auth/login"]')
        form.locator('input[name="login"]').fill(self.login)
        wrong = secrets.token_urlsafe(30) if not correct else None
        form.locator('input[name="password"]').fill(self.password if correct else wrong)
        with self.page.expect_navigation(wait_until="domcontentloaded", timeout=30000), self.page.expect_response(
                lambda r: r.url == BASE + "/api/auth/login" and r.request.method == "POST") as response:
            form.get_by_role("button", name="登录", exact=True).click()
        expected = 303 if correct else 401
        assert response.value.status == expected
        identity = self.get("/api/auth/me")
        assert identity["kind"] == ("user" if correct else "anonymous")
        if correct:
            assert identity["id"] == self.state["user_id"]
            self.page.wait_for_url(BASE + PAGES["library"], timeout=30000)
        return {"http_status": expected, "identity_kind": identity["kind"], "password_logged": False}

    def library_filters(self):
        self.goto("library")
        contract = self.get("/api/contracts/" + self.state["contract_id"])
        self.state["contract"] = contract
        identifier = contract["id"]
        checks = []
        # Each negative query visibly clears the previous result; the positive query restores it.
        def search(identifier_field, bad, good):
            self.fill(identifier_field, bad)
            self.page.locator("#library-search").click()
            self.page.wait_for_function("id => !document.querySelector('#library-rows').textContent.includes(id)", arg=identifier, timeout=30000)
            self.fill(identifier_field, good)
            self.page.locator("#library-search").click()
            self.wait_text("#library-rows", identifier)
            checks.append({"field": identifier_field, "negative_query": bad, "positive_query": good,
                           "negative_excludes_current": True, "positive_includes_current": True})
            self.fill(identifier_field, "")
        search("library-query", "W5-no-match-" + secrets.token_hex(8), contract["title"])
        search("library-type-filter", "W5-不存在类别", contract["contract_type"])
        created = datetime.fromisoformat(contract["created_at_utc"].replace("Z", "+00:00")).date()
        search("library-date-from", (created + timedelta(days=1)).isoformat(), created.isoformat())
        search("library-date-to", (created - timedelta(days=1)).isoformat(), created.isoformat())
        self.page.locator("#library-search").click()
        self.wait_text("#library-rows", identifier)
        self.dropdown("library-selected-contract", identifier)
        self.page.locator("#library-open").click()
        self.wait_text("#library-detail", identifier)
        self.page.locator("#library-detail summary").first.click()
        assert self.state["review_ids"][1] in self.page.locator("#library-detail").inner_text()
        return {"filters": checks, "detail_contract_id": identifier, "review_count": contract["review_count"],
                "date_query_source": "真实created_at_utc，只测试筛选；不是履约日期或伪造业务事实"}

    def export_unconfirmed(self):
        self.page.locator("#library-export-confirm input[type=checkbox]").uncheck()
        self.page.locator("#library-export").click()
        self.page.get_by_text("请先勾选导出确认。", exact=True).wait_for(timeout=15000)
        denied = self.get("/api/contracts/" + self.state["contract_id"] + "/export?confirmed=false", expected=422)
        assert denied["detail"]["code"] == "confirmation_required"
        return {"ui_rejected_without_confirmation": True, "readonly_http_status": 422}

    def export_confirmed(self):
        self.page.locator("#library-export-confirm input[type=checkbox]").check()
        self.page.locator("#library-export").click()
        anchor = self.page.locator("#library-operation a")
        anchor.wait_for(timeout=30000)
        href = anchor.get_attribute("href")
        assert href == "/api/contracts/" + self.state["contract_id"] + "/export?confirmed=true"
        with self.page.expect_download(timeout=30000) as download:
            anchor.click()
        target = IMAGES / "current-run-contract-export.json"
        assert not target.exists()
        download.value.save_as(str(target))
        payload = json.loads(target.read_text(encoding="utf-8"))
        assert payload["contract"]["id"] == self.state["contract_id"]
        actual_reviews = {r["review_id"] for r in payload["reviews"]}
        assert actual_reviews == set(self.state["review_ids"])
        return {"ui_download": True, "path": target.relative_to(ROOT).as_posix(),
                "sha256": digest(target.read_bytes()), "bytes": target.stat().st_size,
                "contract_id": payload["contract"]["id"], "review_ids": sorted(actual_reviews)}

    def version_compare(self):
        self.goto("diff")
        detail = self.get("/api/contracts/" + self.state["contract_id"])
        reviews = detail["reviews"]
        assert len(reviews) == 2
        for side, review in zip(("left", "right"), reviews):
            assert review["review_id"] == self.state["review_ids"][0 if side == "left" else 1]
            self.dropdown(f"diff-{side}-review", f"审查 {review['review_sequence']} · {review['filename']}")
        self.page.locator("#diff-compare").click()
        self.page.locator("#diff-result h3.diff-remove").first.wait_for(timeout=60000)
        labels = self.page.locator("#diff-result h3").all_text_contents()
        actual = {name: sum(t.strip() == name for t in labels) for name in ("新增", "删除", "修改", "差异")}
        expected = {"新增": 0, "删除": 1, "修改": 12, "差异": 0}
        if actual != expected:
            # Keep actual values in the failed evidence instead of asserting a guessed result.
            self.steps[-1]["observed_counts"] = actual
            raise AssertionError("UI comparison counts differ: " + json.dumps(actual, ensure_ascii=False))
        return {"review_ids": self.state["review_ids"], "actual_ui_heading_counts": actual,
                "generic_difference_labels": actual["差异"], "meaning": "载体文本差异，不推定业务法律修订"}

    def obligations(self):
        self.goto("obligation")
        assert self.input("obligation-due-date").input_value() == ""
        before = self.get("/api/obligations")
        assert before.get("items") == [] and before.get("notifications") == []
        self.dropdown("obligation-contract", self.state["contract_id"])
        self.page.locator("#obligation-extract-date").click()
        self.wait_text("#obligation-operation", "未抽取到明确完整的到期日")
        candidate = self.get("/api/contracts/" + self.state["contract_id"] + "/due-date")
        assert candidate["status"] == "not_found" and candidate["due_date"] is None and candidate["persisted"] is False
        assert self.input("obligation-due-date").input_value() == ""
        assert self.input("obligation-description").input_value() == ""
        self.page.locator("#obligation-trigger").click()
        self.wait_text("#obligation-operation", "实际调度返回")
        after = self.get("/api/obligations")
        assert after.get("items") == [] and after.get("notifications") == []
        return {"default_due_date_blank": True, "date_extraction": candidate,
                "manual_trigger_ui_result": self.page.locator("#obligation-operation").inner_text(),
                "obligations": 0, "notifications": 0, "created_obligation": False,
                "production_real_obligation_status": "待用户提供真实履约事项、日期及来源事实；本轮未伪造"}

    def delete_unconfirmed(self):
        self.goto("library")
        self.dropdown("library-selected-contract", self.state["contract_id"])
        self.page.locator("#library-delete-confirm input[type=checkbox]").uncheck()
        self.page.locator("#library-delete").click()
        self.page.get_by_text("请先勾选删除确认。", exact=True).wait_for(timeout=15000)
        current = self.get("/api/contracts/" + self.state["contract_id"])
        assert current["archived_at_utc"] is None
        return {"ui_rejected_without_confirmation": True, "archived_at_utc": None}

    def archive(self):
        # No deletion/ID selection supplied by callers; only the captured new contract is eligible.
        current = self.get("/api/contracts/" + self.state["contract_id"])
        assert current["ownership_kind"] == "user" and current["review_count"] == 2
        assert {r["review_id"] for r in current["reviews"]} == set(self.state["review_ids"])
        self.page.locator("#library-delete-confirm input[type=checkbox]").check()
        self.page.locator("#library-delete").click()
        self.wait_text("#library-operation", "原始输入和审查文件保持不变")
        assert self.get("/api/contracts")["items"] == []
        after = self.get("/api/contracts/" + self.state["contract_id"], expected=404)
        return {"soft_archived_contract_id": self.state["contract_id"], "visible_contracts_after": 0,
                "scoped_detail_http_status": 404, "files_deleted_by_test": False,
                "ui_result": self.page.locator("#library-operation").inner_text()}

    def run(self):
        plan = [
            ("ready-anonymous", "读取同源就绪状态与新匿名范围", "ready且新匿名库为空", self.initial, True),
            ("anonymous-txt", "UI匿名上传现有TXT", "仅新增第1条真实规则审查", lambda: self.upload(0), True),
            ("register", "UI注册唯一W5验收账户", "注册成功但不自动认领", self.register, True),
            ("explicit-claim", "勾选后UI显式认领本匿名合同", "只认领本轮1合同1审查", self.claim, True),
            ("logout", "UI退出登录", "回到匿名且看不到已认领合同", self.logout, True),
            ("wrong-password", "UI输入随机错误密码", "401且保持匿名", lambda: self.login_action(False), False),
            ("login", "UI登录本轮账户", "恢复同一个user身份", lambda: self.login_action(True), True),
            ("grouped-docx", "UI把现有DOCX归入本轮合同", "第2次也是最后一次审查，同组不同输入", lambda: self.upload(1), True),
            ("library-filters-detail", "UI标题/类型/日期筛选并查看详情", "真实正负筛选及本轮最新审查", self.library_filters, False),
            ("export-unconfirmed", "UI未勾确认导出", "明确拒绝且不提供下载", self.export_unconfirmed, False),
            ("export-confirmed", "UI勾确认并实际下载", "当前合同两条审查，记录真实文件SHA256", self.export_confirmed, False),
            ("version-comparison", "UI选择两个真实历史review并比较", "删除1/修改12/笼统差异0", self.version_compare, False),
            ("obligations-unknown", "UI核对空日期、抽取与空窗口手动检查", "无默认日期、不制造生产事项", self.obligations, False),
            ("delete-unconfirmed", "UI未勾确认删除", "拒绝且本轮合同仍未归档", self.delete_unconfirmed, True),
            ("soft-archive", "UI确认仅软归档本轮合同", "归档1合同，原始/审查文件保留", self.archive, True),
        ]
        try:
            for key, action, expected, function, critical in plan:
                self.step(key, action, expected, function, critical=critical)
        except StopFlow:
            pass
        completed = {step["id"] for step in self.steps}
        self.steps.extend({"id": key, "action": action, "expected": expected, "status": "未执行",
                           "actual": "关键前置失败，未继续产生新写入"}
                          for key, action, expected, _, _ in plan if key not in completed)


def main():
    global RESULT, IMAGES, TEMP
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-authorized", action="store_true", help="Run only after parent confirms ready service and bounded authorization")
    parser.add_argument("--label", help="Authorized continuation label; prior failed evidence is never overwritten")
    args = parser.parse_args()
    if not args.run_authorized:
        parser.error("Use --run-authorized only after the parent confirms ready service; no server startup here")
    if args.label:
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", args.label) or len(args.label) > 40:
            parser.error("Label must be lowercase ASCII letters/digits/hyphens, at most 40 characters")
        RESULT = EVIDENCE / ("interaction_check_20261029_" + args.label + ".json")
        IMAGES = IMAGES / args.label
        TEMP = ROOT / (".runtime/w5-browser-20261029-" + args.label)
    if RESULT.exists() or IMAGES.exists() or TEMP.exists():
        raise SystemExit("Existing W5 interaction evidence/runtime retained; inspect partial run before any authorized continuation")
    executable = next((p for p in (Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
                                  Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")) if p.is_file()), None)
    if executable is None:
        raise SystemExit("Existing Chrome/Edge not found; no browser installation attempted")
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        os.environ.pop(name, None)
    os.environ.update(NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")
    IMAGES.mkdir(parents=True)
    TEMP.mkdir(parents=True)
    os.environ.update(TEMP=str(TEMP), TMP=str(TEMP))
    from playwright.sync_api import sync_playwright
    acceptance = None
    fatal = None
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=str(executable), headless=True,
            args=["--disable-background-networking", "--no-first-run", "--disable-sync"])
        context = browser.new_context(viewport={"width": 1440, "height": 1100}, locale="zh-CN",
                                      accept_downloads=True, service_workers="block")
        page = context.new_page()
        acceptance = Acceptance(page, context)
        def route(request_route):
            request = request_route.request
            parts = urlsplit(request.url)
            if parts.scheme in ("data", "blob") or (parts.scheme, parts.netloc) == ("http", "127.0.0.1:17865"):
                request_route.continue_()
            else:
                acceptance.external.append({"origin": parts.scheme + "://" + parts.netloc,
                                            "path": parts.path, "method": request.method, "blocked": True})
                request_route.abort()
        context.route("**/*", route)
        page.on("pageerror", lambda error: acceptance.page_errors.append(acceptance.safe_error(error)))
        try:
            acceptance.run()
        except BaseException as error:
            fatal = acceptance.safe_error(error)
        finally:
            report = {"script_version": "w5-interactions-v1", "script_sha256": digest(Path(__file__).read_bytes()),
                      "evidence_label": args.label or "initial",
                      "captured_at_utc": datetime.now(timezone.utc).isoformat(), "base_url": BASE,
                      "browser_executable": str(executable), "headless": True,
                      "acceptance_login": acceptance.login, "user_id": acceptance.state["user_id"],
                      "contract_id": acceptance.state["contract_id"], "review_ids": acceptance.state["review_ids"],
                      "upload_attempts": acceptance.upload_attempts, "register_attempts": acceptance.register_attempts,
                      "steps": acceptance.steps, "status_counts": {status: sum(s["status"] == status for s in acceptance.steps)
                          for status in ("通过", "失败", "未执行", "未实现")},
                      "blocked_external_requests": acceptance.external, "page_errors": acceptance.page_errors,
                      "fatal": fatal, "password_or_cookie_or_storage_saved": False,
                      "api_verification": "same-origin GET only; business actions use real UI controls",
                      "scope": "one acceptance account; at most two new reviews in one new contract; archive only this contract",
                      "production_reminder_limit": "真实事项及日期事实待用户提供；仅检查无日期边界与空范围手动调度"}
            with RESULT.open("x", encoding="utf-8", newline="\n") as stream:
                json.dump(report, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
            context.close()
            browser.close()
    print(json.dumps({"evidence": RESULT.relative_to(ROOT).as_posix(), "status_counts": report["status_counts"],
                      "upload_attempts": report["upload_attempts"], "review_ids": report["review_ids"],
                      "contract_id": report["contract_id"], "fatal": report["fatal"]}, ensure_ascii=False))
    return 1 if fatal or report["status_counts"]["失败"] or report["status_counts"]["未执行"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
