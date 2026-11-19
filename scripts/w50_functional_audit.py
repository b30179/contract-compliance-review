"""Run the W50 local acceptance audit without changing product code or the original database."""
from __future__ import annotations

import argparse
from base64 import b64decode
from collections import Counter
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from inspect import getsource
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.w44_e2e_walkthrough import W44Walkthrough, shared
from scripts.w49_e2e_recheck import CHROME_FLAGS, digest, now, originals, protect, seal, stage, write_json

EVIDENCE = Path("docs/reports/evidence/W50")
PRIMARY = 3306
SHANGHAI = timezone(timedelta(hours=8))
SCHEMA_SQL = {
    "tables": "SELECT TABLE_NAME, ENGINE, TABLE_COLLATION FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s ORDER BY TABLE_NAME",
    "columns": """SELECT TABLE_NAME, ORDINAL_POSITION, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT, EXTRA
        FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=%s ORDER BY TABLE_NAME, ORDINAL_POSITION""",
    "constraints": """SELECT c.TABLE_NAME, c.CONSTRAINT_NAME, c.CONSTRAINT_TYPE, k.ORDINAL_POSITION,
        k.COLUMN_NAME, k.REFERENCED_TABLE_NAME, k.REFERENCED_COLUMN_NAME, r.UPDATE_RULE, r.DELETE_RULE
        FROM information_schema.TABLE_CONSTRAINTS c
        LEFT JOIN information_schema.KEY_COLUMN_USAGE k
          ON k.CONSTRAINT_SCHEMA=c.CONSTRAINT_SCHEMA AND k.TABLE_NAME=c.TABLE_NAME AND k.CONSTRAINT_NAME=c.CONSTRAINT_NAME
        LEFT JOIN information_schema.REFERENTIAL_CONSTRAINTS r
          ON r.CONSTRAINT_SCHEMA=c.CONSTRAINT_SCHEMA AND r.TABLE_NAME=c.TABLE_NAME AND r.CONSTRAINT_NAME=c.CONSTRAINT_NAME
        WHERE c.TABLE_SCHEMA=%s ORDER BY c.TABLE_NAME,c.CONSTRAINT_NAME,k.ORDINAL_POSITION""",
    "indexes": """SELECT TABLE_NAME, INDEX_NAME, NON_UNIQUE, SEQ_IN_INDEX, COLUMN_NAME, INDEX_TYPE
        FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=%s ORDER BY TABLE_NAME, INDEX_NAME, SEQ_IN_INDEX""",
}
REVIEW_TABLES = ("contracts", "reviews", "review_findings")
DIFF_PAGE = "/ui/06-version-diff/"
REPORT_PAGE = "/ui/05-report/"
COLLABORATION_PAGE = "/ui/04-collaboration/"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def growth(before, after, expected):
    observed = {table: after[table] - before[table] for table in expected}
    require(observed == expected, f"SQL row delta {observed!r} differs from expected {expected!r}")
    return observed


def scope_codes(observed):
    require(observed == {"owner": 200, "other_review": 404, "other_report": 404, "other_contract": 404},
            f"Unexpected isolation HTTP statuses: {observed!r}")
    return observed


def classify_direction(payload):
    provenance = payload["provenance"]
    return {"candidate_pairs": len(payload["items"]),
            "matched_pairs": sum(row.get("status") == "cached" and row.get("is_real_model_response") is True
                                 for row in provenance),
            "fallback_reasons": dict(Counter(row["reason"] for row in provenance if row.get("reason"))),
            "provider_response_calls": payload["provider_response_calls"],
            "external_requests": payload["external_requests"]}


def strict_loopback(url, origin):
    value = urlsplit(url)
    return value.scheme in {"about", "blob", "data", "file"} or (
        value.scheme == "http" and value.netloc == urlsplit(origin).netloc
    )


def fresh_config(db_port, app_port, password, jwt):
    require(1024 <= db_port <= 65535 and 1024 <= app_port <= 65535 and db_port not in {PRIMARY, app_port}
            and app_port != PRIMARY, "Fresh startup requires independent, non-primary ports")
    return {
        "CONTRACT_REVIEW_HOST": "127.0.0.1", "CONTRACT_REVIEW_PORT": str(app_port),
        "CONTRACT_REVIEW_DB_HOST": "127.0.0.1", "CONTRACT_REVIEW_DB_PORT": str(db_port),
        "CONTRACT_REVIEW_DB_USER": "root", "CONTRACT_REVIEW_DB_NAME": "contract_review",
        "CONTRACT_REVIEW_DB_PASSWORD": password, "CONTRACT_REVIEW_JWT_SECRET": jwt,
        "CONTRACT_REVIEW_LLM_ENABLED": "0", "CONTRACT_REVIEW_SMTP_ENABLED": "0",
        "CONTRACT_REVIEW_OCR_ENABLED": "0", "CONTRACT_REVIEW_VERIFY_NUMBERS": "0",
    }


def clean_owned(root, parent):
    """Detach Windows junctions before removing this run's own temporary root."""
    require(root == root.resolve() and root.parent == parent.resolve() and root.name.startswith("w50-audit-"),
            "Refuse cleanup outside this W50-owned directory")
    require(not (os.lstat(root).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT),
            "Refuse cleanup of a reparse root")
    for here, dirs, files in os.walk(root, topdown=True, followlinks=False):
        directory = Path(here).resolve()
        require(directory.is_relative_to(root), "Cleanup escaped task root")
        for name in dirs[:]:
            path = directory / name
            if os.lstat(path).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                os.rmdir(path)
                dirs.remove(name)
        for name in files:
            path = directory / name
            if os.lstat(path).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                path.unlink()

    def retry_readonly(remove, filename, error):
        path = Path(filename)
        attrs = os.lstat(path)
        if (not isinstance(error[1], PermissionError) or not path.resolve().is_relative_to(root)
                or not stat.S_ISREG(attrs.st_mode) or attrs.st_nlink != 1
                or not (attrs.st_file_attributes & stat.FILE_ATTRIBUTE_READONLY)):
            raise error[1]
        os.chmod(path, stat.S_IWRITE)
        remove(path)

    shutil.rmtree(root, onerror=retry_readonly)
    return not root.exists()


def browser_click(page, target):
    from playwright.sync_api import expect

    expect(target).to_be_visible(timeout=30000)
    expect(target).to_be_enabled(timeout=30000)
    point = target.evaluate("""el => {
        el.scrollIntoView({block:'center',inline:'center',behavior:'instant'});
        const rect=el.getBoundingClientRect();
        const x=(Math.max(0,rect.left)+Math.min(innerWidth,rect.right))/2;
        const y=(Math.max(0,rect.top)+Math.min(innerHeight,rect.bottom))/2;
        if (!el.contains(document.elementFromPoint(x,y))) throw Error('Covered UI control');
        return [x,y];
    }""")
    page.mouse.click(*point)


class Audit(W44Walkthrough):
    def __init__(self, base):
        super().__init__(base / "receipt", base / "owned-mysql")
        self.started = time.monotonic()
        self.base_run = base
        self.original = Path(os.environ["W40_ORIGINAL_ROOT"]).resolve()
        self.shots = self.output / "screenshots"
        self.shots.mkdir()
        self.external = []
        self.stopped = {}
        self.created_schema = False
        self.fresh_schema = False
        self.fresh_process = None
        self.state.update(paths={}, schema_review={}, fresh={}, scope="W50 owned MySQL, current-source audit and clean Git startup",
                          primary_listeners_before=self.listeners(PRIMARY), browser_external_attempts=self.external)
        self.state.pop("actual_model", None)

    def prepare(self):
        super().prepare()
        self.created_schema = True
        self.environment.update(CONTRACT_REVIEW_DIRECTION_MODEL="deepseek-flash",
                                CONTRACT_REVIEW_DIRECTION_MODEL_ALIAS="deepseek-flash",
                                PYTHONPATH=os.environ.get("PYTHONPATH", ""),
                                W50_PROJECT=str(ROOT),
                                W50_ORIGINAL=str(self.original), W50_AUDIT_LOG=os.environ["W50_AUDIT_LOG"],
                                HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1")

    def sql(self, statement, args=()):
        from pymysql.cursors import DictCursor

        self.mysql_listener()
        with self.connection() as connection:
            self.identity(connection)
            with connection.cursor(DictCursor) as cursor:
                cursor.execute(statement, args)
                return json.loads(json.dumps(cursor.fetchall(), ensure_ascii=False, default=str))

    def count_tables(self):
        tables = self.sql(SCHEMA_SQL["tables"], (self.db_name,))
        result = {}
        for table in tables:
            name = table["TABLE_NAME"]
            require(re.fullmatch(r"[a-z_]+", name), "Unexpected identifier in owned information_schema")
            result[name] = self.sql(f"SELECT COUNT(*) AS n FROM {self.db_name}.{name}")[0]["n"]
        return result
    def exercise(self):
        from playwright.sync_api import expect, sync_playwright

        require(not self.listeners(9), "The Chrome blocking proxy requires unoccupied port 9")
        self.due = (datetime.now(SHANGHAI).date() + timedelta(days=20)).isoformat()
        versions = []
        for version, price in ((1, "1000"), (2, "1200")):
            path = self.base_run / f"w50-v{version}.txt"
            content = (
                "W50验收采购合同\n采购人：采购测试甲方。供货方：供货测试乙方。\n"
                f"第一条 采购与价款\n采购合同价款为人民币{price}元，按验收单付款。\n"
                f"第二条 履约期限\n合同到期日：{self.due}。乙方在约定期限内交付采购设备。\n"
            )
            if version == 2:
                content += "第三条 争议解决\n双方对履约争议协商解决。\n"
            path.write_text(content, encoding="utf-8")
            versions.append(path)
        self.version_one = self.version_two = self.contract = self.user_a = self.result = None
        self.state["inputs"] = {
            "scope": "clearly marked disposable audit fixtures, with due date anchored to this run",
            "files": [{"file": f.name, "sha256": digest(f), "bytes": f.stat().st_size} for f in versions],
            "due_date": self.due,
        }

        with sync_playwright() as engine, closing(engine.chromium.launch(
            executable_path=str(shared.CHROME), headless=True, args=CHROME_FLAGS,
        )) as browser:
            self.state["chrome_version"] = browser.version
            options = dict(viewport={"width": 1440, "height": 970}, accept_downloads=True,
                           locale="zh-CN", service_workers="block", reduced_motion="reduce")
            with closing(browser.new_context(**options)) as a, closing(browser.new_context(**options)) as b:
                self.routes(a)
                self.routes(b)
                page = a.new_page()
                peer = b.new_page()
                with self.path("W50-S1") as row:
                    row["steps"] = ["页面注册", "原生文件控件上传 v1", "核对资料库", "下载两种报告并断网打开"]
                    actor = self.account(page, self.login, self.login_password)
                    require(actor["kind"] == "user", "Account registration did not authenticate the first user")
                    self.user_a = actor["id"]
                    self.version_one = self.upload_ui(page, versions[0], row)
                    saved = self.review_row(self.version_one)
                    self.contract = saved["contract_id"]
                    require(saved["owner_kind"] == "user" and saved["owner_id"] == self.user_a and
                            saved["input_sha256"] == digest(versions[0]), "Review and persisted owner/input do not match")
                    self.result = self.json(a, "GET", "/api/review/" + self.version_one)
                    rule = self.result["rule_result"]
                    findings = rule["compliance_result"]["findings"]
                    require(findings, "The real rule review returned zero findings to check")
                    require(self.result["llm_result"]["attempted_calls"] == 0, "Offline rule review unexpectedly tried a model")
                    row["checks"].update(record=saved, findings=len(findings), scenario=rule.get("scenario"),
                                         scenario_method=rule.get("scenario_method"), type=rule.get("type"),
                                         type_method=rule.get("type_method"))
                    self.goto(page, "/ui/08-auth-library/")
                    displayed = page.locator(f"#library-rows a[href$='?review_id={self.version_one}']")
                    self.capture(page, row, displayed, "报告", "s1-03-library")
                    row["checks"]["exports"] = self.download_reports(browser, page, row, self.version_one)
                    growth(row["before"], self.count_tables(),
                           {"users": 1, "contracts": 1, "reviews": 1, "review_findings": len(findings)})

                with self.path("W50-S2") as row:
                    row["steps"] = ["从正常上传接口把 v2 保存为同一合同新版本", "点击比较", "刷新重开并点击重算",
                                    "核对两次比较、调换左右与 MySQL 表"]
                    require(self.contract and self.version_one, "S1 did not produce an owned v1 needed for comparison")
                    second = self.upload_version(page, versions[1], self.contract)
                    self.version_two = second["review_id"]
                    versions_in_db = [self.review_row(identity) for identity in (self.version_one, self.version_two)]
                    require([entry["review_sequence"] for entry in versions_in_db] == [1, 2]
                            and all(entry["contract_id"] == self.contract for entry in versions_in_db)
                            and versions_in_db[1]["input_sha256"] == digest(versions[1]),
                            "The two saved reviews do not belong to sequence 1 -> 2 in the same contract")
                    row["checks"]["saved_versions"] = versions_in_db
                    growth(row["before"], self.count_tables(), {
                        "contracts": 0, "reviews": 1, "review_findings": len(second["rule_result"]["compliance_result"]["findings"])
                    })
                    before_compare = self.count_tables()
                    params = {"left_id": self.version_one, "right_id": self.version_two}
                    self.goto(page, DIFF_PAGE, **params)
                    page.wait_for_function("""() => ['diff-left-review','diff-right-review'].every(
                        id => document.querySelector('#'+id+' input')?.value)""", timeout=30000)
                    browser_click(page, page.locator("#diff-compare"))
                    counts = page.locator("#diff-result .od-diff-counts")
                    self.capture(page, row, counts, "修改", "s2-01-first-diff")
                    self.goto(page, DIFF_PAGE, **params)
                    self.capture(page, row, page.locator("#diff-result"), "等待双文本", "s2-02-reopened-empty")
                    page.wait_for_function("""() => ['diff-left-review','diff-right-review'].every(
                        id => document.querySelector('#'+id+' input')?.value)""", timeout=30000)
                    browser_click(page, page.locator("#diff-compare"))
                    self.capture(page, row, counts, "修改", "s2-03-recomputed")
                    forward = self.json(a, "POST", "/api/compare", data=params)
                    repeat = self.json(a, "POST", "/api/compare", data=params)
                    reverse = self.json(a, "POST", "/api/compare", data={"left_id": self.version_two, "right_id": self.version_one})
                    row["checks"].update(forward=forward["counts"], reverse=reverse["counts"],
                                         exact_recomputation=forward == repeat, auto_restored=False,
                                         db_before_compare=before_compare, db_after_compare=self.count_tables())
                    require(forward == repeat and forward["counts"]["modified"] > 0 and
                            forward["counts"]["added"] == reverse["counts"]["removed"] and
                            forward["counts"]["removed"] == reverse["counts"]["added"],
                            "Expected a stable directional clause comparison")
                    require(before_compare != row["checks"]["db_after_compare"],
                            "版本原件都在库中，差异结果没有落库；重开先显示「等待双文本」，再次计算内容一致。")

                with self.path("W50-S3") as row:
                    row["steps"] = ["查看履约页", "读取真实正文日期候选", "用正常接口确认并保存",
                                    "手动检查窗口两次", "重复提交同一事项"]
                    require(self.contract is not None, "S1 did not produce an owned contract needed for due dates")
                    self.goto(page, "/ui/09-obligation/")
                    self.capture(page, row, page.get_by_role("heading", name="站内通知"), "站内通知", "s3-01-before")
                    route = "/api/contracts/" + self.contract + "/due-date"
                    candidate = self.json(a, "GET", route)
                    growth(row["before"], self.count_tables(), {"obligations": 0, "notifications": 0})
                    require(candidate["status"] == "extracted" and candidate["due_date"] == self.due
                            and candidate["confirmation_required"] and not candidate["persisted"],
                            f"Date extraction result: {candidate!r}")
                    evidence = candidate["candidates"][0]["evidence"]
                    submission = {"contract_id": self.contract, "description": "W50验收交付设备",
                                  "due_date": candidate["due_date"], "source_note": evidence}
                    save = self.json(a, "POST", "/api/obligations", data=submission)
                    first_check = self.json(a, "POST", "/api/reminders/run")
                    after_first = self.count_tables()
                    repeat_check = self.json(a, "POST", "/api/reminders/run")
                    after_repeat = self.count_tables()
                    growth(after_first, after_repeat, {"notifications": 0, "obligations": 0})
                    actual = self.sql(f"SELECT id,due_date,source_note,status,revision FROM {self.db_name}.obligations WHERE id=%s",
                                      (save["id"],))[0]
                    notices = self.sql(f"""SELECT id,obligation_id,revision,threshold,channel,status
                          FROM {self.db_name}.notifications WHERE obligation_id=%s""", (save["id"],))
                    require(len(notices) == 1 and notices[0]["threshold"] == 30 and actual["due_date"] == self.due
                            and actual["source_note"] == evidence, "Date, evidence or notification window mismatched")
                    self.goto(page, "/ui/09-obligation/")
                    self.capture(page, row, page.locator("#obligation-notifications"), "W50验收交付设备", "s3-02-notification")
                    duplicate = self.json(a, "POST", "/api/obligations", data=submission)
                    row["checks"].update(candidate=candidate, obligation=actual, notices=notices, first_run=first_check,
                                         repeat_run=repeat_check, after_first_run=after_first, after_repeat_run=after_repeat,
                                         identical_save_id=duplicate["id"], manual_repeat_same_id=save["id"] == duplicate["id"])
                    growth(row["before"], after_first, {"obligations": 1, "notifications": 1})
                    require(duplicate["id"] == save["id"],
                            "同一事项的第二次人工保存生成另一条 obligations 记录。重复执行提醒本身未重复生成通知。")

                with self.path("W50-S4") as row:
                    row["steps"] = ["检查真实 finding 输出", "打开实际人工复核页", "核对审查写入入口与数据库结构"]
                    require(self.version_one, "S1 did not provide a review finding needed by S4")
                    self.goto(page, REPORT_PAGE, review_id=self.version_one)
                    expect(page.locator("#workspace-report-summary")).to_contain_text(self.version_one, timeout=45000)
                    browser_click(page, page.get_by_role("tab", name="技术详情", exact=True))
                    self.capture(page, row, page.locator("#workspace-report-raw"), "复核意见", "s4-01-finding")
                    findings = self.sql(f"""SELECT id,review_id,clause_index,origin,risk_level
                                      FROM {self.db_name}.review_findings WHERE review_id=%s ORDER BY id""",
                                        (self.version_one,))
                    self.goto(page, "/ui/10-human-review/")
                    edit = page.locator("#human-review-edit")
                    expect(edit).to_be_visible(timeout=45000)
                    self.capture(page, row, page.get_by_role("heading", name="提交本人判定"),
                                 "提交本人判定", "s4-02-version-review")
                    columns = self.sql(SCHEMA_SQL["columns"], (self.db_name,))
                    row["checks"].update(selected_finding=findings[0], review_finding_columns=[
                        item["COLUMN_NAME"] for item in columns if item["TABLE_NAME"] == "review_findings"],
                        user_surface="版本评测编辑 ID", live_finding_submit=False)
                    require(False, "产品人工复核入口接受版本评测编辑 ID。审查 finding 没有可提交、持久化并读取的人工复核状态。")

                with self.path("W50-S5") as row:
                    row["steps"] = ["原账号查看本次多 Agent 协作", "第二账号审查相同文件",
                                    "对照两个资料库、认证状态与通知作用域"]
                    require(self.version_one and self.contract and self.user_a, "S1 did not create an owner to test")
                    self.goto(page, COLLABORATION_PAGE, review_id=self.version_one)
                    self.capture(page, row, page.locator("#collaboration-current-input"), self.version_one, "s5-01-owner")
                    other_name = "w50-peer-" + uuid4().hex[:12] + "@example.invalid"
                    other_password = uuid4().hex + "Aa!9"
                    self.private.append(other_password)
                    who = self.account(peer, other_name, other_password)
                    require(who["kind"] == "user" and who["id"] != self.user_a, "A separate owner account was not established")
                    second = self.upload_version(peer, versions[0], "")
                    their_id = second["review_id"]
                    their = self.review_row(their_id)
                    require(their["owner_id"] == who["id"] and their["input_sha256"] == digest(versions[0])
                            and their["contract_id"] != self.contract, "Identical input was not separately assigned to peer")
                    self.goto(peer, COLLABORATION_PAGE, review_id=their_id)
                    self.capture(peer, row, peer.locator("#collaboration-current-input"), their_id, "s5-02-peer")
                    def status(ctx, path):
                        return ctx.request.get(self.origin + path, timeout=30000).status

                    checked = scope_codes({
                        "owner": status(a, f"/api/review/{self.version_one}"),
                        "other_review": status(b, f"/api/review/{self.version_one}"),
                        "other_report": status(b, f"/api/review/{self.version_one}/report.html"),
                        "other_contract": status(b, f"/api/contracts/{self.contract}"),
                    })
                    owners = self.sql(f"""SELECT u.id AS user_id, s.credentials_version
                         FROM {self.db_name}.users u JOIN {self.db_name}.auth_user_state s ON u.id=s.user_id ORDER BY u.id""")
                    notice_counts = [len(self.json(context, "GET", "/api/obligations")["notifications"]) for context in (a, b)]
                    require({item["user_id"] for item in owners} == {self.user_a, who["id"]} and notice_counts[1] == 0,
                            "Two logged-in sessions did not have independent auth state / notices")
                    row["checks"].update(owner_http=checked, independent_auth_rows=owners,
                                         notification_count_a=notice_counts[0], notification_count_b=notice_counts[1],
                                         same_input_owner_reviews=[self.review_row(self.version_one), their])
                    growth(row["before"], self.count_tables(), {"users": 1, "auth_user_state": 1,
                                                                 "contracts": 1, "reviews": 1})

                if self.version_one:
                    with self.step("只读方向回放与统计", ["GET actual direction and analytics in owner browser"]):
                        direction = self.json(a, "GET", f"/api/review/{self.version_one}/direction")
                        self.state["direction"] = classify_direction(direction)
                        require(self.state["direction"]["provider_response_calls"] == 0, "Unexpected model call")
                        report = self.json(a, "GET", f"/api/review/{self.version_one}")
                        compliance = report["rule_result"]["compliance_result"]
                        self.state["risk_snapshot"] = {key: compliance.get(key) for key in ("risk_score", "risk_score_state", "summary")}
                        self.state["risk_snapshot"]["finding_levels"] = dict(Counter(
                            item["risk_level"] for item in compliance["findings"]))
                        analytics = self.json(a, "GET", "/api/analytics")
                        self.state["analytics"] = {key: value for key, value in analytics.items() if key not in ("items", "records")}
                        self.goto(page, "/ui/07-analytics/")
                        self.state["analytics_page"] = {"screenshots": []}
                        self.capture(page, self.state["analytics_page"], page.locator("#analytics-chart-1"),
                                     "每日返回审查结果的合同数", "analytics")


    @contextmanager
    def path(self, key):
        row = {"status": "running", "started_at": now(), "before": self.count_tables(), "after": None,
               "screenshots": [], "steps": [], "checks": {}}
        self.state["paths"][key] = row
        print(key, flush=True)
        try:
            yield row
        except Exception as error:
            row.update(status="failed", error={"type": type(error).__name__, "message": self.safe(str(error))})
        else:
            row["status"] = "pass"
        finally:
            row["after"] = self.count_tables()
            row["table_delta"] = {name: row["after"][name] - count for name, count in row["before"].items()}
            row["completed_at"] = now()
            self.save()

    def capture(self, page, row, proof, text, label):
        from playwright.sync_api import expect

        expect(proof).to_contain_text(text, timeout=45000)
        expect(proof).to_be_visible(timeout=45000)
        proof.evaluate("(el) => el.scrollIntoView({block:'center',behavior:'instant'})")
        name = label + ".png"
        path = self.shots / name
        with closing_cdp(page) as session:
            result = session.send("Page.captureScreenshot", {"format": "png", "fromSurface": True})
        path.write_bytes(b64decode(result["data"], validate=True))
        row["screenshots"].append({"path": "screenshots/" + name, "url": page.url, "visible": text,
                                    "sha256": digest(path), "bytes": path.stat().st_size})

    def goto(self, page, path, **params):
        require(path.startswith("/") and not path.startswith("//"), "Only owned local page paths are accepted")
        page.goto(self.origin + path + ("?" + urlencode(params) if params else ""),
                  wait_until="domcontentloaded", timeout=45000)

    def routes(self, context, *, origin=None):
        target = origin or self.origin

        def restrict(route):
            if strict_loopback(route.request.url, target):
                route.continue_()
                return
            address = urlsplit(route.request.url)
            self.external.append({"scheme": address.scheme, "host": address.hostname})
            route.abort()

        context.route("**/*", restrict)

    def json(self, context, method, path, *, status=200, **kwargs):
        require(path.startswith("/api/") and not urlsplit(path).netloc, "Use normal endpoints in the owned app")
        response = context.request.fetch(self.origin + path, method=method, timeout=120000, **kwargs)
        require(response.status == status, self.safe(f"{method} {path} returned HTTP {response.status}: {response.text()[:1600]}"))
        return response.json()

    def account(self, page, actor, password, action="register"):
        from playwright.sync_api import expect

        self.goto(page, "/account")
        form = page.locator(f"#account-controls form[action='/api/auth/{action}']")
        form.locator("input[name=login]").fill(actor)
        form.locator("input[name=password]").fill(password)
        label = {"register": "注册", "login": "登录"}[action]
        browser_click(page, form.get_by_role("button", name=label, exact=True))
        expect(page.locator("[data-identity-name]")).to_have_text(actor, timeout=45000)
        return self.json(page.context, "GET", "/api/auth/me")

    def upload_ui(self, page, file, row):
        from playwright.sync_api import expect

        self.goto(page, "/ui/02-upload/")
        picker = page.locator("#workspace-contract-file")
        picker.locator("input[type=file]").set_input_files(str(file))
        proof = picker.get_by_text(file.name, exact=False).first
        self.capture(page, row, proof, file.name, "s1-01-upload")
        browser_click(page, page.locator("#workspace-review-submit"))
        output = page.locator("#workspace-review-result")
        link = output.get_by_role("link", name="查看本次合规报告", exact=True)
        expect(link).to_be_visible(timeout=180000)
        review = parse_qs(urlsplit(link.get_attribute("href")).query)["review_id"][0]
        self.capture(page, row, output, "本次审查已返回", "s1-02-result")
        return review

    def upload_version(self, page, file, contract):
        from playwright.sync_api import APIRequestContext

        request: APIRequestContext = page.context.request
        response = request.post(self.origin+"/api/review", timeout=180000, multipart={
            "mode": "rule_based", "contract_id": contract,
            "file": {"name": file.name, "mimeType": "text/plain", "buffer": file.read_bytes()},
        })
        require(response.status == 200 and response.headers.get("x-persisted") == "true",
                self.safe(f"Upload to /api/review returned HTTP {response.status}: {response.text()[:1200]}"))
        return response.json()

    def review_row(self, review_id):
        return self.sql(f"""SELECT r.id, r.contract_id, r.review_sequence, r.input_sha256,
            c.owner_kind,c.owner_id,c.title,r.status
            FROM {self.db_name}.reviews r JOIN {self.db_name}.contracts c ON c.id=r.contract_id WHERE r.id=%s""",
            (review_id,))[0]

    def offline(self, browser, row, markdown, html):
        from playwright.sync_api import expect

        offline = {"navigator_onLine": None, "console_errors": [], "markdown_utf8_readable": False}
        require("审查报告" in markdown.read_text(encoding="utf-8") and markdown.stat().st_size > 0,
                "The actual Markdown export cannot be reopened as UTF-8")
        offline["markdown_utf8_readable"] = True
        with closing(browser.new_context(offline=True, service_workers="block", viewport={"width": 1440, "height": 970})) as ctx:
            self.routes(ctx, origin="http://127.0.0.1:0")
            viewer = ctx.new_page()
            viewer.on("pageerror", lambda error: offline["console_errors"].append(self.safe(str(error))))
            viewer.on("console", lambda message: offline["console_errors"].append(self.safe(message.text))
                      if message.type == "error" else None)
            viewer.goto(html.as_uri(), wait_until="load", timeout=30000)
            offline["navigator_onLine"] = viewer.evaluate("navigator.onLine")
            expect(viewer.locator("h1")).to_contain_text("报告")
            self.capture(viewer, row, viewer.locator("h1"), "报告", "s1-05-offline")
        require(offline["navigator_onLine"] is False and not offline["console_errors"], "The real HTML offline check failed")
        return offline

    def download_reports(self, browser, page, row, review_id):
        from playwright.sync_api import expect

        self.goto(page, REPORT_PAGE, review_id=review_id)
        summary = page.locator("#workspace-report-summary")
        expect(summary).to_contain_text(review_id, timeout=45000)
        self.capture(page, row, summary, "结果标识", "s1-04-report")
        condition = page.locator("#report-export-confirm input")
        browser_click(page, condition)
        expect(condition).to_be_checked()
        browser_click(page, page.locator("#report-export"))
        exports = self.output / "exports"
        exports.mkdir()
        result = []
        for label, ext in (("下载真实 Markdown 报告", "md"), ("下载离线 HTML 报告", "html")):
            link = page.get_by_role("link", name=label, exact=True)
            with page.expect_download(timeout=30000) as event:
                browser_click(page, link)
            path = exports / f"review.{ext}"
            event.value.save_as(str(path))
            result.append({"path": "exports/" + path.name, "sha256": digest(path), "bytes": path.stat().st_size})
        self.state["offline"] = self.offline(browser, row, exports / "review.md", exports / "review.html")
        return result

    def isolated_orm(self):
        from sqlalchemy import URL
        from src.persistence import Database

        self.mysql_listener()
        with self.connection() as connection:
            self.identity(connection)
        return Database.for_mysql_isolated(URL.create(
            "mysql+pymysql", username="root", password=self.db_password, database=self.db_name,
            host="127.0.0.1", port=self.db_port,
        ))

    def schema(self):
        print("schema review", flush=True)
        report = self.state["schema_review"]
        report["schema"], report["mysql_version"] = self.db_name, self.state["mysql_version"]
        report["information_schema"] = {label: {"sql": statement, "params": [self.db_name],
                                                "rows": self.sql(statement, (self.db_name,))}
                                        for label, statement in SCHEMA_SQL.items()}
        report["business_table_counts"] = self.count_tables()
        due_query = (f"EXPLAIN SELECT id FROM {self.db_name}.obligations "
                     "WHERE status=%s AND due_date BETWEEN %s AND %s")
        dates = datetime.now(SHANGHAI).date()
        date_parameters = ["open", dates.isoformat(), (dates+timedelta(days=90)).isoformat()]
        report["due_date_query"] = {"sql": due_query, "params": date_parameters,
                                    "plan": self.sql(due_query, date_parameters)}
        report["owner_query"] = {"sql": f"EXPLAIN SELECT id FROM {self.db_name}.contracts WHERE owner_kind=%s AND owner_id=%s",
                                 "params": ["user", self.user_a]}
        report["owner_query"]["plan"] = self.sql(report["owner_query"]["sql"], report["owner_query"]["params"])
        database = self.isolated_orm()
        try:
            from src.auth.security import migrate_auth_v2
            migration_sql = f"SELECT version,checksum FROM {self.db_name}.schema_migrations ORDER BY version"
            report["migration"] = {
                "sql": migration_sql, "before": self.sql(migration_sql),
                "business_reapply": database.migrate(), "auth_reapply": migrate_auth_v2(database),
                "after": self.sql(migration_sql),
            }
            for name, probe in (("atomicity", lambda: self.atomicity(database)),
                                ("multiprocess", self.parallel_write), ("sensitive_fields", self.sensitive_fields)):
                try:
                    report[name] = probe()
                except Exception as error:
                    report[name] = {"status": "failed", "error": {"type": type(error).__name__, "message": self.safe(str(error))}}
        finally:
            database.dispose()
            self.save()

    def atomicity(self, database):
        from copy import deepcopy
        from sqlalchemy import event
        from src.persistence.repository import Principal, Repository

        require(self.result and self.user_a, "No actual persisted S1 fixture is available to exercise rollback")
        before = self.count_tables()
        result = deepcopy(self.result)
        result["review_id"] = str(uuid4())
        result["input_sha256"] = sha256((self.base_run.name + " W50 rollback control").encode()).hexdigest()

        class AuditRollback(RuntimeError):
            pass

        queries = []

        def fail_at_finding(_connection, _cursor, sql, _params, _ctx, _many):
            statement = sql.lstrip().upper()
            for name in REVIEW_TABLES:
                if statement.startswith("INSERT INTO " + name.upper()):
                    queries.append(name)
                    if name == "review_findings":
                        raise AuditRollback("W50 controlled failure immediately before first findings write")

        failure = None
        event.listen(database.engine, "before_cursor_execute", fail_at_finding)
        try:
            Repository(database).save_review(result, Principal("user", self.user_a))
        except AuditRollback as error:
            failure = str(error)
        finally:
            event.remove(database.engine, "before_cursor_execute", fail_at_finding)
        after = self.count_tables()
        growth(before, after, {table: 0 for table in REVIEW_TABLES})
        require(queries == list(REVIEW_TABLES) and failure and not self.sql(
            f"SELECT id FROM {self.db_name}.reviews WHERE id=%s", (result["review_id"],)),
            "Injected write failed to reach the intended transaction stage")
        return {"status": "pass", "before": before, "after": after, "observed_writes": queries,
                "error": failure, "review_absent": True,
                "scope": "database transaction only; file archive is outside this transaction"}

    def parallel_write(self):
        require(self.result and self.contract and self.user_a, "No saved contract is available for multiprocess writes")
        task = self.base_run / "parallel"
        task.mkdir()
        write_json(task / "input.json", {"review": self.result, "owner": self.user_a, "contract": self.contract})
        before = self.count_tables()
        workers = []
        try:
            for idx in (0, 1):
                with (task / f"worker-{idx}.log").open("xb") as log:
                    worker = subprocess.Popen([sys.executable, "-B", __file__, "--parallel-worker", str(idx),
                                               "--task", str(task)], cwd=ROOT, env=self.environment,
                                              stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
                workers.append(worker)
            deadline = time.monotonic() + 45
            while not all((task / f"ready-{i}").is_file() for i in (0, 1)):
                require(time.monotonic() < deadline and all(w.poll() is None for w in workers), "Writer rendezvous failed")
                time.sleep(.1)
            (task / "go").touch()
            for worker in workers:
                worker.wait(timeout=45)
        finally:
            for worker in workers:
                if worker.poll() is None:
                    worker.terminate()
                    worker.wait(timeout=15)
        outcomes = [json.loads((task / f"out-{idx}.json").read_bytes()) for idx in (0, 1)]
        after = self.count_tables()
        saved = sum(row["status"] == "pass" for row in outcomes)
        growth(before, after, {"reviews": saved, "contracts": 0})
        require(len({row["pid"] for row in outcomes}) == 2, "Not distinct concurrent processes")
        require(len({row["review_sequence"] for row in outcomes if row["status"] == "pass"}) == saved,
                "Duplicate sequence accepted")
        return {"status": "pass" if saved == 2 else "failed", "before": before, "after": after,
                "outcomes": outcomes, "same_contract": True, "mode": "two real processes; no forced SQL lock order"}

    def sensitive_fields(self):
        from src.auth.service import verify_password

        users = self.sql(f"SELECT password_hash FROM {self.db_name}.users")
        tokens = self.sql(f"SELECT token_hash FROM {self.db_name}.auth_tokens")
        texts = self.sql(f"""SELECT JSON_UNQUOTE(JSON_EXTRACT(result_json, '$.rule_result.text')) AS body
                            FROM {self.db_name}.reviews WHERE id=%s""", (self.version_one,))
        return {
            "password_rows": len(users),
            "password_accepts_actual_test_secret_only_via_hash": any(
                row["password_hash"] != self.login_password and verify_password(self.login_password, row["password_hash"])
                for row in users),
            "password_schemes": sorted({row["password_hash"].split("$", 1)[0] for row in users}),
            "opaque_hashed_token_rows": sum(re.fullmatch(r"[0-9a-f]{64}", row["token_hash"]) is not None for row in tokens),
            "token_rows": len(tokens), "contract_original_readable_in_sql": bool(texts and "W50验收采购合同" in texts[0]["body"]),
            "storage_encryption": "not asserted; JSON and finding text are directly readable to authorized SQL roles",
        }

    def business(self):
        cases = self.state["paths"]
        self.state["business_observations"] = {
            "s1": cases.get("W50-S1", {}).get("checks"), "s2": cases.get("W50-S2", {}).get("checks"),
            "s3": cases.get("W50-S3", {}).get("checks"), "s4": cases.get("W50-S4", {}).get("checks"),
            "s5": cases.get("W50-S5", {}).get("checks"), "direction": self.state.get("direction"),
            "risk_snapshot": self.state.get("risk_snapshot"),
        }
        self.save()

    def fresh(self, wait_seconds):
        import venv
        from playwright.sync_api import expect, sync_playwright
        from scripts.w33_runner import process_tree

        print("fresh startup via cmd /d /c start.bat", flush=True)
        self.stop_app()
        require(not self.listeners(self.app_port), "Earlier audit app failed to release the port")
        self.mysql_listener()
        clean = self.base_run / "fresh"
        clean.mkdir()
        report = self.state["fresh"]
        started = time.monotonic()
        report.update(status="running", command=["cmd.exe", "/d", "/c", "start.bat"], clean_copy=str(clean),
                      source_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.original, text=True).strip())
        archive = self.base_run / "fresh-source.tar"
        with archive.open("xb") as stream:
            subprocess.run(["git", "archive", "--format=tar", report["source_commit"]], cwd=self.original, stdout=stream, check=True)
        with tarfile.open(archive) as tree:
            for member in tree:
                require(not member.issym() and not member.islnk() and (clean/member.name).resolve().is_relative_to(clean),
                        "Unsafe path in owned Git archive")
                tree.extract(member, clean, filter="data")
        report["missing_on_clean_checkout"] = [name for name in (
            ".env", ".venv/Scripts/python.exe", "data/processed/laws.jsonl", "data/indexes/laws-chroma",
        ) if not (clean/name).exists()]
        require((clean/"env.example").is_file() and not (clean/".env").exists(), "Fresh copy contains unexpected configuration")
        laws = clean / "data/processed/laws.jsonl"
        laws.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.original/"data/processed/laws.jsonl", laws)
        index = clean/"data/indexes/laws-chroma"
        shutil.copytree(self.original/"data/indexes/laws-chroma", index)
        for manifest in index.glob("snapshot-*/manifest.json"):
            data = json.loads(manifest.read_bytes())
            data.update(index_directory=str(manifest.parent), laws_path=str(laws))
            manifest.write_text(json.dumps(data, ensure_ascii=False)+"\n", encoding="utf-8", newline="\n")

        venv.EnvBuilder(with_pip=False, system_site_packages=True).create(clean/".venv")
        available = self.original/".venv/Lib/site-packages"
        if available.is_dir():
            shutil.copytree(available, clean/".venv/Lib/site-packages", dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        config = fresh_config(self.db_port, self.app_port, self.db_password, self.private[1])
        (clean/".env").write_bytes("".join(f"{key}={value}\n" for key,value in config.items()).encode())
        report["env_keys"] = list(config)
        report["dependency_install"] = "none; a real fresh venv was created and machine-local packages were reused offline"
        report["ocr_enabled"] = False
        report["laws_sha256"] = digest(laws)
        report["launch_file_sha256"] = digest(clean/"start.bat")
        fresh_env = {key: value for key,value in self.environment.items() if not key.startswith("CONTRACT_REVIEW_")}
        fresh_env["CONDA_BAT"] = str(self.base_run/"no-conda-activation.bat")
        prelaunch = self.sql("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=%s", ("contract_review",))
        require(not prelaunch, "The exclusive fresh MySQL schema already exists")
        preflight = subprocess.run([os.environ.get("COMSPEC","cmd.exe"),"/d","/c","start.bat","--check"],
                                   cwd=clean, env=fresh_env, capture_output=True, timeout=120,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        report["check"] = {"exit_code": preflight.returncode,
                           "output": self.safe((preflight.stdout+preflight.stderr).decode("utf-8",errors="replace"))}
        self.save()
        log = self.base_run/"fresh-start-stdout.log"
        try:
            with log.open("xb") as stream:
                self.fresh_process = subprocess.Popen([os.environ.get("COMSPEC","cmd.exe"),"/d","/c","start.bat"],
                    cwd=clean, env=fresh_env, stdout=stream, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
            report["launcher_pid"] = self.fresh_process.pid
            deadline = time.monotonic()+wait_seconds
            health = None
            authenticated = False
            while self.fresh_process.poll() is None and time.monotonic()<deadline:
                try:
                    health = self.request_health()
                except OSError:
                    time.sleep(.4)
                    continue
                if health and health.get("database",{}).get("status")=="ready":
                    listeners = self.listeners(self.app_port)
                    owned_pids = {self.fresh_process.pid, *process_tree(self.fresh_process.pid)}
                    require(listeners and all(row["pid"] in owned_pids for row in listeners), "Fresh app listener is not owned")
                    report["health_at_first_open"] = health
                    report["listen"] = listeners
                    report["serve_seconds"] = round(time.monotonic()-started, 3)
                    with sync_playwright() as engine, closing(engine.chromium.launch(
                        executable_path=str(shared.CHROME), headless=True, args=CHROME_FLAGS,
                    )) as browser:
                        row = {"screenshots": []}
                        options = {"locale":"zh-CN","viewport":{"width":1440,"height":970},"service_workers":"block",
                                   "reduced_motion":"reduce"}
                        with closing(browser.new_context(**options)) as guest:
                            self.routes(guest)
                            page = guest.new_page()
                            self.goto(page,"/ui/01-dashboard/")
                            expect(page.locator("[data-identity-name]")).to_have_text("游客",timeout=45000)
                            guest_identity = self.json(guest,"GET","/api/auth/me")
                            self.capture(page,row,page.get_by_role("heading",name="合同合规审查工作台"),
                                         "合同合规审查工作台","fresh-home")
                            actor = "w50-fresh-"+uuid4().hex[:12]+"@example.invalid"
                            created = self.account(page,actor,self.login_password)
                        with closing(browser.new_context(**options)) as signed:
                            self.routes(signed)
                            page = signed.new_page()
                            logged = self.account(page,actor,self.login_password,"login")
                            self.goto(page,"/ui/01-dashboard/")
                            expect(page.locator("[data-identity-name]")).to_have_text(actor,timeout=45000)
                        require(guest_identity["kind"]=="anonymous" and created["kind"]==logged["kind"]=="user"
                                and created["id"]==logged["id"],"Both fresh access modes were not verified")
                        report.update(screenshots=row["screenshots"], guest_kind=guest_identity["kind"],
                                      registered_kind=created["kind"], logged_in_kind=logged["kind"])
                    authenticated = True
                    break
                time.sleep(.4)
            require(authenticated, "start.bat did not serve the fresh dashboard with a migrated database")
            while time.monotonic()<deadline and self.fresh_process.poll() is None:
                health = self.request_health()
                if health.get("status") in {"ready","failed"}:
                    break
                time.sleep(1)
            report["final_health"] = health
            report["index_status"] = health.get("status") if health else None
            report["as_of"] = health.get("as_of") if health else None
            report["fingerprint"] = health.get("fingerprint") if health else None
            report["build_mode"] = health.get("build_mode") if health else None
            report["migration_versions"] = self.sql("SELECT version FROM contract_review.schema_migrations ORDER BY version")
            require((health or {}).get("status")=="ready" and report["fingerprint"], "Standard startup index was not verified ready")
            report["status"] = "pass"
        except Exception as error:
            report.update(status="failed",error={"type":type(error).__name__,"message":self.safe(str(error))})
            raise
        finally:
            report["seconds"] = round(time.monotonic()-started,3)
            self.fresh_schema = bool(self.sql("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=%s",
                                              ("contract_review",)))
            self.stop_process(self.fresh_process,"fresh_app")
            if log.is_file():
                (self.output/"fresh_start.log").write_text(self.safe(log.read_text(encoding="utf-8",errors="replace")),
                                                          encoding="utf-8",newline="\n")
            self.save()


    def stop_process(self, process, label):
        if process is not None and process.poll() is None:
            # Use only the PID returned by launching this run's owned process tree.
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True,
                           timeout=15, creationflags=subprocess.CREATE_NO_WINDOW, check=False)
            process.wait(timeout=15)
        self.stopped[label] = process is None or process.poll() is not None

    def stop_app(self):
        if self.app is not None and self.app.poll() is None:
            (self.workspace / "server-stop.request").touch()
            try:
                self.app.wait(timeout=30)
            except subprocess.TimeoutExpired:
                pass
        self.stop_process(self.app, "audit_app")

    def full(self, fresh_timeout):
        try:
            for name, function in (("preflight", self.preflight), ("prepare", self.prepare), ("start", self.start),
                                   ("workflows", self.exercise), ("schema_review", self.schema),
                                   ("business", self.business), ("fresh_start", lambda: self.fresh(fresh_timeout))):
                try:
                    function()
                except Exception as error:
                    self.state["errors"].append({"step": name, "type": type(error).__name__, "message": self.safe(str(error))})
                    self.save()
                    if name in {"preflight", "prepare", "start"}:
                        break
        finally:
            pending = [self.stop_app, lambda: self.stop_process(self.fresh_process, "fresh_app"), self.teardown_schemas,
                       self.stop_mysql, lambda: self.stop_process(self.mysql, "mysql")]
            for action in pending:
                try:
                    action()
                except Exception as error:
                    self.state["errors"].append({"step": "cleanup", "type": type(error).__name__, "message": self.safe(str(error))})
            self.state.update(primary_listeners_after=self.listeners(PRIMARY), process_stopped=self.stopped,
                              cleanup_ports={"mysql": self.listeners(self.db_port), "app": self.listeners(self.app_port)},
                              elapsed_seconds=round(time.monotonic()-self.started, 3), dated_at=now())
            self.save()

    def teardown_schemas(self):
        if not self.created_schema:
            return
        require(re.fullmatch(r"contract_review_e2e_[a-f0-9]{16,32}", self.db_name) and self.db_port != PRIMARY,
                "Refuse removal outside the verified scratch instance")
        self.mysql_listener()
        names = [self.db_name]
        if self.fresh_schema:
            names.append("contract_review")
        dropped = {}
        with self.connection() as connection:
            self.identity(connection)
            with connection.cursor() as cursor:
                for name in names:
                    cursor.execute(f"DROP DATABASE {name}")
                    cursor.execute("SELECT COUNT(*) FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=%s", (name,))
                    dropped[name] = cursor.fetchone()[0] == 0
        self.state["schemas_absent"] = dropped
        require(all(dropped.values()), "One or more scratch schemas survived cleanup")


def parallel_worker(args):
    from sqlalchemy import URL
    from src.persistence import Database
    from src.persistence.repository import Principal, Repository

    task = args.task.resolve()
    require(task == ROOT.parent / "parallel" and args.parallel_worker in (0, 1), "Only this worker's task file is allowed")
    instance = int(os.environ["CONTRACT_REVIEW_DB_PORT"])
    require(instance != PRIMARY, "No primary port")
    schema = os.environ["CONTRACT_REVIEW_DB_NAME"]
    own_datadir = Path(os.environ["W44_OWNED_MYSQL_DATADIR"]).resolve()
    require(own_datadir.is_relative_to(ROOT.parent / "owned-mysql"), "Unverified MySQL data directory")
    target = Database.for_mysql_isolated(URL.create("mysql+pymysql", host="127.0.0.1", port=instance,
                                                  username="root", password=os.environ["CONTRACT_REVIEW_DB_PASSWORD"],
                                                  database=schema))
    payload = json.loads((task / "input.json").read_bytes())
    review = payload["review"]
    review["review_id"] = str(uuid4())
    pid = os.getpid()
    report = {"pid": pid, "review_id": review["review_id"], "status": "failed"}
    try:
        with target.engine.connect() as connection:
            path, port, name = connection.exec_driver_sql("SELECT @@datadir, @@port, DATABASE()").one()
        require(Path(path).resolve() == own_datadir and port == instance and name == schema,
                "Actual MySQL identity differs from owned instance")
        (task / f"ready-{args.parallel_worker}").touch()
        deadline = time.monotonic() + 30
        while not (task / "go").is_file():
            require(time.monotonic() < deadline, "Parent did not release writers")
            time.sleep(.025)
        report["write_started_at"] = now()
        stable = Repository(target).save_review(review, Principal("user", payload["owner"]), payload["contract"])
        report.update(status="pass", review_sequence=stable["review_sequence"])
    except Exception as error:
        report["error"] = {"type": type(error).__name__,
                           "message": str(error).replace(os.environ["CONTRACT_REVIEW_DB_PASSWORD"], "[REDACTED]")}
    finally:
        report["write_completed_at"] = now()
        target.dispose()
        write_json(task / f"out-{args.parallel_worker}.json", report)


@contextmanager
def closing_cdp(page):
    session = page.context.new_cdp_session(page)
    try:
        yield session
    finally:
        session.detach()


def sanitized_environment(base, original):
    allowed = {"PATH","SYSTEMROOT","WINDIR","TEMP","TMP","USERPROFILE","LOCALAPPDATA","APPDATA",
               "PROGRAMFILES","COMSPEC","PATHEXT","HOMEDRIVE","HOMEPATH"}
    env = {key:value for key,value in os.environ.items() if key.upper() in allowed}
    temp = base / "tmp"
    temp.mkdir()
    env.update(TEMP=str(temp),TMP=str(temp),PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1",
               W40_ORIGINAL_ROOT=str(original),W50_ORIGINAL=str(original),W50_AUDIT_LOG=str(base/"network.jsonl"),
               GRADIO_ANALYTICS_ENABLED="False",ANONYMIZED_TELEMETRY="False",HF_HUB_OFFLINE="1",
               TRANSFORMERS_OFFLINE="1",LANGSMITH_TRACING="false",LANGCHAIN_TRACING_V2="false")
    return env


def launch(args):
    output = args.output.resolve()
    parent = args.temp_root.resolve()
    require(not output.exists() and (not output.is_relative_to(ROOT) or output.is_relative_to(ROOT/EVIDENCE)),
            "Output must be a new W50 evidence directory")
    require(not parent.is_relative_to(ROOT), "Temporary root must be outside the working tree")
    output.parent.mkdir(parents=True,exist_ok=True)
    parent.mkdir(parents=True,exist_ok=True)
    base = Path(tempfile.mkdtemp(prefix="w50-audit-",dir=parent)).resolve()
    print(f"Owned run directory {base}",flush=True)
    identity = {"formal":originals(),"primary_listeners":Audit.listeners(PRIMARY)}
    report = None
    run_exit = None
    stopped = False
    try:
        project = base/"project"
        project.mkdir()
        head = stage(project)
        # Stage copies only help this audit. Both the expected and actual
        # mounted app read the product's normal relative cache path.
        local_guard = base/"guard"
        local_guard.mkdir()
        (local_guard/"sitecustomize.py").write_text(
            "from pathlib import Path\nimport json,os,sys\n"
            "ROOT=Path(os.environ['W50_PROJECT'])\nCACHE=Path('.runtime/direction-cache')\n"
            + getsource(protect) + "\n"
            "protect(Path(os.environ['W50_AUDIT_LOG']))\n",encoding="utf-8",newline="\n")
        env = sanitized_environment(base,ROOT)
        env.update(PYTHONPATH=str(local_guard),W50_PROJECT=str(project))
        # The startup subprocess imports the same guard from the staged
        # application source tree, which never points at the original repo.
        result = subprocess.run([sys.executable,"-B","scripts/w50_functional_audit.py","--worker",
                                 "--fresh-timeout",str(args.fresh_timeout)],
                                cwd=project,env=env,check=False)
        run_exit = result.returncode
        file = base/"receipt/checks.json"
        if file.is_file():
            report = json.loads(file.read_bytes())
            stopped = bool(report.get("process_stopped")) and all(report["process_stopped"].values()) and not any(
                report.get("cleanup_ports",{}).values())
            report["source_commit_with_opening_worktree"] = head
            network_log = base/"network.jsonl"
            report["python_blocked_network_attempts"] = network_log.read_text(encoding="utf-8").splitlines() if network_log.exists() else []
            report["external_requests"] = len(report["python_blocked_network_attempts"])+len(report["browser_external_attempts"])
            shutil.copytree(base/"receipt",output,ignore=shutil.ignore_patterns("checks.json","server_configuration.json","server_memory.json"))
        else:
            output.mkdir()
            report = {"errors":[{"step":"worker","message":"Worker did not produce evidence"}],"paths":{}}
    finally:
        if run_exit is None or stopped:
            cleaned = clean_owned(base,parent)
        else:
            cleaned = False
    after = {"formal":originals(),"primary_listeners":Audit.listeners(PRIMARY)}
    report["cleanup_temp"] = {"directory":str(base),"verified_absent":cleaned}
    report["wire_exit_code"] = run_exit
    report["formal_boundary"] = {"before":identity,"after":after,"untouched":identity==after,
                                  "index_tree_sha256":seal(identity["formal"]["index"]),
                                  "cache_tree_sha256":seal(identity["formal"]["cache"])}
    write_json(output/"workflows.json",report)
    write_json(output/"schema_review.json",report.get("schema_review",{}))
    print(json.dumps({"output":str(output),"paths":{key:value["status"] for key,value in report.get("paths",{}).items()},
                      "fresh":report.get("fresh",{}).get("status"),"cleanup":cleaned,"formal_unchanged":identity==after},
                     ensure_ascii=False),flush=True)
    return int(not stopped or not cleaned or identity != after or not report.get("paths"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=ROOT/EVIDENCE)
    parser.add_argument("--temp-root",type=Path,default=Path(tempfile.gettempdir()))
    parser.add_argument("--fresh-timeout",type=int,default=1050)
    parser.add_argument("--worker",action="store_true",help=argparse.SUPPRESS)
    parser.add_argument("--parallel-worker",type=int,help=argparse.SUPPRESS)
    parser.add_argument("--task",type=Path,help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.worker or args.parallel_worker is not None:
        require(ROOT.parent.name.startswith("w50-audit-") and not (ROOT/".env").exists()
                and ROOT != Path(os.environ["W40_ORIGINAL_ROOT"]).resolve(), "Owned external worker checkout required")
    if args.parallel_worker is not None:
        parallel_worker(args)
        return 0
    if args.worker:
        Audit(ROOT.parent).full(args.fresh_timeout)
        return 0
    return launch(args)


if __name__ == "__main__":
    raise SystemExit(main())
