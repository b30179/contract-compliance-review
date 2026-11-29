"""W88 真实 Edge 9 页零报错巡检与全链路端到端验收脚本（隔离 SQLite + 隔离 Chroma，零正式库写入）。"""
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
EVIDENCE_DIR = ROOT / "docs" / "reports" / "evidence" / "W88"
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
    work_dir = Path(tempfile.mkdtemp(prefix="w88-live-", dir=str(runtime_parent)))
    app_root = work_dir / "app"
    (app_root / "data/processed").mkdir(parents=True, exist_ok=True)
    gradio_tmp = app_root / ".runtime/gradio"
    gradio_tmp.mkdir(parents=True, exist_ok=True)
    os.environ["GRADIO_TEMP_DIR"] = str(gradio_tmp)
    _seed_laws(app_root / "data/processed/laws.jsonl", max_records=150)

    db_path = work_dir / "w88_live.sqlite3"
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
        "w88_checks": {},
        "all_passed": False,
    }

    try:
        _wait_ready(base_url)

        # 1. 注册并登录隔离账户，准备跨模块端到端真实数据
        with httpx.Client(base_url=base_url, timeout=30.0) as api:
            reg = api.post("/api/auth/register", json={"email": "w88_live_user@example.com", "password": "Passw0rd!W88Live"})
            assert reg.status_code in (200, 201), reg.text
            login = api.post("/api/auth/login", json={"email": "w88_live_user@example.com", "password": "Passw0rd!W88Live"})
            assert login.status_code == 200, login.text

            sample_contract = (
                "云服务技术采购合同\n"
                "甲方：北京远景智慧科技有限公司\n"
                "乙方：上海盛海云服务有限公司\n"
                "统一社会信用代码：91110108MA0123456X\n"
                "联系人手机：13800138000，邮箱：legal@yuanjing.cn，收款银行账号：6222021001122334455。\n"
                "法定代表人身份证号：110105199001011234。\n"
                "第一条 合同金额为人民币320000元，服务期12个月。\n"
                "第二条 乙方享有最终解释权，且乙方有权随时任意解除本合同；甲方逾期付款按日支付0.5%违约金。\n"
            )
            paste_res = api.post(
                "/api/review/text",
                json={
                    "text": sample_contract,
                    "title": "远景-盛海云采购协议",
                    "mode": "rule_based",
                    "stance": "party_a",
                    "orchestration": "multi_specialist",
                },
            )
            assert paste_res.status_code == 200, paste_res.text
            review_id = paste_res.json()["review_id"]

            # 再提交一份存在空白模板与要素缺失的草案，验证行动中心第3栏
            draft_res = api.post(
                "/api/review/text",
                json={
                    "text": "甲方：北京远景智慧科技有限公司\n乙方：[待填写]\n第一条 合同金额：______元，交付期限：______。\n",
                    "title": "远景补充协议草案",
                    "mode": "rule_based",
                },
            )
            assert draft_res.status_code == 200, draft_res.text

            ac_res = api.get("/api/dashboard/action-center")
            assert ac_res.status_code == 200, ac_res.text
            assert ac_res.json()["totals"]["all_actions"] >= 2

            an_res = api.get("/api/analytics", params={"start_date": "2020-01-01", "end_date": "2099-12-31"})
            assert an_res.status_code == 200, an_res.text
            assert "hot_rules" in an_json_check(an_res.json())

            cp_res = api.get("/api/analytics/counterparties", params={"query": "远景"})
            assert cp_res.status_code == 200, cp_res.text
            assert cp_res.json()["total"] >= 1

            red_prev = api.post(
                f"/api/review/{review_id}/redaction-preview",
                json={"categories": ["parties", "phone", "id_card", "bank_account", "tax_id", "email"]},
            )
            assert red_prev.status_code == 200, red_prev.text
            assert "13800138000" not in red_prev.json()["redacted_text"]

            red_docx = api.post(f"/api/review/{review_id}/redacted-export", json={"format": "docx"})
            assert red_docx.status_code == 200, red_docx.text
            doc = Document(BytesIO(red_docx.content))
            doc_text = "\n".join(p.text for p in doc.paragraphs)
            assert "6222021001122334455" not in doc_text
            assert "[银行账号]" in doc_text

            report["w88_checks"]["api_flow"] = {
                "passed": True,
                "review_id": review_id,
                "action_center_total": ac_res.json()["totals"]["all_actions"],
                "counterparty_count": cp_res.json()["total"],
                "redaction_hits": red_prev.json()["total_hits"],
                "redacted_docx_bytes": len(red_docx.content),
            }

            cookies = [
                {
                    "name": k,
                    "value": v,
                    "domain": "127.0.0.1",
                    "path": "/",
                }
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
                    "ok": not console_errors and not page_errors and toast_count == 0 and not busy_hit,
                }
                tab.close()

            page = context.new_page()

            # 交互检查 1: 01-dashboard 行动中心与截图
            page.goto(base_url + "/ui/01-dashboard/", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#dashboard-action-center .od-action-center", timeout=20000)
            page.wait_for_timeout(800)
            ac_locator = page.locator("#dashboard-action-center")
            ac_text = ac_locator.inner_text()
            assert "今日待办行动中心" in ac_text
            page.screenshot(path=str(EVIDENCE_DIR / "w88_dashboard_action_center.png"), full_page=True)
            report["w88_checks"]["ui_dashboard_action_center"] = True

            # 交互检查 2: 02-upload 粘贴文本直审与截图
            page.goto(base_url + "/ui/02-upload/", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#upload-paste-accordion", timeout=20000)
            page.wait_for_timeout(800)
            page.locator("#upload-paste-accordion button").first.click()
            page.wait_for_timeout(400)
            page.locator("#upload-paste-title textarea, #upload-paste-title input").first.fill("前端粘贴审查验收草稿")
            page.locator("#upload-paste-text textarea").first.fill(
                "甲方：广州天河数科有限公司\n乙方：成都星辰外包有限公司\n乙方仅对故意违约承担不超过5%的违约责任，争议由乙方所在地法院管辖。"
            )
            page.locator("#upload-paste-submit").click()
            page.wait_for_selector(".od-upload-result", timeout=20000)
            page.wait_for_timeout(800)
            assert "本次审查已返回" in page.inner_text("#workspace-review-result")
            page.screenshot(path=str(EVIDENCE_DIR / "w88_upload_paste_review.png"), full_page=True)
            report["w88_checks"]["ui_upload_paste_review"] = True

            # 交互检查 3: 07-analytics 时段筛选 + 热点规则 + 相对方画像截图
            page.goto(base_url + "/ui/07-analytics/", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#analytics-cp-search", timeout=20000)
            page.wait_for_timeout(1200)
            page.locator("#analytics-cp-search textarea, #analytics-cp-search input").first.fill("远景")
            page.locator("#analytics-cp-refresh").click()
            page.wait_for_timeout(1200)
            cp_text = page.locator("#analytics-counterparties").inner_text()
            hot_text = page.locator("#analytics-hot-rules").inner_text()
            assert "远景" in cp_text
            assert "热点规则命中下钻" in hot_text and "R-" in hot_text
            page.screenshot(path=str(EVIDENCE_DIR / "w88_analytics_insights.png"), full_page=True)
            report["w88_checks"]["ui_analytics_insights"] = True

            # 交互检查 4: 05-report 脱敏对照预览与截图
            page.goto(base_url + f"/ui/05-report/?review_id={review_id}", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#report-redaction-accordion", timeout=20000)
            page.wait_for_timeout(1200)
            page.locator("#report-redaction-accordion button").first.click()
            page.wait_for_timeout(400)
            page.locator("#report-redaction-preview-btn").click()
            page.wait_for_selector("[data-testid='report-redaction-preview'] .od-redact-pre", timeout=15000)
            page.wait_for_timeout(600)
            preview_box_text = page.locator("#report-redaction-preview").inner_text()
            preview_pre_text = page.locator("#report-redaction-preview .od-redact-pre").inner_text()
            assert "身份证号：1" in preview_box_text
            assert "税号 / 统一社会信用代码：1" in preview_box_text
            assert "[银行账号]" in preview_pre_text and "6222021001122334455" not in preview_pre_text
            page.screenshot(path=str(EVIDENCE_DIR / "w88_report_redaction.png"), full_page=True)
            report["w88_checks"]["ui_report_redaction"] = True

            context.close()
            browser.close()

        report["all_passed"] = (
            all(item["ok"] for item in report["pages"].values())
            and all(
                bool(v.get("passed", v) if isinstance(v, dict) else v)
                for v in report["w88_checks"].values()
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


def an_json_check(payload: dict) -> dict:
    return payload


if __name__ == "__main__":
    raise SystemExit(main())
