"""W87 真实 Edge 9 页零报错巡检与全链路端到端验收脚本（隔离 SQLite + 隔离 Chroma，零正式库写入）。"""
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
EVIDENCE_DIR = ROOT / "docs" / "reports" / "evidence" / "W87"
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
    work_dir = Path(tempfile.mkdtemp(prefix="w87-live-", dir=str(runtime_parent)))
    app_root = work_dir / "app"
    (app_root / "data/processed").mkdir(parents=True, exist_ok=True)
    gradio_tmp = app_root / ".runtime/gradio"
    gradio_tmp.mkdir(parents=True, exist_ok=True)
    os.environ["GRADIO_TEMP_DIR"] = str(gradio_tmp)
    _seed_laws(app_root / "data/processed/laws.jsonl", max_records=150)

    db_path = work_dir / "w87_live.sqlite3"
    os.environ["CONTRACT_REVIEW_JWT_SECRET"] = secrets.token_urlsafe(48)
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"

    db = Database.for_sqlite_fixture(db_path)
    db.migrate()
    service = ReviewService(root=app_root, llm_runtime_config=LLMRuntimeConfig(enabled=False, api_key=None))
    ready = service.prepare_index()
    assert ready.get("status") == "ready", f"index not ready: {ready}"
    app = create_workspace_app(service=service, database=db, with_ui=True, prepare=False)

    import uvicorn
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    srv_thread = threading.Thread(target=server.run, daemon=True)
    srv_thread.start()

    report: dict = {"base_url": base_url, "checks": {}, "screenshots": {}, "page_errors": {}, "all_passed": False}
    try:
        _wait_ready(base_url, timeout=60.0)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            context = browser.new_context(viewport={"width": 1380, "height": 960}, accept_downloads=True)
            page = context.new_page()

            console_errors: list[str] = []
            page_errors: list[str] = []
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            # 1. 创建同一合同的两版审查（v1 高风险 -> v2 修正后风险消减），供 05-report / 08-auth-library / 06-version-diff 验证
            page.goto(f"{base_url}/ui/02-upload/", wait_until="domcontentloaded")
            page.locator("#upload-playbook-apply").wait_for(state="visible", timeout=15000)

            cookies_map = {c["name"]: c["value"] for c in context.cookies()}
            v1_text = (
                "设备采购合同 v1\n"
                "甲方：星河采购有限公司\n乙方：云桥设备科技有限公司\n"
                "合同含税总价：人民币 150000 元，合同期限自2026年12月01日至2027年11月30日。\n"
                "第一条 甲方有权随时单方解除本合同且不承担任何责任。\n"
                "第二条 乙方逾期交付的，每日按合同总金额的 0.5% 支付违约金。\n"
                "第三条 争议提交北京仲裁委员会仲裁。"
            )
            v2_text = (
                "设备采购合同 v2\n"
                "甲方：星河采购有限公司\n乙方：云桥设备科技有限公司\n"
                "合同含税总价：人民币 150000 元，合同期限自2026年12月01日至2027年11月30日。\n"
                "第一条 经双方提前十五日书面协商一致方可解除本合同，已发生费用据实结算。\n"
                "第二条 乙方逾期交付的，每逾期一日按延迟部分价款的 0.3% 支付违约金，累计不超过合同总额 5%。\n"
                "第三条 争议提交北京仲裁委员会仲裁。"
            )
            with httpx.Client(base_url=base_url, cookies=cookies_map, timeout=20.0) as hc:
                r1_res = hc.post(
                    "/api/review",
                    files={"file": ("procurement_v1.txt", v1_text.encode("utf-8"), "text/plain")},
                    data={"mode": "rule_based", "scenario": "采购", "stance": "party_a", "rag_calibrate": "true"},
                )
                assert r1_res.status_code == 200
                v1_id = r1_res.json()["review_id"]

                contracts = hc.get("/api/contracts").json()["items"]
                cid = contracts[0]["id"]

                r2_res = hc.post(
                    "/api/review",
                    files={"file": ("procurement_v2.txt", v2_text.encode("utf-8"), "text/plain")},
                    data={"mode": "rule_based", "contract_id": cid, "scenario": "采购", "stance": "party_a", "rag_calibrate": "true"},
                )
                assert r2_res.status_code == 200
                v2_id = r2_res.json()["review_id"]

                # 确保至少 1 条履约事项用于测试全库三表 ZIP 与单合同归档 ZIP
                hc.post(
                    "/api/obligations",
                    json={"contract_id": cid, "description": "货到验收后15日付款（W87）", "due_date": "2026-12-20", "source_note": "第2条"},
                ).raise_for_status()

                # 验证单合同归档 ZIP
                arch_res = hc.get(f"/api/review/{v1_id}/archive.zip")
                assert arch_res.status_code == 200 and arch_res.content[:2] == b"PK"
                with zipfile.ZipFile(BytesIO(arch_res.content)) as zf:
                    arch_names = set(zf.namelist())

                # 验证全库三表风控汇总包 ZIP
                bundle_res = hc.get("/api/library/risk-bundle.zip")
                assert bundle_res.status_code == 200 and bundle_res.content[:2] == b"PK"
                with zipfile.ZipFile(BytesIO(bundle_res.content)) as zf:
                    bundle_names = set(zf.namelist())

            report["checks"]["archive_and_bundle_zips"] = {
                "passed": (
                    {"01-带批注审查稿.docx", "02-一键修订二稿.docx", "03-离线合规报告.html", "05-人工复核清单.html", "07-合同履约提醒.ics"}.issubset(arch_names)
                    and {"01-合同核心商业要素台账.csv", "02-全库命中红线风险明细.csv", "03-合同履约提醒台账.csv", "04-合同履约日历.ics"}.issubset(bundle_names)
                ),
                "archive_files": sorted(arch_names),
                "bundle_files": sorted(bundle_names),
            }

            # 2. 02-upload 一键套用「采购买方风控策略」+ 截图
            page.locator("#upload-playbook-apply").click()
            page.locator("#upload-playbook-status").get_by_text("已套用策略包").wait_for(state="visible", timeout=10000)
            pb_status_txt = page.locator("#upload-playbook-status").inner_text()
            rag_checked = page.locator("#workspace-rag-calibrate input[type='checkbox']").is_checked()
            shot_pb = EVIDENCE_DIR / "w87_upload_playbook.png"
            page.screenshot(path=str(shot_pb), full_page=False)
            report["screenshots"]["upload_playbook"] = str(shot_pb.relative_to(ROOT)).replace("\\", "/")
            report["checks"]["upload_playbook"] = {
                "passed": ("已套用策略包" in pb_status_txt and rag_checked is True),
                "rag_checked": rag_checked,
            }

            # 3. 08-auth-library 多版本风险演变可视化 + 截图
            page.goto(f"{base_url}/ui/08-auth-library/", wait_until="domcontentloaded")
            page.locator("#evolution-timeline-html .od-evo-card").first.wait_for(state="visible", timeout=15000)
            evo_text = page.locator("#evolution-timeline-html").inner_text()
            has_svg = page.locator("#evolution-timeline-html svg polyline").count() > 0
            page.locator("#library-evolution-section").scroll_into_view_if_needed()
            shot_evo = EVIDENCE_DIR / "w87_library_evolution.png"
            page.screenshot(path=str(shot_evo), full_page=False)
            report["screenshots"]["library_evolution"] = str(shot_evo.relative_to(ROOT)).replace("\\", "/")
            report["checks"]["library_evolution"] = {
                "passed": (has_svg and "已化解红线" in evo_text and "v2" in evo_text),
                "has_svg": has_svg,
            }

            # 4. 06-version-diff 变更条款一键收藏入标准条款库
            page.goto(f"{base_url}/ui/06-version-diff/?left_id={v1_id}&right_id={v2_id}", wait_until="domcontentloaded")
            page.locator("#diff-compare").click()
            page.locator("#diff-clause-qa-link a").wait_for(state="visible", timeout=15000)
            page.locator("#diff-clause-save-lib").click()
            page.locator("#diff-clause-status").get_by_text("已将右侧新版条款").wait_for(state="visible", timeout=10000)
            diff_ok = "已将右侧新版条款" in page.locator("#diff-clause-status").inner_text()
            report["checks"]["diff_clause_to_library"] = {"passed": diff_ok}

            # 5. 全 9 页零报错巡检（重点检查 05-report 无 Error Toast / 无 queue busy）
            page_urls = [
                ("01-dashboard", f"{base_url}/ui/01-dashboard/"),
                ("02-upload", f"{base_url}/ui/02-upload/"),
                ("03-review", f"{base_url}/ui/03-review/?review_id={v1_id}"),
                ("04-collaboration", f"{base_url}/ui/04-collaboration/?review_id={v1_id}"),
                ("05-report", f"{base_url}/ui/05-report/?review_id={v1_id}"),
                ("06-version-diff", f"{base_url}/ui/06-version-diff/?left_id={v1_id}&right_id={v2_id}"),
                ("07-analytics", f"{base_url}/ui/07-analytics/"),
                ("08-auth-library", f"{base_url}/ui/08-auth-library/"),
                ("09-obligation", f"{base_url}/ui/09-obligation/"),
            ]
            sweep_results = {}
            for name, url in page_urls:
                c_before = len(console_errors)
                p_before = len(page_errors)
                page.goto(url, wait_until="domcontentloaded")
                page.wait_for_timeout(2200)
                body_text = page.locator("body").inner_text()
                busy_hit = "This application is currently busy" in body_text
                error_toasts = page.locator(".toast-wrap .error, .toast-body.error").count()
                new_console = console_errors[c_before:]
                new_page_err = page_errors[p_before:]
                sweep_results[name] = {
                    "busy_hit": busy_hit,
                    "error_toasts": error_toasts,
                    "console_errors": len(new_console),
                    "page_errors": len(new_page_err),
                    "passed": (not busy_hit and error_toasts == 0 and len(new_console) == 0 and len(new_page_err) == 0),
                }
                if name == "05-report":
                    shot_rep = EVIDENCE_DIR / "w87_report_clean.png"
                    page.screenshot(path=str(shot_rep), full_page=False)
                    report["screenshots"]["report_clean"] = str(shot_rep.relative_to(ROOT)).replace("\\", "/")

            report["page_errors"] = sweep_results
            report["checks"]["nine_pages_zero_error"] = {
                "passed": all(v["passed"] for v in sweep_results.values()),
            }

            browser.close()

        report["all_passed"] = all(v.get("passed") is True for v in report["checks"].values())
        out_path = EVIDENCE_DIR / "live_acceptance.json"
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["all_passed"] else 1
    finally:
        server.should_exit = True
        srv_thread.join(timeout=8)
        db.dispose()
        shutil.rmtree(work_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
