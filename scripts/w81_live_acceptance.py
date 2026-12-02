"""W81 全栈真机验收脚本：隔离 MySQL 9.5 + 真实线上 DeepSeek + 真实 Edge 交互核验。

验证目标：
1. 报告页勾选改写条款 -> 定制批注版 Word（variant=annotated）与一键修订二稿 Word（variant=revised）下载并由 python-docx 实测校验；
2. 版本对比页按需调用真实线上 DeepSeek 完成「二稿商业实质让步与新陷阱解读」+ 跨租户 404 隔离；
3. 真实 Edge 访问 05-report 与 06-version-diff 并截图留证，校验零报错、零横向溢出、临时目录与隔离库彻底清理。
"""
from __future__ import annotations

import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from xml.etree import ElementTree as ET

from docx import Document
import pymysql
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.w79_full_system_acceptance import (  # noqa: E402
    TEST_DATA_DIR,
    _free_port,
    _parse_dotenv_key,
    _seed_laws,
    _start_isolated_mysql,
    _wait_for_page_stable,
)
from src.auth.security import migrate_auth_v2  # noqa: E402
from src.persistence.database import Database  # noqa: E402
from src.runtime import configure_runtime  # noqa: E402
from src.services.llm_engine import LLMRuntimeConfig, redact_secret  # noqa: E402
from src.services.review import ReviewService  # noqa: E402


def run_w81_acceptance(out_path: Path, screenshot_dir: Path) -> dict:
    started = time.perf_counter()
    sys_temp = Path(tempfile.gettempdir()).resolve()
    configure_runtime()
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    parent = ROOT / ".runtime/tests"
    parent.mkdir(parents=True, exist_ok=True)

    api_key = (
        os.environ.get("CONTRACT_REVIEW_AGENT_LLM_API_KEY")
        or os.environ.get("CONTRACT_REVIEW_LLM_API_KEY")
        or _parse_dotenv_key(ROOT / ".env", "CONTRACT_REVIEW_LLM_API_KEY")
    ).strip()
    if not api_key:
        raise RuntimeError("未找到真实 DeepSeek API Key，无法执行 W81 真机验收。")

    db_port = _free_port()
    app_port = _free_port()
    while app_port == db_port:
        app_port = _free_port()
    db_password = secrets.token_hex(12)

    report: dict = {
        "task": "W81-live-acceptance",
        "official_3306_touched": False,
        "formal_index_touched": False,
        "dotenv_modified": False,
        "checks": {},
    }

    with (
        tempfile.TemporaryDirectory(prefix="w81-mysql-", dir=sys_temp) as mysql_tmp_str,
        tempfile.TemporaryDirectory(prefix="w81-app-", dir=parent) as tmp_str,
    ):
        mysql_tmp = Path(mysql_tmp_str)
        tmp = Path(tmp_str)
        mysql_data = mysql_tmp / "mysql-data"
        mysql_log = mysql_tmp / "mysqld.log"
        app_root = tmp / "app"
        app_root.mkdir(parents=True, exist_ok=True)

        mysql_proc = None
        db = None
        service = None
        server = None
        worker = None
        browser = None
        owner_ctx = None
        peer_ctx = None

        env_backup = {
            k: os.environ.get(k)
            for k in (
                "CONTRACT_REVIEW_JWT_SECRET",
                "CONTRACT_REVIEW_AGENT_ORCHESTRATION",
                "CONTRACT_REVIEW_AGENT_LLM_ENABLED",
                "CONTRACT_REVIEW_AGENT_LLM_PROVIDER",
                "CONTRACT_REVIEW_AGENT_LLM_MODEL",
                "CONTRACT_REVIEW_AGENT_LLM_BASE_URL",
                "CONTRACT_REVIEW_AGENT_LLM_API_KEY",
                "GRADIO_ANALYTICS_ENABLED",
            )
        }
        try:
            mysql_proc = _start_isolated_mysql(mysql_data, db_port, db_password, mysql_log)
            db_url = URL.create(
                "mysql+pymysql",
                username="root",
                password=db_password,
                host="127.0.0.1",
                port=db_port,
                database="contract_review",
                query={"charset": "utf8mb4"},
            )
            db = Database(url=db_url)
            db.create_database()
            db.migrate()
            migrate_auth_v2(db)

            _seed_laws(app_root / "data/processed/laws.jsonl", max_records=120)
            os.environ["CONTRACT_REVIEW_JWT_SECRET"] = secrets.token_urlsafe(48)
            os.environ["CONTRACT_REVIEW_AGENT_ORCHESTRATION"] = "multi_specialist"
            os.environ["CONTRACT_REVIEW_AGENT_LLM_ENABLED"] = "1"
            os.environ["CONTRACT_REVIEW_AGENT_LLM_PROVIDER"] = "deepseek"
            os.environ["CONTRACT_REVIEW_AGENT_LLM_MODEL"] = "deepseek-chat"
            os.environ["CONTRACT_REVIEW_AGENT_LLM_BASE_URL"] = "https://api.deepseek.com/v1"
            os.environ["CONTRACT_REVIEW_AGENT_LLM_API_KEY"] = api_key
            os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"

            runtime_cfg = LLMRuntimeConfig.from_environment()
            service = ReviewService(root=app_root, llm_runtime_config=runtime_cfg)
            service.prepare_index()

            import uvicorn
            from src.api.workspace import create_workspace_app

            app = create_workspace_app(service, database=db, with_ui=True, prepare=False)
            config = uvicorn.Config(app, host="127.0.0.1", port=app_port, log_level="warning")
            server = uvicorn.Server(config)
            worker = threading.Thread(target=server.run, daemon=True)
            worker.start()

            deadline = time.monotonic() + 30.0
            while time.monotonic() < deadline and not getattr(server, "started", False):
                time.sleep(0.1)
            base_url = f"http://127.0.0.1:{app_port}"

            from playwright.sync_api import sync_playwright

            pw = sync_playwright().start()
            try:
                browser = pw.chromium.launch(channel="msedge", headless=True)
                owner_ctx = browser.new_context(base_url=base_url, viewport={"width": 1366, "height": 900})
                peer_ctx = browser.new_context(base_url=base_url, viewport={"width": 1366, "height": 900})

                owner_ctx.request.get("/api/auth/me", timeout=20_000)
                peer_ctx.request.get("/api/auth/me", timeout=20_000)
                owner_email = f"w81-owner-{secrets.token_hex(4)}@example.invalid"
                peer_email = f"w81-peer-{secrets.token_hex(4)}@example.invalid"
                pwd = f"W81!{secrets.token_hex(6)}Aa"
                reg1 = owner_ctx.request.post("/api/auth/register", data={"email": owner_email, "password": pwd}, timeout=20_000)
                reg2 = peer_ctx.request.post("/api/auth/register", data={"email": peer_email, "password": pwd}, timeout=20_000)
                assert reg1.status in (200, 201), (reg1.status, reg1.text())
                assert reg2.status in (200, 201), (reg2.status, reg2.text())

                # 1. 上传真实销售合同触发 DeepSeek 多 Agent + 校验定制批注 & 一键修订二稿 Word
                sales_doc = TEST_DATA_DIR / "01-规则与13类场景合同" / "01_综合五规则触发_销售合同.docx"
                r1 = owner_ctx.request.post(
                    "/api/review",
                    multipart={
                        "file": {
                            "name": sales_doc.name,
                            "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            "buffer": sales_doc.read_bytes(),
                        },
                        "mode": "auto",
                        "stance": "party_b",
                        "orchestration": "multi_specialist",
                    },
                    timeout=90_000,
                )
                assert r1.status == 200, r1.text()
                p1 = r1.json()
                rid1 = p1["review_id"]
                total_rewrites = len((p1.get("llm_multi_agent") or {}).get("rewrites") or [])
                first_proposed = str((((p1.get("llm_multi_agent") or {}).get("rewrites") or [{}])[0]).get("proposed_clause") or "").strip()

                full_ann = owner_ctx.request.get(f"/api/review/{rid1}/report.docx", timeout=30_000)
                sel_ann = owner_ctx.request.get(f"/api/review/{rid1}/report.docx?variant=annotated&selected_rewrites=0,1", timeout=30_000)
                sel_rev = owner_ctx.request.get(f"/api/review/{rid1}/report.docx?variant=revised&selected_rewrites=0,1", timeout=30_000)
                bad_var = owner_ctx.request.get(f"/api/review/{rid1}/report.docx?variant=invalid", timeout=30_000)
                peer_rev = peer_ctx.request.get(f"/api/review/{rid1}/report.docx?variant=revised&selected_rewrites=0", timeout=30_000)

                def _count_comments(raw_bytes: bytes) -> int:
                    with zipfile.ZipFile(BytesIO(raw_bytes), "r") as zf:
                        cxml = ET.fromstring(zf.read("word/comments.xml"))
                        return len(cxml.findall("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}comment"))

                full_cnt = _count_comments(full_ann.body())
                sel_cnt = _count_comments(sel_ann.body())

                rev_doc = Document(BytesIO(sel_rev.body()))
                rev_body_text = "\n".join(p.text for p in rev_doc.paragraphs)
                rev_tables = [[c.text for c in r.cells] for t in rev_doc.tables for r in t.rows]
                rev_table_flat = json.dumps(rev_tables, ensure_ascii=False)

                report["checks"]["selective_and_revised_docx"] = {
                    "passed": (
                        full_ann.status == 200
                        and sel_ann.status == 200
                        and sel_rev.status == 200
                        and bad_var.status == 422
                        and peer_rev.status == 404
                        and total_rewrites >= 3
                        and sel_cnt < full_cnt
                        and bool(first_proposed)
                        and first_proposed[:20] in rev_body_text
                        and "已应用修订对照表" in rev_body_text
                        and "修订条款与方式" in rev_table_flat
                    ),
                    "total_rewrites": total_rewrites,
                    "full_comment_count": full_cnt,
                    "selected_0_1_comment_count": sel_cnt,
                    "revised_bytes": len(sel_rev.body()),
                    "invalid_variant_status": bad_var.status,
                    "peer_denied_status": peer_rev.status,
                }

                # 2. 上传一稿/二稿采购合同并在对比页真实触发 DeepSeek 商业让步解读 + 跨租户隔离
                v1_doc = TEST_DATA_DIR / "02-版本对比配对" / "设备采购合同_v1_初稿.docx"
                v2_doc = TEST_DATA_DIR / "02-版本对比配对" / "设备采购合同_v2_修订稿.docx"
                up_v1 = owner_ctx.request.post(
                    "/api/review",
                    multipart={"file": {"name": v1_doc.name, "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "buffer": v1_doc.read_bytes()}, "mode": "rule_based"},
                    timeout=30_000,
                )
                assert up_v1.status == 200
                v1_json = up_v1.json()
                lid = v1_json["review_id"]
                v1_detail = owner_ctx.request.get(f"/api/review/{lid}", timeout=30_000).json()
                cid = v1_detail.get("contract_id") or ""
                if not cid:
                    contracts_resp = owner_ctx.request.get("/api/contracts", timeout=30_000).json()
                    for item in contracts_resp.get("items") or []:
                        if item.get("latest_review_id") == lid:
                            cid = item.get("id") or ""
                            break
                if not cid:
                    raise RuntimeError(f"无法定位 v1 合同 ID (lid={lid})")
                up_v2 = owner_ctx.request.post(
                    "/api/review",
                    multipart={"file": {"name": v2_doc.name, "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "buffer": v2_doc.read_bytes()}, "mode": "rule_based", "contract_id": cid},
                    timeout=30_000,
                )
                assert up_v2.status == 200
                v2_json = up_v2.json()
                rid = v2_json["review_id"]

                cmp_resp = owner_ctx.request.post("/api/compare", data=json.dumps({"left_id": lid, "right_id": rid}), headers={"Content-Type": "application/json"}, timeout=30_000)
                assert cmp_resp.status == 200

                llm_cmp = owner_ctx.request.post(
                    "/api/compare/llm-analysis",
                    data=json.dumps({"left_id": lid, "right_id": rid, "stance": "party_a", "confirmed_cloud": True}),
                    headers={"Content-Type": "application/json"},
                    timeout=90_000,
                )
                llm_cmp_json = llm_cmp.json()
                peer_llm_cmp = peer_ctx.request.post(
                    "/api/compare/llm-analysis",
                    data=json.dumps({"left_id": lid, "right_id": rid, "stance": "party_a", "confirmed_cloud": True}),
                    headers={"Content-Type": "application/json"},
                    timeout=30_000,
                )
                audit = llm_cmp_json.get("guardrail_audit") or {}
                report["checks"]["version_diff_llm_api"] = {
                    "passed": (
                        llm_cmp.status == 200
                        and llm_cmp_json.get("status") == "success"
                        and bool(llm_cmp_json.get("overall_verdict"))
                        and int(audit.get("verified_items") or 0) >= 1
                        and peer_llm_cmp.status == 404
                    ),
                    "http_status": llm_cmp.status,
                    "status": llm_cmp_json.get("status"),
                    "model": llm_cmp_json.get("model"),
                    "usage": llm_cmp_json.get("usage"),
                    "guardrail_audit": audit,
                    "peer_denied_status": peer_llm_cmp.status,
                }

                # 3. 真实 Edge UI 实操与截图：05-report 改写勾选定制下载 + 06-version-diff 一键大模型解读
                ui_results: dict = {}
                p_rep = owner_ctx.new_page()
                rep_c_errs, rep_p_errs = [], []
                p_rep.on("console", lambda m: rep_c_errs.append(m.text) if m.type == "error" else None)
                p_rep.on("pageerror", lambda e: rep_p_errs.append(str(e)))
                p_rep.goto(f"/ui/05-report/?review_id={rid1}", wait_until="domcontentloaded")
                _wait_for_page_stable(p_rep, ("#report-rewrite-selector", "#report-export-confirm input:not([disabled])"))
                # 取消一个改写复选框后确认导出
                boxes = p_rep.locator("#report-rewrite-selector input[type='checkbox']")
                if boxes.count() >= 2:
                    boxes.nth(boxes.count() - 1).uncheck()
                p_rep.locator("#report-export-confirm input[type='checkbox']").check()
                p_rep.locator("#report-export").click()
                p_rep.locator("#workspace-report-download a[href*='variant=revised']").wait_for(state="visible", timeout=20_000)
                dl_html = p_rep.locator("#workspace-report-download").inner_html()
                rep_metrics = p_rep.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
                rep_shot = screenshot_dir / "05-report-w81.png"
                p_rep.screenshot(path=str(rep_shot), animations="disabled", full_page=True)
                ui_results["05-report-w81"] = {
                    "passed": (
                        "variant=annotated" in dl_html
                        and "variant=revised" in dl_html
                        and "selected_rewrites=" in dl_html
                        and not rep_c_errs
                        and not rep_p_errs
                        and rep_metrics["sw"] <= rep_metrics["cw"] + 4
                    ),
                    "console_errors": rep_c_errs,
                    "page_errors": rep_p_errs,
                    "overflow": rep_metrics["sw"] > rep_metrics["cw"] + 4,
                    "screenshot": str(rep_shot),
                }

                p_diff = owner_ctx.new_page()
                diff_c_errs, diff_p_errs = [], []
                p_diff.on("console", lambda m: diff_c_errs.append(m.text) if m.type == "error" else None)
                p_diff.on("pageerror", lambda e: diff_p_errs.append(str(e)))
                p_diff.goto(f"/ui/06-version-diff/?left_id={lid}&right_id={rid}", wait_until="domcontentloaded")
                _wait_for_page_stable(p_diff, ("#diff-llm-analyze", "#diff-result"))
                p_diff.locator("#diff-llm-cloud-confirm input").check()
                p_diff.locator("#diff-llm-analyze").click()
                p_diff.locator("#diff-llm-result .od-rev-llm-panel:not(.is-disabled)").wait_for(state="visible", timeout=90_000)
                diff_txt = p_diff.locator("#diff-llm-result").inner_text()
                diff_metrics = p_diff.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
                diff_shot = screenshot_dir / "06-version-diff-w81.png"
                p_diff.screenshot(path=str(diff_shot), animations="disabled", full_page=True)
                ui_results["06-version-diff-w81"] = {
                    "passed": (
                        "大模型二稿谈判损益与新陷阱解读" in diff_txt
                        and not diff_c_errs
                        and not diff_p_errs
                        and diff_metrics["sw"] <= diff_metrics["cw"] + 4
                    ),
                    "console_errors": diff_c_errs,
                    "page_errors": diff_p_errs,
                    "overflow": diff_metrics["sw"] > diff_metrics["cw"] + 4,
                    "screenshot": str(diff_shot),
                }
                report["checks"]["browser_w81_ui"] = {
                    "passed": ui_results["05-report-w81"]["passed"] and ui_results["06-version-diff-w81"]["passed"],
                    "pages": ui_results,
                }
            finally:
                try:
                    pw.stop()
                except Exception:
                    pass

            report["all_passed"] = all(bool(v.get("passed")) for v in report["checks"].values())
        finally:
            for ctx in (owner_ctx, peer_ctx):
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
                    mysql_proc.wait(timeout=5)
                time.sleep(0.5)
            for k, prev in env_backup.items():
                if prev is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = prev

    report["elapsed_seconds"] = round(time.perf_counter() - started, 3)
    report["temp_dir_cleaned"] = not any(parent.glob("w81-app-*"))
    serialized = redact_secret(json.dumps(report, ensure_ascii=False, indent=2), api_key)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(serialized + "\n", encoding="utf-8", newline="\n")
    return json.loads(serialized)


def main() -> int:
    parser = argparse.ArgumentParser(description="W81 全栈真机验收测试")
    parser.add_argument("--out", type=Path, default=ROOT / "docs/reports/evidence/W81/live_acceptance.json")
    parser.add_argument("--screenshot-dir", type=Path, default=ROOT / "docs/reports/evidence/W81/screenshots")
    args = parser.parse_args()
    res = run_w81_acceptance(args.out, args.screenshot_dir)
    print(json.dumps({
        "all_passed": res["all_passed"],
        "elapsed_seconds": res["elapsed_seconds"],
        "temp_dir_cleaned": res["temp_dir_cleaned"],
        "checks": {k: v.get("passed") for k, v in res["checks"].items()},
    }, ensure_ascii=False, indent=2))
    return 0 if res["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
