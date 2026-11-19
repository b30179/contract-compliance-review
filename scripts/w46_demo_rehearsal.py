"""Rehearse the eight W46 scenes with local inputs and a disposable real workspace."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing, contextmanager
from html import escape
import importlib.util
import json
from math import isfinite
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import parse_qs, urlencode, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import w40_prepare_validation as validation, w16_delivery_walkthrough as shared
from scripts.w31_e2e_server import local_network_only
from scripts.w42_protection import digest
from scripts.w44_e2e_walkthrough import W44Walkthrough

EVIDENCE = Path("docs/reports/evidence")
POOL = Path("D:/Yuki/logs/contract_pool_20261117/files")
CONTRACT = POOL / "99e00c3082280c1a.pdf"
DEFAULT_SCAN = Path("data/scanned/W11_public_contracts_20261105/baqis-microscope.pdf")
SCAN_VARIABLE = "CONTRACT_REVIEW_DEMO_SCAN_PDF"
OCR_THREADS_VARIABLE = "CONTRACT_REVIEW_OCR_CPU_THREADS"
OCR_PREWARM_SECONDS = 600
# Reserve most of the tree budget for RapidOCR inference and in-flight native allocations.
OCR_PREWARM_WORKING_SET_LIMIT = 425_000_000
R5 = Path(".runtime/w29/narrow-20261111-r5")
W45 = EVIDENCE / "W45/task3_human_62698f3"
VIDEO = {"dir": None, "hold": 0.0, "t0": None}
DEFAULT_VIEWPORT = (1440, 1000)
VIEWPORT = DEFAULT_VIEWPORT
TOUR_ENABLED = False
TOUR = (
    ("dashboard", "/ui/01-dashboard/", "工作台总览", ["真实身份作用域的指标与分母"]),
    ("upload", "/ui/02-upload/", "上传审查", ["场景选择与上传入口"]),
    ("review", "/ui/03-review/", "审查原文", ["条款原文与切片"]),
    ("collaboration", "/ui/04-collaboration/", "协作审查", ["多 Agent 留痕与回放"]),
    ("report", "/ui/05-report/", "合规报告", ["规则信号/方向标注/报告正文/技术详情"]),
    ("version-diff", "/ui/06-version-diff/", "版本对比", ["两版文本与条款差异"]),
    ("analytics", "/ui/07-analytics/", "审查统计", ["五类统计与样本不足提示"]),
    ("auth-library", "/ui/08-auth-library/", "合同资料库", ["资料隔离与匿名记录认领"]),
    ("obligation", "/ui/09-obligation/", "履约提醒", ["到期日与站内通知"]),
    ("human-review", "/ui/10-human-review/", "人工复核", ["双人标注与仲裁入口"]),
)


SCENES = (
    ("upload", "上传真实合同", 3, ("选择指定 PDF", "离线规则审查", "打开本次报告并核对持久化"),
     "核对指定 PDF、索引就绪和审查返回状态。"),
    ("layers", "分层展示报告", 2, ("打开技术详情、规则信号和模型建议", "查看报告正文"),
     "确认当前审查的原始规则、展示规则和模型建议各自已加载。"),
    ("trace", "逐候选溯源与断网阅读", 3, ("确认后下载离线 HTML", "Chrome 断网打开", "逐项核对候选面板"),
     "重新生成同一审查的离线 HTML，并核对候选与面板数量。"),
    ("agents", "多 Agent 执行留痕", 2, ("打开本次协作页", "核对三角色输出和原顺序事件"),
     "从已保存审查的协作链接进入，展开执行事件。"),
    ("direction", "方向判断三字段", 2, ("读取当前候选的方向输出", "分列现场回退与 W45 录制"),
     "检查当前报告候选，缺录制时保留不确定。"),
    ("ocr", "扫描件 OCR", 3, ("读指定扫描 PDF", "调用本地产品 OCR", "核对识别页、引擎和降级"),
     "核对本地 OCR 模型，保留未准备、超时或版面降级结果。"),
    ("library", "个人库、版本对比和履约", 3, ("注册并确认认领", "对照同一真合同的两次审查", "查看日期候选与提醒"),
     "从当前身份的合同库打开版本，缺确认日期时保持提醒列表空白。"),
    ("evidence", "效果与边界", 2, ("读取历史收据", "显示回归、录制和人审分母", "断网打开证据页"),
     "核对已提交收据和来源路径。"),
)
DEFAULT_SCENES = SCENES
CHROME_FLAGS = (
    "--disable-background-networking", "--disable-component-update", "--disable-sync",
    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost",
    "--proxy-server=http://127.0.0.1:9", "--proxy-bypass-list=127.0.0.1;localhost",
)


def json_read(path):
    return json.loads(path.read_bytes())


def save_new(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def scan_input(repo):
    override = os.environ.get(SCAN_VARIABLE)
    if override is None:
        return (repo / DEFAULT_SCAN).resolve()
    path = Path(override)
    if not path.is_absolute():
        raise ValueError(f"{SCAN_VARIABLE} 必须为扫描件的绝对路径。")
    return path.resolve()


def load_validation_runner(repo):
    spec = importlib.util.spec_from_file_location("w42_runner", repo / EVIDENCE / "W42/runner.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    return runner


def windows_ocr_monitor(repo):
    return load_validation_runner(repo) if os.name == "nt" else None


def limit_structure_prewarm(service, monitor, receipt):
    pids = {os.getpid()}
    for worker in service.workers.values():
        if worker.process is not None and worker.process.poll() is None:
            pids.update(monitor.process_tree(worker.process.pid))
    total = sum(info["peak_working_set_bytes"] for pid in pids
                if (info := monitor.process_memory(pid)) is not None)
    receipt["observed_peak_bytes"] = max(receipt["observed_peak_bytes"], total)
    primary = service.workers["structure"]
    if total >= OCR_PREWARM_WORKING_SET_LIMIT and primary.process is not None and primary.process.poll() is None:
        # The venv launcher owns a native Python descendant on Windows.
        killed = subprocess.run(["taskkill", "/PID", str(primary.process.pid), "/T", "/F"],
                                capture_output=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
        if killed.returncode != 0 and primary.process.poll() is None:
            raise RuntimeError("演练达到 OCR 工作集保护线，结构工作进程未能停止。")
        primary.stop(f"演练预热进程峰值工作集之和 {total} B 达到保护线，停止结构进程。")
        receipt["structure_stopped"] = True


def read_preflight(repo):
    mysql = {"path": str(shared.MYSQL), "available": False}
    if shared.MYSQL.is_file():
        proc = subprocess.run([str(shared.MYSQL), "--no-defaults", "--version"], capture_output=True,
                              text=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
        mysql.update(available=proc.returncode==0, version=proc.stdout.strip())
    index = []
    for path in sorted((repo / R5 / "indexes").glob("snapshot-*/manifest.json")):
        value = json_read(path)
        if value.get("as_of") == "2026-11-01" and any(path.parent.rglob("chroma.sqlite3")):
            index.append({"path": str(path), "as_of": value["as_of"], "indexed_count": value.get("indexed_count"),
                          "fingerprint": value.get("fingerprint")})
    inputs = {name: {"path": str(path), "exists": path.is_file(), "sha256": digest(path) if path.is_file() else None}
              for name, path in (("contract", CONTRACT), ("scan", scan_input(repo)))}
    models = Counter()
    cache = repo / ".runtime/w45/recorded-direction-cache"
    for path in sorted(cache.glob("*.json")):
        row = json_read(path)
        if row.get("origin") == "recorded_provider_response":
            model = (row.get("provider_response") or {}).get("model")
            if isinstance(model, str) and model:
                models[model] += 1
    return {"mysql": mysql, "chrome": {"path": str(shared.CHROME), "available": shared.CHROME.is_file()},
            "index": {"source": str(repo / R5), "files_ready": bool(index) and (repo/R5/"data/processed/laws.jsonl").is_file(),
                      "candidates": index}, "inputs": inputs,
            "cache": {"path": str(cache), "recorded_entries": sum(models.values()), "models": dict(models)}}


def local_url(url, origin):
    parsed, allowed = urlsplit(url), urlsplit(origin)
    return parsed.scheme in {"file", "data", "about", "blob"} or (
        parsed.scheme in {"http", "ws"} and parsed.netloc == allowed.netloc
    )


def assert_offline(receipt):
    if receipt["navigator_online"] is not False or receipt["external_requests"] != 0:
        raise ValueError("The real offline viewer must have navigator.onLine=false and zero network requests.")


def viewport_size(value):
    width, separator, height = value.lower().partition("x")
    if not separator or not width.isdecimal() or not height.isdecimal() or min(int(width), int(height)) < 1:
        raise argparse.ArgumentTypeError("Use WIDTHxHEIGHT with positive pixel dimensions.")
    return int(width), int(height)


def browser_context_options():
    width, height = VIEWPORT
    size = {"width": width, "height": height}
    options = {"viewport": size}
    if VIDEO["dir"] is not None:
        options.update(record_video_dir=str(VIDEO["dir"]), record_video_size=size.copy())
    return options


@contextmanager
def recording_cursor():
    if VIDEO["dir"] is None:
        yield
        return

    from playwright.sync_api import Error, Locator, Page
    from unittest.mock import patch

    page_click, locator_click = Page.click, Locator.click

    def move_to(locator):
        try:
            box = locator.bounding_box(timeout=2000)
            if box:
                locator.page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=14)
                locator.page.wait_for_timeout(300)
        except Error:
            pass

    def click_page(page, selector, **kwargs):
        move_to(page.locator(selector).first)
        return page_click(page, selector, **kwargs)

    def click_locator(locator, **kwargs):
        move_to(locator)
        return locator_click(locator, **kwargs)

    with patch.object(Page, "click", click_page), patch.object(Locator, "click", click_locator):
        yield


def offline_view(browser, path=None):
    context = browser.new_context(offline=True, service_workers="block", **browser_context_options())
    attempted = []
    context.on("request", lambda request: attempted.append(urlsplit(request.url).scheme)
               if urlsplit(request.url).scheme in {"http", "https", "ws", "wss"} else None)
    context.route("**/*", lambda route: route.continue_() if local_url(route.request.url, "") else route.abort())
    page = context.new_page()
    try:
        page.goto(path.as_uri() if path else "about:blank", wait_until="load", timeout=30000)
        info = {"navigator_online": page.evaluate("navigator.onLine"), "external_requests": len(attempted),
                "resource_entries": page.evaluate("performance.getEntriesByType('resource').length"),
                "trace_panels": page.locator(".trace").count()}
        assert_offline(info)
        if VIDEO["dir"] and VIDEO["hold"]:
            page.wait_for_timeout(round(VIDEO["hold"] * 1000))
    finally:
        context.close()
    if VIDEO["dir"] and page.video:
        info["video_path"] = str(page.video.path())
    return info


def launch_browser(engine):
    return engine.chromium.launch(executable_path=str(shared.CHROME), headless=True, args=CHROME_FLAGS)


def check(repo):
    data = read_preflight(repo)
    if data["chrome"]["available"]:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as engine, closing(launch_browser(engine)) as browser:
            data["offline"] = offline_view(browser)
    else:
        data["offline"] = None
    return data


class Rehearsal(W44Walkthrough):
    def __init__(self, project_output, mysql_root, *, source_repo, scan, ocr_threads):
        super().__init__(project_output, mysql_root)
        self.source_repo = source_repo.resolve()
        self.scan = scan.resolve()
        self.ocr_threads = ocr_threads
        self.state["scenes"] = []
        self.state["scope"] = "W46 new owned MySQL, existing r5 copy, loopback Chrome, offline HTML viewer"

    @contextmanager
    def scene(self, index, inputs):
        key, title, minutes, steps, advice = SCENES[index]
        began = time.perf_counter()
        row = {"number": index + 1, "key": key, "title": title, "budget_minutes": minutes, "steps": list(steps),
               "inputs": [str(path) for path in inputs], "status": "running", "failure": None}
        self.state["scenes"].append(row)
        if VIDEO["t0"] is not None:
            row["video_t_start"] = round(time.perf_counter() - VIDEO["t0"], 3)
        print(f"{index+1}/{len(SCENES)} {title}", flush=True)
        try:
            yield row
            if row["status"] == "running":
                row["status"] = "ok"
        except Exception as error:
            row.update(status="failed", failure={"type": type(error).__name__,
                       "message": self.safe(str(error))[:1400], "next_step": advice})
        finally:
            row.setdefault("seconds", round(time.perf_counter() - began, 3))
            if VIDEO["t0"] is not None:
                row["video_t_end"] = round(time.perf_counter() - VIDEO["t0"], 3)
            self.save()
        if VIDEO["hold"]:
            time.sleep(float(VIDEO["hold"]))

    def capture(self, page, row):
        target = self.output / (row["key"] + ".png")
        page.screenshot(path=str(target), timeout=15000)
        row["local_capture"] = {"path": str(target), "sha256": digest(target)}

    def ocr(self, row):
        from pypdf import PdfReader
        from src.data_loader.documents import load_contract
        from src.data_loader.ocr_runtime import OcrUnavailable, get_ocr_runtime

        row.update(input_path=str(self.scan), input_sha256=None, total_pages=None,
                   text_layer_pages=None, ocr_page_count=0, ocr_pages=[],
                   prewarm_seconds=None, prewarm_runtime=None, seconds=None)
        if not self.scan.is_file():
            row.update(status="skipped_input_missing", failure={
                "type": "FileNotFoundError", "message": f"扫描件缺失：{self.scan}",
                "next_step": f"请提供本机无文字层的原件，并将绝对路径配置给 {SCAN_VARIABLE}。",
            })
            return

        row["input_sha256"] = digest(self.scan)
        with self.scan.open("rb") as stream:
            reader = PdfReader(stream)
            if reader.is_encrypted and not reader.decrypt(""):
                raise ValueError("指定扫描件无法用空密码读取。")
            row["total_pages"] = len(reader.pages)
            row["text_layer_pages"] = sum(bool((page.extract_text() or "").strip()) for page in reader.pages)
        if row["text_layer_pages"]:
            raise ValueError(f"指定原件有 {row['text_layer_pages']} 页文字层，需要纯图像扫描件。")
        # Match the existing whole-document limit in documents._read_pdf.
        if not 1 <= row["total_pages"] <= 20:
            raise ValueError(f"指定原件有 {row['total_pages']} 页，产品单次 OCR 支持 1 至 20 页。请显式指定合适的原件。")

        model_root = (self.source_repo / ".runtime/ocr-models").resolve()
        extra_libs = (self.source_repo / ".runtime/ocr-extras").resolve()
        row.update(model_root=str(model_root), extra_libs=str(extra_libs), ocr_cpu_threads=None)
        if any(path.is_relative_to(ROOT) for path in (model_root, extra_libs)):
            raise ValueError("OCR 模型和依赖必须位于原始仓库，不能使用演练副本路径。")
        for path in (model_root, extra_libs):
            if not path.is_dir():
                raise FileNotFoundError(f"OCR 本机目录缺失：{path}")
        settings = {
            "CONTRACT_REVIEW_OCR_ENABLED": "1",
            "CONTRACT_REVIEW_OCR_MODEL_ROOT": str(model_root),
            "CONTRACT_REVIEW_OCR_EXTRA_LIBS": str(extra_libs),
            OCR_THREADS_VARIABLE: self.ocr_threads,
            "HF_HUB_OFFLINE": "1",
            "PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK": "True",
        }
        previous = {name: os.environ.get(name) for name in settings}
        os.environ.update(settings)
        service = None
        try:
            service = get_ocr_runtime()
            row["ocr_cpu_threads"] = service.settings.cpu_threads
            monitor = windows_ocr_monitor(self.source_repo)
            memory = {"threshold_bytes": OCR_PREWARM_WORKING_SET_LIMIT, "observed_peak_bytes": 0,
                      "structure_stopped": False}
            row["prewarm_memory"] = memory if monitor is not None else None
            prewarm_started = time.monotonic()
            try:
                service.start()
                while True:
                    if monitor is not None:
                        limit_structure_prewarm(service, monitor, memory)
                    state = service.status()
                    row["prewarm_runtime"] = state
                    if state["state"] in {"ready", "table_unavailable", "degraded"}:
                        break
                    if state["state"] == "unavailable":
                        raise OcrUnavailable(state["message"])
                    remaining = OCR_PREWARM_SECONDS - (time.monotonic() - prewarm_started)
                    if remaining <= 0:
                        raise TimeoutError("产品 OCR 在 600 秒预热预算内仍未就绪。")
                    time.sleep(min(.2, remaining))
            finally:
                row["prewarm_seconds"] = round(time.monotonic() - prewarm_started, 3)

            began = time.monotonic()
            try:
                result = load_contract(self.scan)
                if result["input_sha256"] != row["input_sha256"] or digest(self.scan) != row["input_sha256"]:
                    raise ValueError("扫描件字节摘要不匹配。")
                pages = result["input_ocr_pages"]
                ocr = [page for page in pages if page["source"] == "ocr"]
                row.update(input_text_source=result["input_text_source"], recognized_characters=len(result["text"].strip()),
                           text_layer_pages=sum(page["source"] == "text_layer" for page in pages),
                           ocr_page_count=len(ocr), ocr_pages=[
                               {key: page.get(key) for key in ("page", "engine", "structure_lost",
                                                            "rendered_image_sha256", "fallback_reason")}
                               for page in ocr],
                           unreviewed_pages=result["input_unreviewed_pages"])
                if (len(ocr) != row["total_pages"] or row["text_layer_pages"] or row["unreviewed_pages"]
                        or not row["recognized_characters"] or any(not page["engine"] for page in ocr)):
                    raise ValueError("纯扫描件的全部页面均须返回实际 OCR 文字及引擎。")
                if time.monotonic() - began > row["budget_minutes"] * 60:
                    raise TimeoutError("产品 OCR 镜头超出 3 分钟预算。")
            finally:
                row["seconds"] = round(time.monotonic() - began, 3)
        finally:
            try:
                if service is not None:
                    row["runtime"] = service.status()
                    service.close()
            finally:
                for name, old in previous.items():
                    if old is None:
                        os.environ.pop(name, None)
                    else:
                        os.environ[name] = old

    def browser(self):
        from playwright.sync_api import expect, sync_playwright
        from src.agents.report_generator import CANDIDATE_LAW_NOTICE, LAW_CURRENCY_NOTICE

        if self.listeners(9):
            raise RuntimeError("Local discard proxy port is occupied.")
        rejected = set()
        review_id, payload, candidates = None, None, []
        tour_comparison = {}
        delivered = self.workspace / "offline.html"

        def require_review():
            if not review_id:
                raise RuntimeError("镜头 1 尚未取得可访问的真实审查记录")

        def block_remote(route):
            if local_url(route.request.url, self.origin):
                route.continue_()
            else:
                rejected.add(urlsplit(route.request.url).hostname)
                route.abort()

        with sync_playwright() as engine, closing(launch_browser(engine)) as browser:
            self.state["browser_version"] = browser.version
            context = browser.new_context(accept_downloads=True, service_workers="block", **browser_context_options())
            if VIDEO["dir"]:
                VIDEO["t0"] = time.perf_counter()
            context.route("**/*", block_remote)
            page = context.new_page()

            def go(path):
                page.goto(self.origin + path, wait_until="domcontentloaded", timeout=45000)

            def api(path):
                response = context.request.get(self.origin + path, timeout=30000)
                if response.status != 200:
                    raise RuntimeError(f"GET {path} returned {response.status}")
                return response.json()

            def tab(name, selector):
                page.get_by_role("tab", name=name, exact=True).click(timeout=20000)
                expect(page.locator(selector)).to_be_visible(timeout=25000)

            try:
                with self.scene(0, (CONTRACT,)) as row:
                    go("/ui/02-upload/")
                    expect(page.locator(".topbar-meta [data-identity-name]")).to_have_text("游客", timeout=45000)
                    page.locator("#workspace-contract-file input[type=file]").set_input_files(str(CONTRACT))
                    expect(page.get_by_text(CONTRACT.name, exact=False).first).to_be_visible(timeout=30000)
                    page.locator("#workspace-review-submit").click()
                    link = page.locator("#workspace-review-result a[href*='/ui/05-report/?review_id=']")
                    expect(link).to_be_visible(timeout=165000)
                    review_id = parse_qs(urlsplit(link.get_attribute("href")).query)["review_id"][0]
                    link.click()
                    expect(page.locator("#workspace-report-summary")).to_contain_text(CONTRACT.name, timeout=45000)
                    payload = api("/api/review/" + review_id)
                    rule = payload["rule_result"]
                    candidates = [candidate for item in rule["compliance_result"]["findings"] for candidate in item.get("candidates", ())]
                    assert payload["input_sha256"] == digest(CONTRACT) and rule["text"].strip() and rule["clauses"]
                    assert candidates and all(item["candidate_only"] is True for item in candidates)
                    assert payload["llm_result"]["attempted_calls"] == 0 and self.review_owner(review_id) == "anonymous"
                    row.update(review_id=review_id, input_sha256=payload["input_sha256"], clauses=len(rule["clauses"]),
                               candidate_occurrences=len(candidates), isolated_mysql_owner="anonymous")
                    self.capture(page, row)

                with self.scene(1, (ROOT/"src/ui/workspace.py", CONTRACT)) as row:
                    require_review()
                    panels = (("技术详情", "#workspace-report-raw"), ("规则信号", "#workspace-report-display"),
                              ("模型建议", "#workspace-report-llm"), ("报告正文", "#workspace-report-body"))
                    for name, selector in panels:
                        tab(name, selector)
                    assert payload["llm_result"]["attempted_calls"] == 0
                    row.update(layers=[name for name, _ in panels[:3]], original_report_body_visible=True,
                               llm_attempted_calls=payload["llm_result"]["attempted_calls"])

                with self.scene(2, (CONTRACT, ROOT/"scripts/w28_html_report.py")) as row:
                    require_review()
                    page.locator("#report-export-confirm input").check()
                    page.locator("#report-export").click()
                    target = page.get_by_role("link", name="下载离线 HTML 报告", exact=True)
                    with page.expect_download(timeout=25000) as event:
                        target.click()
                    event.value.save_as(str(delivered))
                    from bs4 import BeautifulSoup
                    dom = BeautifulSoup(delivered.read_text("utf-8"), "html.parser")
                    traces = dom.select(".trace")
                    assert traces and len(traces) == len(candidates)
                    page_text = dom.get_text(" ", strip=True)
                    assert CANDIDATE_LAW_NOTICE in page_text and LAW_CURRENCY_NOTICE in page_text
                    findings = payload["rule_result"]["compliance_result"]["findings"]
                    articles = dom.select("main > article")
                    assert len(articles) == len(findings), "离线报告条款块数量与审查结果不同"
                    for article, finding in zip(articles, findings, strict=True):
                        wanted = [" ".join(f"候选 · {item['law_title']} {item['article_number']}".split())
                                  for item in finding.get("candidates", ())]
                        labels = [node.find_previous_sibling("strong").get_text(" ", strip=True)
                                  for node in article.select(".trace")]
                        assert [" ".join(label.split()) for label in labels] == wanted, "条款内候选标题、条号或位次不同"
                    self.state["offline"] = offline_view(browser, delivered)
                    assert self.state["offline"]["trace_panels"] == len(traces)
                    row.update(html={"path": str(delivered), "sha256": digest(delivered), "bytes": delivered.stat().st_size},
                               offline=self.state["offline"], candidate_occurrences=len(candidates),
                               trace_panels=len(traces), findings_with_candidates=sum(
                                   bool(item.get("candidates")) for item in findings), findings_checked=len(findings))

                with self.scene(3, (CONTRACT, ROOT/"src/agents/supervisor.py")) as row:
                    require_review()
                    go("/ui/04-collaboration/?" + urlencode({"review_id": review_id}))
                    expect(page.locator("#collaboration-current-input")).to_contain_text(CONTRACT.name, timeout=45000)
                    for name in ("extractor", "compliance", "reporter"):
                        expect(page.locator("#workspace-specialist-"+name)).to_be_visible()
                    page.get_by_text("实际运行事件（按返回顺序）", exact=True).click()
                    expected = payload["rule_result"]["events"]
                    events = page.locator("#workspace-collaboration-events textarea")
                    assert expected and "\n".join(str(item) for item in expected) == events.input_value(timeout=15000)
                    row.update(events=len(expected), event_order_matches_saved=True, specialist_panels=3)
                    self.capture(page, row)

                with self.scene(4, (CONTRACT, ROOT/W45/"w45_replay_checks.json")) as row:
                    require_review()
                    go("/ui/05-report/?" + urlencode({"review_id": review_id}))
                    expect(page.locator("#workspace-report-summary")).to_contain_text(CONTRACT.name, timeout=45000)
                    tab("方向标注", "#workspace-direction")
                    page.locator("#direction-read").click()
                    expect(page.locator("#workspace-direction")).to_contain_text("承担主体", timeout=30000)
                    directions = api("/api/review/"+review_id+"/direction")
                    fields = ("obligor", "direction", "condition")
                    assert directions["items"] and all(all(key in item for key in fields) for item in directions["items"])
                    assert directions["external_requests"] == directions["provider_response_calls"] == 0
                    replay = json_read(ROOT/W45/"w45_replay_checks.json")
                    row.update(fields=list(fields), live_pairs=len(directions["items"]),
                               live_all_unknown=sum(all(item[key]=="不确定" for key in fields) for item in directions["items"]),
                               live_recorded=sum(p.get("is_real_model_response") is True for p in directions["provenance"]),
                               archived_replay={"recorded_entries": replay["recorded_entries"], "recorded_pairs": replay["recorded_pairs"],
                                                "model": replay["actual_model"]})
                    self.capture(page, row)

                with self.scene(5, (self.scan, ROOT/"src/data_loader/documents.py")) as row:
                    self.ocr(row)

                with self.scene(6, (CONTRACT, ROOT/"src/services/workspace.py")) as row:
                    require_review()
                    go("/account")
                    form = page.locator("#account-controls form[action='/api/auth/register']")
                    form.locator("input[name=login]").fill(self.login)
                    form.locator("input[name=password]").fill(self.login_password)
                    form.get_by_role("button", name="注册", exact=True).click()
                    expect(page.locator("[data-identity-name]")).to_have_text(self.login, timeout=30000)
                    go("/ui/08-auth-library/")
                    tab("认领匿名记录", "#library-claim")
                    page.locator("#library-claim-confirm input").check()
                    page.locator("#library-claim").click()
                    expect(page.locator("#library-claim-result")).to_contain_text("认领", timeout=30000)
                    page.get_by_role("tab", name="合同列表", exact=True).click()
                    page.locator("#library-search").click()
                    expect(page.locator(f"#library-rows a[href$='?review_id={review_id}']")).to_be_visible(timeout=30000)
                    assert self.review_owner(review_id) == "user"
                    owner_record = next(item for item in api("/api/contracts")["items"]
                                        if any(entry["review_id"]==review_id for entry in item["reviews"]))
                    contract_id = owner_record["id"]
                    row["private_library"] = {"claimed": True, "review_id": review_id, "contract_id": contract_id}
                    second = context.request.post(self.origin + "/api/review", timeout=120000, multipart={
                        "mode": "rule_based", "contract_id": contract_id,
                        "file": {"name": CONTRACT.name, "mimeType": "application/pdf", "buffer": CONTRACT.read_bytes()},
                    })
                    assert second.status == 200 and second.headers.get("x-persisted") == "true"
                    version = second.json()
                    second_id = version["review_id"]
                    assert second_id != review_id and version["input_sha256"] == payload["input_sha256"]
                    detail = api("/api/contracts/"+contract_id)
                    assert {review_id, second_id} <= {item["review_id"] for item in detail["reviews"]}
                    tour_comparison = {"left_id": review_id, "right_id": second_id}
                    go("/ui/06-version-diff/?" + urlencode(tour_comparison))
                    page.wait_for_function(
                        "() => ['diff-left-review', 'diff-right-review'].every(id => document.querySelector('#' + id + ' input')?.value)",
                        timeout=30000,
                    )
                    page.locator("#diff-compare").click(timeout=30000)
                    change = page.locator("#diff-result .od-diff-counts")
                    expect(change).to_be_visible(timeout=35000)
                    counts = [int(change.locator(f".diff-{kind} .numeric").inner_text()) for kind in ("add","remove","change")]
                    assert counts == [0,0,0]
                    row["version_comparison"] = {"left_review_id": review_id, "right_review_id": second_id,
                                                 "same_original_uploaded_twice":True,
                                                 "changed": sum(counts)}
                    go("/ui/09-obligation/")
                    expect(page.locator("#obligation-rows")).to_be_visible(timeout=25000)
                    date = api("/api/contracts/"+contract_id+"/due-date")
                    reminder_run = context.request.post(self.origin + "/api/reminders/run", timeout=30000)
                    assert reminder_run.status == 200
                    obligations = api("/api/obligations")
                    assert isinstance(obligations["items"], list) and isinstance(obligations["notifications"], list)
                    row["reminders"] = {"date_candidate_status": date.get("status"), "items": len(obligations["items"]),
                                        "notifications": len(obligations["notifications"]), "saved_in_this_scene": 0,
                                        "manual_check_status": reminder_run.status,
                                        "scope": "核对真实日期候选、列表和手动检查，等待人工确认后才保存义务"}
                    self.capture(page, row)

                with self.scene(7, (ROOT/W45/"checks.json", ROOT/W45/"w45_human_eval.json", ROOT/EVIDENCE/"W44/checks.json")) as row:
                    w45 = json_read(ROOT/W45/"checks.json")
                    human = json_read(ROOT/W45/"w45_human_eval.json")
                    w44 = json_read(ROOT/EVIDENCE/"W44/checks.json")
                    summary = {"regression": w45["gates"]["G1"], "number_gate": w45["gates"]["G2"],
                               "recorded_entries": w45["gates"]["G6"]["recorded_entries"],
                               "recorded_pair_positions": w45["gates"]["G6"]["recorded_pair_positions"],
                               "human_reviewed": human["human_reviewed"], "accuracy": human["accuracy"],
                               "human_denominators": {f: x["judged_pairs"] for f,x in human["fields"].items()},
                               "historical_w44_screenshots": w44["e2e_selected"]["shot_count"]}
                    content = self.workspace/"effect-and-limits.html"
                    content.write_text("<!doctype html><meta charset=utf-8><h1>效果与边界</h1><pre>"
                                       +escape(json.dumps(summary,ensure_ascii=False,indent=2))+"</pre>",encoding="utf-8")
                    row["receipt_values"] = summary
                    row["offline"] = offline_view(browser, content)
                    self.state.setdefault("offline", row["offline"])

                if TOUR_ENABLED:
                    for index, (slug, route, _, _) in enumerate(TOUR, start=len(DEFAULT_SCENES)):
                        with self.scene(index, ()) as row:
                            row["tour_page"], row["tour_slug"] = route, slug
                            if slug in {"review", "collaboration", "report"} and review_id:
                                route += "?" + urlencode({"review_id": review_id})
                            elif slug == "version-diff" and tour_comparison:
                                route += "?" + urlencode(tour_comparison)
                            go(route)
                            expect(page.get_by_role("heading", level=1).first).to_be_visible(timeout=30000)
                            self.capture(page, row)
            finally:
                context.close()
                self.state["browser_blocked_external"] = sorted(value or "unknown" for value in rejected)


def prepare_project(scratch):
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    names = subprocess.check_output(["git","ls-files","-z","--","src"],cwd=ROOT).decode("utf-8").split("\0")
    project = scratch/"project"
    validation.create_project({"head":head,"source_files":{name:digest(ROOT/name) for name in names if name}},
                              scratch,project,scratch/"source.tar")
    for directory in ("data/processed","indexes"):
        shutil.copytree(ROOT/R5/directory,project/R5/directory)
    for path in sorted((project/R5/"indexes").glob("snapshot-*/manifest.json")):
        value = json_read(path)
        value["index_directory"] = str(path.parent)
        if value.get("fingerprint_version")=="eligible-records-v2":
            value["laws_path"] = str(project/R5/"data/processed/laws.jsonl")
        path.write_text(json.dumps(value,ensure_ascii=False,sort_keys=True)+"\n",encoding="utf-8",newline="\n")
    (project/".git").write_text("gitdir: "+str(ROOT/".git")+"\n",encoding="utf-8")
    shutil.copy2(Path(__file__),project/"scripts/w46_demo_rehearsal.py")
    return project


def write_demo(out, result):
    out.mkdir(parents=True,exist_ok=True)
    if any((out/name).exists() for name in ("demo_rehearsal.json","demo_rehearsal.md","demo_scenes")):
        raise FileExistsError("Select a new W46 evidence output.")
    scene_root = out/"demo_scenes"
    scene_root.mkdir()
    for row in result["scenes"]:
        receipt = scene_root/f"{row['number']:02d}_{row['key']}.json"
        row["artifact"] = receipt.relative_to(ROOT).as_posix()
        save_new(receipt,row)
    save_new(out/"demo_rehearsal.json",result)
    pre = result["preflight"]
    lines = ["# W46 演示演练", "", "录屏预算为 20 分钟，各镜头实跑秒数另列。", "",
             "## 录前检查", "",
             f"- MySQL 程序可用 {pre['mysql']['available']}，独占实例就绪 {result['isolated_mysql_ready']}。",
             f"- r5 快照文件就绪 {pre['index']['files_ready']}，实跑复用 {result['index_reused']}。",
             f"- 指定合同在位 {pre['inputs']['contract']['exists']}，指定扫描件在位 {pre['inputs']['scan']['exists']}。",
             f"- W45 缓存实读 {pre['cache']['recorded_entries']} 条记录。Chrome 断网验证 {result['offline']}。",
             "- 现场录屏需保留未知、OCR 降级和无日期状态。应用业务交互走本机回环，离线 HTML 在真实断网视图打开。",
             "", "| 镜头 | 结果 | 实跑秒 | 录屏预算分钟 | 证据 |", "| --- | --- | ---: | ---: | --- |"]
    for row in result["scenes"]:
        lines.append(f"| {row['title']} | {row['status']} | {row['seconds']} | {row['budget_minutes']} | [{row['key']}](demo_scenes/{Path(row['artifact']).name}) |")
    lines += ["","## 风险与处置",""]
    for row in result["scenes"]:
        if row["failure"]:
            lines.append(f"- {row['title']}。{row['failure']['message']} {row['failure']['next_step']}")
    lines += ["","履约展示按可用日期与通知记录呈现。版本对比只使用实际保存的两次审查。真实邮件与长期调度未纳入本场演练。",""]
    with (out/"demo_rehearsal.md").open("x",encoding="utf-8",newline="\n") as stream:
        stream.write("\n".join(lines))


def command_run(out):
    pre = read_preflight(ROOT)
    scratch = Path(tempfile.mkdtemp(prefix="w46-demo-")).resolve()
    if scratch.is_relative_to(ROOT):
        raise ValueError("The demo workspace must be outside the repository.")
    project = prepare_project(scratch)
    worker = scratch/"worker"
    log = scratch/"worker-supervisor"
    log.mkdir()
    runner = load_validation_runner(ROOT)
    began = time.perf_counter()
    worker_args = ["scripts/w46_demo_rehearsal.py", "--worker", str(worker),
                   "--scan-pdf", pre["inputs"]["scan"]["path"], "--ocr-threads",
                   os.environ.get(OCR_THREADS_VARIABLE, "4")]
    if VIDEO["dir"]:
        worker_args += ["--video-dir", str(VIDEO["dir"]), "--hold-seconds", str(VIDEO["hold"])]
        recorder_cache = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
        if recorder_cache:
            worker_args += ["--video-browser-cache", recorder_cache]
    if VIEWPORT != DEFAULT_VIEWPORT:
        worker_args += ["--viewport", f"{VIEWPORT[0]}x{VIEWPORT[1]}"]
    if TOUR_ENABLED:
        worker_args.append("--tour")
    runner.job(log, worker_args, project)
    execution = json_read(log/"command.json")
    receipt = worker/"checks.json"
    state = json_read(receipt) if receipt.is_file() else {}
    scenes = state.get("scenes") or []
    for i in range(len(scenes), len(SCENES)):
        key,title,budget,steps,advice = SCENES[i]
        errors = state.get("errors") or []
        scenes.append({"number":i+1,"key":key,"title":title,"budget_minutes":budget,"steps":list(steps),
                       "inputs":[],"status":"failed","seconds":None,"failure":{
                           "type":"prerequisite","message":execution["memory_stop"] or (errors[0]["message"] if errors else "演练进程提前退出"),
                           "next_step":advice}})
    for row in scenes:
        if row["status"] == "running":
            row.update(status="failed",seconds=None,failure={"type":"interrupted","message":"当前步骤未结束",
                                                              "next_step":"查看独占演练日志和资源守护收据。"})
    offline = state.get("offline")
    results = {
        "preflight":pre, "scenes":scenes, "offline":offline,
        "navigator_online":offline["navigator_online"] if offline else None,
        "external_requests":state.get("external_requests"), "provider_response_calls":state.get("provider_response_calls"),
        "blocked_external_attempts":execution["blocked_external_attempts"],
        "browser_blocked_external":state.get("browser_blocked_external"),
        "isolated_mysql_ready":(worker/"server_configuration.json").is_file(),
        "index_reused":(worker/"server_configuration.json").is_file(),
        "product_e2e_upload":scenes[0]["status"]=="ok", "worker_exit_code":execution["exit_code"],
        "memory_stop":execution["memory_stop"], "process_lifetime_peaks":execution["process_lifetime_peaks"],
        "seconds":round(time.perf_counter()-began,3), "worker_receipt":str(receipt) if receipt.is_file() else None,
        "worker_supervisor_receipt":str(log/"command.json"),
    }
    tour_passed = all(row["status"] == "ok" for row in scenes[len(DEFAULT_SCENES):])
    results["passed"] = (len(scenes)==len(SCENES) and tour_passed and results["product_e2e_upload"] and offline is not None
                         and results["navigator_online"] is False and results["external_requests"] == 0
                         and results["provider_response_calls"] == 0 and execution["blocked_external_attempts"] == 0
                         and state.get("browser_blocked_external")==[] and execution["exit_code"] == 0)
    write_demo(out,results)
    print(json.dumps({key:results[key] for key in ("passed","product_e2e_upload","navigator_online","external_requests",
                                                  "worker_exit_code","seconds")},ensure_ascii=False))
    return 0 if results["passed"] else 1


def main(argv=None):
    global SCENES, TOUR_ENABLED, VIEWPORT
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check",action="store_true")
    mode.add_argument("--run",action="store_true")
    mode.add_argument("--worker",type=Path,help=argparse.SUPPRESS)
    p.add_argument("--scan-pdf", type=Path, help=argparse.SUPPRESS)
    p.add_argument("--ocr-threads", default="4", help=argparse.SUPPRESS)
    p.add_argument("--out-dir",type=Path,default=ROOT/EVIDENCE/"W46")
    p.add_argument("--video-dir", type=Path, help="Record native-resolution WebM files in this directory.")
    p.add_argument("--hold-seconds", type=float, default=0.0, help="Pause after each scene. Default: 0.")
    p.add_argument("--viewport", type=viewport_size, default=DEFAULT_VIEWPORT, metavar="WIDTHxHEIGHT")
    p.add_argument("--tour", action="store_true", help="Append a tour of the ten application pages.")
    p.add_argument("--video-browser-cache", help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    if not isfinite(args.hold_seconds) or args.hold_seconds < 0:
        p.error("--hold-seconds must be finite and non-negative")
    if args.video_browser_cache and (not args.worker or not args.video_dir):
        p.error("--video-browser-cache is only for an isolated recording worker")
    VIDEO.update(dir=args.video_dir.resolve() if args.video_dir else None, hold=args.hold_seconds, t0=None)
    VIEWPORT = args.viewport
    TOUR_ENABLED = args.tour
    SCENES = DEFAULT_SCENES
    if TOUR_ENABLED:
        SCENES += tuple((f"tour-{slug}", title, 1, tuple(steps), "核对巡览页。") for slug, _, title, steps in TOUR)
    if args.worker:
        original = Path(os.environ["W40_ORIGINAL_ROOT"]).resolve()
        target = args.worker.resolve()
        if (ROOT == original or ROOT.is_relative_to(original) or (ROOT/".env").exists()
                or target.is_relative_to(original) or target.parent!=ROOT.parent):
            p.error("Worker requires an external isolated source copy and output.")
        local_network_only()
        if args.video_browser_cache:
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = args.video_browser_cache
        harness = Rehearsal(target, ROOT.parent/"owned-mysql", source_repo=original,
                            scan=args.scan_pdf or scan_input(original), ocr_threads=args.ocr_threads)
        with recording_cursor():
            return harness.execute()
    if args.check:
        print(json.dumps(check(ROOT),ensure_ascii=False,indent=2))
        return 0
    out = args.out_dir.resolve()
    if not any(out.is_relative_to(ROOT/EVIDENCE/wave) for wave in ("W46", "W46b")):
        p.error("Select an output inside the W46 or W46b evidence directory.")
    if any((out/name).exists() for name in ("demo_rehearsal.json","demo_rehearsal.md","demo_scenes")):
        p.error("Select a new W46 evidence output.")
    return command_run(out)


if __name__ == "__main__":
    raise SystemExit(main())
