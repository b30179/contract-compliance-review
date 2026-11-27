"""W79 全方位真机实操验收测试（隔离 MySQL 9.5 + 真实 Web + 真实线上 DeepSeek + 真实 Edge 交互）。

严禁连接正式库 3306、严禁写入正式索引或修改 .env，也不执行 git push。
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any
from xml.etree import ElementTree as ET
import zipfile

import fitz
import pymysql
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.auth.security import migrate_auth_v2  # noqa: E402
from src.persistence.database import Database  # noqa: E402
from src.rag.index import eligible_law  # noqa: E402
from src.runtime import configure_runtime  # noqa: E402
from src.services.llm_engine import LLMRuntimeConfig, redact_secret  # noqa: E402
from src.services.review import ReviewService  # noqa: E402
from src.ui.navigation import NAVIGATION  # noqa: E402

MYSQLD_EXE = Path(r"C:\Program Files\MySQL\MySQL Server 9.5\bin\mysqld.exe")
TEST_DATA_DIR = Path(r"D:\Yuki\毕设工作区\测试数据包")
PAGE_PATHS = {key: path for key, path, _ in NAVIGATION}


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])
    if port == 3306:
        return _free_port()
    return port


def _parse_dotenv_key(dotenv_path: Path, key_name: str) -> str:
    if not dotenv_path.is_file():
        return ""
    for line in dotenv_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        k, v = stripped.split("=", 1)
        if k.strip() == key_name:
            return v.strip().strip('"').strip("'")
    return ""


def _seed_laws(laws_path: Path, *, max_records: int = 120) -> int:
    source_laws = ROOT / "data/processed/laws.jsonl"
    laws_path.parent.mkdir(parents=True, exist_ok=True)
    today_iso = datetime.now(timezone(timedelta(hours=8))).date().isoformat()
    selected: list[str] = []
    keywords = ("民法典", "合同", "违约", "买卖", "租赁", "服务", "仲裁", "电子签名", "担保")
    with source_laws.open("r", encoding="utf-8") as stream:
        for line in stream:
            raw = line.strip()
            if not raw:
                continue
            record = json.loads(raw)
            try:
                ok, _ = eligible_law(record, today_iso)
            except ValueError:
                continue
            if not ok:
                continue
            blob = json.dumps(record, ensure_ascii=False)
            if any(kw in blob for kw in keywords):
                selected.append(json.dumps(record, ensure_ascii=False))
                if len(selected) >= max_records:
                    break
    if not selected:
        raise RuntimeError("未能从只读法规库筛选到有效商务法规记录。")
    laws_path.write_text("\n".join(selected) + "\n", encoding="utf-8")
    return len(selected)


def _start_isolated_mysql(datadir: Path, port: int, password: str, log_path: Path) -> subprocess.Popen:
    if not MYSQLD_EXE.is_file():
        raise FileNotFoundError(f"未找到本机 MySQL 9.5：{MYSQLD_EXE}")
    datadir.mkdir(parents=True, exist_ok=True)
    basedir = MYSQLD_EXE.parents[1]
    init_proc = subprocess.run(
        [
            str(MYSQLD_EXE),
            "--no-defaults",
            "--initialize-insecure",
            f"--basedir={basedir.as_posix()}",
            f"--datadir={datadir.as_posix()}",
            "--console",
        ],
        cwd=datadir.parent,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
        check=False,
    )
    if init_proc.returncode != 0:
        raise RuntimeError(f"mysqld 初始化失败：{init_proc.stderr[-500:]}")

    log_handle = log_path.open("wb")
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.Popen(
        [
            str(MYSQLD_EXE),
            "--no-defaults",
            f"--basedir={basedir.as_posix()}",
            f"--datadir={datadir.as_posix()}",
            f"--log-error={(datadir.parent / 'mysqld.err').as_posix()}",
            "--bind-address=127.0.0.1",
            f"--port={port}",
            "--mysqlx=OFF",
            f"--pid-file={(datadir.parent / 'mysql.pid').as_posix()}",
            "--console",
        ],
        cwd=datadir.parent,
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        creationflags=flags,
    )

    deadline = time.monotonic() + 60.0
    conn = None
    while proc.poll() is None and time.monotonic() < deadline:
        try:
            conn = pymysql.connect(host="127.0.0.1", port=port, user="root", password="", charset="utf8mb4")
            break
        except Exception:
            time.sleep(0.3)
    if conn is None:
        log_handle.close()
        tail = ""
        try:
            tail = log_path.read_text(encoding="utf-8", errors="replace")[-600:]
        except OSError:
            pass
        if proc.poll() is None:
            proc.terminate()
        raise RuntimeError(f"隔离 MySQL 实例启动超时（rc={proc.poll()}）：{tail}")

    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("SELECT @@port, @@datadir")
                observed_port, observed_datadir = cur.fetchone()
                if int(observed_port) != port or int(observed_port) == 3306:
                    raise RuntimeError(f"MySQL 端口隔离校验失败：{observed_port}")
                if Path(str(observed_datadir)).resolve() != datadir.resolve():
                    raise RuntimeError(f"MySQL datadir 隔离校验失败：{observed_datadir}")
                cur.execute("ALTER USER 'root'@'localhost' IDENTIFIED BY %s", (password,))
                cur.execute("CREATE USER IF NOT EXISTS 'root'@'127.0.0.1' IDENTIFIED BY %s", (password,))
                cur.execute("GRANT ALL PRIVILEGES ON *.* TO 'root'@'127.0.0.1' WITH GRANT OPTION")
                cur.execute("FLUSH PRIVILEGES")
            conn.commit()
    finally:
        log_handle.close()
    return proc


def _validate_docx_bytes(data: bytes) -> dict[str, Any]:
    with zipfile.ZipFile(BytesIO(data), "r") as zf:
        names = set(zf.namelist())
        has_comments = "word/comments.xml" in names
        has_doc = "word/document.xml" in names
        comment_count = 0
        authors: list[str] = []
        has_rewrite = False
        if has_comments:
            root = ET.fromstring(zf.read("word/comments.xml"))
            w_ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            nodes = root.findall(f"{{{w_ns}}}comment")
            comment_count = len(nodes)
            authors = sorted({str(n.attrib.get(f"{{{w_ns}}}author") or "") for n in nodes})
            comments_text = "".join(root.itertext())
            has_rewrite = ("建议改写条款" in comments_text) or ("改写" in comments_text)
        has_table = False
        has_revision_table = False
        if has_doc:
            doc_root = ET.fromstring(zf.read("word/document.xml"))
            w_ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            has_table = bool(doc_root.findall(f".//{{{w_ns}}}tbl"))
            doc_text = "".join(doc_root.itertext())
            has_revision_table = "谈判修改建议对照表" in doc_text
    return {
        "valid": bool(has_doc and has_comments and comment_count > 0),
        "bytes": len(data),
        "has_document_xml": has_doc,
        "has_comments_xml": has_comments,
        "comment_count": comment_count,
        "authors": authors,
        "has_rewrite_comments": has_rewrite,
        "has_table": has_table,
        "has_revision_table": has_revision_table,
    }


def _make_oversized_pdf(path: Path, target_min_bytes: int = 5_600_000) -> int:
    """生成体积 > 5 MiB 的多页高噪扫描样张 PDF，供本地压缩预处理真实压测。"""
    doc = fitz.open()
    page_idx = 0
    while True:
        page = doc.new_page(width=1200, height=1600)
        raw_pixels = os.urandom(1200 * 1600 * 3)
        pix = fitz.Pixmap(fitz.csRGB, 1200, 1600, raw_pixels, False)
        page.insert_image(page.rect, stream=pix.tobytes("png"))
        page.insert_text((80, 100), f"Oversized Contract Page {page_idx + 1}", fontsize=24)
        page_idx += 1
        doc.save(path, garbage=0, deflate=False)
        size = path.stat().st_size
        if size >= target_min_bytes or page_idx >= 5:
            doc.close()
            return size


def _wait_for_page_stable(page: Any, selectors: tuple[str, ...], timeout_ms: int = 30_000) -> None:
    for selector in selectors:
        page.locator(selector).first.wait_for(state="visible", timeout=timeout_ms)
    page.wait_for_function(
        """(sels) => {
            const bars = Array.from(document.querySelectorAll('[role=progressbar]'))
                .some(node => node.getClientRects().length > 0);
            if (bars) return false;
            return sels.every(sel => {
                const el = document.querySelector(sel);
                if (!el) return false;
                return !(el.textContent || '').includes('正在读取真实记录');
            });
        }""",
        arg=list(selectors),
        timeout=timeout_ms,
    )
    page.evaluate("() => (document.fonts ? document.fonts.ready : Promise.resolve())")
    page.wait_for_timeout(250)


def run_acceptance(out_path: Path, screenshot_dir: Path) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright
    from uvicorn import Config, Server
    from src.api.workspace import create_workspace_app

    ascii_temp_root = Path(tempfile.gettempdir()).resolve()
    configure_runtime()
    screenshot_dir = screenshot_dir.resolve()
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    parent = (ROOT / ".runtime/tests").resolve()
    parent.mkdir(parents=True, exist_ok=True)

    api_key = os.environ.get("CONTRACT_REVIEW_LLM_API_KEY") or _parse_dotenv_key(
        ROOT / ".env", "CONTRACT_REVIEW_LLM_API_KEY"
    )
    if not api_key:
        raise RuntimeError("未检测到 DeepSeek API Key，无法执行 W79 真实线上模型全链路验收。")

    env_backup = {
        k: os.environ.get(k)
        for k in (
            "CONTRACT_REVIEW_JWT_SECRET",
            "CONTRACT_REVIEW_AGENT_ORCHESTRATION",
            "CONTRACT_REVIEW_AGENT_LLM_ENABLED",
            "CONTRACT_REVIEW_DB_HOST",
            "CONTRACT_REVIEW_DB_PORT",
            "CONTRACT_REVIEW_DB_USER",
            "CONTRACT_REVIEW_DB_NAME",
            "CONTRACT_REVIEW_DB_PASSWORD",
            "GRADIO_ANALYTICS_ENABLED",
        )
    }

    started = time.perf_counter()
    report: dict[str, Any] = {
        "task": "W79-full-system-acceptance",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "official_3306_touched": False,
        "formal_index_touched": False,
        "dotenv_modified": False,
        "scenarios": {},
        "all_passed": False,
    }

    with (
        tempfile.TemporaryDirectory(prefix="w79-acceptance-", dir=parent) as tmp_str,
        tempfile.TemporaryDirectory(prefix="w79-mysql-", dir=ascii_temp_root) as mysql_tmp_str,
    ):
        sandbox = Path(tmp_str).resolve()
        mysql_sandbox = Path(mysql_tmp_str).resolve()
        mysql_datadir = mysql_sandbox / "mysql-data"
        mysql_log = mysql_sandbox / "mysql.log"
        svc_root = sandbox / "service"
        db_port = _free_port()
        app_port = _free_port()
        while app_port == db_port:
            app_port = _free_port()
        db_password = secrets.token_hex(20)
        jwt_secret = secrets.token_urlsafe(48)

        mysql_proc: subprocess.Popen | None = None
        db: Database | None = None
        service: ReviewService | None = None
        server: Server | None = None
        worker: threading.Thread | None = None
        sock: socket.socket | None = None
        browser = None
        owner_ctx = None
        guest_ctx = None
        peer_ctx = None

        try:
            # 0. 基础设施初始化：独占 MySQL 9.5 + Chroma 法规索引 + FastAPI/Gradio Web
            mysql_proc = _start_isolated_mysql(mysql_datadir, db_port, db_password, mysql_log)
            os.environ["CONTRACT_REVIEW_JWT_SECRET"] = jwt_secret
            os.environ["CONTRACT_REVIEW_AGENT_ORCHESTRATION"] = "multi_specialist"
            os.environ["CONTRACT_REVIEW_AGENT_LLM_ENABLED"] = "1"
            os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"
            os.environ["CONTRACT_REVIEW_DB_HOST"] = "127.0.0.1"
            os.environ["CONTRACT_REVIEW_DB_PORT"] = str(db_port)
            os.environ["CONTRACT_REVIEW_DB_USER"] = "root"
            os.environ["CONTRACT_REVIEW_DB_NAME"] = "contract_review"
            os.environ["CONTRACT_REVIEW_DB_PASSWORD"] = db_password

            db = Database.from_environment()
            db.create_database()
            db.migrate()
            migrate_auth_v2(db)

            llm_cfg = LLMRuntimeConfig(
                enabled=True,
                provider="deepseek",
                model="deepseek-chat",
                base_url="https://api.deepseek.com/v1",
                api_key=api_key,
            )
            service = ReviewService(root=svc_root, llm_runtime_config=llm_cfg)
            seeded_laws = _seed_laws(service.laws_path, max_records=120)
            readiness = service.prepare_index()
            if readiness.get("status") != "ready":
                raise RuntimeError(f"隔离索引初始化失败：{readiness.get('message')}")

            app = create_workspace_app(service, database=db, with_ui=True, prepare=False)
            sock = socket.socket()
            sock.bind(("127.0.0.1", 0))
            actual_app_port = sock.getsockname()[1]
            base_url = f"http://127.0.0.1:{actual_app_port}"
            server = Server(Config(app, log_level="warning", access_log=False))
            worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            worker.start()
            for _ in range(180):
                if server.started:
                    break
                time.sleep(0.1)
            if not server.started:
                raise RuntimeError("uvicorn Web 服务启动超时")

            report["infrastructure"] = {
                "mysql_port": db_port,
                "mysql_datadir_isolated": str(mysql_datadir),
                "app_port": actual_app_port,
                "seeded_laws": seeded_laws,
                "indexed_count": readiness.get("indexed_count"),
            }

            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="msedge", headless=True)
                guest_ctx = browser.new_context(base_url=base_url, viewport={"width": 1366, "height": 900})
                owner_ctx = browser.new_context(base_url=base_url, viewport={"width": 1366, "height": 900}, accept_downloads=True)
                peer_ctx = browser.new_context(base_url=base_url, viewport={"width": 1366, "height": 900})

                # 场景 0：健康检查与 favicon
                h_resp = guest_ctx.request.get("/api/health")
                fav_resp = guest_ctx.request.get("/favicon.ico")
                report["scenarios"]["health_and_favicon"] = {
                    "passed": h_resp.status == 200 and fav_resp.status == 200 and h_resp.json().get("database", {}).get("status") == "ready",
                    "health_status": h_resp.status,
                    "favicon_status": fav_resp.status,
                    "db_health": h_resp.json().get("database"),
                }

                # 场景 1：游客上传 -> 注册登录 owner -> 认领匿名记录 -> peer 跨租户隔离
                me_guest = owner_ctx.request.get("/api/auth/me")
                guest_file = TEST_DATA_DIR / "01-规则与13类场景合同" / "02_采购合同.txt"
                guest_upload = owner_ctx.request.post(
                    "/api/review",
                    multipart={
                        "file": {"name": guest_file.name, "mimeType": "text/plain", "buffer": guest_file.read_bytes()},
                        "mode": "rule_based",
                        "stance": "party_b",
                        "orchestration": "multi_specialist",
                    },
                    timeout=60_000,
                )
                guest_rid = guest_upload.json()["review_id"]

                owner_email = f"w79-owner-{secrets.token_hex(4)}@example.invalid"
                owner_pw = f"Owner-{secrets.token_hex(8)}!"
                peer_email = f"w79-peer-{secrets.token_hex(4)}@example.invalid"
                peer_pw = f"Peer-{secrets.token_hex(8)}!"

                reg_owner = owner_ctx.request.post("/api/auth/register", data={"email": owner_email, "password": owner_pw})
                claim_resp = owner_ctx.request.post("/api/auth/claim")
                reg_peer = peer_ctx.request.post("/api/auth/register", data={"email": peer_email, "password": peer_pw})
                claim_json = claim_resp.json()
                claimed_cid = owner_ctx.request.get(f"/api/review/{guest_rid}").json().get("db_contract_id")

                peer_read_review = peer_ctx.request.get(f"/api/review/{guest_rid}")
                peer_read_docx = peer_ctx.request.get(f"/api/review/{guest_rid}/report.docx")
                peer_read_contract = peer_ctx.request.get(f"/api/contracts/{claimed_cid}")

                report["scenarios"]["guest_register_claim_isolation"] = {
                    "passed": (
                        me_guest.status == 200
                        and guest_upload.status == 200
                        and reg_owner.status in (200, 201)
                        and reg_peer.status in (200, 201)
                        and claim_resp.status == 200
                        and claim_json.get("claimed_contracts", 0) >= 1
                        and peer_read_review.status == 404
                        and peer_read_docx.status == 404
                        and peer_read_contract.status == 404
                    ),
                    "claim_result": claim_json,
                    "claimed_contract_id": claimed_cid,
                    "peer_denied_statuses": {
                        "review": peer_read_review.status,
                        "docx": peer_read_docx.status,
                        "contract": peer_read_contract.status,
                    },
                }

                # 场景 2：真实线上 DeepSeek 多 Agent + 规则/RAG 护栏（销售合同 + 真实公开示范合同）
                ds_cases = []
                primary_ds_rid = ""
                for fpath in (
                    TEST_DATA_DIR / "01-规则与13类场景合同" / "01_综合五规则触发_销售合同.docx",
                    TEST_DATA_DIR / "01-规则与13类场景合同" / "真实公开示范文本参考" / "P020191129401345965439.docx",
                ):
                    r = owner_ctx.request.post(
                        "/api/review",
                        multipart={
                            "file": {
                                "name": fpath.name,
                                "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                "buffer": fpath.read_bytes(),
                            },
                            "mode": "auto",
                            "stance": "party_b",
                            "orchestration": "multi_specialist",
                        },
                        timeout=180_000,
                    )
                    payload = r.json()
                    if not primary_ds_rid and fpath.name.startswith("01_"):
                        primary_ds_rid = payload["review_id"]
                    ma = payload.get("llm_multi_agent") or {}
                    ds_cases.append(
                        {
                            "filename": fpath.name,
                            "http_status": r.status,
                            "x_persisted": r.headers.get("x-persisted"),
                            "review_id": payload.get("review_id"),
                            "llm_status": ma.get("status"),
                            "provider": ma.get("provider"),
                            "model": ma.get("model"),
                            "external_requests": ma.get("external_requests"),
                            "provider_response_calls": ma.get("provider_response_calls"),
                            "semantic_findings_count": len(ma.get("semantic_findings") or []),
                            "rewrites_count": len(ma.get("rewrites") or []),
                            "guardrail_audit": ma.get("guardrail_audit"),
                            "usage": ma.get("usage"),
                        }
                    )

                with pymysql.connect(
                    host="127.0.0.1", port=db_port, user="root", password=db_password, database="contract_review", charset="utf8mb4"
                ) as conn:
                    with conn.cursor() as cur:
                        cur.execute("SELECT COUNT(*) FROM reviews WHERE id IN (%s, %s)", (ds_cases[0]["review_id"], ds_cases[1]["review_id"]))
                        mysql_persisted_count = int(cur.fetchone()[0])

                report["scenarios"]["real_deepseek_multi_agent"] = {
                    "passed": (
                        mysql_persisted_count == 2
                        and all(
                            c["http_status"] == 200
                            and c["llm_status"] in {"success", "partial"}
                            and int(c["provider_response_calls"] or 0) >= 3
                            and c["semantic_findings_count"] > 0
                            and c["rewrites_count"] > 0
                            for c in ds_cases
                        )
                    ),
                    "mysql_persisted_reviews": mysql_persisted_count,
                    "cases": ds_cases,
                }

                # 场景 3：自定义红线 + 人工复核 + 四种格式导出
                cr_resp = owner_ctx.request.post(
                    "/api/custom-rules",
                    data={
                        "name": "W79单方解释权监控",
                        "keywords": "最终解释权、随时解除",
                        "risk_level": "高",
                        "advice": "改为双方协商解释及合理催告解除。",
                    },
                )
                cr_list = owner_ctx.request.get("/api/custom-rules").json()
                findings_resp = owner_ctx.request.get(f"/api/review/{primary_ds_rid}/findings")
                first_finding_id = findings_resp.json()["items"][0]["finding_id"]
                save_hr = owner_ctx.request.put(
                    f"/api/review/{primary_ds_rid}/findings/{first_finding_id}/human-review",
                    data={"note": "W79真机验收复核：已对照原条款与DeepSeek改写意见。", "confirmed": True},
                )

                exp_md = owner_ctx.request.get(f"/api/review/{primary_ds_rid}/report")
                exp_html = owner_ctx.request.get(f"/api/review/{primary_ds_rid}/report.html")
                exp_docx = owner_ctx.request.get(f"/api/review/{primary_ds_rid}/report.docx", timeout=60_000)
                exp_chk = owner_ctx.request.get(f"/api/review/{primary_ds_rid}/findings/report.html")
                docx_meta = _validate_docx_bytes(exp_docx.body()) if exp_docx.status == 200 else {"valid": False}

                report["scenarios"]["custom_rules_human_review_and_exports"] = {
                    "passed": (
                        cr_resp.status in (200, 201)
                        and len(cr_list.get("items") or []) >= 1
                        and save_hr.status == 200
                        and exp_md.status == 200
                        and exp_html.status == 200
                        and bool(exp_html.headers.get("content-security-policy"))
                        and exp_docx.status == 200
                        and docx_meta.get("valid") is True
                        and docx_meta.get("has_revision_table") is True
                        and docx_meta.get("has_rewrite_comments") is True
                        and exp_chk.status == 200
                    ),
                    "custom_rule_count": len(cr_list.get("items") or []),
                    "human_review_status": save_hr.status,
                    "export_statuses": {
                        "md": exp_md.status,
                        "html": exp_html.status,
                        "docx": exp_docx.status,
                        "checklist": exp_chk.status,
                    },
                    "docx_validation": docx_meta,
                }

                # 场景 4：版本对比 + 谈判成效摘要 + HTML/DOCX 导出 + 跨租户隔离
                v1_path = TEST_DATA_DIR / "02-版本对比配对" / "设备采购合同_v1_初稿.docx"
                v2_path = TEST_DATA_DIR / "02-版本对比配对" / "设备采购合同_v2_修订稿.docx"
                up_v1 = owner_ctx.request.post(
                    "/api/review",
                    multipart={"file": {"name": v1_path.name, "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "buffer": v1_path.read_bytes()}, "mode": "rule_based", "stance": "party_a", "orchestration": "multi_specialist"},
                    timeout=90_000,
                ).json()
                v1_cid = owner_ctx.request.get(f"/api/review/{up_v1['review_id']}").json()["db_contract_id"]
                up_v2 = owner_ctx.request.post(
                    "/api/review",
                    multipart={"file": {"name": v2_path.name, "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "buffer": v2_path.read_bytes()}, "mode": "rule_based", "contract_id": str(v1_cid), "stance": "party_a", "orchestration": "multi_specialist"},
                    timeout=90_000,
                ).json()
                cmp_resp = owner_ctx.request.post("/api/compare", data={"left_id": up_v1["review_id"], "right_id": up_v2["review_id"]})
                cmp_html = owner_ctx.request.get(f"/api/compare/export.html?left_id={up_v1['review_id']}&right_id={up_v2['review_id']}")
                cmp_docx = owner_ctx.request.get(f"/api/compare/export.docx?left_id={up_v1['review_id']}&right_id={up_v2['review_id']}")
                peer_cmp = peer_ctx.request.get(f"/api/compare/export.docx?left_id={up_v1['review_id']}&right_id={up_v2['review_id']}")
                with zipfile.ZipFile(BytesIO(cmp_docx.body()), "r") as zf:
                    cmp_docx_ok = "word/document.xml" in zf.namelist()

                report["scenarios"]["version_diff_export_and_isolation"] = {
                    "passed": (
                        cmp_resp.status == 200
                        and cmp_html.status == 200
                        and bool(cmp_html.headers.get("content-security-policy"))
                        and cmp_docx.status == 200
                        and cmp_docx_ok
                        and peer_cmp.status == 404
                    ),
                    "compare_status": cmp_resp.status,
                    "export_html_status": cmp_html.status,
                    "export_docx_status": cmp_docx.status,
                    "peer_compare_denied": peer_cmp.status,
                }

                # 场景 5：履约到期日抽取、站内提醒窗口与去重
                obl1_path = TEST_DATA_DIR / "03-履约日期与提醒" / "01_30天内到期_2026-12-12.txt"
                obl2_path = TEST_DATA_DIR / "03-履约日期与提醒" / "04_已逾期7天_2026-11-20.txt"
                up_o1 = owner_ctx.request.post(
                    "/api/review",
                    multipart={"file": {"name": obl1_path.name, "mimeType": "text/plain", "buffer": obl1_path.read_bytes()}, "mode": "rule_based"},
                    timeout=60_000,
                ).json()
                up_o2 = owner_ctx.request.post(
                    "/api/review",
                    multipart={"file": {"name": obl2_path.name, "mimeType": "text/plain", "buffer": obl2_path.read_bytes()}, "mode": "rule_based"},
                    timeout=60_000,
                ).json()
                o1_cid = owner_ctx.request.get(f"/api/review/{up_o1['review_id']}").json()["db_contract_id"]
                o2_cid = owner_ctx.request.get(f"/api/review/{up_o2['review_id']}").json()["db_contract_id"]
                due_probe = owner_ctx.request.get(f"/api/contracts/{o1_cid}/due-date?review_id={up_o1['review_id']}").json()
                save_o1 = owner_ctx.request.post("/api/obligations", data={"contract_id": o1_cid, "description": "30天内付款履约测试", "due_date": "2026-12-12", "source_note": "W79实测"})
                save_o2 = owner_ctx.request.post("/api/obligations", data={"contract_id": o2_cid, "description": "已逾期事项测试", "due_date": "2026-11-20", "source_note": "W79实测"})
                rem_run1 = owner_ctx.request.post("/api/reminders/run").json()
                rem_run2 = owner_ctx.request.post("/api/reminders/run").json()
                obls_after = owner_ctx.request.get("/api/obligations").json()

                report["scenarios"]["obligations_and_reminders_dedup"] = {
                    "passed": (
                        save_o1.status in (200, 201)
                        and save_o2.status in (200, 201)
                        and int(rem_run1.get("created_count") or 0) >= 2
                        and int(rem_run2.get("created_count") or 0) == 0
                        and len(obls_after.get("notifications") or []) >= 2
                    ),
                    "due_probe_status": due_probe.get("status"),
                    "due_probe_date": due_probe.get("due_date"),
                    "metrics": obls_after.get("metrics"),
                    "run1_created": rem_run1.get("created_count"),
                    "run2_created": rem_run2.get("created_count"),
                    "notification_count": len(obls_after.get("notifications") or []),
                }

                # 场景 6：批量包 ZIP + 4 类异常边界防御
                zip_path = TEST_DATA_DIR / "05-批量包与异常边界" / "合同包测试_含正常与损坏件.zip"
                batch_resp = owner_ctx.request.post(
                    "/api/review/batch",
                    multipart={"files": {"name": zip_path.name, "mimeType": "application/zip", "buffer": zip_path.read_bytes()}},
                    timeout=120_000,
                )
                boundary_results = {}
                for fname, expected_code in (
                    ("异常_不支持格式.xyz", 415),
                    ("异常_空文件.txt", 422),
                    ("异常_损坏PDF.pdf", 422),
                    ("异常_加密PDF.pdf", 422),
                ):
                    fpath = TEST_DATA_DIR / "05-批量包与异常边界" / fname
                    br = owner_ctx.request.post(
                        "/api/review",
                        multipart={"file": {"name": fname, "mimeType": "application/octet-stream", "buffer": fpath.read_bytes()}, "mode": "rule_based"},
                    )
                    boundary_results[fname] = {"status": br.status, "expected": expected_code, "detail": br.json().get("detail")}

                batch_json = batch_resp.json() if batch_resp.status == 200 else {}
                report["scenarios"]["batch_and_error_boundaries"] = {
                    "passed": (
                        batch_resp.status == 200
                        and (batch_json.get("overview") or {}).get("ok_count", 0) >= 2
                        and (batch_json.get("overview") or {}).get("failed_count", 0) >= 1
                        and all(v["status"] == v["expected"] for v in boundary_results.values())
                    ),
                    "batch_status": batch_resp.status,
                    "batch_overview": batch_json.get("overview"),
                    "boundary_checks": boundary_results,
                }

                # 场景 7：合同软归档与只读回看/历史导出
                arch_del = owner_ctx.request.delete(f"/api/contracts/{claimed_cid}?confirmed=true")
                active_ids = {item["id"] for item in owner_ctx.request.get("/api/contracts").json().get("items") or []}
                arch_ids = {item["id"] for item in owner_ctx.request.get("/api/contracts?archived=true").json().get("items") or []}
                arch_md = owner_ctx.request.get(f"/api/review/{guest_rid}/report?archived=true")
                arch_html = owner_ctx.request.get(f"/api/review/{guest_rid}/report.html?archived=true")
                arch_docx = owner_ctx.request.get(f"/api/review/{guest_rid}/report.docx?archived=true")
                arch_peer = peer_ctx.request.get(f"/api/review/{guest_rid}/report?archived=true")

                report["scenarios"]["archive_and_readonly_export"] = {
                    "passed": (
                        arch_del.status == 200
                        and claimed_cid not in active_ids
                        and claimed_cid in arch_ids
                        and arch_md.status == 200
                        and arch_html.status == 200
                        and arch_docx.status == 200
                        and arch_peer.status == 404
                    ),
                    "archive_delete_status": arch_del.status,
                    "removed_from_active": claimed_cid not in active_ids,
                    "present_in_archived": claimed_cid in arch_ids,
                    "archived_export_statuses": {"md": arch_md.status, "html": arch_html.status, "docx": arch_docx.status},
                    "peer_denied": arch_peer.status,
                }

                # 场景 8：真实 Edge 全站 9 页交互实测 + W78 新面板 + 拓扑点击联动 + 截图
                pages_spec = (
                    ("01-dashboard", "/ui/01-dashboard/", ("#dashboard-metrics", "#dashboard-contracts")),
                    ("02-upload", "/ui/02-upload/", ("#upload-identity", "#workspace-review-stance", "#workspace-review-submit")),
                    ("03-review", f"/ui/03-review/?review_id={primary_ds_rid}", ("#review-document", "#review-current-state", "#review-current-findings")),
                    ("04-collaboration", f"/ui/04-collaboration/?review_id={primary_ds_rid}", ("#workspace-collaboration-topology", "#workspace-collaboration-llm-multi-agent")),
                    ("05-report", f"/ui/05-report/?review_id={primary_ds_rid}", ("#workspace-report-priority", "#workspace-report-display")),
                    ("06-version-diff", "/ui/06-version-diff/", ("#diff-result",)),
                    ("07-analytics", "/ui/07-analytics/", ("#analytics-status", "#analytics-chart-1")),
                    ("08-auth-library", "/ui/08-auth-library/", ("#library-status", "#library-rows")),
                    ("09-reminders", "/ui/09-obligation/", ("#obligation-status", "#obligation-rows")),
                )

                pages_report = []
                collab_interactive_ok = False
                report_ma_visible = False
                db_ui_checks: dict[str, dict[str, Any]] = {}
                for pkey, purl, sels in pages_spec:
                    page = owner_ctx.new_page()
                    page.set_default_timeout(30_000)
                    c_errs: list[str] = []
                    p_errs: list[str] = []
                    page.on("console", lambda msg, b=c_errs: b.append(msg.text) if msg.type == "error" else None)
                    page.on("pageerror", lambda err, b=p_errs: b.append(str(err)))
                    try:
                        resp = page.goto(purl, wait_until="domcontentloaded")
                        _wait_for_page_stable(page, sels)

                        if pkey in ("01-dashboard", "06-version-diff", "08-auth-library"):
                            body_text = page.locator("body").inner_text()
                            has_unavailable = "项目数据库暂不可用" in body_text
                            has_empty_db = "暂无入库合同" in body_text
                            has_real_contract = (
                                "设备采购合同_v1_初稿" in body_text
                                if pkey == "01-dashboard"
                                else "01_综合五规则触发_销售合同" in body_text
                                if pkey == "08-auth-library"
                                else True
                            )
                            db_ui_checks[pkey] = {
                                "no_unavailable_banner": not has_unavailable,
                                "no_empty_db_banner": not has_empty_db,
                                "shows_real_contracts": has_real_contract,
                            }

                        if pkey == "04-collaboration":
                            panel_txt = page.locator("#workspace-collaboration-llm-multi-agent").inner_text()
                            node_loc = page.locator("#workspace-collaboration-topology [data-stage-target]").first
                            if node_loc.count() > 0:
                                node_loc.click()
                                page.wait_for_timeout(150)
                            highlighted = page.locator(".od-collab-card.is-highlighted").count()
                            collab_interactive_ok = ("deepseek" in panel_txt.lower()) and (highlighted >= 1)

                        if pkey == "05-report":
                            tab_btn = page.get_by_role("tab", name="模型建议")
                            if tab_btn.count() > 0:
                                tab_btn.first.click()
                                page.locator("#workspace-report-llm-multi-agent").wait_for(state="visible", timeout=15_000)
                                page.wait_for_timeout(200)
                            rep_txt = page.locator("#workspace-report-llm-multi-agent").inner_text()
                            report_ma_visible = "deepseek" in rep_txt.lower()

                        metrics = page.evaluate(
                            """() => ({
                                scrollWidth: document.documentElement.scrollWidth,
                                clientWidth: document.documentElement.clientWidth,
                                overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth + 4,
                            })"""
                        )
                        shot = screenshot_dir / f"{pkey}.png"
                        page.screenshot(path=str(shot), animations="disabled", full_page=True)
                        pages_report.append(
                            {
                                "page_key": pkey,
                                "http_status": resp.status if resp else None,
                                "console_errors": c_errs,
                                "page_errors": p_errs,
                                "horizontal_overflow": bool(metrics["overflow"]),
                                "scroll_width": metrics["scrollWidth"],
                                "client_width": metrics["clientWidth"],
                                "screenshot": str(shot),
                            }
                        )
                    finally:
                        page.close()

                db_ui_ok = len(db_ui_checks) == 3 and all(
                    v["no_unavailable_banner"] and v["no_empty_db_banner"] and v["shows_real_contracts"]
                    for v in db_ui_checks.values()
                )
                report["scenarios"]["browser_9pages_and_w78_interactions"] = {
                    "passed": (
                        len(pages_report) == 9
                        and all(p["http_status"] == 200 for p in pages_report)
                        and sum(len(p["console_errors"]) for p in pages_report) == 0
                        and sum(len(p["page_errors"]) for p in pages_report) == 0
                        and not any(p["horizontal_overflow"] for p in pages_report)
                        and collab_interactive_ok
                        and report_ma_visible
                        and db_ui_ok
                    ),
                    "collab_panel_and_topology_click_ok": collab_interactive_ok,
                    "report_ma_panel_visible": report_ma_visible,
                    "db_ui_checks": db_ui_checks,
                    "pages": pages_report,
                }

                # 场景 9：本地脏文件预处理工具 prepare_contract_file.py 实测（.doc 引导 + >5MiB PDF 压缩后上传）
                prep_dir = sandbox / "prep"
                prep_dir.mkdir(parents=True, exist_ok=True)
                doc_src = TEST_DATA_DIR / "01-规则与13类场景合同" / "真实公开示范文本参考" / "P020191129399501063388.doc"
                doc_copy = prep_dir / doc_src.name
                shutil.copy2(doc_src, doc_copy)
                doc_cli = subprocess.run(
                    [sys.executable, "-B", "scripts/prepare_contract_file.py", "--input", str(doc_copy)],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    check=False,
                )

                doc_converted_path = prep_dir / f"{doc_copy.stem}_prepared.docx"
                doc_upload_status = None
                if doc_cli.returncode == 0 and doc_converted_path.is_file():
                    up_doc = owner_ctx.request.post(
                        "/api/review",
                        multipart={
                            "file": {"name": doc_converted_path.name, "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "buffer": doc_converted_path.read_bytes()},
                            "mode": "rule_based",
                        },
                        timeout=60_000,
                    )
                    doc_upload_status = up_doc.status

                big_pdf = prep_dir / "oversized_scan.pdf"
                compressed_pdf = prep_dir / "compressed_scan.pdf"
                orig_bytes = _make_oversized_pdf(big_pdf)
                pdf_cli = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        "scripts/prepare_contract_file.py",
                        "--input",
                        str(big_pdf),
                        "--output",
                        str(compressed_pdf),
                        "--max-mb",
                        "4.5",
                    ],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    check=False,
                )
                comp_bytes = compressed_pdf.stat().st_size if compressed_pdf.is_file() else 0
                comp_upload_status = None
                if compressed_pdf.is_file() and comp_bytes <= 5 * 1024 * 1024:
                    up_comp = owner_ctx.request.post(
                        "/api/review",
                        multipart={
                            "file": {"name": compressed_pdf.name, "mimeType": "application/pdf", "buffer": compressed_pdf.read_bytes()},
                            "mode": "rule_based",
                        },
                        timeout=60_000,
                    )
                    comp_upload_status = up_comp.status

                report["scenarios"]["local_prep_cli"] = {
                    "passed": (
                        (doc_cli.returncode == 2 or doc_upload_status == 200)
                        and pdf_cli.returncode == 0
                        and orig_bytes > 5 * 1024 * 1024
                        and 0 < comp_bytes <= 5 * 1024 * 1024
                        and comp_upload_status == 422
                    ),
                    "doc_cli_returncode": doc_cli.returncode,
                    "doc_upload_http_status": doc_upload_status,
                    "doc_cli_message": (doc_cli.stdout or doc_cli.stderr).strip()[:200],
                    "oversized_pdf_bytes": orig_bytes,
                    "compressed_pdf_bytes": comp_bytes,
                    "compressed_image_pdf_upload_status_without_ocr": comp_upload_status,
                }

            report["all_passed"] = all(bool(v.get("passed")) for v in report["scenarios"].values())
        finally:
            for ctx in (guest_ctx, owner_ctx, peer_ctx):
                if ctx is not None:
                    try:
                        ctx.close()
                    except Exception:
                        pass
            if browser is not None:
                try:
                    browser.close()
                except Exception:
                    pass
            if server is not None:
                server.should_exit = True
                if worker is not None:
                    worker.join(timeout=20)
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
            if service is not None:
                service.stop_preparation()
            if db is not None:
                db.dispose()
            if mysql_proc is not None and mysql_proc.poll() is None:
                try:
                    with pymysql.connect(host="127.0.0.1", port=db_port, user="root", password=db_password, connect_timeout=3) as sconn:
                        with sconn.cursor() as scur:
                            scur.execute("SHUTDOWN")
                except Exception:
                    pass
                try:
                    mysql_proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    mysql_proc.terminate()
                    try:
                        mysql_proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        mysql_proc.kill()
                        mysql_proc.wait(timeout=5)
                time.sleep(0.5)
            for k, prev in env_backup.items():
                if prev is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = prev

    report["elapsed_seconds"] = round(time.perf_counter() - started, 3)
    report["temp_dir_cleaned"] = not any(parent.glob("w79-acceptance-*"))
    serialized = redact_secret(json.dumps(report, ensure_ascii=False, indent=2), api_key)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(serialized + "\n", encoding="utf-8", newline="\n")
    return json.loads(serialized)


def main() -> int:
    parser = argparse.ArgumentParser(description="W79 全方位真机实操验收测试")
    parser.add_argument("--out", type=Path, default=ROOT / "docs/reports/evidence/W79/acceptance.json")
    parser.add_argument("--screenshot-dir", type=Path, default=ROOT / "docs/reports/evidence/W79/screenshots")
    args = parser.parse_args()
    result = run_acceptance(args.out, args.screenshot_dir)
    print(json.dumps({"all_passed": result["all_passed"], "elapsed_seconds": result["elapsed_seconds"], "temp_dir_cleaned": result["temp_dir_cleaned"], "summary": {k: v.get("passed") for k, v in result["scenarios"].items()}}, ensure_ascii=False, indent=2))
    return 0 if result["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
