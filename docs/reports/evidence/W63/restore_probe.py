"""从干净工作区启动，在两个独占 MySQL 间验证业务和文件恢复。"""
from contextlib import closing, contextmanager
from datetime import datetime, timedelta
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
from urllib.parse import urlencode
from urllib.request import build_opener, ProxyHandler
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parents[1] / "W62")]
from clean_launch_probe import ENV_KEYS, FLAGS, free_port, listener_closed, stage
from overnight_probe import IsolatedMySQL, SHANGHAI


def digest_file(path):
    with path.open("rb") as stream:
        return sha256(stream.read()).hexdigest()


def files_snapshot(directory):
    return {p.relative_to(directory).as_posix(): digest_file(p)
            for p in sorted(directory.rglob("*")) if p.is_file()}


def json_digest(data):
    return sha256(json.dumps(data, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def schema_snapshot(instance):
    """比较所有业务表的完整行，收据仅保留计数和摘要。"""
    with instance.connect() as connection, connection.cursor() as cursor:
        cursor.execute("SELECT @@datadir, @@port")
        directory, port = cursor.fetchone()
        assert Path(directory).resolve() == instance.data and port == instance.port and port != 3306
        cursor.execute("USE contract_review")
        cursor.execute("SHOW TABLES")
        tables = [r[0] for r in cursor.fetchall()]
        result = {}
        for name in tables:
            assert name.isascii() and name.replace("_", "").isalnum()
            cursor.execute(f"SELECT * FROM `{name}`")
            rows = cursor.fetchall()
            result[name] = {"rows": len(rows), "sha256": json_digest(sorted(json_digest(row) for row in rows))}
        return result


def initialize_pair(source, target, logs, record):
    # 只在空模板初始化时减少磁盘同步，正式测试实例仍用既有的隔离启动入口。
    command = source.options + [
        "--initialize-insecure", "--console", "--skip-log-bin",
        "--innodb-flush-log-at-trx-commit=2", "--sync-binlog=0", "--innodb-doublewrite=OFF",
    ]
    record["initialize"] = {"command": command}
    with (logs / "mysql-initialize.log").open("xb") as stream:
        completed = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT,
                                   timeout=300, creationflags=FLAGS)
    record["initialize"]["exit_code"] = completed.returncode
    completed.check_returncode()
    shutil.copytree(source.data, target.data,
                    ignore=shutil.ignore_patterns("auto.cnf", "*.pid", "*.err"))


def empty_instance_identity(instance):
    with instance.connect() as connection, connection.cursor() as cursor:
        cursor.execute("SELECT @@server_uuid, @@datadir, @@port")
        server_id, directory, port = cursor.fetchone()
        assert Path(directory).resolve() == instance.data and port == instance.port and port != 3306
        cursor.execute("SHOW DATABASES LIKE 'contract_review'")
        assert cursor.fetchone() is None
        return server_id


def versions(instance):
    with instance.connect() as connection, connection.cursor() as cursor:
        cursor.execute("SELECT version FROM contract_review.schema_migrations ORDER BY version")
        return [row[0] for row in cursor.fetchall()]


def stage_project(project, guard, laws):
    # 复用已验的快捷入口夹具。测试法规在外部副本中替换为完整真实源文件。
    stage(project, guard)
    shutil.copy2(laws, project / "data/processed/laws.jsonl")
    for relative in ("docs/reports/evidence/W29/citation_map_20261111_v3_r5",
                     "docs/reports/evidence/W29/citation_map_20261110"):
        if (ROOT / relative).is_dir():
            shutil.copytree(ROOT / relative, project / relative)
    assert not (project / "data/reviews").exists()
    assert not (project / "data/indexes").exists()


def stage_indexes(indexes, project):
    target = project / "data/indexes"
    shutil.copytree(indexes, target)
    for file in target.rglob("snapshot-*/manifest.json"):
        manifest = json.loads(file.read_text("utf-8"))
        manifest.update(index_directory=str(file.parent), laws_path=str(project / "data/processed/laws.jsonl"))
        file.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


@contextmanager
def workspace(project, guard, instance, jwt, logs, label, record):
    port = free_port()
    assert port not in {3306, instance.port}
    url = f"http://127.0.0.1:{port}"
    capture = logs / f"{label}-url.txt"
    env = {key: value for key, value in os.environ.items() if key.upper() in ENV_KEYS}
    env.update(PYTHONPATH=str(guard), W62_LAUNCH_CAPTURE=str(capture), PYTHONUTF8="1",
               ANONYMIZED_TELEMETRY="False", HF_HUB_OFFLINE="1",
               CONTRACT_REVIEW_HOST="127.0.0.1", CONTRACT_REVIEW_PORT=str(port),
               CONTRACT_REVIEW_DB_HOST="127.0.0.1", CONTRACT_REVIEW_DB_PORT=str(instance.port),
               CONTRACT_REVIEW_DB_NAME="contract_review", CONTRACT_REVIEW_DB_USER="root",
               CONTRACT_REVIEW_DB_PASSWORD=instance.password, CONTRACT_REVIEW_JWT_SECRET=jwt,
               CONTRACT_REVIEW_OCR_ENABLED="0", CONTRACT_REVIEW_LLM_ENABLED="0", CONTRACT_REVIEW_SMTP_ENABLED="0")
    command = ["cmd.exe", "/d", "/c", "一键启动.cmd", "--timeout", "330"]
    start = time.monotonic()
    with (logs / f"{label}.log").open("xb") as log:
        child = subprocess.Popen(command, cwd=project, env=env, stdin=subprocess.DEVNULL,
                                 stdout=log, stderr=subprocess.STDOUT, creationflags=FLAGS)
    try:
        opener = build_opener(ProxyHandler({}))
        deadline = start + 520
        while time.monotonic() < deadline and child.poll() is None:
            try:
                with opener.open(url + "/api/health", timeout=2) as response:
                    health = json.load(response)
                if health["status"] == "failed":
                    raise RuntimeError(health["message"])
                if health["status"] == "ready" and capture.is_file():
                    break
            except (OSError, HTTPException, ValueError):
                pass
            time.sleep(0.5)
        else:
            raise RuntimeError(f"{label} 未完成启动")
        assert capture.read_text("utf-8").splitlines() == [url + "/ui/01-dashboard/"]
        assert health["database"]["status"] == "ready", health["database"]
        assert health["scheduler"]["running"]
        schema_versions = versions(instance)
        recovered = 2 not in schema_versions
        if recovered:
            # 使用项目原有迁移入口核对并补齐隔离库。迁移器自行判定结构能否重试。
            python = project / ".runtime/venv/Scripts/python.exe"
            preparation = [str(python), "-B", "scripts/prepare_database.py"]
            with (logs / f"{label}-migration-recheck.log").open("xb") as log:
                completed = subprocess.run(preparation, cwd=project, env=env, stdout=log,
                                           stderr=subprocess.STDOUT, timeout=90, creationflags=FLAGS)
            record["migration_recheck"] = {"command": preparation, "exit_code": completed.returncode,
                                          "versions_before": schema_versions}
            schema_versions = versions(instance)
        assert {1, 2, 4}.issubset(schema_versions), schema_versions
        record["launches"][label] = {
            "command": command, "port": port, "mysql_port": instance.port, "cmd_pid": child.pid,
            "seconds": round(time.monotonic() - start, 2), "indexed_laws": health["indexed_count"],
            "build_mode": health.get("build_mode"), "scheduler_last_run": health["scheduler"]["last_run"]["status"],
            "schema_versions": schema_versions, "explicit_migration_recheck": recovered,
        }
        print(f"{label}: ready, sources={health['indexed_count']}", flush=True)
        yield url
    finally:
        if child.poll() is None:
            subprocess.run(["taskkill", "/PID", str(child.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, creationflags=FLAGS, timeout=20)
            child.wait(timeout=15)
        end = time.monotonic() + 15
        while not listener_closed(port) and time.monotonic() < end:
            time.sleep(0.25)
        record["closed_app_ports"][label] = listener_closed(port)
        assert record["closed_app_ports"][label], f"{label} 仍在监听"


def go(page, url, path, params=None):
    suffix = "?" + urlencode(params) if params else ""
    response = page.goto(url + path + suffix, wait_until="domcontentloaded", timeout=60000)
    assert response is not None and response.ok, path


def json_call(context, url, method, path, *, data=None, status=200):
    response = context.request.fetch(url + path, method=method, data=data, timeout=60000)
    assert response.status == status, (method, path, response.status)
    return response.json()


def account(page, url, login, password, action):
    go(page, url, "/account")
    form = page.locator(f"#account-controls form[action='/api/auth/{action}']")
    form.locator("input[name=login]").fill(login)
    form.locator("input[name=password]").fill(password)
    form.get_by_role("button", name={"register": "注册", "login": "登录"}[action], exact=True).click()
    expect(page.locator("[data-identity-name]")).to_have_text(login, timeout=45000)
    identity = json_call(page.context, url, "GET", "/api/auth/me")
    assert identity["kind"] == "user" and identity["id"]
    return identity["id"]


def browser_session(browser, url):
    context = browser.new_context(locale="zh-CN", service_workers="block")
    context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(url + "/") else route.abort())
    return closing(context)


def seed(browser, url, owned, accounts, record):
    today = datetime.now(SHANGHAI).date()
    due = (today + timedelta(days=21)).isoformat()
    body = ("隔离采购验收合同\n采购人：甲方。供货方：乙方。\n第一条 采购价款\n设备总价人民币{price}元。"
            f"\n第二条 履约期限\n合同到期日：{due}。乙方负责交付并提供验收清单。"
            "\n第三条 违约责任\n逾期按未交付部分价款每日2%计收违约金。\n")
    sample = owned / "w63-sample-v1.txt"
    sample.write_text(body.format(price=1000), encoding="utf-8")
    with browser_session(browser, url) as owner, browser_session(browser, url) as peer:
        page = owner.new_page()
        go(page, url, "/ui/01-dashboard/")
        expect(page.get_by_role("heading", name="合同合规审查工作台", exact=True)).to_be_visible(timeout=45000)
        go(page, url, "/ui/02-upload/")
        page.locator("#workspace-contract-file input[type=file]").set_input_files(sample)
        page.locator("#workspace-review-submit").click()
        link = page.locator("#workspace-review-result").get_by_role("link", name="查看本次合规报告", exact=True)
        expect(link).to_be_visible(timeout=190000)
        first = link.get_attribute("href").split("review_id=", 1)[1]
        guest_items = json_call(owner, url, "GET", "/api/contracts")["items"]
        assert len(guest_items) == 1 and guest_items[0]["review_count"] == 1
        contract = guest_items[0]["id"]
        owner_identity = account(page, url, *accounts[0], "register")
        assert json_call(owner, url, "GET", "/api/contracts")["items"] == []
        go(page, url, "/ui/08-auth-library/")
        page.get_by_role("tab", name="认领匿名记录", exact=True).click()
        page.locator("#library-claim-confirm input").check()
        page.locator("#library-claim").click()
        expect(page.locator("#library-claim-result")).to_contain_text("认领完成", timeout=45000)
        assert json_call(owner, url, "GET", f"/api/contracts/{contract}")["id"] == contract
        other_identity = account(peer.new_page(), url, *accounts[1], "register")
        json_call(peer, url, "GET", f"/api/review/{first}", status=404)

        form = {"mode": "rule_based", "contract_id": contract,
                "file": {"name": "w63-sample-v2.txt", "mimeType": "text/plain",
                         "buffer": body.format(price=1200).encode("utf-8")}}
        uploaded = owner.request.post(url + "/api/review", multipart=form, timeout=180000)
        assert uploaded.ok and uploaded.headers["x-persisted"] == "true", uploaded.status
        second = uploaded.json()["review_id"]
        params = {"left_id": first, "right_id": second}
        comparison = json_call(owner, url, "POST", "/api/compare", data=params)
        assert comparison["counts"].get("modified", 0) > 0
        refreshed = json_call(owner, url, "GET", "/api/compare?" + urlencode(params))
        assert refreshed["counts"] == comparison["counts"]

        candidate = json_call(owner, url, "GET", f"/api/contracts/{contract}/due-date", status=200)
        assert candidate["due_date"] == due and candidate["confirmation_required"]
        payload = {"contract_id": contract, "description": "核对设备交付和验收清单", "due_date": due,
                   "source_note": candidate["candidates"][0]["evidence"]}
        obligation = json_call(owner, url, "POST", "/api/obligations", data=payload)
        reminder = json_call(owner, url, "POST", "/api/reminders/run")
        again = json_call(owner, url, "POST", "/api/reminders/run")
        assert reminder["created_count"] == 1 and again["created_count"] == 0
        metrics = json_call(owner, url, "GET", "/api/dashboard")["metrics"]
        assert (metrics["reviewed_contracts"], metrics["review_count"], metrics["notification_count"]) == (1, 2, 1)
        report = f"/api/review/{second}/report"
        signatures = {}
        for key, suffix in (("html", ".html"), ("markdown", "")):
            result = owner.request.get(url + report + suffix)
            assert result.ok and result.body(), key
            signatures[key] = sha256(result.body()).hexdigest()
        record["business"] = {
            "guest_persisted": True, "explicit_claim": True, "peer_before_restart_http": 404,
            "reviews": 2, "comparison_counts": comparison["counts"], "obligations": 1,
            "notification_first": reminder["created_count"], "notification_repeat": again["created_count"],
            "report_digests": signatures,
        }
        return {"contract": contract, "params": params, "obligation": obligation["id"],
                "owner": owner_identity, "peer": other_identity, "signatures": signatures,
                "comparison": comparison["counts"]}


def readback(browser, url, accounts, identity, record, *, db_only_files=None):
    with browser_session(browser, url) as owner, browser_session(browser, url) as peer:
        page = owner.new_page()
        assert account(page, url, *accounts[0], "login") == identity["owner"]
        assert account(peer.new_page(), url, *accounts[1], "login") == identity["peer"]
        selected = identity["params"]["right_id"]
        details = json_call(owner, url, "GET", f"/api/contracts/{identity['contract']}")
        assert details["review_count"] == 2 and details["id"] == identity["contract"]
        go(page, url, "/ui/08-auth-library/")
        expect(page.locator("#library-rows")).to_contain_text(details["title"], timeout=45000)
        go(page, url, "/ui/05-report/", {"review_id": selected})
        expect(page.locator("#workspace-report-summary")).to_contain_text(selected, timeout=45000)
        compared = json_call(owner, url, "GET", "/api/compare?" + urlencode(identity["params"]))
        assert compared["counts"] == identity["comparison"]
        ledger = json_call(owner, url, "GET", "/api/obligations")
        assert [item["id"] for item in ledger["items"]] == [identity["obligation"]]
        assert len(ledger["notifications"]) == 1
        assert ledger["notifications"][0]["obligation_id"] == identity["obligation"]
        json_call(peer, url, "GET", f"/api/contracts/{identity['contract']}", status=404)
        json_call(peer, url, "GET", f"/api/review/{selected}", status=404)
        assert json_call(peer, url, "GET", "/api/obligations")["items"] == []
        assert json_call(owner, url, "POST", "/api/reminders/run")["created_count"] == 0
        report_path = url + f"/api/review/{selected}/report"
        html = owner.request.get(report_path + ".html")
        assert html.status == 200 and sha256(html.body()).hexdigest() == identity["signatures"]["html"]
        markdown = owner.request.get(report_path)
        record.update(library_and_report_visible=True, two_reviews=True, rightful_owner=True, comparison=True,
                      obligation_and_notification=True, peer_http=404, html_unchanged=True,
                      markdown_before_restoring_files=markdown.status)
        if db_only_files is not None:
            assert markdown.status == 404, "数据库单独恢复时 Markdown 的实际行为已变化"
            source, target = db_only_files
            assert not target.exists()
            shutil.copytree(source, target)
            assert files_snapshot(source) == files_snapshot(target)
            markdown = owner.request.get(report_path)
        assert markdown.ok and sha256(markdown.body()).hexdigest() == identity["signatures"]["markdown"]
        record["markdown_http_after_files"] = markdown.status
        record["markdown_unchanged"] = True


def backup(instance, backup_path, restore, record):
    binary = shutil.which("mysql" if restore else "mysqldump")
    assert binary and instance.port != 3306
    # CLI 凭据只给子进程。记录的命令不带密码，输出也不入库。
    env = {key: value for key, value in os.environ.items() if key.upper() in ENV_KEYS}
    env["MYSQL_PWD"] = instance.password
    command = [binary, "--no-defaults", "--protocol=TCP", "--host=127.0.0.1",
               f"--port={instance.port}", "--user=root", "--default-character-set=utf8mb4"]
    if restore:
        command += ["--binary-mode=1"]
        with backup_path.open("rb") as stream:
            outcome = subprocess.run(command, stdin=stream, env=env, capture_output=True, timeout=120, creationflags=FLAGS)
    else:
        command += ["--single-transaction", "--no-tablespaces", "--set-gtid-purged=OFF",
                    "--databases", "contract_review", f"--result-file={backup_path}"]
        outcome = subprocess.run(command, env=env, capture_output=True, timeout=120, creationflags=FLAGS)
    record["restore" if restore else "dump"] = {"command": command, "exit_code": outcome.returncode}
    if outcome.returncode:
        msg = outcome.stderr.decode("utf-8", "replace").replace(instance.password, "[REDACTED]")
        raise RuntimeError(msg[-500:])


def readonly_cleanup(operation, filename, exc_info):
    if not isinstance(exc_info[1], PermissionError):
        raise exc_info[1]
    Path(filename).chmod(stat.S_IREAD | stat.S_IWRITE)
    operation(filename)


def run(parent, chrome, receipts, law_excerpt=None):
    owned = Path(tempfile.mkdtemp(prefix="codex-w63-restore-", dir=parent)).resolve()
    assert owned.parent == parent and not owned.is_relative_to(ROOT)
    logs = owned / "logs"
    logs.mkdir()
    records = {"status": "running", "launches": {}, "closed_app_ports": {}, "formal_db_connections": 0,
               "external_requests": 0, "provider_response_calls": 0,
               "scope": "同一台 Windows 的干净副本，复用本机已装依赖，使用完整法规源在副本内构建索引"}
    source_dir, target_dir = owned / "source-project", owned / "target-project"
    source_guard, target_guard = owned / "source-guard", owned / "target-guard"
    binary = Path(shutil.which("mysqld"))
    instances = []
    jwt = uuid4().hex + uuid4().hex
    accounts = [(f"w63-{tag}-{uuid4().hex[:8]}@example.invalid", uuid4().hex + "aA1!")
                for tag in ("owner", "peer")]
    full_laws = ROOT / "data/processed/laws.jsonl"
    law_source = law_excerpt or full_laws
    if law_excerpt is not None:
        assert law_excerpt.parent == parent and law_excerpt.name == "codex-w63-law-experiment.jsonl"
    secret_values = [jwt] + [pair[1] for pair in accounts]
    try:
        stage_project(source_dir, source_guard, law_source)
        records["law_source_sha256"] = digest_file(law_source)
        records["law_original_sha256"] = digest_file(full_laws)
        records["full_law_corpus"] = law_excerpt is None
        if law_excerpt is not None:
            records["scope"] = "同机干净副本、复用已装依赖，按本机真实法规的固定子集验证业务和恢复"
        assert digest_file(source_dir / "data/processed/laws.jsonl") == records["law_source_sha256"]
        for label in ("source", "target"):
            folder = owned / f"codex-w62-overnight-w63-{label}"
            folder.mkdir()
            instances.append(IsolatedMySQL(folder, binary))
        source, target = instances
        assert source.port != target.port
        initialize_pair(source, target, logs, records)
        for instance in instances:
            instance.options.extend(("--skip-log-bin", "--innodb-doublewrite=OFF"))
        records["isolated_mysql_options"] = ["--skip-log-bin", "--innodb-doublewrite=OFF",
                                              "--innodb-flush-log-at-trx-commit=2", "--sync-binlog=0"]
        records["source_mysql"] = source.start()
        records["source_mysql"]["empty_instance_id"] = empty_instance_identity(source)
        source.protect_account()
        secret_values.append(source.password)
        print("source: isolated MySQL initialized", flush=True)
        with sync_playwright() as playwright, closing(playwright.chromium.launch(
                executable_path=str(chrome), headless=True,
                args=["--no-proxy-server", "--disable-background-networking"])) as browser:
            with workspace(source_dir, source_guard, source, jwt, logs, "initial", records) as url:
                identity = seed(browser, url, owned, accounts, records)
            source.stop()
            assert listener_closed(source.port)
            records["source_mysql_restarted"] = source.start()
            records["restart_readback"] = {}
            with workspace(source_dir, source_guard, source, jwt, logs, "restart", records) as url:
                readback(browser, url, accounts, identity, records["restart_readback"])
            print("source: business and restart readback passed", flush=True)
            before = schema_snapshot(source)
            dump = owned / "contract_review.sql"
            backup(source, dump, False, records)
            records["dump"].update(bytes=dump.stat().st_size, sha256=digest_file(dump))
            assets = owned / "backup-review-files"
            shutil.copytree(source_dir / "data/reviews", assets)
            records["file_backup"] = {"files": len(files_snapshot(assets)), "sha256": json_digest(files_snapshot(assets))}
            source.stop()
            assert listener_closed(source.port)

            records["target_mysql"] = target.start()
            records["target_mysql"]["empty_instance_id"] = empty_instance_identity(target)
            assert records["source_mysql"]["empty_instance_id"] != records["target_mysql"]["empty_instance_id"]
            target.protect_account()
            secret_values.append(target.password)
            backup(target, dump, True, records)
            restored = schema_snapshot(target)
            assert before == restored
            records["restore"].update(before_app_all_tables_equal=True, tables=restored)
            stage_project(target_dir, target_guard, law_source)
            assert digest_file(target_dir / "data/processed/laws.jsonl") == records["law_source_sha256"]
            # 目标库独立。复制本轮刚构建的法规索引，迁移清单中的副本路径。
            stage_indexes(source_dir / "data/indexes", target_dir)
            records["restore_readback"] = {}
            with workspace(target_dir, target_guard, target, jwt, logs, "restored", records) as url:
                readback(browser, url, accounts, identity, records["restore_readback"],
                         db_only_files=(assets, target_dir / "data/reviews"))
            print("target: restore and owner-scoped browser readback passed", flush=True)
        records["status"] = "passed"
    except Exception as error:
        msg = str(error)
        for secret in secret_values:
            msg = msg.replace(secret, "[REDACTED]")
        records.update(status="failed", error=msg, error_type=type(error).__name__)
        raise
    finally:
        records["mysql_listeners_closed"] = []
        for instance in instances:
            try:
                instance.stop()
            finally:
                records["mysql_listeners_closed"].append(listener_closed(instance.port))
        for file in logs.glob("*.log"):
            data = file.read_text("utf-8", errors="replace")
            for secret in secret_values:
                data = data.replace(secret, "[REDACTED]")
            with (receipts / file.name).open("x", encoding="utf-8") as stream:
                stream.write(data)
        if all(records["mysql_listeners_closed"]) and all(records["closed_app_ports"].values()):
            assert owned.resolve().parent == parent and owned.name.startswith("codex-w63-restore-")
            shutil.rmtree(owned, onerror=readonly_cleanup)
        records["owned_scratch_removed"] = not owned.exists()
        with (receipts / "business.json").open("x", encoding="utf-8") as output:
            json.dump(records, output, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("temporary_parent", type=Path)
    parser.add_argument("chrome", type=Path)
    parser.add_argument("receipts", type=Path)
    parser.add_argument("--law-excerpt", type=Path)
    args = parser.parse_args()
    run(args.temporary_parent.resolve(), args.chrome.resolve(), args.receipts.resolve(),
        law_excerpt=args.law_excerpt.resolve() if args.law_excerpt else None)
