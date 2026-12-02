"""W82 全栈真机验收脚本：隔离 MySQL 9.5 + 真实线上 DeepSeek + 真实 Edge 交互核验。

验证目标：
1. 05-report 交互式条款追问助手（真实 DeepSeek + 原文锚定护栏 + 跨租户 404 + Edge UI 实操截图）；
2. 02-upload 支持 DOCX 混包 + 按需启动大模型跨文档冲突深审（真实 DeepSeek + 双文件护栏 + 跨租户 404 + Edge UI 截图）；
3. 07-obligations 大模型里程碑与条件义务拆解（真实 DeepSeek + 预填表单不自动入库 + 跨租户 404 + Edge UI 截图）；
4. 全程零碰正式 3306 库与正式索引，结束彻底清理临时实例与临时目录。
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import sys
import tempfile
import threading
import time

from docx import Document
import pymysql
from sqlalchemy.engine import URL
import subprocess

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


def _make_docx(path: Path, title: str, paragraphs: list[str]) -> Path:
    doc = Document()
    doc.add_paragraph(title)
    for p in paragraphs:
        doc.add_paragraph(p)
    doc.save(str(path))
    return path


def run_w82_acceptance(out_path: Path, screenshot_dir: Path) -> dict:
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
        raise RuntimeError("未找到真实 DeepSeek API Key，无法执行 W82 真机验收。")

    db_port = _free_port()
    app_port = _free_port()
    while app_port == db_port:
        app_port = _free_port()
    db_password = secrets.token_hex(12)

    report: dict = {
        "task": "W82-live-acceptance",
        "official_3306_touched": False,
        "formal_index_touched": False,
        "dotenv_modified": False,
        "checks": {},
    }

    with (
        tempfile.TemporaryDirectory(prefix="w82-mysql-", dir=sys_temp) as mysql_tmp_str,
        tempfile.TemporaryDirectory(prefix="w82-app-", dir=parent) as tmp_str,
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
                pwd = f"W82!{secrets.token_hex(6)}Aa"
                reg1 = owner_ctx.request.post(
                    "/api/auth/register",
                    data={"email": f"w82-owner-{secrets.token_hex(4)}@example.invalid", "password": pwd},
                    timeout=20_000,
                )
                reg2 = peer_ctx.request.post(
                    "/api/auth/register",
                    data={"email": f"w82-peer-{secrets.token_hex(4)}@example.invalid", "password": pwd},
                    timeout=20_000,
                )
                assert reg1.status in (200, 201) and reg2.status in (200, 201)

                # 准备含里程碑付款条款的销售合同与一份存在多处冲突的补充协议
                sales_doc = TEST_DATA_DIR / "01-规则与13类场景合同" / "01_综合五规则触发_销售合同.docx"
                r_sales = owner_ctx.request.post(
                    "/api/review",
                    multipart={
                        "file": {
                            "name": sales_doc.name,
                            "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            "buffer": sales_doc.read_bytes(),
                        },
                        "mode": "rule_based",
                        "stance": "party_b",
                    },
                    timeout=60_000,
                )
                assert r_sales.status == 200, r_sales.text()
                rid_sales = r_sales.json()["review_id"]

                # 1. API 测试：/api/review/{id}/qa + 跨租户 404 + 空问题 422
                json_headers = {"Content-Type": "application/json"}
                bad_qa = owner_ctx.request.post(f"/api/review/{rid_sales}/qa", data=json.dumps({"question": "  ", "confirmed_cloud": True}), headers=json_headers, timeout=20_000)
                peer_qa = peer_ctx.request.post(f"/api/review/{rid_sales}/qa", data=json.dumps({"question": "能否限定责任上限？", "confirmed_cloud": True}), headers=json_headers, timeout=20_000)
                ok_qa = owner_ctx.request.post(
                    f"/api/review/{rid_sales}/qa",
                    data=json.dumps({"question": "第三条免责条款对我方有何不利，如何加最小兜底限制？", "stance": "party_b", "confirmed_cloud": True}),
                    headers=json_headers,
                    timeout=90_000,
                )
                ok_qa_json = ok_qa.json()
                qa_audit = ok_qa_json.get("guardrail_audit") or {}
                report["checks"]["contract_qa_api"] = {
                    "passed": (
                        bad_qa.status == 422
                        and peer_qa.status == 404
                        and ok_qa.status == 200
                        and ok_qa_json.get("status") == "success"
                        and bool(ok_qa_json.get("direct_answer"))
                        and float(qa_audit.get("grounding_pass_rate", 0)) >= 0.5
                    ),
                    "http_status": ok_qa.status,
                    "empty_status": bad_qa.status,
                    "peer_denied_status": peer_qa.status,
                    "model": ok_qa_json.get("model"),
                    "usage": ok_qa_json.get("usage"),
                    "guardrail_audit": qa_audit,
                }

                # 2. Edge 实操 05-report 法务追问 Tab + 真实 DeepSeek + 截图
                p_qa = owner_ctx.new_page()
                qa_c_errs, qa_p_errs = [], []
                p_qa.on("console", lambda m: qa_c_errs.append(m.text) if m.type == "error" else None)
                p_qa.on("pageerror", lambda e: qa_p_errs.append(str(e)))
                p_qa.goto(f"/ui/05-report/?review_id={rid_sales}&tab=qa", wait_until="domcontentloaded")
                _wait_for_page_stable(p_qa, ("#qa-preset-1", "#qa-question", "#qa-submit"))
                p_qa.locator("#qa-preset-1").click()
                p_qa.locator("#qa-cloud-confirm input").check()
                p_qa.locator("#qa-submit").click()
                p_qa.locator("#qa-result .od-qa-turn:not(.is-disabled):not(.is-error)").first.wait_for(state="visible", timeout=90_000)
                qa_txt = p_qa.locator("#qa-result").inner_text()
                qa_metrics = p_qa.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
                qa_shot = screenshot_dir / "05-report-qa-w82.png"
                p_qa.screenshot(path=str(qa_shot), animations="disabled", full_page=True)
                report["checks"]["browser_qa_ui"] = {
                    "passed": (
                        "已通过原文锚定护栏" in qa_txt
                        and not qa_c_errs
                        and not qa_p_errs
                        and qa_metrics["sw"] <= qa_metrics["cw"] + 4
                    ),
                    "console_errors": qa_c_errs,
                    "page_errors": qa_p_errs,
                    "overflow": qa_metrics["sw"] > qa_metrics["cw"] + 4,
                    "screenshot": str(qa_shot),
                }

                # 3. Edge 实操 02-upload DOCX 混包 + 跨文档冲突深审 + 截图 + 跨租户 404
                primary_docx = _make_docx(
                    fixtures_dir / "主合同_设备采购协议.docx",
                    "工业检测设备采购主合同",
                    [
                        "买方（甲方）：天启智能制造有限公司；卖方（乙方）：精工自动化科技有限公司。",
                        "第一条 价款与支付：设备总价款人民币 500000 元，乙方交付并经甲方验收合格后 15 个工作日内支付 30% 尾款；剩余 5% 质保金于质保期满 12 个月后退还。",
                        "第二条 违约责任：乙方逾期交货的，每日按合同总价款的 0.5% 向甲方支付违约金。",
                        "第三条 争议解决：因本合同引起的任何争议，双方协商不成向甲方所在地有管辖权的人民法院起诉。",
                    ],
                )
                supp_docx = _make_docx(
                    fixtures_dir / "补充协议_商务条款变更.docx",
                    "设备采购补充协议",
                    [
                        "第一条 价款变更：经双方友好协商，本设备采购合同含税总价款调整为人民币 460000 元。",
                        "第二条 违约责任修改：乙方逾期交货的，每日按未交付部分价款的 0.05% 向甲方支付违约金，且违约金总额不超过 5%。",
                        "第三条 争议解决修改：凡因本合同及补充协议引发的争议，均提交中国国际经济贸易仲裁委员会在北京仲裁。",
                    ],
                )

                p_up = owner_ctx.new_page()
                up_c_errs, up_p_errs = [], []
                p_up.on("console", lambda m: up_c_errs.append(m.text) if m.type == "error" else None)
                p_up.on("pageerror", lambda e: up_p_errs.append(str(e)))
                p_up.goto("/ui/02-upload/", wait_until="domcontentloaded")
                _wait_for_page_stable(p_up, ("#upload-identity", "#workspace-contract-file"))
                # 展开合同包手风琴面板后再等待批量组件可见
                p_up.locator("button:has-text('合同包批量审查')").first.click()
                p_up.locator("[data-batch-files]").wait_for(state="visible", timeout=15_000)
                p_up.wait_for_selector("[data-batch-ready='1']", state="attached", timeout=15_000)
                p_up.locator("[data-batch-files]").set_input_files([str(primary_docx), str(supp_docx)])
                p_up.locator("[data-batch-inspect]").click()
                p_up.locator("select[data-batch-role]").first.wait_for(state="visible", timeout=20_000)
                p_up.locator("[data-batch-start]").click()
                p_up.locator("[data-batch-links] a").first.wait_for(state="visible", timeout=40_000)
                p_up.locator("[data-batch-conflict-btn]").wait_for(state="visible", timeout=15_000)
                p_up.locator("[data-batch-conflict-confirm]").check()
                p_up.locator("[data-batch-conflict-btn]").click()
                p_up.locator("[data-batch-conflict-result] .od-conflict-panel:not(.is-disabled):not(.is-error)").wait_for(
                    state="visible", timeout=90_000
                )
                conflict_txt = p_up.locator("[data-batch-conflict-result]").inner_text()
                up_metrics = p_up.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
                up_shot = screenshot_dir / "02-upload-batch-conflict-w82.png"
                p_up.screenshot(path=str(up_shot), animations="disabled", full_page=True)

                # 获取刚生成的主合同 review_id 并核验跨租户 404
                batch_links = p_up.locator("[data-batch-links] a")
                batch_rids = [
                    (batch_links.nth(i).get_attribute("href") or "").split("review_id=")[-1]
                    for i in range(batch_links.count())
                ]
                peer_cross = peer_ctx.request.post(
                    "/api/review/batch/cross-analysis",
                    data=json.dumps({"review_ids": batch_rids, "confirmed_cloud": True}),
                    headers=json_headers,
                    timeout=20_000,
                )
                bad_cross = owner_ctx.request.post(
                    "/api/review/batch/cross-analysis",
                    data=json.dumps({"review_ids": batch_rids[:1], "confirmed_cloud": True}),
                    headers=json_headers,
                    timeout=20_000,
                )
                report["checks"]["batch_docx_and_conflict"] = {
                    "passed": (
                        "已通过双文件原文护栏" in conflict_txt
                        and peer_cross.status == 404
                        and bad_cross.status == 422
                        and not up_c_errs
                        and not up_p_errs
                        and up_metrics["sw"] <= up_metrics["cw"] + 4
                    ),
                    "peer_denied_status": peer_cross.status,
                    "single_doc_status": bad_cross.status,
                    "console_errors": up_c_errs,
                    "page_errors": up_p_errs,
                    "overflow": up_metrics["sw"] > up_metrics["cw"] + 4,
                    "screenshot": str(up_shot),
                }

                # 4. 07-obligations 大模型里程碑与条件义务拆解 + 预填表单不自动入库 + 跨租户 404 + Edge 截图
                primary_rid = batch_rids[0]
                for i in range(batch_links.count()):
                    if "主合同_设备采购协议" in (batch_links.nth(i).inner_text() or ""):
                        primary_rid = (batch_links.nth(i).get_attribute("href") or "").split("review_id=")[-1]
                        break
                primary_detail = owner_ctx.request.get(f"/api/review/{primary_rid}", timeout=20_000).json()
                primary_cid = primary_detail.get("db_contract_id") or primary_detail.get("contract_id") or ""
                if not primary_cid:
                    contracts_list = owner_ctx.request.get("/api/contracts", timeout=20_000).json().get("items") or []
                    for citem in contracts_list:
                        if citem.get("latest_review_id") == primary_rid:
                            primary_cid = citem.get("id") or ""
                            break
                assert primary_cid, "未找到已入库主合同 contract_id"

                peer_ob_llm = peer_ctx.request.post(
                    f"/api/contracts/{primary_cid}/obligations-llm",
                    data=json.dumps({"confirmed_cloud": True}),
                    headers=json_headers,
                    timeout=20_000,
                )

                p_ob = owner_ctx.new_page()
                ob_c_errs, ob_p_errs = [], []
                p_ob.on("console", lambda m: ob_c_errs.append(m.text) if m.type == "error" else None)
                p_ob.on("pageerror", lambda e: ob_p_errs.append(str(e)))
                p_ob.goto("/ui/09-obligation/", wait_until="domcontentloaded")
                _wait_for_page_stable(p_ob, ("#obligation-status", "#obligation-rows"))
                p_ob.locator("button[role='tab']:has-text('录入履约事项')").click()
                p_ob.locator("#obligation-contract").wait_for(state="visible", timeout=15_000)
                # 通过 Gradio Dropdown 选择目标合同
                p_ob.locator("#obligation-contract input").click()
                p_ob.locator("li[role='option'], ul.options li, div[role='listbox'] [role='option']").filter(
                    has_text="主合同_设备采购协议"
                ).first.click()
                p_ob.locator("#obligation-llm-cloud-confirm input").check()
                p_ob.locator("#obligation-llm-extract").click()
                p_ob.locator("#obligation-llm-result .od-ob-llm-panel:not(.is-disabled):not(.is-error)").wait_for(
                    state="visible", timeout=90_000
                )
                p_ob.locator("#obligation-llm-fill:not([disabled])").wait_for(state="visible", timeout=15_000)
                p_ob.locator("#obligation-llm-fill").click()
                p_ob.wait_for_function(
                    "() => { const el = document.querySelector('#obligation-description input, #obligation-description textarea'); return Boolean(el && el.value.trim().length > 0); }",
                    timeout=15_000,
                )
                prefilled_desc = p_ob.locator("#obligation-description input, #obligation-description textarea").first.input_value()
                ob_txt = p_ob.locator("#obligation-llm-result").inner_text()
                ob_metrics = p_ob.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
                ob_shot = screenshot_dir / "09-obligation-llm-w82.png"
                p_ob.screenshot(path=str(ob_shot), animations="disabled", full_page=True)

                # 确认仅预填未自动入库
                saved_obs = owner_ctx.request.get("/api/obligations", timeout=20_000).json().get("items") or []
                report["checks"]["obligation_llm_and_ui"] = {
                    "passed": (
                        "已通过原句锚定护栏" in ob_txt
                        and bool(prefilled_desc.strip())
                        and len(saved_obs) == 0
                        and peer_ob_llm.status == 404
                        and not ob_c_errs
                        and not ob_p_errs
                        and ob_metrics["sw"] <= ob_metrics["cw"] + 4
                    ),
                    "prefilled_description": prefilled_desc,
                    "db_obligations_after_prefill": len(saved_obs),
                    "peer_denied_status": peer_ob_llm.status,
                    "console_errors": ob_c_errs,
                    "page_errors": ob_p_errs,
                    "overflow": ob_metrics["sw"] > ob_metrics["cw"] + 4,
                    "screenshot": str(ob_shot),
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
                if "worker" in locals() and worker is not None:
                    worker.join(timeout=20)
            if "service" in locals() and service is not None:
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
    report["temp_dir_cleaned"] = not any(parent.glob("w82-app-*"))
    serialized = redact_secret(json.dumps(report, ensure_ascii=False, indent=2), api_key)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(serialized + "\n", encoding="utf-8", newline="\n")
    return json.loads(serialized)


def main() -> int:
    parser = argparse.ArgumentParser(description="W82 隔离 MySQL + 真实 DeepSeek + Edge 验收")
    parser.add_argument("--out", type=Path, default=ROOT / "docs/reports/evidence/W82/live_acceptance.json")
    parser.add_argument("--screenshot-dir", type=Path, default=ROOT / "docs/reports/evidence/W82/screenshots")
    args = parser.parse_args()
    res = run_w82_acceptance(args.out, args.screenshot_dir)
    print(json.dumps({
        "all_passed": res["all_passed"],
        "elapsed_seconds": res["elapsed_seconds"],
        "temp_dir_cleaned": res["temp_dir_cleaned"],
        "checks": {k: v["passed"] for k, v in res["checks"].items()},
    }, ensure_ascii=False, indent=2))
    return 0 if res["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
