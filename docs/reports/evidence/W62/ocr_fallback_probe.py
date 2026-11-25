"""让真实 RapidOCR 处理指定扫描页，核对正常接口、报告和离线导出。"""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
from threading import Thread
import time
from unittest.mock import patch
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright
from pypdf import PdfReader, PdfWriter
import uvicorn

from src.api.workspace import create_workspace_app
from src.data_loader.ocr_runtime import OcrUnavailable, get_ocr_runtime
from src.persistence.database import Database
from src.services.review import ReviewService
from tests.test_w40_index_guard import fixture_law


REPORT = "/ui/05-report/"
OCR_FIELDS = ("input_text_source", "structure_lost", "input_ocr_pages", "input_ocr_tables", "input_warnings")


def digest(value):
    return hashlib.sha256(value).hexdigest()


def excerpt(source, target, page_numbers):
    reader = PdfReader(source)
    writer = PdfWriter()
    for number in page_numbers:
        page = reader.pages[number - 1]
        assert not (page.extract_text() or "").strip()
        writer.add_page(page)
    with target.open("xb") as output:
        writer.write(output)


def browser_flow(browser, url, pdf, runtime, output, state):
    warnings_js = r"""warnings => {
        const normalized = s => s.replace(/\s+/g, '');
        return warnings.filter(w => normalized(document.body.textContent).includes(normalized(w))).length;
    }"""
    tables_js = """() => [...document.querySelectorAll('table')]
        .filter(t => t.caption?.textContent.includes('OCR'))
        .map(t => ({caption: t.caption.textContent.trim(), rows: [...t.rows].map(r =>
            [...r.cells].map(c => [c.textContent.trim(), c.rowSpan, c.colSpan]))}))"""
    primary = runtime.workers["structure"]
    original = primary.call
    call_count = 0

    def fail_structure_on_second(page, timeout):
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            raise OcrUnavailable("验收探针：仅第2页结构识别不可用")
        return original(page, timeout)

    blocked = []

    def local_route(route):
        address = urlsplit(route.request.url)
        if address.scheme in {"http", "https", "ws", "wss"} and address.hostname != "127.0.0.1":
            blocked.append(address.hostname)
            route.abort()
        else:
            route.continue_()

    with closing(browser.new_context(service_workers="block", locale="zh-CN")) as context:
        context.route("**/*", local_route)
        page = context.new_page()
        page.goto(url + "/ui/01-dashboard/", wait_until="domcontentloaded", timeout=60000)
        api = context.request
        form = {"file": {"name": pdf.name, "mimeType": "application/pdf", "buffer": pdf.read_bytes()},
                "mode": "rule_based"}
        start = time.monotonic()
        with patch.object(primary, "call", side_effect=fail_structure_on_second):
            first = api.post(url + "/api/review", multipart=form, timeout=200000)
        state["upload_http_status"] = first.status
        state["upload_seconds"] = round(time.monotonic() - start, 2)
        assert first.ok and first.headers["x-persisted"] == "true", first.text()[:300]
        review = first.json()
        review_id = review["review_id"]
        rule = review["rule_result"]
        stored = api.get(url + "/api/review/" + review_id).json()["rule_result"]
        assert all(stored[key] == rule[key] for key in OCR_FIELDS)
        pages = rule["input_ocr_pages"]
        assert [row["engine"] for row in pages] == ["pp_structure_v3_mobile", "rapidocr_onnx"]
        assert pages[1]["structure_lost"] is True and rule["structure_lost"] is True
        assert pages[1]["fallback_reason"] == "验收探针：仅第2页结构识别不可用"
        assert not [table for table in rule["input_ocr_tables"] if table["page"] == 2]
        state["pages"] = [{key: item[key] for key in ("page", "source", "engine", "structure_lost",
                                                     "rendered_image_sha256", "fallback_reason")} for item in pages]
        state["structure_call_count"] = call_count
        state["persisted_fields"] = list(OCR_FIELDS)
        warnings = rule["input_warnings"]

        page.goto(url + REPORT + "?review_id=" + review_id, wait_until="domcontentloaded", timeout=60000)
        page.locator("#workspace-report-summary").wait_for(timeout=60000)
        page.get_by_text("识别表格（待复核）", exact=False).first.wait_for(timeout=60000)
        online_tables = page.evaluate(tables_js)
        assert online_tables
        page.get_by_role("tab", name="报告正文").click(timeout=30000)
        page.locator("#workspace-report-body").wait_for()
        page.wait_for_function(f"warnings => ({warnings_js})(warnings) === warnings.length",
                               arg=warnings, timeout=60000)
        online_count = page.evaluate(warnings_js, warnings)
        response = api.get(url + "/api/review/" + review_id + "/report.html")
        assert response.ok
        document = response.body()
        export = output / "offline-report.html"
        export.write_bytes(document)
        with closing(browser.new_context(offline=True, service_workers="block")) as offline:
            offline.route("**/*", local_route)
            reader = offline.new_page()
            reader.goto(export.as_uri(), wait_until="domcontentloaded", timeout=30000)
            offline_tables = reader.evaluate(tables_js)
            offline_count = reader.evaluate(warnings_js, warnings)
            assert reader.evaluate("navigator.onLine") is False
            assert offline_tables == online_tables and online_count == offline_count == len(warnings)
        state["report"] = {"online_tables": len(online_tables), "warnings": len(warnings),
                           "same_offline_tables": offline_tables == online_tables,
                           "offline_warnings": offline_count, "navigator_online": False,
                           "html_sha256": digest(document)}

        library_before = api.get(url + "/api/contracts").json()
        failed = OcrUnavailable("验收探针：两路 OCR 均未完成")
        with patch.object(runtime, "recognize", side_effect=failed):
            rejected = api.post(url + "/api/review", multipart=form, timeout=60000)
        assert rejected.status == 422, rejected.text()[:300]
        assert library_before == api.get(url + "/api/contracts").json()
        recovered = api.post(url + "/api/review", multipart=form, timeout=200000)
        assert recovered.ok and recovered.headers["x-persisted"] == "true", recovered.text()[:300]
        retry = recovered.json()
        assert retry["review_id"] != review_id
        assert all(row["engine"] == "pp_structure_v3_mobile" for row in retry["rule_result"]["input_ocr_pages"])
        restored_old = api.get(url + "/api/review/" + review_id).json()["rule_result"]
        assert all(restored_old[key] == rule[key] for key in OCR_FIELDS)
        assert api.get(url + "/api/review/" + review_id + "/report.html").body() == document
        state["recovery"] = {"forced_failure_http": rejected.status, "failed_attempt_preserved_library": True,
                             "retry_http": recovered.status, "new_review": True, "old_export_identical": True,
                             "retry_page_engines": [row["engine"] for row in retry["rule_result"]["input_ocr_pages"]]}
    state["blocked_browser_hosts"] = blocked


def run(source, model_root, extras, chrome, receipt, *, sample=None, extract=excerpt, flow=browser_flow):
    os.environ.update(GRADIO_ANALYTICS_ENABLED="False", HF_HUB_DISABLE_TELEMETRY="1",
                      CONTRACT_REVIEW_OCR_ENABLED="1", CONTRACT_REVIEW_OCR_MODEL_ROOT=str(model_root),
                      CONTRACT_REVIEW_OCR_EXTRA_LIBS=str(extras), CONTRACT_REVIEW_OCR_CPU_THREADS="4",
                      CONTRACT_REVIEW_OCR_STARTUP_TIMEOUT="280", CONTRACT_REVIEW_OCR_TABLE_STARTUP_TIMEOUT="180",
                      CONTRACT_REVIEW_SMTP_ENABLED="0", CONTRACT_REVIEW_SMTP_APPROVED="0",
                      CONTRACT_REVIEW_LLM_ENABLED="0", CONTRACT_REVIEW_LLM_APPROVED="0")
    denied = []

    def guard(event, args):
        if event == "socket.connect" and (not isinstance(args[1], tuple)
                                          or args[1][0] not in {"127.0.0.1", "::1"} or args[1][1] == 3306):
            denied.append("拒绝外网或正式库连接")
            raise PermissionError("只允许隔离回环连接")

    sys.addaudithook(guard)
    state = dict(sample or {
        "sample": "baqis-microscope.pdf", "source_pages": [22, 23],
        "source_url": "https://www.baqis.ac.cn/upload/file/20230321/8377a5c8f4734a4bb00eff91050a54dd.pdf",
        "injection": "第二页的结构工作进程调用抛出受控异常，RapidOCR 工作进程正常执行",
    })
    state.update(source_sha256=digest(source.read_bytes()), external_requests=0,
                 provider_response_calls=0, formal_db_connections=0)
    output = Path.cwd() / "probe-output"
    output.mkdir()
    pdf = output / "scan.pdf"
    extract(source, pdf, state["source_pages"])
    state["submitted_sha256"] = digest(pdf.read_bytes())
    service = ReviewService()
    service.laws_path.parent.mkdir(parents=True, exist_ok=True)
    service.laws_path.write_text("".join(json.dumps(fixture_law(f"w62-fixture-{i}"), ensure_ascii=False) + "\n"
                                         for i in range(3)), encoding="utf-8")
    assert service.prepare_index()["status"] == "ready"
    db = Database.for_sqlite_fixture(":memory:")
    db.migrate()
    runtime = get_ocr_runtime()
    app = create_workspace_app(service, database=db, prepare=False)
    with closing(socket.socket()) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]})
        thread.start()
        try:
            runtime.start()
            deadline = time.monotonic() + 400
            while time.monotonic() < deadline:
                status = runtime.status()
                if status["table"]["state"] == "ready" and status["fallback"] == "ready" and server.started:
                    break
                time.sleep(0.5)
            else:
                raise TimeoutError(f"OCR 状态：{runtime.status()}")
            state["ocr_ready"] = status
            with sync_playwright() as playwright, closing(playwright.chromium.launch(
                    executable_path=str(chrome), headless=True, args=["--no-proxy-server", "--disable-background-networking"])) as browser:
                flow(browser, f"http://127.0.0.1:{port}", pdf, runtime, output, state)
            state["status"] = "passed"
        except Exception as error:
            state.update(status="failed", error_type=type(error).__name__, error=str(error))
            raise
        finally:
            server.should_exit = True
            thread.join(20)
            runtime.close()
            db.dispose()
            state["server_stopped"] = not thread.is_alive()
            state["ocr_workers_stopped"] = all(worker.process is None or worker.process.poll() is not None
                                               for worker in runtime.workers.values())
            state["blocked_network"] = len(denied)
            with receipt.open("x", encoding="utf-8") as stream:
                json.dump(state, stream, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    run(*(Path(arg).resolve() for arg in sys.argv[1:]))
