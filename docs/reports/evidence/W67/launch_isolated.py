"""启动 W67 的隔离工作台。应用、数据与进程均限本次临时目录。"""
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
from threading import Thread
import time

RECEIPTS = Path(__file__).resolve().parent / "audit-app" if len(sys.argv) == 1 else Path(sys.argv[2])
PARENT = Path("D:/Yuki/tmp").resolve()


def receipt(name, data):
    path = RECEIPTS / name
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False)
        stream.write("\n")


def local_closed(port):
    with closing(socket.socket()) as sock:
        sock.settimeout(0.2)
        return sock.connect_ex(("127.0.0.1", port)) != 0


def stage(root, project):
    project.mkdir()
    for relative in ("src", "tests", "scripts", "docs/design",
                     "docs/reports/evidence/W29/citation_map_20261111_v3_r5"):
        if (root / relative).is_dir():
            shutil.copytree(root / relative, project / relative,
                            ignore=shutil.ignore_patterns("__pycache__", ".git"))
    shutil.copy2(root / "docs/reports/evidence/W62/overnight_probe.py", project / "mysql_fixture.py")
    shutil.copy2(Path(__file__), project / "launch_isolated.py")
    target = project / "data/processed/laws.jsonl"
    target.parent.mkdir(parents=True)
    sys.path.insert(0, str(root))
    from tests.test_w40_index_guard import fixture_law
    with target.open("x", encoding="utf-8") as output:
        for i in range(3):
            output.write(json.dumps(fixture_law(f"w67-business-fixture-{i}"), ensure_ascii=False) + "\n")
    return target


def parent_run():
    root = Path.cwd().resolve()
    RECEIPTS.mkdir()
    scratch = Path(tempfile.mkdtemp(prefix="codex-w67-app-", dir=PARENT)).resolve()
    project = scratch / "project"
    status = {"head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
              "official_database_access": 0, "provider_calls": 0}
    try:
        laws = stage(root, project)
        status["laws_fixture"] = {"synthetic": True, "records": 3, "sha256": sha256(laws.read_bytes()).hexdigest()}
        status["src_sha256"] = {p.relative_to(project).as_posix(): sha256(p.read_bytes()).hexdigest()
                                for p in (project / "src").rglob("*") if p.suffix in {".py", ".css"}}
        env = {key: value for key, value in os.environ.items()
               if key.upper() in {"SYSTEMROOT", "SYSTEMDRIVE", "PATH", "COMSPEC", "TEMP", "TMP",
                                    "USERPROFILE", "LOCALAPPDATA", "APPDATA", "PROGRAMDATA",
                                    "PROGRAMFILES", "PROGRAMFILES(X86)", "WINDIR", "HOMEDRIVE", "HOMEPATH"}}
        env.update(PYTHONUTF8="1", GRADIO_ANALYTICS_ENABLED="False", ANONYMIZED_TELEMETRY="False",
                   HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", CONTRACT_REVIEW_OCR_ENABLED="0",
                   CONTRACT_REVIEW_LLM_ENABLED="0", CONTRACT_REVIEW_SMTP_ENABLED="0",
                   LANGSMITH_TRACING="false")
        guard = scratch / "guard"
        guard.mkdir()
        (guard / "sitecustomize.py").write_text(
            "import sys\n"
            "def local(event,args):\n"
            "    if event == 'socket.connect':\n"
            "        target=args[1]\n"
            "        if not isinstance(target,tuple) or target[0] not in ('127.0.0.1','::1') or target[1]==3306:\n"
            "            raise PermissionError('W67 isolation guard')\n"
            "sys.addaudithook(local)\n", encoding="ascii")
        env["PYTHONPATH"] = str(guard)
        with (RECEIPTS / "app.log").open("xb") as log:
            proc = subprocess.run([sys.executable, "-B", "launch_isolated.py", "--worker", str(RECEIPTS)],
                                  cwd=project, env=env, stdout=log, stderr=subprocess.STDOUT)
        status["returncode"] = proc.returncode
    finally:
        assert scratch.resolve(strict=True).parent == PARENT and scratch.name.startswith("codex-w67-app-")
        def unlock(remove, path, _):
            os.chmod(path, stat.S_IWRITE)
            remove(path)
        for attempt in range(3):
            try:
                shutil.rmtree(scratch, onerror=unlock)
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(1)
        status["scratch_removed"] = not scratch.exists()
        receipt("app-process.json", status)


def serve():
    import secrets
    from uuid import uuid4
    import uvicorn
    from sqlalchemy.engine import URL
    from mysql_fixture import IsolatedMySQL
    from src.api.workspace import create_workspace_app
    from src.auth.security import migrate_auth_v2
    from src.persistence.database import Database
    from src.services.review import ReviewService

    project = Path.cwd().resolve()
    root = project.parent
    assert root.parent == PARENT and root.name.startswith("codex-w67-app-") and not (project / ".env").exists()
    mysql_root = root / "codex-w62-overnight-w67"
    mysql_root.mkdir()
    db = server = thread = None
    app_port = None
    mysql = IsolatedMySQL(mysql_root, Path(shutil.which("mysqld")))
    mysql.options.extend(("--skip-log-bin", "--innodb-doublewrite=OFF"))
    try:
        service = ReviewService(project)
        index = service.prepare_index()
        assert index["status"] == "ready", index
        mysql.initialize()
        version = mysql.start()
        mysql.protect_account()
        db = Database.for_mysql_isolated(URL.create(
            "mysql+pymysql", username="root", password=mysql.password, host="127.0.0.1",
            port=mysql.port, database="contract_review_e2e_" + uuid4().hex))
        db.create_database()
        db.migrate()
        migrate_auth_v2(db)
        os.environ["CONTRACT_REVIEW_JWT_SECRET"] = secrets.token_urlsafe(48)
        app = create_workspace_app(service, database=db, prepare=False)
        with closing(socket.socket()) as listener:
            listener.bind(("127.0.0.1", 0))
            app_port = listener.getsockname()[1]
            assert app_port != 3306 and app_port != mysql.port
            server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
            thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
            thread.start()
            deadline = time.monotonic() + 45
            while not server.started:
                assert thread.is_alive() and time.monotonic() < deadline
                time.sleep(0.1)
            receipt("app-ready.json", {"url": f"http://127.0.0.1:{app_port}", "mysql": version,
                     "stop_flag": str(root / "stop"), "app_port": app_port,
                     "index": {key: index.get(key) for key in ("status","indexed_count","preparation_seconds")}})
            deadline = time.monotonic() + 2400
            while not (root / "stop").exists() and time.monotonic() < deadline and thread.is_alive():
                time.sleep(1)
            server.should_exit = True
            thread.join(timeout=35)
            assert not thread.is_alive()
    finally:
        if server and thread and thread.is_alive():
            server.should_exit = True
            thread.join(timeout=15)
        if db:
            db.dispose()
        mysql.stop()
        receipt("app-cleanup.json", {"app_closed": app_port is None or local_closed(app_port),
                                    "mysql_closed": local_closed(mysql.port)})


if __name__ == "__main__":
    serve() if "--worker" in sys.argv else parent_run()
