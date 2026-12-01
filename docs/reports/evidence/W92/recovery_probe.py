"""用独占的源库和目标库验证业务快照恢复，不连接应用配置的数据库。"""
from __future__ import annotations

from datetime import date, timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[4]
FILES = (
    "data/reviews", "data/custom_rules", ".runtime/clause-library",
    ".runtime/playbooks", ".runtime/contract_tags", ".runtime/signoffs", ".runtime/audit_logs",
)


def json_ok(response):
    assert response.status_code == 200, (response.request.url.path, response.status_code, response.text[:250])
    return response.json()


def files_snapshot(path: Path):
    return {item.relative_to(path).as_posix(): sha256(item.read_bytes()).hexdigest()
            for item in sorted(path.rglob("*")) if item.is_file()}


def run_worker(owned: Path, mysql_scratch: Path) -> dict:
    assert owned.parent == ROOT / ".runtime/tests" and owned.name.startswith("w92-recovery-")
    assert mysql_scratch.is_dir() and mysql_scratch.name.startswith("w92-mysql-")
    sys.path[:0] = [str(ROOT), str(ROOT / "docs/reports/evidence/W62")]
    from fastapi.testclient import TestClient
    from sqlalchemy.engine import URL

    from overnight_probe import IsolatedMySQL
    from src.api.workspace import create_workspace_app
    from src.auth.security import migrate_auth_v2
    from src.persistence.database import Database
    from src.services.llm_engine import LLMRuntimeConfig
    from src.services.review import ReviewService, _today
    from tests.test_w18_batch_review import pdf_bytes, prepare_small_index

    binary_path = shutil.which("mysqld")
    assert binary_path, "找不到本机 mysqld 工具"
    binary = Path(binary_path)
    instances = []
    for label in ("source", "target"):
        folder = mysql_scratch / f"codex-w62-overnight-w92-{label}"
        folder.mkdir()
        instance = IsolatedMySQL(folder, binary)
        instance.options.extend(("--skip-log-bin", "--innodb-doublewrite=OFF"))
        instances.append(instance)
    source, target = instances
    allowed_ports = {source.port, target.port}
    assert len(allowed_ports) == 2 and 3306 not in allowed_ports

    def isolated_socket(event, args):
        if event == "socket.connect":
            address = args[1]
            # Windows asyncio 用回环 socketpair 唤醒事件循环。
            if not (isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1") and address[1] != 3306):
                raise PermissionError("W92 仅允许本机回环，禁止正式数据库端口。")

    sys.addaudithook(isolated_socket)
    os.environ["CONTRACT_REVIEW_JWT_SECRET"] = secrets.token_urlsafe(48)
    email, password = "w92-restore@example.invalid", secrets.token_urlsafe(24)
    schema = "contract_review_e2e_" + uuid4().hex
    databases = []
    proof = {"formal_db_connections": 0, "external_requests": 0}

    def service_at(path):
        path.mkdir()
        return ReviewService(root=path, llm_runtime_config=LLMRuntimeConfig(enabled=False, api_key=None))

    def database(instance):
        db = Database.for_mysql_isolated(URL.create(
            "mysql+pymysql", username="root", password=instance.password, host="127.0.0.1",
            port=instance.port, database=schema,
        ))
        db.create_database()
        databases.append(db)
        return db

    def sql(instance, tool, options, **kwargs):
        args = [str(binary.with_name(tool + ".exe")), "--no-defaults", "--protocol=TCP", "--host=127.0.0.1",
                f"--port={instance.port}", "--user=root", "--default-character-set=utf8mb4", *options, schema]
        subprocess.run(args, env={**os.environ, "MYSQL_PWD": instance.password}, check=True, timeout=100,
                       creationflags=subprocess.CREATE_NO_WINDOW, **kwargs)

    def table_counts(instance):
        with instance.connect() as connection, connection.cursor() as cursor:
            connection.select_db(schema)
            cursor.execute("SHOW TABLES")
            names = [row[0] for row in cursor.fetchall()]
            counts = {}
            for name in names:
                assert name.isidentifier()
                cursor.execute(f"SELECT COUNT(*) FROM {name}")
                counts[name] = cursor.fetchone()[0]
            return counts

    def page_hash(client, review_id):
        response = client.get(f"/api/review/{review_id}/original-page/1?archived=true")
        assert response.status_code == 200 and response.headers["content-type"] == "image/png"
        return sha256(response.content).hexdigest()

    def start_mysql(instance):
        try:
            return instance.start()
        except RuntimeError as error:
            log = (instance.root / "mysql.log").read_text(encoding="utf-8", errors="replace")
            raise RuntimeError("\n".join(log.splitlines()[-12:])) from error

    def archived_state(client, contract_id, review_ids):
        archived = json_ok(client.get("/api/contracts?archived=true"))["items"]
        assert contract_id in {item["id"] for item in archived}
        reviews = [json_ok(client.get(f"/api/review/{rid}?archived=true")) for rid in review_ids]
        assert [review["review_id"] for review in reviews] == list(review_ids)
        first, last = review_ids
        return {
            "review_ids": list(review_ids),
            "input_hashes": [review["input_sha256"] for review in reviews],
            "page_hashes": [page_hash(client, rid) for rid in review_ids],
            "findings": json_ok(client.get(f"/api/review/{first}/findings?archived=true"))["items"],
            "tags": json_ok(client.get("/api/library/tags"))["items"][contract_id],
            "archive_zip": sorted(json_ok_zip(client.get(f"/api/review/{last}/archive.zip?archived=true"))),
        }

    try:
        source.initialize()
        target.initialize()
        proof["source_mysql"] = start_mysql(source)
        source.protect_account()
        source_db = database(source)
        source_db.migrate()
        migrate_auth_v2(source_db)
        original = service_at(owned / "source-app")
        prepare_small_index(original)
        app = create_workspace_app(original, database=source_db, with_ui=False, prepare=False)
        with TestClient(app) as client:
            json_ok(client.post("/api/auth/register", json={"login": email, "password": password}))
            pdf = pdf_bytes(text="第一条 责任限制：在任何情况下，甲方不承担任何责任。")
            first = json_ok(client.post("/api/review", files={"file": ("w92-v1.pdf", pdf, "application/pdf")}))
            contract = json_ok(client.get("/api/contracts"))["items"][0]["id"]
            pdf_next = pdf_bytes(text="第一条 责任约定。任何情况下甲方均不承担任何责任。第二条 双方书面确认交付。")
            last = json_ok(client.post("/api/review", files={"file": ("w92-v2.pdf", pdf_next, "application/pdf")},
                                       data={"contract_id": contract}))
            review_ids = first["review_id"], last["review_id"]
            finding_path = f"/api/review/{review_ids[0]}/findings"
            findings = json_ok(client.get(finding_path))["items"]
            assert findings
            json_ok(client.put(f"{finding_path}/{findings[0]['finding_id']}/human-review",
                               json={"note": "本轮隔离人工复核夹具", "confirmed": True}))
            signoff_path = f"/api/review/{review_ids[1]}/signoff"
            signed = json_ok(client.post(signoff_path, json={
                "decision": "conditional_approve", "conditions": ["核对书面交付记录"], "approver": "隔离验收角色",
            }))
            json_ok(client.put(f"/api/contracts/{contract}/tags", json={"tags": ["夹具"], "note": "验收环境"}))
            json_ok(client.post("/api/custom-rules", json={"name": "夹具红线", "keywords": ["书面交付"]}))
            json_ok(client.post("/api/clause-library", json={"title": "夹具条款", "content": "双方核对交付。"}))
            json_ok(client.post("/api/playbooks", json={"name": "夹具审查策略"}))
            # 另留活跃合同，验证归档记录和当前履约可分别回读。
            active = json_ok(client.post("/api/review/text", json={"text": "双方确认验收单。", "title": "活跃夹具"}))
            active_id = next(item["id"] for item in json_ok(client.get("/api/contracts"))["items"] if item["id"] != contract)
            due = (date.fromisoformat(_today()) + timedelta(days=6)).isoformat()
            obligation = json_ok(client.post("/api/obligations", json={
                "contract_id": active_id, "description": "核对交付记录", "due_date": due, "source_note": "隔离验收指定日期",
            }))
            json_ok(client.post("/api/reminders/run"))
            reminders = json_ok(client.get("/api/obligations"))
            notifications = reminders["notifications"]
            assert notifications and obligation["id"] in {item["id"] for item in reminders["items"]}
            json_ok(client.delete(f"/api/contracts/{contract}?confirmed=true"))
            before = archived_state(client, contract, review_ids)
            audit = json_ok(client.get("/api/audit-logs"))["items"]
            assert before["findings"] and audit and before["input_hashes"][0] != before["input_hashes"][1]
        source_db.dispose()

        dump = owned / "snapshot.sql"
        sql(source, "mysqldump", ["--single-transaction", "--no-tablespaces", "--set-gtid-purged=OFF", "--hex-blob",
                                  f"--result-file={dump}"])
        snapshot = owned / "snapshot-files"
        for relative in FILES:
            shutil.copytree(original.root / relative, snapshot / relative)
        backup_files = files_snapshot(snapshot)
        source_tables = table_counts(source)
        proof["backup_created"] = {"sql_bytes": dump.stat().st_size, "file_dirs": list(FILES),
                                   "files": len(backup_files), "tables": source_tables}
        source.stop()

        proof["target_mysql"] = start_mysql(target)
        target.protect_account()
        target_db = database(target)
        with dump.open("rb") as stream:
            sql(target, "mysql", ["--binary-mode=1"], stdin=stream)
        assert table_counts(target) == source_tables
        restored = service_at(owned / "target-app")
        for relative in FILES:
            shutil.copytree(snapshot / relative, restored.root / relative)
        assert files_snapshot(restored.root) == backup_files
        target_app = create_workspace_app(restored, database=target_db, with_ui=False, prepare=False)
        with TestClient(target_app) as client:
            assert client.get(f"/api/review/{review_ids[0]}?archived=true").status_code == 404
            json_ok(client.post("/api/auth/login", json={"login": email, "password": password}))
            assert json_ok(client.get("/api/audit-logs"))["items"] == audit
            assert archived_state(client, contract, review_ids) == before
            assert json_ok(client.get(f"/api/review/{active['review_id']}"))["review_id"] == active["review_id"]
            assert json_ok(client.get("/api/custom-rules"))["items"][0]["name"] == "夹具红线"
            assert json_ok(client.get("/api/clause-library"))["items"][0]["title"] == "夹具条款"
            assert any(item["name"] == "夹具审查策略" for item in json_ok(client.get("/api/playbooks"))["items"])
            exported = json_ok(client.get(f"/api/contracts/{contract}/export?confirmed=true"))
            assert exported["contract"]["id"] == contract and len(exported["reviews"]) == 2
            workspace = target_app.state.workspace
            actor = workspace.auth.authenticate(client.cookies["contract_auth"])
            restored_signoff = workspace._signoff_store().get(actor, review_ids[1])
            assert all(value == restored_signoff[key] for key, value in signed.items() if key != "html")
            restored_reminders = json_ok(client.get("/api/obligations"))
            assert restored_reminders["notifications"] == notifications
            assert restored_reminders["items"] == reminders["items"]
        proof["restore_verified"] = {
            "review_versions": len(review_ids), "pdf_page_sha256": before["page_hashes"],
            "human_review": True, "signoff": True, "archived": True, "historical_notifications": len(notifications),
            "owner_scope": True, "file_digests_match": True, "table_counts_match": True, "audit_entries": len(audit),
        }
    finally:
        for db in databases:
            db.dispose()
        for instance in instances:
            instance.stop()
        proof["isolated_processes_stopped"] = all(instance.process is not None and instance.process.poll() is not None
                                                  for instance in instances)
        proof["isolated_ports_closed"] = []
        for instance in instances:
            with socket.socket() as listener:
                listener.settimeout(1)
                proof["isolated_ports_closed"].append(listener.connect_ex(("127.0.0.1", instance.port)) != 0)
    return proof


def json_ok_zip(response):
    from io import BytesIO
    from zipfile import ZipFile

    assert response.status_code == 200, (response.request.url.path, response.status_code)
    with ZipFile(BytesIO(response.content)) as archive:
        return archive.namelist()


def main():
    if len(sys.argv) == 3:
        print(json.dumps(run_worker(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()), ensure_ascii=True))
        return
    parent = ROOT / ".runtime/tests"
    parent.mkdir(parents=True, exist_ok=True)
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith(
        ("CONTRACT_REVIEW_", "PYTHONPATH", "OPENAI_", "MINIMAX", "DASHSCOPE", "DEEPSEEK", "MYSQL_"),
    )}
    env.update(CONTRACT_REVIEW_SMTP_ENABLED="0", CONTRACT_REVIEW_LLM_ENABLED="0",
               CONTRACT_REVIEW_OCR_ENABLED="0", GRADIO_ANALYTICS_ENABLED="False", PYTHONUTF8="1")
    with (TemporaryDirectory(prefix="w92-recovery-", dir=parent) as scratch,
          TemporaryDirectory(prefix="w92-mysql-") as mysql_scratch):
        completed = subprocess.run([sys.executable, "-B", __file__, scratch, mysql_scratch], env=env,
                                   timeout=300, capture_output=True, text=True)
        if completed.returncode:
            raise RuntimeError(completed.stderr[-3500:])
        result = json.loads(completed.stdout.splitlines()[-1])
    result["scratch_removed"] = not Path(scratch).exists() and not Path(mysql_scratch).exists()
    print(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()
