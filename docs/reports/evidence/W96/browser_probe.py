"""用本机 Edge 与独占 MySQL 实走审查、认领、履约和归档。"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from urllib.parse import urlsplit
from uuid import uuid4
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[4]


def response_json(response):
    assert response.ok, (response.status, urlsplit(response.url).path, response.text()[:350])
    return response.json()


def worker(scratch, mysql_folder):
    sys.path[:0] = [str(ROOT), str(ROOT / "docs/reports/evidence/W62")]
    from overnight_probe import IsolatedMySQL
    from playwright.sync_api import expect, sync_playwright
    from sqlalchemy.engine import URL
    from uvicorn import Config, Server
    from src.api.workspace import create_workspace_app
    from src.notify.service import SHANGHAI
    from src.persistence.database import Database
    from src.services.llm_engine import LLMRuntimeConfig
    from src.services.review import ReviewService
    from tests.test_w18_batch_review import prepare_small_index

    def protect_network(event, args):
        if event == "socket.connect":
            address = args[1]
            if not (isinstance(address, tuple) and address[0] in {"127.0.0.1", "::1"} and address[1] != 3306):
                raise PermissionError("只允许访问本次隔离使用的本地端口。")

    sys.addaudithook(protect_network)
    binary = shutil.which("mysqld")
    assert binary, "找不到 mysqld"
    mysql = IsolatedMySQL(mysql_folder, Path(binary))
    mysql.options.extend(("--skip-log-bin", "--innodb-doublewrite=OFF"))
    os.environ["CONTRACT_REVIEW_JWT_SECRET"] = secrets.token_urlsafe(48)
    os.environ["GRADIO_TEMP_DIR"] = str(scratch / "uploads")
    proof = {"external_requests": 0, "provider_response_calls": 0, "formal_db_connections": 0,
             "elapsed_seconds": {}, "steps": {}}
    steps = proof["steps"]
    db = service = listener = server = runner = None
    try:
        start = monotonic()
        mysql.initialize()
        proof["mysql"] = mysql.start()
        mysql.protect_account()
        proof["elapsed_seconds"]["mysql_initialize_and_start"] = round(monotonic() - start, 3)
        db = Database.for_mysql_isolated(URL.create("mysql+pymysql", username="root", password=mysql.password,
            host="127.0.0.1", port=mysql.port, database="contract_review_e2e_" + uuid4().hex))
        db.create_database()
        db.migrate()

        start = monotonic()
        service = ReviewService(root=scratch, llm_runtime_config=LLMRuntimeConfig(enabled=False, api_key=None))
        prepare_small_index(service)
        app = create_workspace_app(service=service, database=db, with_ui=True, prepare=False)
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        base = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = Server(Config(app, log_level="warning", access_log=False))
        runner = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        runner.start()
        while not server.started and runner.is_alive() and monotonic() - start < 75:
            sleep(.1)
        assert server.started
        proof["elapsed_seconds"]["small_index_and_web_ready"] = round(monotonic() - start, 3)

        expect.set_options(timeout=35000)
        due = datetime.now(SHANGHAI).date() + timedelta(days=10)
        payment = f"第二条 甲方应于{due.year}年{due.month}月{due.day}日支付服务费。"
        original = "服务合同\n第一条 在任何情况下，甲方均不承担任何责任。\n" + payment
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            proof["edge_version"] = browser.version
            owner = browser.new_context(base_url=base, viewport={"width": 1440, "height": 1000})
            foreign = browser.new_context(base_url=base, viewport={"width": 1100, "height": 900}, color_scheme="dark")
            for ctx in (owner, foreign):
                ctx.route("**/*", lambda route: route.continue_() if
                          urlsplit(route.request.url).netloc == urlsplit(base).netloc else route.abort())
            page = owner.new_page()
            page_errors = []
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            start = monotonic()
            page.goto("/ui/02-upload/", wait_until="domcontentloaded")
            page.locator("#upload-paste-accordion button").first.click()
            page.locator("#upload-paste-title textarea, #upload-paste-title input").first.fill("W96 隔离服务合同")
            page.locator("#upload-paste-text textarea").fill(original)
            proof["elapsed_seconds"]["upload_page_interactive"] = round(monotonic() - start, 3)
            start = monotonic()
            page.locator("#upload-paste-submit").click()
            report = page.locator('a[href*="/ui/05-report/?review_id="]').first
            expect(report).to_be_visible()
            rid = urlsplit(report.get_attribute("href")).query.split("review_id=", 1)[1].split("&", 1)[0]
            proof["elapsed_seconds"]["guest_rule_review"] = round(monotonic() - start, 3)
            steps["guest_rule_review"] = True

            api = "/api/review/" + rid
            assert foreign.request.get(api).status == 404
            assert foreign.request.get(api + "/report.docx").status == 404
            steps["foreign_report_and_download_denied"] = True
            response_json(owner.request.post("/api/auth/register", data={
                "email": "w96-owner@example.invalid", "password": "Passw0rd!" + secrets.token_urlsafe(20),
            }))
            claim = response_json(owner.request.post("/api/auth/claim"))
            assert claim["claimed_reviews"] == 1
            snapshot = response_json(owner.request.get(api))
            cid = snapshot["db_contract_id"]
            steps["guest_claimed"] = True

            clause_index = next(i for i, row in enumerate(snapshot["rule_result"]["clauses"])
                                if payment in row["text"])
            clause = snapshot["rule_result"]["clauses"][clause_index]
            link = (f"/ui/03-review/?review_id={rid}&clause_index={clause_index}"
                    f"&evidence_start={clause['start_offset']}&evidence_end={clause['end_offset']}")
            page.goto(link, wait_until="domcontentloaded")
            expect(page.locator("[data-evidence-target]")).to_contain_text(payment)
            page.get_by_role("link", name="从此原文录入履约事项").click()
            expect(page.locator("#obligation-description textarea, #obligation-description input").first).to_be_visible()
            page.locator("#obligation-description textarea, #obligation-description input").first.fill("甲方支付服务费")
            page.locator("#obligation-due-date textarea, #obligation-due-date input").first.fill(due.isoformat())
            page.locator("#obligation-source-note textarea").fill("已对照隔离测试合同第二条")
            page.locator("#obligation-save").click()
            expect(page.locator("#obligation-operation")).to_contain_text("已")
            confirmed = response_json(owner.request.get("/api/obligations"))["items"]
            assert len(confirmed) == 1 and payment in confirmed[0]["source_evidence"]["excerpt"]
            steps["source_highlight_and_manual_obligation_in_edge"] = True
            assert response_json(owner.request.post("/api/reminders/run"))["created_count"] == 1
            assert response_json(owner.request.post("/api/reminders/run"))["created_count"] == 0
            steps["reminder_repeat_created"] = 0

            finding = response_json(owner.request.get(api + "/findings"))["items"][0]["finding_id"]
            response_json(owner.request.put(f"{api}/findings/{finding}/human-review",
                data={"note": "隔离业务验收意见", "confirmed": True}))
            revised = response_json(owner.request.post("/api/review/text", data={
                "title": "W96 隔离修订版", "text": original.replace("在任何情况下，甲方均不承担任何责任。", "双方按约定承担违约责任。"),
                "mode": "rule_based", "contract_id": cid, "base_review_id": rid,
            }))["review_id"]
            compare = response_json(owner.request.post("/api/compare", data={"left_id": rid, "right_id": revised}))
            assert compare["comparison_saved"]
            response_json(owner.request.post(f"/api/review/{revised}/signoff",
                data={"decision": "conditional_approve", "conditions": ["核对第二条付款日期"]}))
            steps["finding_review_compare_signoff"] = True

            # 以两次独立页面读取同一版本测试并发读路径，区分授权会话和外部会话。
            peer = foreign.new_page()
            peer.goto(f"/ui/05-report/?review_id={revised}", wait_until="domcontentloaded")
            page.goto(f"/ui/05-report/?review_id={revised}", wait_until="domcontentloaded")
            expect(page.locator("#report-quick-nav")).to_be_visible()
            assert foreign.request.get(f"/api/review/{revised}").status == 404
            steps["owner_and_foreign_report_tabs"] = True

            start = monotonic()
            response_json(owner.request.delete(f"/api/contracts/{cid}?confirmed=true"))
            assert owner.request.get(api).status == 404
            assert owner.request.get(api + "?archived=true").ok
            word = owner.request.get(api + "/report.docx?archived=true")
            assert word.ok
            with ZipFile(BytesIO(word.body())) as document:
                assert "word/document.xml" in document.namelist()
            archived = response_json(owner.request.get("/api/obligations"))
            assert archived["items"] == [] and archived["notifications"][0]["contract_archived"]
            proof["elapsed_seconds"]["archive_and_word"] = round(monotonic() - start, 3)
            steps["archive_word_and_notification_history"] = True
            proof["browser_page_errors"] = page_errors
            assert not page_errors
            browser.close()
    except Exception as error:
        proof["error"] = f"{type(error).__name__}: {error}"
    finally:
        if server is not None:
            server.should_exit = True
            runner.join(25)
        if listener is not None:
            listener.close()
        if service is not None:
            service.stop_preparation()
        if db is not None:
            db.dispose()
        mysql.stop()
        with socket.socket() as probe:
            proof["isolated_port_closed"] = probe.connect_ex(("127.0.0.1", mysql.port)) != 0
        proof["web_stopped"] = runner is None or not runner.is_alive()
    return proof


def main():
    if len(sys.argv) == 3:
        print(json.dumps(worker(Path(sys.argv[1]), Path(sys.argv[2])), ensure_ascii=True))
        return 0
    home = ROOT / ".runtime/tests"
    home.mkdir(parents=True, exist_ok=True)
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith((
        "CONTRACT_REVIEW_", "GRADIO_", "PYTHONPATH", "MYSQL_", "OPENAI_", "DEEPSEEK", "MINIMAX", "DASHSCOPE",
    ))}
    env.update(CONTRACT_REVIEW_SMTP_ENABLED="0", CONTRACT_REVIEW_OCR_ENABLED="0",
               CONTRACT_REVIEW_LLM_ENABLED="0", GRADIO_ANALYTICS_ENABLED="False", PYTHONUTF8="1")
    with TemporaryDirectory(prefix="w96-edge-", dir=home) as scratch, TemporaryDirectory(prefix="codex-w62-overnight-w96-") as db:
        result = subprocess.run([sys.executable, "-B", __file__, scratch, db], env=env,
                                capture_output=True, encoding="utf-8", timeout=340)
        proof = json.loads(result.stdout.splitlines()[-1]) if result.returncode == 0 else {"error": result.stderr[-3000:]}
    proof["scratch_removed"] = not Path(scratch).exists() and not Path(db).exists()
    print(json.dumps(proof, ensure_ascii=True))
    return int("error" in proof or not proof["scratch_removed"])


if __name__ == "__main__":
    raise SystemExit(main())
