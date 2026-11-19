"""Recheck the workspace with owned MySQL, system Chrome and a copied r5 index."""
from __future__ import annotations

import argparse
from base64 import b64decode
from collections import Counter
from contextlib import closing
from datetime import datetime
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
R5 = Path(".runtime/w29/narrow-20261111-r5")
FORMAL_LAWS = Path("data/processed/laws.jsonl")
FORMAL_INDEX = Path("data/indexes/laws-chroma")
CACHE = Path(".runtime/direction-cache")
EVIDENCE = Path("docs/reports/evidence/W49/e2e_recheck")
DEFAULT_FIRST = ROOT / "data/raw/chinese_contracts/beijing-official-contracts/originals/67e646e941ecec12898cad9e.pdf"
DEFAULT_DEMO = Path("D:/Yuki/logs/contract_pool_20261117/files/99e00c3082280c1a.pdf")
CHROME_FLAGS = (
    "--disable-background-networking", "--disable-component-update", "--disable-sync",
    "--no-first-run", "--proxy-server=http://127.0.0.1:9", "--proxy-bypass-list=127.0.0.1;localhost",
    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost",
)


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def digest(path):
    with Path(path).open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def tree(directory):
    if not directory.is_dir():
        raise FileNotFoundError(directory)
    return {item.relative_to(directory).as_posix(): digest(item)
            for item in sorted(directory.rglob("*")) if item.is_file()}


def seal(mapping):
    return sha256(json.dumps(mapping, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def write_json(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False)
        stream.write("\n")


def protect(artifact):
    """Permit loopback except the primary port, and keep direction cache read-only."""
    original = Path(os.environ["W40_ORIGINAL_ROOT"]).resolve()
    protected = (original, (ROOT / CACHE).resolve())

    def audit(event, args):
        if event in {"socket.connect", "socket.getaddrinfo"}:
            endpoint = args[1] if event == "socket.connect" else args[0]
            host = endpoint[0] if isinstance(endpoint, tuple) else endpoint
            port = endpoint[1] if isinstance(endpoint, tuple) and len(endpoint) >= 2 else args[1] if event == "socket.getaddrinfo" else None
            if host not in {None, "127.0.0.1", "localhost", "::1", b"127.0.0.1", b"localhost", b"::1"} or port == 3306:
                with artifact.open("a", encoding="utf-8") as log:
                    log.write(json.dumps({"audit_event": event, "host": str(host), "port": port}) + "\n")
                raise RuntimeError("W49 allows only non-primary loopback connections")
        if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
            writes = bool(args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC))
            path = Path(os.fsdecode(args[0]))
            if writes or path.name.casefold() == ".env":
                resolved = path.resolve()
                if resolved == original / ".env":
                    raise PermissionError("Original project credentials are outside the test scope")
                if writes and any(resolved.is_relative_to(directory) for directory in protected):
                    raise PermissionError("Original project and copied direction responses are read-only")

    sys.addaudithook(audit)


def stage(project):
    for directory in ("src", "scripts", "docs/design", "docs/reports/evidence/W29/citation_map_20261110",
                      "docs/reports/evidence/W29/citation_map_20261111_v3_r5",
                      R5 / "data/processed", R5 / "indexes", CACHE):
        shutil.copytree(ROOT / directory, project / directory, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    dataset = Path("data/eval/w11_version_pairs_complete.json")
    (project / dataset).parent.mkdir(parents=True)
    shutil.copy2(ROOT / dataset, project / dataset)
    (project / FORMAL_LAWS).parent.mkdir(parents=True)
    shutil.copy2(ROOT / FORMAL_LAWS, project / FORMAL_LAWS)
    for manifest in (project / R5 / "indexes").glob("snapshot-*/manifest.json"):
        data = json.loads(manifest.read_bytes())
        data.update(index_directory=str(manifest.parent), laws_path=str(project / R5 / "data/processed/laws.jsonl"))
        manifest.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    subprocess.run(["git", "init", "--quiet", str(project)], check=True)
    (project / ".git/objects/info/alternates").write_text((ROOT / ".git/objects").as_posix() + "\n",
                                                        encoding="utf-8", newline="\n")
    subprocess.run(["git", "-C", str(project), "update-ref", "HEAD", head], check=True)
    return head


def serve(argv):
    """Observe the product callback's actual return without changing that return."""
    from threading import Lock
    from unittest.mock import patch
    from src.services.direction import DirectionAnnotator, FIELDS
    from scripts.w44_e2e_server import main as w44_server

    protect(Path(os.environ["W49_PYTHON_NETWORK"]))
    annotate = DirectionAnnotator.annotate
    evidence = Path(os.environ["W49_DIRECTIONS"])
    lock = Lock()

    def observe(annotator, payload):
        result = annotate(annotator, payload)
        provenance = result.get("provenance", [])
        cached = [row for row in provenance if row.get("status") == "cached" and row.get("is_real_model_response") is True]
        observed = {
            "review_id": payload["review_id"],
            "pairs": len(result.get("items", [])),
            "matched_pairs": len(cached),
            "determinate_items": sum(any(item.get(field) != "不确定" for field in FIELDS) for item in result.get("items", [])),
            "field_coverage": result.get("field_coverage"),
            "origin_counts": dict(Counter(row.get("origin") or "fallback" for row in provenance)),
            "fallback_reasons": dict(Counter(row.get("reason") for row in provenance if row.get("reason"))),
            "models": sorted(set(row["model"] for row in cached)),
            "cache_keys": [row["cache_key"] for row in cached],
            "cache_sha256": [row["cache_sha256"] for row in cached],
            "provider_response_calls": result["provider_response_calls"],
            "external_requests": result["external_requests"],
        }
        with lock, evidence.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(observed, ensure_ascii=False) + "\n")
        return result

    sys.argv = ["w44_e2e_server.py", *argv]
    with patch.object(DirectionAnnotator, "annotate", observe):
        return w44_server()


def worker(args):
    from pypdf import PdfReader
    from playwright.sync_api import expect, sync_playwright
    from scripts.w44_e2e_walkthrough import W44Walkthrough, shared

    base = ROOT.parent
    protect(base / "python-network.jsonl")
    if (ROOT / ".env").exists() or not base.name.startswith("w49-e2e-"):
        raise ValueError("require an isolated worker checkout")

    class Walkthrough(W44Walkthrough):
        def __init__(self):
            super().__init__(base / "worker-evidence", base / "owned-mysql")
            self.db_port = args.db_port or self.db_port
            self.app_port = args.app_port or self.app_port
            if {self.db_port, self.app_port} & {0, 3306} or self.db_port == self.app_port:
                raise ValueError("two distinct non-primary ports required")
            self.origin = f"http://127.0.0.1:{self.app_port}"
            self.state.update(db_port=self.db_port, app_port=self.app_port, inputs=[], clicks=[], exports=[],
                              mysql_executable=str(shared.MYSQL), browser_executable=str(shared.CHROME))
            self.state.pop("actual_model", None)
            self.created_schema = False
            self.browser_attempts = []
            self.direction_path = self.output / "direction-returns.jsonl"
            for folder in ("screenshots", "exports"):
                (self.output / folder).mkdir()

        def prepare(self):
            super().prepare()
            self.created_schema = True
            self.environment.update(
                CONTRACT_REVIEW_DIRECTION_MODEL="deepseek-flash", CONTRACT_REVIEW_DIRECTION_MODEL_ALIAS="deepseek-flash",
                W40_ORIGINAL_ROOT=os.environ["W40_ORIGINAL_ROOT"], W49_DIRECTIONS=str(self.direction_path),
                W49_PYTHON_NETWORK=str(base / "python-network.jsonl"), PYTHONUTF8="1",
                PYTHONDONTWRITEBYTECODE="1", TEMP=str(base), TMP=str(base),
                GRADIO_ANALYTICS_ENABLED="False", ANONYMIZED_TELEMETRY="False",
                LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false",
            )

        def start(self):
            command = [sys.executable, "-B", "scripts/w49_e2e_recheck.py", "--server",
                       "--workspace", str(self.workspace), "--port", str(self.app_port),
                       "--evidence", str(self.output)]
            with self.step("启动实际 Gradio 并复用物理索引副本", command) as row:
                self.mysql_listener()
                with (self.logs / "service.txt").open("xb") as log:
                    self.app = subprocess.Popen(command, cwd=ROOT, env=self.environment, stdout=log,
                        stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
                deadline = time.monotonic() + 150
                while self.app.poll() is None and time.monotonic() < deadline:
                    try:
                        health = self.request_health()
                        if health.get("status") == "ready":
                            break
                    except OSError:
                        pass
                    time.sleep(.4)
                else:
                    raise RuntimeError("the owned app did not reach readiness")
                config = json.loads((self.output / "server_configuration.json").read_bytes())
                listener = self.listeners(self.app_port)
                service_log = (self.logs / "service.txt").read_text("utf-8", errors="replace")
                server_pids = {int(pid) for pid in re.findall(r"Started server process \[(\d+)\]", service_log)}
                assert len(listener) == 1 and listener[0]["pid"] in server_pids, "listener must belong to the owned uvicorn log"
                assert config["db"]["name"] == self.db_name and config["db"]["port"] == self.db_port, "active MySQL schema mismatch"
                assert health["build_mode"] == "reused" and health["database"]["status"] == "ready", "snapshot or MySQL not ready"
                self.state["retrieval"] = {"scope": "existing r5 snapshot", "as_of": config["as_of"],
                    "ranking": config["ranking"], "index": config["index"], "laws_sha256": config["laws_sha256"]}
                row.update(launch_pid=self.app.pid, service_pid=listener[0]["pid"], listener=listener)

        def inspect_review(self, review_id):
            with self.connection() as connection:
                self.identity(connection)
                with connection.cursor() as cursor:
                    cursor.execute(f"SELECT result_json FROM {self.db_name}.reviews WHERE id=%s", (review_id,))
                    row = cursor.fetchone()
            assert row
            result = json.loads(row[0])
            assert result["llm_result"]["attempted_calls"] == 0
            return result

        def capture(self, page, proof, keyword, label, *, click=True):
            expect(proof).to_be_visible(timeout=45000)
            expect(proof).to_contain_text(keyword, timeout=45000)
            proof.evaluate("(element) => element.scrollIntoView({block: 'nearest', behavior: 'instant'})")
            entry = {"step": label, "url": page.url, "visible_assertion": keyword}
            if click:
                self.state["clicks"].append(entry.copy())
            index = len(self.state["shots"]) + 1
            file = self.output / "screenshots" / f"{index:02d}.png"
            # Capture the visible Chrome surface after the DOM assertion.
            # Playwright's screenshot wrapper can wait forever on web fonts.
            session = page.context.new_cdp_session(page)
            try:
                rendered = session.send("Page.captureScreenshot", {"format": "png", "fromSurface": True})
            finally:
                session.detach()
            with file.open("xb") as image:
                image.write(b64decode(rendered["data"], validate=True))
            self.state["shots"].append({**entry, "path": file.relative_to(self.output).as_posix(),
                                       "sha256": digest(file), "bytes": file.stat().st_size, "valid": True})
            self.save()

        def browser(self):
            if self.listeners(9):
                raise RuntimeError("the Chrome denial proxy requires local port 9 to be unused")

            def network(route):
                url = urlsplit(route.request.url)
                if url.scheme in {"file", "data", "about", "blob"} or route.request.url.startswith(self.origin + "/"):
                    route.continue_()
                else:
                    self.browser_attempts.append({"scheme": url.scheme, "host": url.hostname})
                    route.abort()

            with sync_playwright() as driver, closing(driver.chromium.launch(
                    executable_path=str(shared.CHROME), headless=True, args=CHROME_FLAGS)) as browser:
                self.state["chrome_version"] = browser.version
                with closing(browser.new_context(viewport={"width": 1440, "height": 970}, locale="zh-CN",
                                                 accept_downloads=True, service_workers="block",
                                                 reduced_motion="reduce")) as context:
                    context.route("**/*", network)
                    page = context.new_page()
                    page.on("pageerror", lambda error: self.state.setdefault("browser_script_errors", []).append(str(error)[:300]))
                    page.on("response", lambda response: self.state.setdefault("browser_http_errors", []).append(
                        {"path": urlsplit(response.url).path, "status": response.status}) if response.status >= 400 else None)
                    page.goto(self.origin + "/ui/01-dashboard/", wait_until="domcontentloaded", timeout=45000)
                    expect(page.locator("[data-identity-name]")).to_have_text("游客", timeout=30000)

                    def press(control):
                        expect(control).to_be_visible(timeout=45000)
                        expect(control).to_be_enabled(timeout=45000)
                        point = control.evaluate("""element => {
                            element.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'});
                            const rect = element.getBoundingClientRect();
                            const x = (Math.max(0, rect.left) + Math.min(innerWidth, rect.right)) / 2;
                            const y = (Math.max(0, rect.top) + Math.min(innerHeight, rect.bottom)) / 2;
                            if (!element.contains(document.elementFromPoint(x, y))) {
                                throw new Error('Chrome click target is covered: ' + element.id);
                            }
                            return [x, y];
                        }""")
                        page.mouse.click(*point)

                    def follow(link):
                        destination = link.get_attribute("href")
                        press(link)
                        page.wait_for_url(lambda url: urlsplit(url).path == urlsplit(destination).path
                                          and urlsplit(url).query == urlsplit(destination).query,
                                          wait_until="domcontentloaded", timeout=30000)

                    def diagnose(page_name):
                        self.state.setdefault("browser_diagnostics", {})[page_name] = page.evaluate("""() => ({
                            path: location.pathname, title: document.title, ready: document.readyState,
                            body: document.body.innerText.slice(0, 700)
                        })""")

                    def nav(path):
                        press(page.locator(f'.nav-link[href="{path}"]'))
                        page.wait_for_url("**" + path, wait_until="domcontentloaded", timeout=45000)

                    def tab(title):
                        press(page.get_by_role("tab", name=title, exact=True))

                    def upload(file, label):
                        nav("/ui/02-upload/")
                        picker = page.locator("#workspace-contract-file input[type=file]")
                        picker.set_input_files(str(file))
                        expect(page.locator("#workspace-contract-file").get_by_text(file.name, exact=False).first
                               ).to_be_visible(timeout=30000)
                        press(page.locator("#workspace-review-submit"))
                        output = page.locator("#workspace-review-result")
                        link = output.get_by_role("link", name="查看本次合规报告", exact=True)
                        expect(link).to_be_visible(timeout=180000)
                        self.capture(page, output, "本次审查已返回", "上传审查 " + label)
                        review_id = parse_qs(urlsplit(link.get_attribute("href")).query)["review_id"][0]
                        record = self.inspect_review(review_id)
                        rule = record["rule_result"]
                        assert record["input_sha256"] == digest(file) and rule["text"].strip() and rule["clauses"]
                        assert self.review_owner(review_id) == "anonymous"
                        reader = PdfReader(file)
                        self.state["inputs"].append({"path": str(file), "sha256": record["input_sha256"],
                            "pdf_pages": len(reader.pages), "bytes": file.stat().st_size, "review_id": review_id,
                            "extracted_chars": len(rule["text"]), "clauses": len(rule["clauses"]),
                            "llm_attempted_calls": record["llm_result"]["attempted_calls"]})
                        return review_id, output

                    with self.step("真实 PDF 一", ["system Chrome file picker and workspace buttons"]):
                        first_id, output = upload(args.contract_first, "公开工程合同")
                        follow(output.get_by_role("link", name="查看本次合规报告", exact=True))
                        summary = page.locator("#workspace-report-summary")
                        try:
                            expect(summary).to_contain_text(args.contract_first.name, timeout=45000)
                            self.capture(page, summary, "抽取条款", "打开第一份合同报告")
                        except AssertionError:
                            diagnose("first_report")
                            raise
                        follow(page.get_by_role("link", name="查看本次协作", exact=True))
                        collaboration = page.locator("#collaboration-current-input")
                        expect(collaboration).to_contain_text(args.contract_first.name, timeout=45000)
                        self.capture(page, collaboration, "本次文件", "打开本次协作记录")
                        press(page.get_by_text("实际运行事件（按返回顺序）", exact=True))
                        events = page.locator("#workspace-collaboration-events textarea")
                        expect(events).not_to_have_value("", timeout=30000)
                        expect(events).not_to_have_value("暂无本次运行事件。")
                        self.capture(page, page.get_by_text("实际运行事件（按返回顺序）", exact=True), "实际运行事件", "展开本次运行事件")

                    with self.step("真实 PDF 二及独立证据页", ["real second upload, rule tabs, direction callback"]):
                        demo_id, output = upload(args.contract_demo, "公开商务合同")
                        follow(output.get_by_role("link", name="查看本次合规报告", exact=True))
                        summary = page.locator("#workspace-report-summary")
                        expect(summary).to_contain_text(args.contract_demo.name, timeout=45000)
                        self.capture(page, summary, "结果标识", "查看商务合同报告")
                        tab("技术详情")
                        self.capture(page, page.locator("#workspace-report-raw"), "复核意见", "查看原始逐条规则")
                        tab("规则信号")
                        self.capture(page, page.locator("#workspace-report-display"), "规则信号", "查看实际规则信号")
                        tab("报告正文")
                        self.capture(page, page.locator("#workspace-report-body"), "审查报告", "打开完整报告正文")
                        tab("方向标注")
                        press(page.locator("#direction-read"))
                        panel = page.locator("#workspace-direction")
                        expect(panel).to_contain_text("候选对", timeout=60000)
                        visible = [item for item in panel.locator("article").all()
                                   if any(value.strip() != "不确定" for value in item.locator("dd").all_inner_texts())]
                        observed = [json.loads(line) for line in self.direction_path.read_text("utf-8").splitlines()]
                        direction = next(entry for entry in observed if entry["review_id"] == demo_id)
                        assert direction["determinate_items"] == len(visible) and direction["provider_response_calls"] == 0
                        direction.update(status="pass" if visible else "skipped", configured_model="deepseek-flash",
                                         configured_alias="deepseek-flash", source=str(CACHE))
                        assert not visible or direction["matched_pairs"] > 0
                        self.state["direction"] = direction
                        self.capture(page, (visible[0].locator("dt").first if visible else panel.locator("p").nth(1)),
                                     "承担主体" if visible else "全部不确定", "从报告读取方向标注")

                    with self.step("标准报告下载及实际断网打开", ["real report export links and offline Chromium context"]):
                        confirmation = page.locator("#report-export-confirm input")
                        press(confirmation)
                        expect(confirmation).to_be_checked()
                        press(page.locator("#report-export"))
                        confirm = page.get_by_role("link", name="下载离线 HTML 报告", exact=True)
                        self.capture(page, confirm, "下载离线 HTML 报告", "确认并生成双格式下载链接")
                        for name, suffix in (("下载真实 Markdown 报告", "md"), ("下载离线 HTML 报告", "html")):
                            with page.expect_download(timeout=40000) as downloaded:
                                press(page.get_by_role("link", name=name, exact=True))
                            target = self.output / "exports" / ("review." + suffix)
                            downloaded.value.save_as(str(target))
                            assert target.stat().st_size > 0
                            self.state["exports"].append({"path": target.relative_to(self.output).as_posix(),
                                "url": downloaded.value.url, "bytes": target.stat().st_size, "sha256": digest(target)})
                            self.state["clicks"].append({"step": name, "url": page.url, "visible_assertion": name})
                        with closing(browser.new_context(offline=True, viewport={"width": 1440, "height": 970},
                                                         service_workers="block")) as offline:
                            def offline_network(route):
                                url = urlsplit(route.request.url)
                                if url.scheme in {"file", "data", "about", "blob"}:
                                    route.continue_()
                                else:
                                    self.browser_attempts.append({"scheme": url.scheme, "host": url.hostname})
                                    route.abort()

                            offline.route("**/*", offline_network)
                            viewer = offline.new_page()
                            errors = []
                            viewer.on("pageerror", lambda error: errors.append(str(error)))
                            viewer.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
                            viewer.goto(target.as_uri(), wait_until="load", timeout=30000)
                            online = viewer.evaluate("navigator.onLine")
                            self.capture(viewer, viewer.locator("h1").first, "报告", "断网阅读下载的 HTML", click=False)
                            self.state["offline"] = {"navigator_onLine": online, "console_errors": errors,
                                "url": viewer.url}
                            assert online is False and not errors

                    with self.step("真实注册", ["submit account form after verifying the anonymous review flow"]):
                        press(page.locator('a[href="/account"]:visible').first)
                        form = page.locator("#account-controls form[action='/api/auth/register']")
                        form.locator("input[name=login]").fill(self.login)
                        form.locator("input[name=password]").fill(self.login_password)
                        press(form.get_by_role("button", name="注册", exact=True))
                        expect(page.locator("[data-identity-name]")).to_have_text(self.login, timeout=30000)
                        self.capture(page, page.get_by_role("heading", name="登录注册与账户维护"), "账户维护", "提交测试账户注册")
                        for identifier in (first_id, demo_id):
                            assert self.review_owner(identifier) == "anonymous", "registration must not claim reviews implicitly"

        def inventory(self):
            self.mysql_listener()
            with self.connection() as connection:
                identity = self.identity(connection)
                with connection.cursor() as cursor:
                    cursor.execute("SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s ORDER BY TABLE_NAME", (self.db_name,))
                    names = [entry[0] for entry in cursor.fetchall()]
                    counts = {}
                    for name in names:
                        assert re.fullmatch("[a-z_]+", name)
                        cursor.execute(f"SELECT COUNT(*) FROM {self.db_name}.{name}")
                        counts[name] = cursor.fetchone()[0]
            assert counts.get("reviews") == 2 and counts.get("users") == 1
            self.state["mysql"] = {"path": str(shared.MYSQL), "version": self.state["mysql_version"],
                "schema": self.db_name, "db_port": self.db_port, "app_port": self.app_port,
                "identity": identity, "table_row_counts": counts}

        def stop_app(self):
            if self.app is not None and self.app.poll() is None:
                with self.step("停止本轮 uvicorn 并确认端口释放", ["owned workspace stop marker"]) as row:
                    (self.workspace / "server-stop.request").touch()
                    try:
                        self.app.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        super().stop_app()
                    deadline = time.monotonic() + 5
                    while self.listeners(self.app_port) and time.monotonic() < deadline:
                        time.sleep(.15)
                    assert self.app.poll() is not None and not self.listeners(self.app_port)
                    row["exit_code"] = self.app.returncode

        def drop_schema(self):
            if not self.created_schema:
                return
            assert re.fullmatch(r"contract_review_e2e_[0-9a-f]{16,32}", self.db_name) and self.db_port != 3306
            with self.step("清理独占库并复查不存在", ["verify owned datadir and schema; DROP owned schema"]) as row:
                self.mysql_listener()
                with self.connection() as connection:
                    self.identity(connection)
                    with connection.cursor() as cursor:
                        cursor.execute(f"DROP DATABASE {self.db_name}")
                        cursor.execute("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=%s", (self.db_name,))
                        assert cursor.fetchone() is None
                self.state["schema_verified_absent"] = row["verified_absent"] = True

        def run(self):
            try:
                for phase in (self.preflight, self.prepare, self.start, self.browser, self.inventory):
                    phase()
            except (Exception, KeyboardInterrupt) as error:
                self.state["errors"].append({"type": type(error).__name__, "message": str(error)})
            finally:
                for phase in (self.stop_app, self.drop_schema, self.stop_mysql):
                    try:
                        phase()
                    except Exception as error:
                        self.state["errors"].append({"type": type(error).__name__, "message": str(error)})
                self.state["cleanup_ports"] = {"app": self.listeners(self.app_port), "db": self.listeners(self.db_port)}
                self.isolation["primary_listener_after"] = self.listeners(3306)
                self.state["owned_processes_stopped"] = all(p is None or p.poll() is not None for p in (self.app, self.mysql))
                self.state["browser_external_attempts"] = self.browser_attempts
                file = base / "python-network.jsonl"
                self.state["python_blocked_external_attempts"] = file.read_text("utf-8").splitlines() if file.exists() else []
                self.state["cache_copy_after"] = tree(ROOT / CACHE)
                self.state["completed"] = True
                self.save()
            return int(bool(self.state["errors"]))

    return Walkthrough().run()


def originals():
    return {"laws_sha256": digest(ROOT / FORMAL_LAWS), "index": tree(ROOT / FORMAL_INDEX), "cache": tree(ROOT / CACHE)}


def promote(args):
    output = args.output.resolve()
    if output.exists() or (output.is_relative_to(ROOT) and not output.is_relative_to(ROOT / EVIDENCE)):
        raise ValueError("choose a fresh W49 evidence directory")
    temporary_parent = args.temp_root.resolve()
    if temporary_parent.is_relative_to(ROOT):
        raise ValueError("temporary root must be outside the original checkout")
    inputs = [args.contract_first.resolve(), args.contract_demo.resolve()]
    if any(not item.is_file() or item.suffix.lower() != ".pdf" for item in inputs) or inputs[0] == inputs[1]:
        raise ValueError("two distinct real PDF files are required")
    before = originals()
    temporary_parent.mkdir(parents=True, exist_ok=True)
    ephemeral = Path(tempfile.mkdtemp(prefix="w49-e2e-", dir=temporary_parent)).resolve()
    assert ephemeral.parent == temporary_parent
    result = {}
    run_at = now()
    try:
        project = ephemeral / "project"
        project.mkdir()
        head = stage(project)
        assert tree(project / CACHE) == before["cache"]
        env = {key: value for key, value in os.environ.items()
               if key.upper() in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE",
                                  "LOCALAPPDATA", "APPDATA", "PROGRAMFILES", "COMSPEC", "PATHEXT")}
        env.update(W40_ORIGINAL_ROOT=str(ROOT), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
                   TEMP=str(ephemeral), TMP=str(ephemeral), HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                   GRADIO_ANALYTICS_ENABLED="False", ANONYMIZED_TELEMETRY="False")
        command = [sys.executable, "-B", "scripts/w49_e2e_recheck.py", "--worker",
                   "--contract-first", str(inputs[0]), "--contract-demo", str(inputs[1])]
        for name, port in (("--db-port", args.db_port), ("--app-port", args.app_port)):
            if port is not None:
                command.extend((name, str(port)))
        process = subprocess.run(command, cwd=project, env=env, check=False)
        observed = ephemeral / "worker-evidence"
        result = json.loads((observed / "checks.json").read_bytes())
        result["worker_exit_code"] = process.returncode
        result["runtime_code_head_with_opening_worktree"] = head
        output.mkdir(parents=True)
        for directory in ("screenshots", "exports"):
            shutil.copytree(observed / directory, output / directory)
    finally:
        # The ephemeral root is freshly created outside the repository. It is
        # the only directory this CLI may remove.
        assert ephemeral.resolve() == ephemeral and ephemeral.parent == temporary_parent and ephemeral.name.startswith("w49-e2e-")
        shutil.rmtree(ephemeral)
    after = originals()
    result["recorded_at"] = run_at
    result["cleanup_temp"] = {"owned_temp_root": str(ephemeral), "verified_absent": not ephemeral.exists()}
    result["formal"] = {"before": before, "after": after, "unchanged": before == after,
                        "index_tree_sha256": seal(before["index"]), "cache_tree_sha256": seal(before["cache"])}
    result["cache_copy_bytes_unchanged"] = result.pop("cache_copy_after", None) == before["cache"]
    direction = result.get("direction") or {}
    result["provider_response_calls"] = direction.get("provider_response_calls")
    result["external_requests"] = len(result["browser_external_attempts"]) + len(result["python_blocked_external_attempts"])
    result["accepted"] = bool(not result["errors"] and len(result["clicks"]) >= 12 and len(result["shots"]) >= 12
        and len(result["inputs"]) == 2 and len(result["exports"]) == 2 and result["offline"]["navigator_onLine"] is False
        and result["provider_response_calls"] == result["external_requests"] == 0 and before == after
        and result["schema_verified_absent"] and result["owned_processes_stopped"] and not any(result["cleanup_ports"].values())
        and not ephemeral.exists() and result["cache_copy_bytes_unchanged"])
    write_json(output / "rehearsal.json", result)
    print(f"accepted={result['accepted']} shots={len(result['shots'])} clicks={len(result['clicks'])} evidence={output}", flush=True)
    return int(not result["accepted"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "--server":
        return serve(argv[1:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract-first", type=Path, default=DEFAULT_FIRST)
    parser.add_argument("--contract-demo", type=Path, default=DEFAULT_DEMO)
    parser.add_argument("--db-port", type=int)
    parser.add_argument("--app-port", type=int)
    parser.add_argument("--output", type=Path, default=ROOT / EVIDENCE)
    parser.add_argument("--temp-root", type=Path, default=Path(tempfile.gettempdir()))
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    for port in (args.db_port, args.app_port):
        if port is not None and (not 1024 <= port <= 65535 or port == 3306):
            parser.error("port must be 1024–65535 and must exclude 3306")
    if args.db_port is not None and args.db_port == args.app_port:
        parser.error("ports must be distinct")
    return worker(args) if args.worker else promote(args)


if __name__ == "__main__":
    raise SystemExit(main())
