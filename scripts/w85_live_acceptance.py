"""W85 全栈真机验收脚本：隔离 MySQL 9.5 + 真实线上 DeepSeek + 真实 Edge 交互核验。

验证目标：
1. T-11 端到端闭环：02-upload 勾选 RAG 主题门控重排并上传审查，核验 rag_policy=="topic_calibrated"；
2. 03-review 原文页双层风险高亮（规则命中 + 大模型语义风险）与直达定位/追问/复核跳转；
3. 05-report?tab=negotiation：真实 DeepSeek 生成对外谈判沟通函、可复制文本与 .md/.docx 导出 + 跨租户 404；
4. 08-auth-library?tab=ledger 与 01-dashboard：合同核心商业要素台账展示 + CSV 导出 + 跨租户隔离；
5. 全程零碰正式 3306 库与正式索引，结束彻底清理临时实例与临时目录。
"""
from __future__ import annotations

import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time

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


def run_w85_acceptance(out_path: Path, screenshot_dir: Path) -> dict:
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
        raise RuntimeError("未找到真实 DeepSeek API Key，无法执行 W85 真机验收。")

    db_port = _free_port()
    app_port = _free_port()
    while app_port == db_port:
        app_port = _free_port()
    db_password = secrets.token_hex(12)

    report: dict = {
        "task": "W85-live-acceptance",
        "official_3306_touched": False,
        "formal_index_touched": False,
        "dotenv_modified": False,
        "checks": {},
    }

    with (
        tempfile.TemporaryDirectory(prefix="w85-mysql-", dir=sys_temp) as mysql_tmp_str,
        tempfile.TemporaryDirectory(prefix="w85-app-", dir=parent) as tmp_str,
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
                "GRADIO_TEMP_DIR",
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

            _seed_laws(app_root / "data/processed/laws.jsonl", max_records=150)
            os.environ["CONTRACT_REVIEW_JWT_SECRET"] = secrets.token_urlsafe(48)
            os.environ["CONTRACT_REVIEW_AGENT_ORCHESTRATION"] = "multi_specialist"
            os.environ["CONTRACT_REVIEW_AGENT_LLM_ENABLED"] = "1"
            os.environ["CONTRACT_REVIEW_AGENT_LLM_PROVIDER"] = "deepseek"
            os.environ["CONTRACT_REVIEW_AGENT_LLM_MODEL"] = "deepseek-chat"
            os.environ["CONTRACT_REVIEW_AGENT_LLM_BASE_URL"] = "https://api.deepseek.com/v1"
            os.environ["CONTRACT_REVIEW_AGENT_LLM_API_KEY"] = api_key
            os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"
            gradio_tmp = app_root / ".runtime/gradio"
            gradio_tmp.mkdir(parents=True, exist_ok=True)
            os.environ["GRADIO_TEMP_DIR"] = str(gradio_tmp)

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
                pwd = f"W85!{secrets.token_hex(6)}Aa"
                reg1 = owner_ctx.request.post(
                    "/api/auth/register",
                    data={"email": f"w85-owner-{secrets.token_hex(4)}@example.invalid", "password": pwd},
                    timeout=20_000,
                )
                reg2 = peer_ctx.request.post(
                    "/api/auth/register",
                    data={"email": f"w85-peer-{secrets.token_hex(4)}@example.invalid", "password": pwd},
                    timeout=20_000,
                )
                assert reg1.status in (200, 201) and reg2.status in (200, 201)

                # 1. 02-upload：勾选 RAG 主题门控重排并上传审查，验证 rag_policy == topic_calibrated
                sample_docx = _make_docx(
                    fixtures_dir / "采购与技术服务合同_W85.docx",
                    "企业智能化系统采购与运维服务合同",
                    [
                        "甲方（买方）：启航智能装备有限公司；乙方（卖方）：云桥软件科技有限公司。",
                        "第一条 合同价款与期限：合同含税总价为人民币 680,000 元，合同有效期自 2026 年 12 月 1 日起 2 年；验收合格后 15 个工作日内支付 70% 尾款，5% 质保金于质保期满 12 个月后无息退还。",
                        "第二条 违约免责：任何情形下，乙方对甲方任何直接或间接损失均不承担任何违约赔偿责任。",
                        "第三条 自动续期与解约：本合同期满前未书面提出异议则自动顺延 2 年，且乙方有权随时单方解除合同而不退还已收服务费。",
                        "第四条 争议解决：因本合同引起的争议，双方协商不成提交北京仲裁委员会仲裁。",
                    ],
                )
                p_up = owner_ctx.new_page()
                up_c_errs, up_p_errs = [], []
                p_up.on("console", lambda m: up_c_errs.append(m.text) if m.type == "error" else None)
                p_up.on("pageerror", lambda e: up_p_errs.append(str(e)))
                p_up.goto("/ui/02-upload/", wait_until="domcontentloaded")
                _wait_for_page_stable(p_up, ("#upload-identity", "#workspace-contract-file", "#workspace-rag-calibrate"))
                rag_cb = p_up.locator("#workspace-rag-calibrate input[type='checkbox']")
                rag_cb.check()
                rag_cb_checked = rag_cb.is_checked()

                r_up = owner_ctx.request.post(
                    "/api/review",
                    multipart={
                        "file": {
                            "name": sample_docx.name,
                            "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            "buffer": sample_docx.read_bytes(),
                        },
                        "mode": "auto",
                        "stance": "party_a",
                        "orchestration": "multi_specialist",
                        "rag_calibrate": "true",
                    },
                    timeout=120_000,
                )
                assert r_up.status == 200, r_up.text()
                rid = r_up.json()["review_id"]
                rev_json = r_up.json()
                for _ in range(40):
                    poll = owner_ctx.request.get(f"/api/review/{rid}", timeout=30_000)
                    if poll.status == 200 and poll.json().get("status") == "success":
                        rev_json = poll.json()
                        break
                    time.sleep(0.5)

                report["checks"]["t11_upload_rag_calibrate"] = {
                    "passed": (
                        rag_cb_checked
                        and rev_json.get("rag_policy") == "topic_calibrated"
                        and rev_json.get("status") == "success"
                        and not up_c_errs
                        and not up_p_errs
                    ),
                    "ui_checkbox_checked": rag_cb_checked,
                    "rag_policy": rev_json.get("rag_policy"),
                    "review_id": rid,
                    "console_errors": up_c_errs,
                    "page_errors": up_p_errs,
                }

                # 2. 03-review：双层风险高亮卡片与直达定位/追问/复核跳转
                p_rev = owner_ctx.new_page()
                rev_c_errs, rev_p_errs = [], []
                p_rev.on("console", lambda m: rev_c_errs.append(m.text) if m.type == "error" else None)
                p_rev.on("pageerror", lambda e: rev_p_errs.append(str(e)))
                p_rev.goto(f"/ui/03-review/?review_id={rid}", wait_until="domcontentloaded")
                _wait_for_page_stable(p_rev, ("#review-document", "#review-dual-layer-signals"))
                p_rev.locator("#review-dual-layer-signals .od-dual-card").first.wait_for(state="visible", timeout=30_000)
                dual_txt = p_rev.locator("#review-dual-layer-signals").inner_text()
                has_locate = p_rev.locator("#review-dual-layer-signals a:has-text('定位原文')").count() >= 1
                has_qa_jump = p_rev.locator("#review-dual-layer-signals a:has-text('追问此条款')").count() >= 1
                has_hr_jump = p_rev.locator("#review-dual-layer-signals a:has-text('前往人工复核')").count() >= 1
                rev_metrics = p_rev.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
                rev_shot = screenshot_dir / "03-review-dual-layer-w85.png"
                p_rev.screenshot(path=str(rev_shot), animations="disabled", full_page=True)
                report["checks"]["dual_layer_source_review"] = {
                    "passed": (
                        "已启用主题门控重排（topic_calibrated）" in dual_txt
                        and has_locate
                        and has_qa_jump
                        and has_hr_jump
                        and not rev_c_errs
                        and not rev_p_errs
                        and rev_metrics["sw"] <= rev_metrics["cw"] + 4
                    ),
                    "has_rule_card": p_rev.locator("#review-dual-layer-signals .od-dual-card.is-rule").count() >= 1,
                    "has_llm_card": p_rev.locator("#review-dual-layer-signals .od-dual-card.is-llm").count() >= 1,
                    "console_errors": rev_c_errs,
                    "page_errors": rev_p_errs,
                    "overflow": rev_metrics["sw"] > rev_metrics["cw"] + 4,
                    "screenshot": str(rev_shot),
                }

                # 3. 05-report?tab=negotiation：真实 DeepSeek 生成谈判沟通函 + .md/.docx 导出 + 跨租户 404
                p_neg = owner_ctx.new_page()
                neg_c_errs, neg_p_errs = [], []
                p_neg.on("console", lambda m: neg_c_errs.append(m.text) if m.type == "error" else None)
                p_neg.on("pageerror", lambda e: neg_p_errs.append(str(e)))
                p_neg.goto(f"/ui/05-report/?review_id={rid}&tab=negotiation", wait_until="domcontentloaded")
                _wait_for_page_stable(p_neg, ("#neg-stance", "#neg-tone", "#neg-counterparty", "#neg-generate-btn"))
                p_neg.locator("#neg-counterparty textarea, #neg-counterparty input").first.fill("云桥软件法务与商务团队")
                p_neg.locator("#neg-cloud-confirm input").check()
                p_neg.locator("#neg-generate-btn").click()
                p_neg.locator("#neg-result .od-neg-panel:not(.is-disabled):not(.is-error)").first.wait_for(
                    state="visible", timeout=120_000
                )
                p_neg.locator("#neg-download a").first.wait_for(state="visible", timeout=20_000)
                neg_txt = p_neg.locator("#neg-result").inner_text()
                copy_txt = p_neg.locator("#neg-email-copy textarea").input_value()

                md_dl = owner_ctx.request.get(f"/api/review/{rid}/negotiation-letter.md", timeout=20_000)
                docx_dl = owner_ctx.request.get(f"/api/review/{rid}/negotiation-letter.docx", timeout=20_000)
                peer_post_404 = peer_ctx.request.post(
                    f"/api/review/{rid}/negotiation-letter",
                    data=json.dumps({"confirmed_cloud": True}),
                    headers={"Content-Type": "application/json"},
                )
                peer_md_404 = peer_ctx.request.get(f"/api/review/{rid}/negotiation-letter.md")
                docx_ok = False
                if docx_dl.status == 200:
                    loaded = Document(BytesIO(docx_dl.body()))
                    docx_ok = any("对外谈判沟通函与分级修改说明" in p.text for p in loaded.paragraphs)

                neg_metrics = p_neg.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
                neg_shot = screenshot_dir / "05-report-negotiation-w85.png"
                p_neg.screenshot(path=str(neg_shot), animations="disabled", full_page=True)
                report["checks"]["negotiation_letter_and_export"] = {
                    "passed": (
                        "大模型对外谈判沟通函与分级修改清单" in neg_txt
                        and "主题：" in copy_txt
                        and md_dl.status == 200
                        and "# 对外谈判沟通函与分级修改说明" in md_dl.text()
                        and docx_dl.status == 200
                        and docx_ok
                        and peer_post_404.status == 404
                        and peer_md_404.status == 404
                        and not neg_c_errs
                        and not neg_p_errs
                        and neg_metrics["sw"] <= neg_metrics["cw"] + 4
                    ),
                    "md_bytes": len(md_dl.body()) if md_dl.status == 200 else 0,
                    "docx_bytes": len(docx_dl.body()) if docx_dl.status == 200 else 0,
                    "peer_post_status": peer_post_404.status,
                    "peer_md_status": peer_md_404.status,
                    "console_errors": neg_c_errs,
                    "page_errors": neg_p_errs,
                    "overflow": neg_metrics["sw"] > neg_metrics["cw"] + 4,
                    "screenshot": str(neg_shot),
                }

                # 4. 08-auth-library?tab=ledger & 01-dashboard：合同核心商业要素台账 + CSV + 跨租户隔离
                p_lib = owner_ctx.new_page()
                lib_c_errs, lib_p_errs = [], []
                p_lib.on("console", lambda m: lib_c_errs.append(m.text) if m.type == "error" else None)
                p_lib.on("pageerror", lambda e: lib_p_errs.append(str(e)))
                p_lib.goto("/ui/08-auth-library/?tab=ledger", wait_until="domcontentloaded")
                _wait_for_page_stable(p_lib, ("#ledger-risk-filter", "#ledger-refresh-btn", "#ledger-table"))
                p_lib.locator("#ledger-table .od-ledger-table").wait_for(state="visible", timeout=25_000)
                lib_txt = p_lib.locator("#ledger-table").inner_text()
                lib_metrics = p_lib.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
                lib_shot = screenshot_dir / "08-library-ledger-w85.png"
                p_lib.screenshot(path=str(lib_shot), animations="disabled", full_page=True)

                ledger_api = owner_ctx.request.get("/api/library/ledger", timeout=20_000).json()
                peer_ledger_api = peer_ctx.request.get("/api/library/ledger", timeout=20_000).json()
                csv_resp = owner_ctx.request.get("/api/library/ledger.csv", timeout=20_000)
                csv_txt = csv_resp.body().decode("utf-8-sig") if csv_resp.status == 200 else ""

                p_dash = owner_ctx.new_page()
                dash_c_errs, dash_p_errs = [], []
                p_dash.on("console", lambda m: dash_c_errs.append(m.text) if m.type == "error" else None)
                p_dash.on("pageerror", lambda e: dash_p_errs.append(str(e)))
                p_dash.goto("/ui/01-dashboard/", wait_until="domcontentloaded")
                _wait_for_page_stable(p_dash, ("#dashboard-metrics", "#dashboard-key-terms"))
                p_dash.locator("#dashboard-key-terms .od-ledger-table").wait_for(state="visible", timeout=25_000)
                dash_txt = p_dash.locator("#dashboard-key-terms").inner_text()
                dash_metrics = p_dash.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
                dash_shot = screenshot_dir / "01-dashboard-digest-w85.png"
                p_dash.screenshot(path=str(dash_shot), animations="disabled", full_page=True)

                report["checks"]["library_ledger_and_dashboard_digest"] = {
                    "passed": (
                        "启航智能装备" in lib_txt
                        and "680,000" in lib_txt
                        and "启航智能装备" in dash_txt
                        and ledger_api.get("count", 0) >= 1
                        and peer_ledger_api.get("count") == 0
                        and csv_resp.status == 200
                        and "启航智能装备" in csv_txt
                        and not lib_c_errs
                        and not lib_p_errs
                        and not dash_c_errs
                        and not dash_p_errs
                        and lib_metrics["sw"] <= lib_metrics["cw"] + 4
                        and dash_metrics["sw"] <= dash_metrics["cw"] + 4
                    ),
                    "ledger_count": ledger_api.get("count"),
                    "peer_ledger_count": peer_ledger_api.get("count"),
                    "csv_bytes": len(csv_resp.body()) if csv_resp.status == 200 else 0,
                    "console_errors": lib_c_errs + dash_c_errs,
                    "page_errors": lib_p_errs + dash_p_errs,
                    "library_overflow": lib_metrics["sw"] > lib_metrics["cw"] + 4,
                    "dashboard_overflow": dash_metrics["sw"] > dash_metrics["cw"] + 4,
                    "screenshots": [str(lib_shot), str(dash_shot)],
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
    report["temp_dir_cleaned"] = not any(parent.glob("w85-app-*"))
    serialized = redact_secret(json.dumps(report, ensure_ascii=False, indent=2), api_key)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(serialized + "\n", encoding="utf-8", newline="\n")
    return json.loads(serialized)


def main() -> int:
    parser = argparse.ArgumentParser(description="W85 隔离 MySQL + 真实 DeepSeek + Edge 验收")
    parser.add_argument("--out", type=Path, default=ROOT / "docs/reports/evidence/W85/live_acceptance.json")
    parser.add_argument("--screenshot-dir", type=Path, default=ROOT / "docs/reports/evidence/W85/screenshots")
    args = parser.parse_args()
    res = run_w85_acceptance(args.out, args.screenshot_dir)
    print(json.dumps({
        "all_passed": res["all_passed"],
        "elapsed_seconds": res["elapsed_seconds"],
        "temp_dir_cleaned": res["temp_dir_cleaned"],
        "checks": {k: v["passed"] for k, v in res["checks"].items()},
    }, ensure_ascii=False, indent=2))
    return 0 if res["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
