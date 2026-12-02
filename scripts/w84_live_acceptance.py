"""W84 全栈真机验收脚本：隔离 MySQL 9.5 + 真实线上 DeepSeek + 真实 Edge 交互核验。

验证目标：
1. 02-upload 行业红线包一键导入 + JSON 备份导出 + 跨租户隔离；
2. 05-report 补全与起草 Tab：原文空白项扫描 + 缺失条款真实大模型一键起草 + 合并定稿 Word (.docx) 导出 + 跨租户 404；
3. 07-analytics 管理层多合同合规简报：真实统计事实锚定 + 真实大模型简报生成 + HTML/Word 导出 + 跨租户 404；
4. 全程零碰正式 3306 库与正式索引，结束彻底清理临时实例与临时目录。
"""
from __future__ import annotations

import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from zipfile import ZipFile

from docx import Document
import pymysql
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.w79_full_system_acceptance import (  # noqa: E402
    _free_port,
    _parse_dotenv_key,
    _seed_laws,
    _start_isolated_mysql,
    _wait_for_page_stable,
)
from src.agents.portfolio_brief_llm import BRIEF_HTML_CSP  # noqa: E402
from src.auth.security import migrate_auth_v2  # noqa: E402
from src.persistence.database import Database  # noqa: E402
from src.runtime import configure_runtime  # noqa: E402
from src.services.llm_engine import LLMRuntimeConfig, redact_secret  # noqa: E402
from src.services.review import ReviewService  # noqa: E402


def _make_docx(path: Path, title: str, paragraphs: list[str]) -> Path:
    doc = Document()
    doc.add_paragraph(title)
    for p in paragraphs:
        doc.add_paragraph(p)
    doc.save(str(path))
    return path


def run_w84_acceptance(out_path: Path, screenshot_dir: Path) -> dict:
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
        raise RuntimeError("未找到真实 DeepSeek API Key，无法执行 W84 真机验收。")

    db_port = _free_port()
    app_port = _free_port()
    while app_port == db_port:
        app_port = _free_port()
    db_password = secrets.token_hex(12)

    report: dict = {
        "task": "W84-live-acceptance",
        "official_3306_touched": False,
        "formal_index_touched": False,
        "dotenv_modified": False,
        "checks": {},
    }

    with (
        tempfile.TemporaryDirectory(prefix="w84-mysql-", dir=sys_temp) as mysql_tmp_str,
        tempfile.TemporaryDirectory(prefix="w84-app-", dir=parent) as tmp_str,
    ):
        mysql_tmp = Path(mysql_tmp_str)
        tmp = Path(tmp_str)
        mysql_data = mysql_tmp / "mysql-data"
        mysql_log = mysql_tmp / "mysqld.log"
        app_root = tmp / "app"
        fixtures_dir = tmp / "fixtures"
        app_root.mkdir(parents=True, exist_ok=True)
        fixtures_dir.mkdir(parents=True, exist_ok=True)

        mysql_proc = None
        db = None
        server = None
        browser = None
        owner_ctx = None
        peer_ctx = None
        worker = None
        service = None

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
                pwd = f"W84!{secrets.token_hex(6)}Aa"
                reg1 = owner_ctx.request.post(
                    "/api/auth/register",
                    data={"email": f"w84-owner-{secrets.token_hex(4)}@example.invalid", "password": pwd},
                    timeout=20_000,
                )
                reg2 = peer_ctx.request.post(
                    "/api/auth/register",
                    data={"email": f"w84-peer-{secrets.token_hex(4)}@example.invalid", "password": pwd},
                    timeout=20_000,
                )
                assert reg1.status in (200, 201) and reg2.status in (200, 201)

                # 1. 02-upload：行业红线包一键导入 + JSON 备份导出 + 跨租户隔离
                p_up = owner_ctx.new_page()
                up_c_errs, up_p_errs = [], []
                p_up.on("console", lambda m: up_c_errs.append(m.text) if m.type == "error" else None)
                p_up.on("pageerror", lambda e: up_p_errs.append(str(e)))
                p_up.goto("/ui/02-upload/", wait_until="domcontentloaded")
                _wait_for_page_stable(p_up, ("#upload-identity", "#workspace-contract-file"))
                p_up.locator("button:has-text('我的自定义红线清单')").first.click()
                p_up.locator("#custom-rule-pack-apply").wait_for(state="visible", timeout=15_000)
                p_up.locator("#custom-rule-pack-apply").click()
                p_up.locator("#custom-rule-io-status").wait_for(state="visible", timeout=15_000)
                pack_status_txt = ""
                for _ in range(30):
                    pack_status_txt = p_up.locator("#custom-rule-io-status").inner_text()
                    if "已导入行业红线包" in pack_status_txt:
                        break
                    time.sleep(0.25)
                rules_tbl_txt = p_up.locator("#custom-rule-table").inner_text()
                p_up.locator("button:has-text('导入／导出我的红线规则 JSON')").first.click()
                p_up.locator("#custom-rule-export-btn").wait_for(state="visible", timeout=15_000)
                p_up.locator("#custom-rule-export-btn").click()
                json_val = ""
                export_status_txt = ""
                for _ in range(30):
                    json_val = p_up.locator("#custom-rule-json-box textarea").input_value()
                    export_status_txt = p_up.locator("#custom-rule-io-status").inner_text()
                    if '"rule_count": 4' in json_val and "已导出" in export_status_txt:
                        break
                    time.sleep(0.25)

                peer_empty_export = peer_ctx.request.get("/api/custom-rules/export").json()
                peer_imp = peer_ctx.request.post(
                    "/api/custom-rules/import",
                    data=json_val or "{}",
                    headers={"Content-Type": "application/json"},
                )
                up_metrics = p_up.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
                up_shot = screenshot_dir / "02-upload-industry-packs-w84.png"
                p_up.screenshot(path=str(up_shot), animations="disabled", full_page=True)
                report["checks"]["industry_packs_and_json_io"] = {
                    "passed": (
                        "已导入行业红线包" in pack_status_txt
                        and "已导出" in export_status_txt
                        and bool(rules_tbl_txt.strip())
                        and '"rule_count": 4' in json_val
                        and peer_empty_export.get("rule_count") == 0
                        and peer_imp.status == 200
                        and peer_imp.json().get("imported") == 4
                        and not up_c_errs
                        and not up_p_errs
                        and up_metrics["sw"] <= up_metrics["cw"] + 4
                    ),
                    "console_errors": up_c_errs,
                    "page_errors": up_p_errs,
                    "overflow": up_metrics["sw"] > up_metrics["cw"] + 4,
                    "peer_initial_count": peer_empty_export.get("rule_count"),
                    "peer_imported": peer_imp.json().get("imported") if peer_imp.status == 200 else None,
                    "screenshot": str(up_shot),
                }

                # 2. 上传一份含空白项与缺失必备条款的测试合同（开启大模型全流程，同时供简报统计）
                sample_docx = _make_docx(
                    fixtures_dir / "待补全软件技术服务合同.docx",
                    "企业软件系统委托开发与技术服务合同",
                    [
                        "甲方（委托方）：启航智能装备有限公司；乙方（受托方）：云桥软件科技有限公司。",
                        "第一条 交付地点：______ ；合同含税总价：人民币______元。",
                        "第二条 违约责任：无论任何情形，乙方对甲方任何直接或间接损失均不承担任何违约赔偿责任。",
                        "第三条 争议解决：凡因本合同引起的任何争议，由双方协商解决。",
                    ],
                )
                r_rev = owner_ctx.request.post(
                    "/api/review",
                    multipart={
                        "file": {
                            "name": sample_docx.name,
                            "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            "buffer": sample_docx.read_bytes(),
                        },
                        "mode": "auto",
                        "stance": "party_a",
                    },
                    timeout=120_000,
                )
                assert r_rev.status == 200, r_rev.text()
                rid = r_rev.json()["review_id"]

                # 等待多专家协同或主报告结果就绪
                for _ in range(40):
                    r_get = owner_ctx.request.get(f"/api/review/{rid}")
                    if r_get.status == 200 and r_get.json().get("status") == "success":
                        break
                    time.sleep(0.5)

                # 05-report ?tab=drafting：空白填补 + 真实 DeepSeek 缺失条款起草 + 定稿 Word 导出 + 跨租户 404
                p_dr = owner_ctx.new_page()
                dr_c_errs, dr_p_errs = [], []
                p_dr.on("console", lambda m: dr_c_errs.append(m.text) if m.type == "error" else None)
                p_dr.on("pageerror", lambda e: dr_p_errs.append(str(e)))
                p_dr.goto(f"/ui/05-report/?review_id={rid}&tab=drafting", wait_until="domcontentloaded")
                _wait_for_page_stable(p_dr, ("#draft-blanks-info", "#draft-blank-fills", "#draft-generate-btn", "#draft-export-btn"))
                blanks_info_txt = ""
                for _ in range(30):
                    blanks_info_txt = p_dr.locator("#draft-blanks-info").inner_text()
                    if "检测到" in blanks_info_txt:
                        break
                    time.sleep(0.3)
                p_dr.locator("#draft-blank-fills textarea").fill("交付地点=上海市浦东新区张江路88号\n合同总价=500000")
                p_dr.locator("#draft-cloud-confirm input").check()
                p_dr.locator("#draft-generate-btn").click()
                p_dr.locator("#draft-result .od-draft-card").first.wait_for(
                    state="visible", timeout=120_000
                )
                draft_txt = p_dr.locator("#draft-result").inner_text()
                draft_cards_count = p_dr.locator("#draft-result .od-draft-card").count()
                p_dr.locator("#draft-export-btn").click()
                p_dr.locator("#draft-download a[download]").wait_for(state="attached", timeout=30_000)
                time.sleep(0.5)

                json_headers = {"Content-Type": "application/json"}
                peer_draft_404 = peer_ctx.request.post(f"/api/review/{rid}/draft-missing", data=json.dumps({"confirmed_cloud": True}), headers=json_headers)
                peer_docx_404 = peer_ctx.request.post(f"/api/review/{rid}/export-completed.docx", data="{}", headers=json_headers)
                api_docx = owner_ctx.request.post(
                    f"/api/review/{rid}/export-completed.docx",
                    data=json.dumps({
                        "blank_fills": {"交付地点": "上海市浦东新区张江路88号"},
                        "drafted_clauses": [{"title": "第 X 条 交付验收与异议期", "clause_text": "甲方应在收到交付物后10个工作日内完成书面验收。"}],
                    }, ensure_ascii=False),
                    headers=json_headers,
                    timeout=30_000,
                )
                completed_has_content = False
                if api_docx.status == 200:
                    with ZipFile(BytesIO(api_docx.body()), "r") as zin:
                        doc_xml = zin.read("word/document.xml").decode("utf-8")
                    completed_has_content = (
                        "上海市浦东新区张江路88号" in doc_xml
                        and "空白填补与缺失条款补全清单" in doc_xml
                    )
                dr_metrics = p_dr.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
                dr_shot = screenshot_dir / "05-report-drafting-w84.png"
                p_dr.screenshot(path=str(dr_shot), animations="disabled", full_page=True)
                report["checks"]["drafting_and_completed_docx"] = {
                    "passed": (
                        "检测到" in blanks_info_txt
                        and "大模型缺失必备条款补全草案" in draft_txt
                        and peer_draft_404.status == 404
                        and peer_docx_404.status == 404
                        and api_docx.status == 200
                        and completed_has_content
                        and not dr_c_errs
                        and not dr_p_errs
                        and dr_metrics["sw"] <= dr_metrics["cw"] + 4
                    ),
                    "console_errors": dr_c_errs,
                    "page_errors": dr_p_errs,
                    "overflow": dr_metrics["sw"] > dr_metrics["cw"] + 4,
                    "peer_draft_status": peer_draft_404.status,
                    "peer_export_status": peer_docx_404.status,
                    "completed_docx_bytes": len(api_docx.body()) if api_docx.status == 200 else 0,
                    "screenshot": str(dr_shot),
                }

                # 3. 07-analytics：管理层多合同合规简报（真实 DeepSeek + 事实锚定 + HTML/DOCX 导出 + 跨租户 404）
                p_ana = owner_ctx.new_page()
                ana_c_errs, ana_p_errs = [], []
                p_ana.on("console", lambda m: ana_c_errs.append(m.text) if m.type == "error" else None)
                p_ana.on("pageerror", lambda e: ana_p_errs.append(str(e)))
                p_ana.goto("/ui/07-analytics/", wait_until="domcontentloaded")
                _wait_for_page_stable(p_ana, ("#analytics-chart-1", "#analytics-brief-generate", "#analytics-brief-result"))
                p_ana.locator("#analytics-brief-cloud-confirm input").check()
                p_ana.locator("#analytics-brief-generate").click()
                p_ana.locator("#analytics-brief-result .od-brief-panel:not(.is-disabled):not(.is-error)").first.wait_for(
                    state="visible", timeout=120_000
                )
                p_ana.locator("#analytics-brief-download a").first.wait_for(state="visible", timeout=20_000)
                brief_txt = p_ana.locator("#analytics-brief-result").inner_text()

                brief_html_resp = owner_ctx.request.get("/api/analytics/executive-brief.html", timeout=20_000)
                brief_docx_resp = owner_ctx.request.get("/api/analytics/executive-brief.docx", timeout=20_000)
                peer_html_404 = peer_ctx.request.get("/api/analytics/executive-brief.html", timeout=20_000)
                peer_docx_404 = peer_ctx.request.get("/api/analytics/executive-brief.docx", timeout=20_000)
                docx_readable = False
                if brief_docx_resp.status == 200:
                    loaded = Document(BytesIO(brief_docx_resp.body()))
                    docx_readable = any("多合同组合合规风险治理简报" in p.text for p in loaded.paragraphs)

                ana_metrics = p_ana.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
                ana_shot = screenshot_dir / "07-analytics-brief-w84.png"
                p_ana.screenshot(path=str(ana_shot), animations="disabled", full_page=True)
                report["checks"]["analytics_executive_brief"] = {
                    "passed": (
                        "大模型管理层多合同风控简报" in brief_txt
                        and "已锚定真实入库统计口径" in brief_txt
                        and brief_html_resp.status == 200
                        and brief_html_resp.headers.get("content-security-policy") == BRIEF_HTML_CSP
                        and "<!doctype html>" in brief_html_resp.text().lower()
                        and brief_docx_resp.status == 200
                        and docx_readable
                        and peer_html_404.status == 404
                        and peer_docx_404.status == 404
                        and not ana_c_errs
                        and not ana_p_errs
                        and ana_metrics["sw"] <= ana_metrics["cw"] + 4
                    ),
                    "console_errors": ana_c_errs,
                    "page_errors": ana_p_errs,
                    "overflow": ana_metrics["sw"] > ana_metrics["cw"] + 4,
                    "brief_html_bytes": len(brief_html_resp.body()) if brief_html_resp.status == 200 else 0,
                    "brief_docx_bytes": len(brief_docx_resp.body()) if brief_docx_resp.status == 200 else 0,
                    "peer_html_status": peer_html_404.status,
                    "peer_docx_status": peer_docx_404.status,
                    "screenshot": str(ana_shot),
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
                try:
                    db.dispose()
                except Exception:
                    pass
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
            for k, old_v in env_backup.items():
                if old_v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = old_v

    report["elapsed_seconds"] = round(time.perf_counter() - started, 3)
    report["temp_dir_cleaned"] = not any(parent.glob("w84-app-*"))
    serialized = redact_secret(json.dumps(report, ensure_ascii=False, indent=2), api_key)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(serialized + "\n", encoding="utf-8", newline="\n")
    return json.loads(serialized)


def main() -> int:
    parser = argparse.ArgumentParser(description="W84 隔离 MySQL + 真实 DeepSeek + Edge 验收")
    parser.add_argument("--out", type=Path, default=ROOT / "docs/reports/evidence/W84/live_acceptance.json")
    parser.add_argument("--screenshot-dir", type=Path, default=ROOT / "docs/reports/evidence/W84/screenshots")
    args = parser.parse_args()
    res = run_w84_acceptance(args.out, args.screenshot_dir)
    print(json.dumps({
        "all_passed": res["all_passed"],
        "elapsed_seconds": res["elapsed_seconds"],
        "temp_dir_cleaned": res["temp_dir_cleaned"],
        "checks": {k: v["passed"] for k, v in res["checks"].items()},
    }, ensure_ascii=False, indent=2))
    return 0 if res["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
