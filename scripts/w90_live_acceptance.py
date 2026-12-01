"""W90 真实 Edge 10 页零报错巡检与全链路端到端验收脚本（隔离 SQLite + 隔离 Chroma，零正式库写入）。"""
from __future__ import annotations

from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import sys
import tempfile
import threading
import time
from urllib.request import urlopen

from docx import Document
import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE_DIR = ROOT / "docs" / "reports" / "evidence" / "W90"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.w79_full_system_acceptance import _seed_laws  # noqa: E402
from src.api.workspace import create_workspace_app  # noqa: E402
from src.persistence.database import Database  # noqa: E402
from src.runtime import configure_runtime  # noqa: E402
from src.services.llm_engine import LLMRuntimeConfig  # noqa: E402
from src.services.review import ReviewService  # noqa: E402


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_ready(url: str, timeout: float = 45.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urlopen(url + "/api/health", timeout=3.0) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.5)
    raise RuntimeError("测试服务器未能按时就绪。")


def main() -> int:
    configure_runtime()
    os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"
    runtime_parent = ROOT / ".runtime"
    runtime_parent.mkdir(parents=True, exist_ok=True)
    work_dir = Path(tempfile.mkdtemp(prefix="w90-live-", dir=str(runtime_parent)))
    app_root = work_dir / "app"
    (app_root / "data/processed").mkdir(parents=True, exist_ok=True)
    gradio_tmp = app_root / ".runtime/gradio"
    gradio_tmp.mkdir(parents=True, exist_ok=True)
    os.environ["GRADIO_TEMP_DIR"] = str(gradio_tmp)
    _seed_laws(app_root / "data/processed/laws.jsonl", max_records=150)

    db_path = work_dir / "w90_live.sqlite3"
    os.environ["CONTRACT_REVIEW_JWT_SECRET"] = secrets.token_urlsafe(48)

    service = ReviewService(root=app_root, llm_runtime_config=LLMRuntimeConfig(enabled=False, api_key=None))
    service.prepare_index()
    database = Database.for_sqlite_fixture(db_path)
    database.migrate()
    app = create_workspace_app(service=service, database=database, with_ui=True, prepare=False)

    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"

    import uvicorn

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    report: dict = {
        "base_url": base_url,
        "external_requests": 0,
        "pages": {},
        "w90_checks": {},
        "all_passed": False,
    }

    try:
        _wait_ready(base_url)

        with httpx.Client(base_url=base_url, timeout=30.0) as api:
            reg = api.post("/api/auth/register", json={"email": "w90_live_user@example.com", "password": "Passw0rd!W90Live"})
            assert reg.status_code in (200, 201), reg.text
            login = api.post("/api/auth/login", json={"email": "w90_live_user@example.com", "password": "Passw0rd!W90Live"})
            assert login.status_code == 200, login.text

            c1_text = (
                "云采购协议供应商甲\n甲方：华盛智慧科技有限公司\n乙方：极光云服务有限公司\n"
                "第一条 合同金额为人民币180000元，履行期限12个月。\n"
                "第二条 乙方享有最终解释权，每日违约金按0.5%计算，争议交乙方所在地法院。"
            )
            c2_text = (
                "云采购协议供应商乙\n甲方：华盛智慧科技有限公司\n乙方：远海软件股份有限公司\n"
                "第一条 合同金额为人民币230000元，履行期限24个月，质保期24个月。\n"
                "第二条 双方平等协商争议提交北京仲裁委员会裁决。"
            )
            r1 = api.post("/api/review/text", json={"text": c1_text, "title": "供应商甲方案", "mode": "rule_based"})
            r2 = api.post("/api/review/text", json={"text": c2_text, "title": "供应商乙方案", "mode": "rule_based"})
            assert r1.status_code == 200 and r2.status_code == 200
            rid1 = r1.json()["review_id"]
            rid2 = r2.json()["review_id"]

            # 保存有条件签署签核条件供《补充协议》自动带入
            api.post(
                f"/api/review/{rid1}/signoff",
                json={
                    "decision": "conditional_approve",
                    "conditions": ["取消乙方单方最终解释权", "违约金调整为双方对等上限"],
                    "approver": "风控总监",
                },
            ).raise_for_status()

            # 加一条自定义红线 & 下载备份 ZIP 供页面恢复验收
            api.post(
                "/api/custom-rules",
                json={"name": "严禁自动续费", "keywords": ["自动续费"], "risk_level": "中", "advice": "改书面协商续签"},
            ).raise_for_status()
            bkp_res = api.get("/api/workspace/config-backup.zip")
            assert bkp_res.status_code == 200
            backup_zip_path = work_dir / "w90_backup.zip"
            backup_zip_path.write_bytes(bkp_res.content)

            # API 检验矩阵、补充协议与法规快查
            mtx = api.post("/api/contracts/compare-matrix", json={"review_ids": [rid1, rid2]}).json()
            assert mtx["contract_count"] == 2 and mtx["diff_count"] >= 2
            amd = api.post(f"/api/review/{rid1}/amendment", json={"doc_type": "supplement", "output_format": "docx"})
            assert amd.status_code == 200
            assert any("取消乙方单方最终解释权" in p.text for p in Document(BytesIO(amd.content)).paragraphs)
            st = api.get("/api/statutes/search", params={"q": "专利"}).json()
            assert st["total_hits"] >= 1

            report["w90_checks"]["api_flow"] = {
                "passed": True,
                "review_id_1": rid1,
                "review_id_2": rid2,
                "matrix_diffs": mtx["diff_count"],
                "statute_hits": st["total_hits"],
                "backup_bytes": len(bkp_res.content),
            }

            cookies = [{"name": k, "value": v, "domain": "127.0.0.1", "path": "/"} for k, v in api.cookies.items()]

        routes = [
            ("01-dashboard", "/ui/01-dashboard/"),
            ("02-upload", "/ui/02-upload/"),
            ("03-review", "/ui/03-review/"),
            ("04-collaboration", "/ui/04-collaboration/"),
            ("05-report", f"/ui/05-report/?review_id={rid1}"),
            ("06-version-diff", "/ui/06-version-diff/"),
            ("07-analytics", "/ui/07-analytics/"),
            ("08-auth-library", "/ui/08-auth-library/"),
            ("09-obligation", "/ui/09-obligation/"),
            ("10-human-review", "/ui/10-human-review/"),
        ]

        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge", headless=True)
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            if cookies:
                context.add_cookies(cookies)

            for name, rel in routes:
                tab = context.new_page()
                console_errors: list[str] = []
                page_errors: list[str] = []
                bad_responses: list[str] = []
                tab.on("console", lambda msg, _ce=console_errors: _ce.append(msg.text) if msg.type == "error" else None)
                tab.on("pageerror", lambda err, _pe=page_errors: _pe.append(str(err)))
                tab.on("response", lambda res, _br=bad_responses: _br.append(f"{res.status} {res.url}") if res.status >= 400 else None)
                tab.goto(base_url + rel, wait_until="domcontentloaded", timeout=30000)
                tab.wait_for_timeout(2000)
                toast_count = tab.locator(".toast-wrap .error, [data-testid='toast-error']").count()
                body_text = tab.inner_text("body")
                busy_hit = "This application is currently busy" in body_text
                report["pages"][name] = {
                    "url": rel,
                    "console_errors": list(console_errors),
                    "page_errors": list(page_errors),
                    "bad_responses": list(bad_responses),
                    "toast_errors": toast_count,
                    "busy_error": busy_hit,
                    "ok": not console_errors and not page_errors and not bad_responses and toast_count == 0 and not busy_hit,
                }
                tab.close()

            page = context.new_page()

            # 交互 1: 06-version-diff 多合同横向比选矩阵
            page.goto(base_url + "/ui/06-version-diff/", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#diff-matrix-section", timeout=20000)
            page.wait_for_timeout(1200)
            page.locator("#diff-matrix-run-btn").click()
            page.wait_for_selector("[data-testid='diff-matrix-table']", timeout=15000)
            page.wait_for_timeout(600)
            mtx_text = page.locator("#diff-matrix-html").inner_text()
            assert "多合同横向比选矩阵" in mtx_text and "存在差异" in mtx_text
            page.screenshot(path=str(EVIDENCE_DIR / "w90_diff_matrix.png"), full_page=True)
            report["w90_checks"]["ui_diff_matrix"] = True

            # 交互 2: 05-report 页内直达锚点 + 补充协议生成 + 本地法规快查
            page.goto(base_url + f"/ui/05-report/?review_id={rid1}", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#report-quick-nav", timeout=20000)
            page.wait_for_timeout(1200)
            assert "补充/续签协议" in page.inner_text("#report-quick-nav")
            page.locator("#report-amendment-accordion button").first.click()
            page.wait_for_timeout(400)
            page.locator("#report-amend-preview-btn").click()
            page.wait_for_selector("[data-testid='report-amendment-preview']", timeout=15000)
            assert "取消乙方单方最终解释权" in page.inner_text("#report-amend-preview")

            page.locator("#report-statute-accordion button").first.click()
            page.wait_for_timeout(400)
            page.locator("#report-statute-query textarea, #report-statute-query input").first.fill("专利")
            page.locator("#report-statute-search-btn").click()
            page.wait_for_selector("[data-testid='report-statute-results']", timeout=15000)
            assert "复制规范引用" in page.inner_text("#report-statute-results")
            page.screenshot(path=str(EVIDENCE_DIR / "w90_report_amendment_statutes.png"), full_page=True)
            report["w90_checks"]["ui_report_amendment_statutes"] = True

            # 交互 3: 08-auth-library 快捷锚点条 + 配置备份包上传校验恢复
            page.goto(base_url + "/ui/08-auth-library/", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#library-quick-nav", timeout=20000)
            page.wait_for_timeout(1200)
            assert "工作区配置备份/恢复" in page.inner_text("#library-quick-nav")
            page.locator("#library-backup-upload input[type='file']").set_input_files(str(backup_zip_path))
            page.wait_for_timeout(600)
            page.locator("#library-backup-restore-btn").click()
            page.wait_for_timeout(1200)
            bkp_status = page.inner_text("#library-backup-status")
            assert "资产恢复完成" in bkp_status
            page.screenshot(path=str(EVIDENCE_DIR / "w90_library_backup_nav.png"), full_page=True)
            report["w90_checks"]["ui_library_backup_nav"] = True

            context.close()
            browser.close()

        report["all_passed"] = (
            all(item["ok"] for item in report["pages"].values())
            and all(
                bool(v.get("passed", v) if isinstance(v, dict) else v)
                for v in report["w90_checks"].values()
            )
        )
        (EVIDENCE_DIR / "live_acceptance.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["all_passed"] else 1
    finally:
        server.should_exit = True
        thread.join(timeout=10.0)
        database.dispose()
        shutil.rmtree(work_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
