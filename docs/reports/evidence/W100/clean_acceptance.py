"""在本机独立 Windows 副本执行 W100，收据只保存摘要。"""
import argparse
from contextlib import contextmanager
from hashlib import file_digest, sha256
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
from time import monotonic, sleep
from urllib.request import build_opener, ProxyHandler
import venv
from xml.etree import ElementTree
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[4]
EVIDENCE = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(EVIDENCE.parent / "W62"), str(EVIDENCE.parent / "W63"), str(EVIDENCE.parent / "W64")]

from clean_launch_probe import ENV_KEYS, FLAGS, free_port, listener_closed
from full_startup_probe import initialize, wait_for_index
from restore_probe import browser_session, empty_instance_identity, go, versions
from overnight_probe import IsolatedMySQL


LAW = Path("data/processed/laws.jsonl")
SCAN = Path(r"D:/Yuki/logs/contract_collector/pool/177eaf99adb2a4ca_20261108_133605_014520.pdf")
TEXT = ROOT / "data/raw/chinese_contracts/beijing-market-contracts/texts/t20221017_2837494.txt"
COMMAND = ["cmd.exe", "/d", "/c", "一键启动.cmd", "--timeout", "330"]
OPENER = build_opener(ProxyHandler({}))


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def allowed_paths():
    paths = subprocess.check_output(["git", "ls-files", "-z", "--", "src", "scripts", "docs/design"], cwd=ROOT)
    selected = [Path(name) for name in paths.decode("utf-8").split("\0") if name]
    selected.extend(Path(name) for name in (
        "一键启动.cmd", "start.bat", "env.example", "requirements.txt", "requirements-ocr.txt",
        "docs/reports/evidence/W29/citation_map_20261110/citation_map.json",
        "docs/reports/evidence/W29/citation_map_20261111_v3_r5/citation_map.json",
        "docs/reports/evidence/W36/rule_basis_map.json", "data/raw/regulations/flk_20261110/articles.jsonl",
    ) if (ROOT / name).is_file())
    return [path for path in selected if path != Path("scripts/package_release.py")]


def stage(scratch, out, proof):
    project = scratch / "workspace"
    project.mkdir()
    fingerprints = {}
    for path in [*allowed_paths(), LAW]:
        source, target = ROOT / path, project / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        fingerprints[path.as_posix()] = digest(target)
        assert digest(source) == fingerprints[path.as_posix()]
    proof["snapshot"] = {
        "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "files": fingerprints, "initial_env": (project / ".env").exists(),
        "initial_index": (project / "data/indexes").exists(), "initial_reviews": (project / "data/reviews").exists(),
    }
    assert not any(proof["snapshot"][key] for key in ("initial_env", "initial_index", "initial_reviews"))
    with (out / "snapshot.json").open("x", encoding="utf-8") as stream:
        json.dump(proof["snapshot"], stream, ensure_ascii=False, indent=2)
    proof["snapshot"] = {"head": proof["snapshot"]["head"], "selected_files": len(fingerprints),
                         "law_sha256": fingerprints[LAW.as_posix()], "manifest": "snapshot.json"}

    runtime = project / ".runtime"
    isolated_venv = runtime / "venv"
    venv.EnvBuilder(with_pip=True).create(isolated_venv)
    source = ROOT / ".runtime/venv/Lib/site-packages"
    shutil.copytree(source, isolated_venv / "Lib/site-packages", dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for item in ("ocr-models", "ocr-extras"):
        shutil.copytree(ROOT / ".runtime" / item, runtime / item, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    python = isolated_venv / "Scripts/python.exe"
    return project, python


def guard_folder(scratch):
    directory = scratch / "guard"
    directory.mkdir()
    (directory / "sitecustomize.py").write_text(
        "import os,sys,webbrowser\n"
        "from pathlib import Path\n"
        "def restrict(event,args):\n"
        "    if event == 'socket.connect':\n"
        "        address=args[1]\n"
        "        if not isinstance(address,tuple) or address[0] not in ('127.0.0.1','::1') or address[1]==3306:\n"
        "            raise PermissionError('W100 only permits loopback excluding port 3306')\n"
        "def capture(url,*args,**kwargs):\n"
        "    with Path(os.environ['W62_LAUNCH_CAPTURE']).open('a',encoding='utf-8') as handle:\n"
        "        handle.write(url+'\\n')\n"
        "    return True\n"
        "sys.addaudithook(restrict)\n"
        "webbrowser.open=capture\n",
        encoding="ascii",
    )
    return directory


def http_json(url, path):
    with OPENER.open(url + path, timeout=5) as response:
        return json.load(response)


@contextmanager
def launch(project, env, out, name, proof):
    port = int(env["CONTRACT_REVIEW_PORT"])
    capture = project / f"{name}-opened-url.txt"
    url = f"http://127.0.0.1:{port}"
    started = monotonic()
    with (out / f"{name}.log").open("xb") as log:
        child = subprocess.Popen(COMMAND, cwd=project, env={**env, "W62_LAUNCH_CAPTURE": str(capture)},
                                 stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, creationflags=FLAGS)
    try:
        health = wait_for_index(project, url, child, started, proof)
        deadline = monotonic() + 20
        while not capture.is_file() and monotonic() < deadline and child.poll() is None:
            sleep(0.2)
        assert capture.read_text("utf-8").splitlines() == [url + "/ui/01-dashboard/"]
        assert health["database"]["status"] == "ready"
        proof.update(ready_seconds=round(monotonic() - started, 2), index_count=health["indexed_count"],
                     build_mode=health["build_mode"], dashboard_address_captured=True)
        yield url
    finally:
        if child.poll() is None:
            subprocess.run(["taskkill.exe", "/PID", str(child.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=25, creationflags=FLAGS)
            child.wait(timeout=20)
        deadline = monotonic() + 20
        while not listener_closed(port) and monotonic() < deadline:
            sleep(0.2)
        proof["port_closed"] = listener_closed(port)
        assert proof["port_closed"]


def wait_ocr(url):
    started = monotonic()
    while monotonic() - started < 360:
        status = http_json(url, "/api/ocr/status")
        if status["state"] == "ready":
            return status
        if status["state"] in {"unavailable", "degraded", "table_unavailable"}:
            raise RuntimeError(f"OCR 主路未就绪，状态为 {status.get('state')}，{status.get('primary_reason')}")
        sleep(2)
    raise TimeoutError("结构 OCR 就绪超时")


def response_ok(response):
    assert response.ok, (response.status, response.url, response.text()[:260])
    return response


def account(page, url, login, password, action):
    go(page, url, "/account", {"mode": action})
    form = page.locator(f"#account-controls form[action='/api/auth/{action}']")
    form.locator("input[name=login]").fill(login)
    form.locator("input[name=password]").fill(password)
    form.get_by_role("button", name={"register": "注册", "login": "登录"}[action], exact=True).click()
    expect(page.locator("[data-identity-name]")).to_have_text(login, timeout=45000)
    identity = response_ok(page.context.request.get(url + "/api/auth/me")).json()
    assert identity["kind"] == "user"


def docx_proof(response):
    blob = response_ok(response).body()
    with ZipFile(BytesIO(blob)) as archive:
        source = archive.read("word/document.xml")
        assert "word/comments.xml" in archive.namelist()
        parsed = ElementTree.fromstring(source)
        content = "".join(node.text or "" for node in parsed.iter() if node.tag.endswith("}t"))
    assert content.strip()
    return {"http": response.status, "bytes": len(blob), "body_text_sha256": sha256(content.encode()).hexdigest()}


def online_flow(browser, url, owner, proof):
    with browser_session(browser, url) as ctx:
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        go(page, url, "/ui/01-dashboard/")
        expect(page.get_by_role("heading", name="合同合规审查工作台", exact=True)).to_be_visible(timeout=60000)
        account(page, url, *owner, "register")
        rid_map = {}
        for label, sample in (("text", TEXT), ("scan", SCAN)):
            go(page, url, "/ui/02-upload/")
            picker = page.locator("#workspace-contract-file")
            picker.locator("input[type=file]").set_input_files(str(sample))
            expect(picker).to_contain_text(sample.name, timeout=45000)
            started = monotonic()
            page.locator("#workspace-review-submit").click()
            link = page.locator("#workspace-review-result").get_by_role("link", name="查看本次合规报告", exact=True)
            expect(link).to_be_visible(timeout=360000)
            rid = link.get_attribute("href").split("review_id=", 1)[1].split("&", 1)[0]
            go(page, url, "/ui/05-report/", {"review_id": rid})
            expect(page.locator("#report-quick-nav")).to_be_visible(timeout=60000)
            api = url + f"/api/review/{rid}"
            review = response_ok(ctx.request.get(api)).json()
            cid = review["db_contract_id"]
            rule = review["rule_result"]
            findings = response_ok(ctx.request.get(api + "/findings")).json()["items"]
            assert findings, "审查结果未提供人工复核条目"
            finding = findings[0]
            note = "W100 隔离验收人工意见" + label
            response_ok(ctx.request.put(api + f"/findings/{finding['finding_id']}/human-review",
                                        data={"note": note, "confirmed": True}))
            row = {"review_id": rid, "contract_id": cid, "input_sha256": digest(sample), "seconds": round(monotonic() - started, 2),
                   "findings": len(findings), "finding_id": finding["finding_id"], "human_review_saved": True,
                   "word": docx_proof(ctx.request.get(api + "/report.docx"))}
            if label == "scan":
                pages = rule["input_ocr_pages"]
                assert len(pages) == 5 and all(p["source"] == "ocr" for p in pages)
                row["ocr_engines"] = sorted({p.get("engine") for p in pages if p.get("engine")})
                orig = response_ok(ctx.request.get(api + "/original-page/2")).body()
                assert orig.startswith(b"\x89PNG\r\n\x1a\n")
                row["page2_sha256"] = sha256(orig).hexdigest()
                go(page, url, "/ui/03-review/", {"review_id": rid, "pdf_page": 2})
                expect(page.locator("[data-source-preview]")).to_be_visible(timeout=60000)
            else:
                disabled = response_ok(ctx.request.post(api + "/qa", data={"question": "该合同有何需要复核？",
                                                                             "confirmed_cloud": True})).json()
                assert disabled["status"] == "disabled"
                row["cloud_unconfigured"] = disabled["status"]
            response_ok(ctx.request.delete(url + f"/api/contracts/{cid}?confirmed=true"))
            assert ctx.request.get(api).status == 404
            assert response_ok(ctx.request.get(api + "?archived=true")).json()["review_id"] == rid
            row["archived"] = True
            proof[label] = row
            rid_map[label] = (rid, cid, finding["finding_id"], note)
            print(f"{label} 审查、复核、Word 和归档通过", flush=True)
        proof["page_errors"] = errors
        assert not errors
        return rid_map


def archived_readback(browser, url, owner, identities, proof):
    with browser_session(browser, url) as ctx, browser_session(browser, url) as peer:
        page = ctx.new_page()
        account(page, url, *owner, "login")
        archived = response_ok(ctx.request.get(url + "/api/contracts?archived=true")).json()["items"]
        assert {row["id"] for row in archived} == {record[1] for record in identities.values()}
        go(page, url, "/ui/08-auth-library/", {"tab": "archive"})
        for label, (rid, _cid, finding_id, note) in identities.items():
            prefix = url + f"/api/review/{rid}"
            row = proof[label]
            assert ctx.request.get(prefix).status == 404
            assert response_ok(ctx.request.get(prefix + "?archived=true")).json()["input_sha256"] == row["input_sha256"]
            items = response_ok(ctx.request.get(prefix + "/findings?archived=true")).json()["items"]
            assert any(item["finding_id"] == finding_id and item["note"] == note for item in items)
            assert docx_proof(ctx.request.get(prefix + "/report.docx?archived=true"))["body_text_sha256"] == row["word"]["body_text_sha256"]
            assert peer.request.get(prefix + "?archived=true").status == 404
            if label == "scan":
                before = response_ok(ctx.request.get(prefix + "/original-page/2?archived=true")).body()
                assert sha256(before).hexdigest() == row["page2_sha256"]
                assert peer.request.get(prefix + "/original-page/2?archived=true").status == 404
                row["original_page_and_scope_after_restart"] = True
            row["history_and_word_after_restart"] = True


def run(scratch, out, proof):
    print("正在准备独立源码和本机依赖的副本。", flush=True)
    project, python = stage(scratch, out, proof)
    guard = guard_folder(scratch)
    folder = scratch / "codex-w62-overnight-w100"
    folder.mkdir()
    mysql = IsolatedMySQL(folder, Path(shutil.which("mysqld")))
    port = free_port()
    assert port not in {3306, mysql.port, 17860}
    env = {key: value for key, value in os.environ.items() if key.upper() in ENV_KEYS}
    env.update(PYTHONPATH=str(guard), PYTHONUTF8="1", PYTHONUNBUFFERED="1", GRADIO_ANALYTICS_ENABLED="False",
               PIP_NO_INDEX="1", ANONYMIZED_TELEMETRY="False", HF_HUB_OFFLINE="1",
               CONTRACT_REVIEW_HOST="127.0.0.1", CONTRACT_REVIEW_PORT=str(port),
               CONTRACT_REVIEW_DB_HOST="127.0.0.1", CONTRACT_REVIEW_DB_PORT=str(mysql.port),
               CONTRACT_REVIEW_DB_NAME="contract_review", CONTRACT_REVIEW_DB_USER="root",
               CONTRACT_REVIEW_JWT_SECRET=secrets.token_urlsafe(48), CONTRACT_REVIEW_OCR_ENABLED="1",
               CONTRACT_REVIEW_LLM_ENABLED="0", CONTRACT_REVIEW_SMTP_ENABLED="0")
    proof["dependencies"] = {"preparation": "复用本机已安装的依赖到新隔离 venv", "offline_pip_check": False}
    result = subprocess.run([str(python), "-B", "-m", "pip", "--isolated", "check"], cwd=project, env=env, check=True,
                            capture_output=True, encoding="utf-8", creationflags=FLAGS, timeout=120)
    proof["dependencies"].update(offline_pip_check=True, stdout=result.stdout.strip())
    (python.parents[1] / ".contract-review-ready").write_text("Dependencies verified by pip check.\n", encoding="utf-8")
    proof["public_inputs"] = {"text_sha256": digest(TEXT), "scan_sha256": digest(SCAN)}
    assert proof["public_inputs"]["scan_sha256"] == "bb475d43ca3d7cf60b6be2f40ac62e3988969e46127fd448b4e172d01991e32e"
    owner = ("w100-isolated@example.invalid", "W100-a8!" + secrets.token_urlsafe(24))
    try:
        initialize(mysql, out / "mysql-initialize.log", proof)
        mysql.options.append("--skip-log-bin")
        proof["mysql"] = mysql.start()
        proof["mysql"]["empty_before_migration"] = bool(empty_instance_identity(mysql))
        mysql.protect_account()
        env["CONTRACT_REVIEW_DB_PASSWORD"] = mysql.password
        prepare = [str(python), "-B", "scripts/prepare_database.py"]
        prepared = subprocess.run(prepare, env=env, cwd=project, capture_output=True, encoding="utf-8",
                                  errors="replace", creationflags=FLAGS, timeout=150)
        proof["database_prepare"] = {"command": prepare, "exit_code": prepared.returncode, "schema_versions": versions(mysql)}
        assert prepared.returncode == 0 and proof["database_prepare"]["schema_versions"] == [1, 2, 4]
        missing = subprocess.run([str(python), "-B", "scripts/preflight_env.py", "--check"], cwd=project,
            env={**env, "CONTRACT_REVIEW_OCR_MODEL_ROOT": str(project / "missing-ocr-models")}, capture_output=True,
            encoding="utf-8", errors="replace", creationflags=FLAGS, timeout=120)
        proof["missing_ocr"] = {"exit_code": missing.returncode,
                                "clear_message": "未完整预置的 OCR 模型" in missing.stdout}
        print(f"空库迁移完成，缺 OCR 模型检查：{proof['missing_ocr']}", flush=True)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True,
                                                  args=["--no-proxy-server", "--disable-background-networking"])
            proof["edge_version"] = browser.version
            try:
                proof["first_launch"] = {}
                with launch(project, env, out, "first-launch", proof["first_launch"]) as url:
                    assert proof["first_launch"]["build_mode"] == "fresh"
                    proof["ocr"] = wait_ocr(url)
                    proof["flows"] = {}
                    identities = online_flow(browser, url, owner, proof["flows"])
                stopped = mysql.process.pid
                mysql.stop()
                assert listener_closed(mysql.port)
                proof["mysql_restart"] = mysql.start()
                assert proof["mysql_restart"]["pid"] != stopped
                print("隔离应用与数据库已重启，正在回查归档。", flush=True)
                proof["second_launch"] = {}
                with launch(project, {**env, "CONTRACT_REVIEW_OCR_ENABLED": "0"}, out, "restart-launch", proof["second_launch"]) as url:
                    assert proof["second_launch"]["build_mode"] == "reused"
                    archived_readback(browser, url, owner, identities, proof["flows"])
            finally:
                browser.close()
    finally:
        mysql.stop()
        proof["isolated_database_port_closed"] = listener_closed(mysql.port)
        for file in out.glob("*.log"):
            if file.name in {"first-launch.log", "restart-launch.log"}:
                content = file.read_text("utf-8", errors="replace")
                for value in (mysql.password, env["CONTRACT_REVIEW_JWT_SECRET"], owner[1]):
                    if value and value in content:
                        content = content.replace(value, "[REDACTED]")
                        file.write_text(content, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    out = parser.parse_args().out_dir.resolve()
    out.mkdir(parents=True, exist_ok=False)
    proof = {"status": "failed", "command": COMMAND, "formal_db_connections": 0,
             "external_requests": 0, "provider_response_calls": 0}
    parent = (Path(os.environ["LOCALAPPDATA"]) / "Temp").resolve()
    with tempfile.TemporaryDirectory(prefix="codex-w100-clean-", dir=parent) as folder:
        scratch = Path(folder).resolve()
        assert scratch.parent == parent and scratch.name.startswith("codex-w100-clean-")
        try:
            run(scratch, out, proof)
            assert proof["missing_ocr"] == {"exit_code": 1, "clear_message": True}
            proof["status"] = "passed"
        except Exception as error:
            proof["error"] = f"{type(error).__name__}: {error}"
            import traceback
            traceback.print_exc()
    proof["scratch_removed"] = not scratch.exists()
    with (out / "verification.json").open("x", encoding="utf-8") as stream:
        json.dump(proof, stream, ensure_ascii=False, indent=2)
    return int(proof["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
