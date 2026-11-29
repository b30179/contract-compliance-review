"""W89 真实 Edge 10 页零报错巡检与全链路端到端验收脚本（隔离 SQLite + 隔离 Chroma，零正式库写入）。"""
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
import zipfile

from docx import Document
import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE_DIR = ROOT / "docs" / "reports" / "evidence" / "W89"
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
    work_dir = Path(tempfile.mkdtemp(prefix="w89-live-", dir=str(runtime_parent)))
    app_root = work_dir / "app"
    (app_root / "data/processed").mkdir(parents=True, exist_ok=True)
    gradio_tmp = app_root / ".runtime/gradio"
    gradio_tmp.mkdir(parents=True, exist_ok=True)
    os.environ["GRADIO_TEMP_DIR"] = str(gradio_tmp)
    _seed_laws(app_root / "data/processed/laws.jsonl", max_records=150)

    db_path = work_dir / "w89_live.sqlite3"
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
        "w89_checks": {},
        "all_passed": False,
    }

    try:
        _wait_ready(base_url)

        with httpx.Client(base_url=base_url, timeout=30.0) as api:
            reg = api.post("/api/auth/register", json={"email": "w89_live_user@example.com", "password": "Passw0rd!W89Live"})
            assert reg.status_code in (200, 201), reg.text
            login = api.post("/api/auth/login", json={"email": "w89_live_user@example.com", "password": "Passw0rd!W89Live"})
            assert login.status_code == 200, login.text

            sample_contract = (
                "云平台外包采购合同\n"
                "甲方：北京天穹科技有限公司\n"
                "乙方：深圳海岳云服务有限公司\n"
                "第一条 合同含税总价为人民币280000元，服务期限12个月。\n"
                "第二条 乙方享有最终解释权，且可随时任意解除合同；甲方逾期按日支付0.5%违约金，双方争议提交乙方所在地法院。\n"
            )
            paste_res = api.post(
                "/api/review/text",
                json={
                    "text": sample_contract,
                    "title": "天穹-海岳云采购",
                    "mode": "rule_based",
                    "stance": "party_a",
                    "orchestration": "multi_specialist",
                },
            )
            assert paste_res.status_code == 200, paste_res.text
            review_id = paste_res.json()["review_id"]
            contracts = api.get("/api/contracts").json()["items"]
            contract_id = contracts[0]["id"]

            # 1. API 条款全文检索 & 标签
            cs = api.get("/api/library/clause-search", params={"q": "最终解释权"}).json()
            assert cs["total_hits"] >= 1
            tag_res = api.put(
                f"/api/contracts/{contract_id}/tags",
                json={"tags": ["核心采购", "需重审违约金"], "note": "已反馈业务方待退回修改"},
            )
            assert tag_res.status_code == 200, tag_res.text

            # 2. API 范本列表与导出校验
            tpls = api.get("/api/templates").json()
            assert tpls["count"] == 5
            tpl_docx = api.post(
                "/api/templates/tpl-saas-procurement/render",
                json={"output_format": "docx", "fields": {"party_a": "天穹科技", "party_b": "智联云"}},
            )
            assert tpl_docx.status_code == 200
            doc = Document(BytesIO(tpl_docx.content))
            assert any("天穹科技" in p.text for p in doc.paragraphs)

            # 3. API 审计日志检查（稍后与 UI 操作一起复验 CSV）
            audit_res = api.get("/api/audit-logs").json()
            assert audit_res["count"] >= 3

            report["w89_checks"]["api_flow"] = {
                "passed": True,
                "review_id": review_id,
                "contract_id": contract_id,
                "clause_hits": cs["total_hits"],
                "template_count": tpls["count"],
                "audit_events_initial": audit_res["count"],
            }

            cookies = [
                {"name": k, "value": v, "domain": "127.0.0.1", "path": "/"}
                for k, v in api.cookies.items()
            ]

        routes = [
            ("01-dashboard", "/ui/01-dashboard/"),
            ("02-upload", "/ui/02-upload/"),
            ("03-review", "/ui/03-review/"),
            ("04-collaboration", "/ui/04-collaboration/"),
            ("05-report", f"/ui/05-report/?review_id={review_id}"),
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

            # 交互 1: 02-upload 标准范本预览与一键送审
            page.goto(base_url + "/ui/02-upload/", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#upload-template-accordion", timeout=20000)
            page.wait_for_timeout(800)
            page.locator("#upload-template-accordion button").first.click()
            page.wait_for_timeout(400)
            page.locator("#upload-tpl-party-a textarea, #upload-tpl-party-a input").first.fill("北京范本演示甲方有限公司")
            page.locator("#upload-tpl-party-b textarea, #upload-tpl-party-b input").first.fill("上海范本演示乙方有限公司")
            page.locator("#upload-tpl-review-btn").click()
            page.wait_for_selector(".od-upload-result", timeout=20000)
            page.wait_for_selector("[data-testid='upload-tpl-preview']", timeout=15000)
            page.wait_for_timeout(600)
            assert "本次审查已返回" in page.inner_text("#workspace-review-result")
            assert "北京范本演示甲方有限公司" in page.inner_text("#upload-tpl-preview")
            page.screenshot(path=str(EVIDENCE_DIR / "w89_upload_template.png"), full_page=True)
            report["w89_checks"]["ui_upload_template"] = True

            # 交互 2: 05-report 审批签核决策单保存与渲染
            page.goto(base_url + f"/ui/05-report/?review_id={review_id}", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#report-signoff-accordion", timeout=20000)
            page.wait_for_timeout(1200)
            page.locator("#report-signoff-accordion button").first.click()
            page.wait_for_timeout(400)
            # 通过下拉选「有条件签署」
            page.locator("#report-signoff-decision input").first.click()
            page.wait_for_timeout(200)
            page.get_by_role("option", name="有条件签署").click()
            page.locator("#report-signoff-approver textarea, #report-signoff-approver input").first.fill("张法务总监")
            page.locator("#report-signoff-conditions textarea").first.fill("删除单方最终解释权\n下调逾期日违约金比例至 0.05%")
            page.locator("#report-signoff-comment textarea").first.fill("完成上述两项条款谈判修订后准予用印签署。")
            page.locator("#report-signoff-save-btn").click()
            page.wait_for_timeout(1000)
            so_text = page.locator("#report-signoff-panel").inner_text()
            assert "有条件签署" in so_text and "张法务总监" in so_text
            page.screenshot(path=str(EVIDENCE_DIR / "w89_report_signoff.png"), full_page=True)
            report["w89_checks"]["ui_report_signoff"] = True

            # 交互 3: 08-auth-library 全库条款检索与合同标签展示
            page.goto(base_url + "/ui/08-auth-library/", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#library-clause-search-section", timeout=20000)
            page.wait_for_timeout(1200)
            page.locator("#library-clause-query textarea, #library-clause-query input").first.fill("最终解释权")
            page.locator("#library-clause-search-btn").click()
            page.wait_for_selector("[data-testid='library-clause-results']", timeout=15000)
            page.wait_for_timeout(600)
            assert "天穹-海岳云采购" in page.locator("#library-clause-results").inner_text()
            assert "核心采购" in page.locator("#library-tags-html").inner_text()
            page.screenshot(path=str(EVIDENCE_DIR / "w89_library_search_tags.png"), full_page=True)
            report["w89_checks"]["ui_library_search_tags"] = True

            # 交互 4: 07-analytics 审计日志台账展示
            page.goto(base_url + "/ui/07-analytics/", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#analytics-audit-section [data-testid='analytics-audit-table']", timeout=20000)
            page.wait_for_timeout(1000)
            audit_text = page.locator("#analytics-audit-html").inner_text()
            assert "提交审批签核决策" in audit_text
            assert "范本生成并直接送审" in audit_text
            page.screenshot(path=str(EVIDENCE_DIR / "w89_analytics_audit.png"), full_page=True)
            report["w89_checks"]["ui_analytics_audit"] = True

            context.close()
            browser.close()

        # 复核签核后 archive.zip 是否自动纳入 08/09 签核决策单，及审计日志 CSV
        with httpx.Client(base_url=base_url, cookies={c["name"]: c["value"] for c in cookies}, timeout=30.0) as api2:
            zip_res = api2.get(f"/api/review/{review_id}/archive.zip")
            assert zip_res.status_code == 200
            with zipfile.ZipFile(BytesIO(zip_res.content)) as zf:
                names = zf.namelist()
                assert "08-审批签核决策单.html" in names and "09-审批签核决策单.docx" in names
            csv_res = api2.get("/api/audit-logs/export.csv")
            assert csv_res.status_code == 200
            assert "signoff_save" in csv_res.content.decode("utf-8-sig")
            report["w89_checks"]["archive_zip_with_signoff"] = True

        report["all_passed"] = (
            all(item["ok"] for item in report["pages"].values())
            and all(
                bool(v.get("passed", v) if isinstance(v, dict) else v)
                for v in report["w89_checks"].values()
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
