"""Capture the ten mounted Gradio pages with disposable, local-only inputs."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import sys
import tempfile
import threading
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PORT = 17860
ORIGIN = f"http://127.0.0.1:{PORT}"
OUTPUT = ROOT / "docs/reports/evidence/W13/screenshots_20261106"
CHROME = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
VIEWPORT = {"width": 1440, "height": 960}
CPU_LIMIT_PCT = 45.0
SAMPLE_TITLE = "界面验证样例"
VERSIONS = {
    "w13-sample-v1.txt": f"{SAMPLE_TITLE}\n第一条 交付与验收\n交付清单经双方确认后办理验收。\n"
                        "第二条 违约责任\n供方在任何情况下均不承担任何责任。\n",
    "w13-sample-v2.txt": f"{SAMPLE_TITLE}\n第一条 交付与验收\n交付清单和验收记录均经双方确认。\n"
                        "第二条 违约责任\n各方按约定承担各自的违约责任。\n",
}
READY = {
    "dashboard": ("#dashboard-contracts", "w13-sample"),
    "upload": ("#upload-identity", "匿名会话"),
    "review": ("#review-document", SAMPLE_TITLE),
    "collaboration": ("#collaboration-current-input", "w13-sample-v2.txt"),
    "report": ("#workspace-report-summary", "w13-sample-v2.txt"),
    "version-diff": ("#diff-result", "等待双文本"),
    "analytics": ("#analytics-chart-1", "分母"),
    "auth-library": ("#library-rows", "w13-sample"),
    "obligation": ("#obligation-rows", "暂无履约事项"),
    "human-review": ("#human-review-batch-progress", "未开始"),
}
TOKEN = re.compile(
    r"\beyJ[\w-]+\.[\w-]+\.[\w-]+\b|\bsk-[A-Za-z0-9_-]{12,}"
    r"|\b(?:Bearer\s+|(?:api[_ -]?key|access[_ -]?token|refresh[_ -]?token)\s*[:=]\s*)[\w.-]{12,}",
    re.IGNORECASE,
)


def cpu_percent() -> float:
    if sys.platform != "win32":
        if hasattr(os, "getloadavg"):
            return 100 * os.getloadavg()[0] / (os.cpu_count() or 1)
        raise RuntimeError("无法读取本机 CPU 使用率。")

    import ctypes
    from ctypes import wintypes

    def counters():
        idle, kernel, user = (wintypes.FILETIME() for _ in range(3))
        if not ctypes.windll.kernel32.GetSystemTimes(
            ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user),
        ):
            raise RuntimeError("无法读取本机 CPU 使用率。")
        return tuple(value.dwHighDateTime << 32 | value.dwLowDateTime
                     for value in (idle, kernel, user))

    first = counters()
    time.sleep(1.2)
    last = counters()
    idle, kernel, user = (b - a for a, b in zip(first, last))
    return 100 * (1 - idle / (kernel + user))


def reserve_port() -> socket.socket:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        listener.bind(("127.0.0.1", PORT))
    except OSError:
        listener.close()
        raise RuntimeError(f"端口 {PORT} 已占用或无法绑定，截图采集停止。") from None
    return listener


def _configure_fixture(directory: Path) -> None:
    for key in tuple(os.environ):
        if key.startswith("CONTRACT_REVIEW_"):
            os.environ.pop(key)
    for key, name in {"TEMP": "tmp", "TMP": "tmp", "GRADIO_TEMP_DIR": "gradio",
                      "HF_HOME": "huggingface", "XDG_CACHE_HOME": "cache",
                      "MPLCONFIGDIR": "matplotlib"}.items():
        target = directory / name
        target.mkdir(parents=True, exist_ok=True)
        os.environ[key] = str(target)
    tempfile.tempdir = str(directory / "tmp")
    os.environ.update(
        CONTRACT_REVIEW_JWT_SECRET=secrets.token_urlsafe(48),
        CONTRACT_REVIEW_OCR_ENABLED="0", CONTRACT_REVIEW_SMTP_ENABLED="0",
        OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
        ANONYMIZED_TELEMETRY="False", GRADIO_ANALYTICS_ENABLED="False",
        LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false",
        HF_HUB_DISABLE_TELEMETRY="1", NO_PROXY="127.0.0.1,localhost",
    )


def _masked(value):
    from scripts.w13_desensitize import find_sensitive

    if isinstance(value, str):
        chars = list(value)
        spans = [(start, end) for start, end, _ in find_sensitive(value)]
        spans.extend(match.span() for match in TOKEN.finditer(value))
        for start, end in spans:
            chars[start:end] = ["■"] * (end - start)
        return "".join(chars)
    if isinstance(value, list):
        return [_masked(item) for item in value]
    if isinstance(value, dict):
        return {key: _masked(item) for key, item in value.items()}
    return value


@contextmanager
def _serve(directory: Path, listener: socket.socket):
    import uvicorn

    # Keep the real application entry point, with its runtime directories
    # already configured to the new isolated fixture.
    with patch("src.runtime.configure_runtime"):
        from src.api.workspace import create_workspace_app
        from src.persistence import Database
        from src.rag.index import eligible_law
        from src.services.human_review import DATASET, HumanReviewStore
        from src.services.review import ReviewService, _today

        service = ReviewService(root=directory)
        service.index_path = directory / "verification-index"
        service.laws_path.parent.mkdir(parents=True)
        selected = []
        with (ROOT / "data/processed/laws.jsonl").open(encoding="utf-8") as source:
            for line in source:
                if eligible_law(json.loads(line), _today())[0]:
                    selected.append(line)
                if len(selected) == 3:
                    break
        if len(selected) != 3:
            raise RuntimeError("缺少截图夹具所需的三条有效法规。")
        service.laws_path.write_text("".join(selected), encoding="utf-8")
        if service.prepare_index()["status"] != "ready":
            raise RuntimeError("截图夹具的独立法规索引未就绪。")
        database = Database.for_sqlite_fixture(directory / "workspace.sqlite3")
        try:
            database.migrate()
            data = _masked(json.loads(DATASET.read_text(encoding="utf-8")))
            dataset = directory / "version-pairs.json"
            dataset.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            store = HumanReviewStore(dataset, directory / "unused-human-labels.csv")
            with patch("src.ui.human_review.HumanReviewStore", return_value=store):
                app = create_workspace_app(service, database=database, prepare=False)
        except BaseException:
            database.dispose()
            raise

    server = uvicorn.Server(uvicorn.Config(
        app, log_level="warning", access_log=False, timeout_graceful_shutdown=5,
    ))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 30
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.05)
        if not server.started:
            raise RuntimeError("本机隔离工作台未在规定时间内启动。")
        yield
    finally:
        server.should_exit = True
        thread.join(12)
        service.stop_preparation()
        database.dispose()


def _seed_reviews(context) -> None:
    contract_id = ""
    for filename, body in VERSIONS.items():
        response = context.request.post(ORIGIN + "/api/review", timeout=45000, multipart={
            "file": {"name": filename, "mimeType": "text/plain", "buffer": body.encode("utf-8")},
            "mode": "rule_based", "contract_id": contract_id,
        })
        if not response.ok or response.headers.get("x-persistence-status") != "saved":
            raise RuntimeError("样例的离线审查或隔离入库未成功。")
        result = response.json()
        if result["mode"] != "rule_based" or result["llm_result"]["attempted_calls"] != 0:
            raise RuntimeError("截图夹具返回的审查模式不符合离线要求。")
        saved = context.request.get(ORIGIN + "/api/review/" + result["review_id"])
        if not saved.ok or not (contract_id := saved.json().get("db_contract_id")):
            raise RuntimeError("隔离库未返回样例的合同关联。")


def _visible_text(page) -> str:
    return page.evaluate("""() => [
        document.body.innerText,
        ...Array.from(document.querySelectorAll("input, textarea, svg text"))
          .filter(e => e.getClientRects().length && e.type !== "hidden"
                       && getComputedStyle(e).visibility === "visible")
          .map(e => e.value ?? e.textContent)
    ].join("\\n")""")


def _sensitive_types(text: str) -> list[str]:
    from scripts.w13_desensitize import find_sensitive

    kinds = {kind for _, _, kind in find_sensitive(text)}
    if TOKEN.search(text):
        kinds.add("token")
    return sorted(kinds)


def _page_capture(page, key, route, label, scratch: Path) -> dict:
    from playwright.sync_api import Error as BrowserError, expect

    row = {"page": key, "label": label, "route": route,
           "resolution": None, "sensitive_text_found": None}
    stage = "navigation"
    try:
        response = page.goto(ORIGIN + route, wait_until="domcontentloaded", timeout=30000)
        if response is None or not response.ok:
            raise RuntimeError("页面未返回成功响应。")
        expect(page.locator("#workspace-heading")).to_be_visible(timeout=22000)
        expect(page.locator(".sidebar a[aria-current=page]")).to_have_attribute("href", route)
        stage = "loaded_content"
        selector, text = READY[key]
        content = page.locator(selector)
        if text:
            expect(content).to_contain_text(text, timeout=22000)
        else:
            expect(content).to_be_visible(timeout=22000)
        if key == "version-diff":
            page.get_by_role("tab", name="上传两份文件").click()
            for side, (filename, body) in zip(("left", "right"), VERSIONS.items()):
                stage = f"upload_{side}_version"
                field = page.locator(f"#diff-{side}-file")
                field.locator("input[type=file]").set_input_files({
                    "name": filename, "mimeType": "text/plain", "buffer": body.encode("utf-8"),
                })
                expect(field).to_contain_text(filename, timeout=22000)
            stage = "compare_versions"
            page.locator("#diff-compare-files").click()
            expect(page.locator("#diff-result .od-diff-counts")).to_be_visible(timeout=22000)
        stage = "fonts"
        if not page.evaluate("() => document.fonts.ready.then(() => [...document.fonts].some(f => f.status === 'loaded'))"):
            raise RuntimeError("页面本地字体未加载。")
        stage = "privacy_scan"
        kinds = _sensitive_types(_visible_text(page))
        row.update(sensitive_text_found=bool(kinds), sensitive_types=kinds)
        if kinds:
            raise RuntimeError("页面可见文字命中敏感模式。")
        stage = "screenshot"
        target = scratch / (key + ".png")
        raw = page.screenshot(path=str(target), animations="disabled")
        row.update(status="PASS", file=target.name, resolution=VIEWPORT,
                   sha256=hashlib.sha256(raw).hexdigest())
    except (AssertionError, BrowserError, RuntimeError) as error:
        row.update(status="FAIL", stage=stage, error_type=type(error).__name__)
    row["timestamp"] = datetime.now().astimezone().isoformat()
    return row


def _capture(directory: Path, chrome: Path) -> list[dict]:
    from playwright.sync_api import sync_playwright
    from src.ui.layout import NAVIGATION

    if len(NAVIGATION) != 10 or {key for key, _, _ in NAVIGATION} != set(READY):
        raise RuntimeError("工作台导航与十页截图清单不一致。")
    rows = []
    with sync_playwright() as play:
        browser = play.chromium.launch(executable_path=str(chrome), headless=True, args=[
            "--disable-background-networking", "--disable-gpu", "--renderer-process-limit=1",
        ])
        context = browser.new_context(viewport=VIEWPORT, device_scale_factor=1, service_workers="block")
        context.route("**/*", lambda request: request.continue_()
                      if request.request.url.startswith((ORIGIN + "/", "data:", "blob:")) else request.abort())
        page = context.new_page()
        page.set_default_timeout(20000)
        errors = []
        page.on("pageerror", lambda error: errors.append(type(error).__name__))
        try:
            _seed_reviews(context)
            for entry in NAVIGATION:
                before = len(errors)
                row = _page_capture(page, *entry, directory)
                if len(errors) != before:
                    row.update(status="FAIL", stage="pageerror")
                rows.append(row)
                print(f"{row['page']} {row['status']}", flush=True)
        finally:
            context.close()
            browser.close()
    return rows


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="采集十个工作台页面的本机运行截图（W13-D）")
    parser.add_argument("--out-dir", type=Path, default=OUTPUT, help="新的截图输出目录")
    parser.add_argument("--chrome", type=Path, default=CHROME, help="已安装的 Chrome 可执行文件")
    args = parser.parse_args(argv)
    if args.out_dir.exists():
        parser.error("输出目录已存在，请提供新的 --out-dir。")
    if not args.chrome.is_file():
        parser.error("找不到本机 Chrome。")
    try:
        listener = reserve_port()
    except RuntimeError as error:
        parser.exit(2, str(error) + "\n")

    with listener:
        load = round(cpu_percent(), 2)
        print(f"端口 {PORT} 已预留，采集前全机 CPU {load:.2f}%。", flush=True)
        if load > CPU_LIMIT_PCT:
            parser.exit(2, f"CPU 使用率超过 {CPU_LIMIT_PCT:g}%，采集未启动。\n")
        label = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        directory = ROOT / ".runtime/w13" / ("screenshots_" + label)
        directory.mkdir(parents=True)
        _configure_fixture(directory)
        with _serve(directory, listener):
            rows = _capture(directory, args.chrome)

    ok = len(rows) == 10 and all(row["status"] == "PASS" for row in rows)
    checks = {
        "status": "PASS" if ok else "FAIL", "port": PORT, "cpu_before_pct": load,
        "cpu_limit_pct": CPU_LIMIT_PCT,
        "source": "实际 Gradio 工作台。两个无个人信息的本机合成版本走真实离线审查，"
                  "只写隔离 SQLite。人工复核语料使用逐字符遮蔽副本，台账为空。",
        "llm_attempted_calls": 0, "browser_request_scope": "loopback/data/blob", "pages": rows,
    }
    receipt = (json.dumps(checks, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (directory / "checks.json").write_bytes(receipt)
    if not ok:
        print(f"采集未通过，未发布截图。检查记录 {directory / 'checks.json'}")
        return 1
    args.out_dir.mkdir(parents=True)
    for row in rows:
        with (args.out_dir / row["file"]).open("xb") as file:
            file.write((directory / row["file"]).read_bytes())
    with (args.out_dir / "checks.json").open("xb") as file:
        file.write(receipt)
    print(f"截图目录 {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
