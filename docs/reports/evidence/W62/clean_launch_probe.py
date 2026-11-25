"""从没有 .env 和运行数据的项目副本启动，复用本机已安装的 Python 依赖。"""
from contextlib import closing
from hashlib import sha256
from http.client import HTTPException
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import build_opener, ProxyHandler
from uuid import uuid4
import venv

from playwright.sync_api import sync_playwright


ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
from overnight_probe import IsolatedMySQL
from tests.test_w40_index_guard import fixture_law


FLAGS = subprocess.CREATE_NO_WINDOW
ENV_KEYS = {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA",
            "APPDATA", "PROGRAMFILES", "COMSPEC", "PATHEXT", "HOMEDRIVE", "HOMEPATH"}


def stage(project, guard):
    project.mkdir()
    for item in ("一键启动.cmd", "start.bat", "requirements.txt", "env.example"):
        shutil.copy2(ROOT / item, project / item)
    for item in ("src", "scripts", "docs/design"):
        shutil.copytree(ROOT / item, project / item, ignore=shutil.ignore_patterns("__pycache__"))
    laws = project / "data/processed/laws.jsonl"
    laws.parent.mkdir(parents=True)
    laws.write_text("".join(json.dumps(fixture_law(f"w62-launch-{i}"), ensure_ascii=False) + "\n"
                           for i in range(3)), encoding="utf-8")
    isolated_python = project / ".runtime/venv"
    venv.EnvBuilder(with_pip=False, system_site_packages=True).create(isolated_python)
    packages = ROOT / ".venv/Lib/site-packages"
    # Python 3.11 按 Windows 系统编码读取 .pth，转义路径可保持文件为 ASCII。
    link = isolated_python / "Lib/site-packages/w62_existing_packages.pth"
    link.write_text(f"import site; site.addsitedir({ascii(str(packages))})\n", encoding="ascii")
    (isolated_python / ".contract-review-ready").touch(exist_ok=False)
    assert not (project / ".env").exists()
    guard.mkdir()
    (guard / "sitecustomize.py").write_text(
        "import os,sys,webbrowser\n"
        "from pathlib import Path\n"
        "def guard(event,args):\n"
        "    if event == 'socket.connect':\n"
        "        addr=args[1]\n"
        "        if not isinstance(addr,tuple) or addr[0] not in ('127.0.0.1','::1') or addr[1]==3306:\n"
        "            raise PermissionError('isolated launch guard')\n"
        "def capture(url,*args,**kwargs):\n"
        "    with Path(os.environ['W62_LAUNCH_CAPTURE']).open('a',encoding='utf-8') as output:\n"
        "        output.write(url+'\\n')\n"
        "    return True\n"
        "sys.addaudithook(guard)\n"
        "webbrowser.open=capture\n", encoding="ascii")


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def listener_closed(port):
    with socket.socket() as sock:
        sock.settimeout(1)
        return sock.connect_ex(("127.0.0.1", port)) != 0


def check_browser(url, chrome, record, with_database):
    with sync_playwright() as playwright, closing(playwright.chromium.launch(
            executable_path=str(chrome), headless=True,
            args=["--no-proxy-server", "--disable-background-networking"])) as browser, closing(
            browser.new_context(service_workers="block")) as context:
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(url + "/") else route.abort())
        page = context.new_page()
        assert page.goto(url + "/ui/01-dashboard/", wait_until="domcontentloaded").ok
        page.get_by_role("heading", name="合同合规审查工作台", exact=True).wait_for(timeout=60000)
        assert "合同合规审查系统" in page.title(), page.title()
        record["chrome_title"] = page.title()
        sample = ("隔离验收采购合同\n采购人：测试甲方。供货方：测试乙方。\n第一条 采购范围\n"
                  "乙方供货后提交清单。\n第二条 价款\n合同总价人民币1000元。").encode()
        upload = {"name": "isolated-contract.txt", "mimeType": "text/plain", "buffer": sample}
        reviewed = context.request.post(url + "/api/review", multipart={"file": upload, "mode": "rule_based"}, timeout=90000)
        assert reviewed.ok and reviewed.headers["x-persisted"] == str(with_database).lower(), reviewed.text()[:350]
        identifier = reviewed.json()["review_id"]
        download = context.request.get(url + f"/api/review/{identifier}/report.html")
        assert download.ok and len(download.body()) > 1024
        record["flow"] = {"upload_status": reviewed.status, "persisted": with_database, "export_status": download.status,
                          "html_sha256": sha256(download.body()).hexdigest()}


def run(parent, chrome, receipt, mode):
    owned = Path(tempfile.mkdtemp(prefix="codex-w62-overnight-launch-", dir=parent)).resolve()
    project, guard = owned / "project", owned / "guard"
    assert mode in {"mysql", "offline"}
    mysql = IsolatedMySQL(owned, Path(shutil.which("mysqld"))) if mode == "mysql" else None
    app_port = free_port()
    assert app_port != 3306 and (mysql is None or app_port != mysql.port)
    url = f"http://127.0.0.1:{app_port}"
    expected = url + "/ui/01-dashboard/"
    capture = owned / "captured-urls.txt"
    cmd = ["cmd.exe", "/d", "/c", "一键启动.cmd", "--timeout", "180"]
    run_started = time.monotonic()
    record = {"command": cmd, "mode": mode, "clean_env_no_dotenv": True, "reused_local_dependencies": True,
              "law_fixture_count": 3, "external_requests": 0, "provider_response_calls": 0, "formal_db_connections": 0}
    secret = uuid4().hex + uuid4().hex
    child = None
    log = owned / "launch.log"
    try:
        stage(project, guard)
        env = {key: value for key, value in os.environ.items() if key.upper() in ENV_KEYS}
        env.update(PYTHONPATH=str(guard), W62_LAUNCH_CAPTURE=str(capture), PYTHONUTF8="1",
                   ANONYMIZED_TELEMETRY="False", HF_HUB_OFFLINE="1",
                   CONTRACT_REVIEW_HOST="127.0.0.1", CONTRACT_REVIEW_PORT=str(app_port),
                   CONTRACT_REVIEW_JWT_SECRET=secret,
                   CONTRACT_REVIEW_OCR_ENABLED="0", CONTRACT_REVIEW_LLM_ENABLED="0", CONTRACT_REVIEW_SMTP_ENABLED="0")
        if mysql is not None:
            mysql.initialize()
            record["isolated_mysql"] = mysql.start()
            mysql.protect_account()
            env.update(CONTRACT_REVIEW_DB_HOST="127.0.0.1", CONTRACT_REVIEW_DB_PORT=str(mysql.port),
                       CONTRACT_REVIEW_DB_NAME="contract_review", CONTRACT_REVIEW_DB_USER="root",
                       CONTRACT_REVIEW_DB_PASSWORD=mysql.password)
        with log.open("xb") as stream:
            child = subprocess.Popen(cmd, cwd=project, env=env, stdin=subprocess.DEVNULL,
                                     stdout=stream, stderr=subprocess.STDOUT, creationflags=FLAGS)
        opener = build_opener(ProxyHandler({}))
        deadline = time.monotonic() + 230
        while time.monotonic() < deadline and child.poll() is None:
            try:
                with opener.open(url + "/api/health", timeout=2) as response:
                    health = json.load(response)
                if health["status"] == "ready" and capture.is_file():
                    break
            except (OSError, HTTPException, ValueError):
                pass
            time.sleep(0.4)
        else:
            raise RuntimeError("快捷启动未就绪，查看日志")
        assert capture.read_text("utf-8").splitlines() == [expected]
        db_status = "ready" if mysql is not None else "unconfigured"
        assert health["database"]["status"] == db_status
        assert health["scheduler"]["running"] is (mysql is not None)
        assert health["indexed_count"] == 3
        repeated = subprocess.run(cmd, cwd=project, env=env, stdin=subprocess.DEVNULL,
                                  capture_output=True, timeout=35, creationflags=FLAGS)
        assert repeated.returncode == 0 and capture.read_text("utf-8").splitlines() == [expected, expected]
        record.update(target=expected, database=db_status, indexed_fixture_laws=health["indexed_count"],
                      repeat_launcher_exit=repeated.returncode, reused_listening_process=child.poll() is None)
        check_browser(url, chrome, record, with_database=mysql is not None)
        record["status"] = "passed"
    except Exception as error:
        record.update(status="failed", error_type=type(error).__name__,
                      error=str(error).replace(secret, "[REDACTED]"))
        raise
    finally:
        if child is not None and child.poll() is None:
            subprocess.run(["taskkill", "/PID", str(child.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=20, creationflags=FLAGS)
            child.wait(timeout=10)
        if mysql is not None:
            mysql.stop()
        record.update(seconds=round(time.monotonic() - run_started, 2), owned_app_port_closed=listener_closed(app_port),
                      owned_mysql_port_closed=listener_closed(mysql.port) if mysql is not None else None)
        if log.exists():
            output = log.read_text(encoding="utf-8", errors="replace").replace(secret, "[REDACTED]")
            if mysql is not None and mysql.password:
                output = output.replace(mysql.password, "[REDACTED]")
            receipt.with_suffix(".log").write_text(output, encoding="utf-8")
        if record["owned_app_port_closed"] and record["owned_mysql_port_closed"] is not False:
            assert owned.parent == parent and owned.name.startswith("codex-w62-overnight-launch-")
            shutil.rmtree(owned)
        record["owned_scratch_removed"] = not owned.exists()
        with receipt.open("x", encoding="utf-8") as stream:
            json.dump(record, stream, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    run(*(Path(item).resolve() for item in sys.argv[1:4]), mode=sys.argv[4])
