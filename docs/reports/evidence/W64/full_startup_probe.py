"""用隔离数据库和完整法规源核对建库、认证、首次建索引与报告导出。"""
from contextlib import closing
from hashlib import sha256
from http.client import HTTPException
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from urllib.request import ProxyHandler, build_opener
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

ROOT = Path.cwd().resolve()
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parents[1] / "W63")]
from restore_probe import (ENV_KEYS, FLAGS, IsolatedMySQL, browser_session, digest_file,
                           empty_instance_identity, free_port, go, listener_closed, stage_project, versions)


def initialize(instance, log, record):
    command = instance.options + ["--initialize-insecure", "--console", "--skip-log-bin",
                                  "--innodb-flush-log-at-trx-commit=2", "--sync-binlog=0",
                                  "--innodb-doublewrite=OFF"]
    record["initialize"] = {"command": command}
    start = time.monotonic()
    with log.open("xb") as stream:
        result = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, timeout=320, creationflags=FLAGS)
    record["initialize"].update(exit_code=result.returncode, seconds=round(time.monotonic() - start, 2))
    result.check_returncode()


def verify_database(project, env, instance, log, record):
    python = project / ".runtime/venv/Scripts/python.exe"
    command = [str(python), "-B", "scripts/prepare_database.py"]
    start = time.monotonic()
    with log.open("xb") as stream:
        result = subprocess.run(command, cwd=project, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                timeout=150, creationflags=FLAGS)
    schema = versions(instance)
    stdout = log.read_text("utf-8", errors="replace")
    record["database"] = {
        "command": command, "exit_code": result.returncode, "seconds": round(time.monotonic() - start, 2),
        "schema_versions": schema, "auth_ready": "database.health=ready auth=ready" in stdout,
    }
    assert result.returncode == 0 and schema == [1, 2, 4] and record["database"]["auth_ready"], "隔离库认证未就绪"


def wait_for_index(project, url, child, start, record):
    opener = build_opener(ProxyHandler({}))
    deadline = start + 1500
    signal = None
    sample_second = -45
    progress = record["index_progress"] = []
    index_root = project / "data/indexes/laws-chroma"
    while time.monotonic() < deadline and child.poll() is None:
        second = round(time.monotonic() - start, 2)
        try:
            with opener.open(url + "/api/health", timeout=4) as response:
                health = json.load(response)
        except (OSError, HTTPException, ValueError):
            time.sleep(1)
            continue
        if signal != health["status"] or second - sample_second >= 45:
            worker = {}
            files = list((project / ".runtime/index-preparation").glob("*.json"))
            if files:
                try:
                    observed = json.loads(max(files, key=lambda p: p.stat().st_mtime).read_text("utf-8"))
                    worker = {key: observed.get(key) for key in ("phase", "status", "resource_controls")}
                except (OSError, ValueError):
                    pass
            sizes = []
            for file in index_root.glob("snapshot-*/chroma/chroma.sqlite3"):
                try:
                    sizes.append(file.stat().st_size)
                except OSError:
                    pass
            entry = {"elapsed_seconds": second, "status": health["status"], "index_sqlite_bytes": max(sizes, default=0),
                     "database": health["database"]["status"], "worker": worker}
            progress.append(entry)
            print(json.dumps(entry, ensure_ascii=False), flush=True)
            signal, sample_second = health["status"], second
        if health["status"] == "failed":
            raise RuntimeError(health["message"])
        if health["status"] == "ready":
            return health
        time.sleep(1.5)
    raise TimeoutError(f"索引观测未到 ready，末状态 {signal}，启动器退出码 {child.poll()}")


def exercise(url, public_sample, chrome):
    with sync_playwright() as playwright, closing(playwright.chromium.launch(
            executable_path=str(chrome), headless=True,
            args=["--no-proxy-server", "--disable-background-networking"])) as browser, browser_session(browser, url) as context:
        page = context.new_page()
        go(page, url, "/ui/01-dashboard/")
        expect(page.get_by_role("heading", name="合同合规审查工作台", exact=True)).to_be_visible(timeout=45000)
        go(page, url, "/ui/02-upload/")
        picker = page.locator("#workspace-contract-file")
        picker.locator("input[type=file]").set_input_files(public_sample)
        expect(picker).to_contain_text(public_sample.name, timeout=45000)
        page.locator("#workspace-review-submit").click()
        link = page.locator("#workspace-review-result").get_by_role("link", name="查看本次合规报告", exact=True)
        expect(link).to_be_visible(timeout=180000)
        review = link.get_attribute("href").split("review_id=", 1)[1]
        go(page, url, "/ui/05-report/", {"review_id": review})
        expect(page.locator("#workspace-report-summary")).to_contain_text(review, timeout=45000)
        api = context.request
        result = api.get(url + f"/api/review/{review}")
        assert result.ok
        data = result.json()
        findings = data["rule_result"]["compliance_result"]["findings"]
        assert data["llm_result"]["attempted_calls"] == 0 and findings
        candidates = sum(len(item.get("candidates") or []) for item in findings)
        assert candidates > 0
        library = api.get(url + "/api/contracts").json()["items"]
        assert len(library) == 1 and library[0]["review_count"] == 1
        result = {}
        for label, suffix in (("markdown", ""), ("html", ".html")):
            response = api.get(url + f"/api/review/{review}/report" + suffix)
            assert response.ok and response.body()
            result[label] = {"status": response.status, "bytes": len(response.body()),
                             "sha256": sha256(response.body()).hexdigest()}
        return {"browser_upload": True, "report_visible": True, "anonymous_persisted": True,
                "findings": len(findings), "candidate_occurrences": candidates, "exports": result}


def clear_readonly(operation, filename, error):
    if not isinstance(error[1], PermissionError):
        raise error[1]
    Path(filename).chmod(stat.S_IREAD | stat.S_IWRITE)
    operation(filename)


def main(parent, chrome, out):
    owned = Path(tempfile.mkdtemp(prefix="codex-w64-cold-", dir=parent)).resolve()
    assert owned.parent == parent and not owned.is_relative_to(ROOT)
    project, guard = owned / "workspace", owned / "guard"
    logs = owned / "logs"
    logs.mkdir()
    mysql_root = owned / "codex-w62-overnight-w64"
    mysql_root.mkdir()
    mysql = IsolatedMySQL(mysql_root, Path(shutil.which("mysqld")))
    port = free_port()
    assert port not in (3306, 17860, mysql.port)
    url = f"http://127.0.0.1:{port}"
    capture = owned / "dashboard-url.txt"
    laws = ROOT / "data/processed/laws.jsonl"
    relative_sample = "data/raw/chinese_contracts/beijing-market-contracts/texts/t20221017_2837494.txt"
    sample = ROOT / relative_sample
    command = ["cmd.exe", "/d", "/c", "一键启动.cmd", "--timeout", "330"]
    jwt = uuid4().hex * 2
    record = {"status": "running", "start_head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
              "owned_scratch": str(owned), "formal_db_connections": 0, "external_requests": 0,
              "provider_response_calls": 0, "app_port": port, "launch_command": command,
              "scope": "本机独立项目副本与 MySQL；复用本机 Python 依赖；完整本地法规源首次建索引"}
    child = None
    try:
        stage_project(project, guard, laws)
        # 准备留证所需的指纹。运行副本的检索文件可能包含并行 T-11 工作。
        record["source_sha256"] = {p.relative_to(project).as_posix(): digest_file(p)
                                   for p in sorted((project / "src").rglob("*.py"))}
        input_hash = digest_file(laws)
        assert digest_file(project / "data/processed/laws.jsonl") == input_hash and not (project / "data/indexes").exists()
        record["laws"] = {"bytes": laws.stat().st_size, "sha256": input_hash, "initial_index_directory_exists": False}
        record["public_sample"] = {"path": relative_sample, "sha256": digest_file(sample), "bytes": sample.stat().st_size}
        initialize(mysql, logs / "mysql-initialize.log", record)
        mysql.options.append("--skip-log-bin")
        record["mysql"] = {**mysql.start(), "uuid": empty_instance_identity(mysql)}
        mysql.protect_account()
        env = {key: value for key, value in os.environ.items() if key.upper() in ENV_KEYS}
        env.update(PYTHONPATH=str(guard), W62_LAUNCH_CAPTURE=str(capture), PYTHONUTF8="1",
                   ANONYMIZED_TELEMETRY="False", HF_HUB_OFFLINE="1",
                   CONTRACT_REVIEW_HOST="127.0.0.1", CONTRACT_REVIEW_PORT=str(port),
                   CONTRACT_REVIEW_DB_HOST="127.0.0.1", CONTRACT_REVIEW_DB_PORT=str(mysql.port),
                   CONTRACT_REVIEW_DB_NAME="contract_review", CONTRACT_REVIEW_DB_USER="root",
                   CONTRACT_REVIEW_DB_PASSWORD=mysql.password, CONTRACT_REVIEW_JWT_SECRET=jwt,
                   CONTRACT_REVIEW_OCR_ENABLED="0", CONTRACT_REVIEW_LLM_ENABLED="0", CONTRACT_REVIEW_SMTP_ENABLED="0")
        verify_database(project, env, mysql, logs / "database.log", record)
        print("隔离库业务和认证迁移已就绪", flush=True)
        start = time.monotonic()
        with (logs / "launch.log").open("xb") as stream:
            child = subprocess.Popen(command, cwd=project, env=env, stdin=subprocess.DEVNULL,
                                     stdout=stream, stderr=subprocess.STDOUT, creationflags=FLAGS)
        health = wait_for_index(project, url, child, start, record)
        capture_deadline = time.monotonic() + 15
        while not capture.exists() and time.monotonic() < capture_deadline and child.poll() is None:
            time.sleep(0.25)
        assert capture.read_text("utf-8").splitlines() == [url + "/ui/01-dashboard/"]
        assert health["database"]["status"] == "ready" and health["build_mode"] == "fresh"
        manifest = next((project / "data/indexes/laws-chroma").glob("snapshot-*/manifest.json"))
        raw = json.loads(manifest.read_text("utf-8"))
        indexed = health["indexed_count"]
        assert raw["source_sha256"] == input_hash and raw["indexed_count"] == indexed
        record["index"] = {"status": "ready", "mode": health["build_mode"], "indexed": indexed,
                           "seconds_to_ready": round(time.monotonic() - start, 2), "manifest_sha256": digest_file(manifest)}
        record["business"] = exercise(url, sample, chrome)
        record["status"] = "passed"
    except Exception as error:
        msg = str(error).replace(jwt, "[REDACTED]")
        if mysql.password:
            msg = msg.replace(mysql.password, "[REDACTED]")
        record.update(status="failed", error=msg, error_type=type(error).__name__)
        raise
    finally:
        if child is not None and child.poll() is None:
            subprocess.run(["taskkill", "/PID", str(child.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=20, creationflags=FLAGS)
            child.wait(timeout=15)
        mysql.stop()
        for path in (*logs.glob("*.log"), *mysql_root.glob("mysql.log")):
            data = path.read_text("utf-8", errors="replace").replace(jwt, "[REDACTED]")
            if mysql.password:
                data = data.replace(mysql.password, "[REDACTED]")
            with (out / path.name).open("x", encoding="utf-8") as stream:
                stream.write(data)
        for _ in range(25):
            if listener_closed(port) and listener_closed(mysql.port):
                break
            time.sleep(0.3)
        record["cleanup"] = {"app_port_closed": listener_closed(port), "mysql_port_closed": listener_closed(mysql.port)}
        if all(record["cleanup"].values()):
            assert owned.resolve().parent == parent and owned.name.startswith("codex-w64-cold-")
            shutil.rmtree(owned, onerror=clear_readonly)
        record["cleanup"]["owned_scratch_removed"] = not owned.exists()
        with (out / "startup.json").open("x", encoding="utf-8") as stream:
            json.dump(record, stream, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main(*(Path(value).resolve() for value in sys.argv[1:]))
