"""W86 真实浏览器端到端验收脚本（严格隔离数据库与存储，零正式库写入）。"""
from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen
import zipfile

from docx import Document
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE_DIR = ROOT / "docs" / "reports" / "evidence" / "W86"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.w79_full_system_acceptance import _seed_laws  # noqa: E402


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _make_docx_bytes(paragraphs: list[str]) -> bytes:
    from io import BytesIO

    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _wait_ready(url: str, timeout: float = 45.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urlopen(url + "/api/health", timeout=3.0) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.6)
    raise RuntimeError("测试服务器未能按时就绪。")


def main() -> int:
    import threading
    import uvicorn
    from src.persistence.database import Database
    from src.runtime import configure_runtime
    from src.services.llm_engine import LLMRuntimeConfig
    from src.services.review import ReviewService
    from src.api.workspace import create_workspace_app

    configure_runtime()
    os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"
    runtime_parent = ROOT / ".runtime"
    runtime_parent.mkdir(parents=True, exist_ok=True)
    work_dir = Path(tempfile.mkdtemp(prefix="w86-live-", dir=str(runtime_parent)))
    app_root = work_dir / "app"
    (app_root / "data/processed").mkdir(parents=True, exist_ok=True)
    gradio_tmp = app_root / ".runtime/gradio"
    gradio_tmp.mkdir(parents=True, exist_ok=True)
    os.environ["GRADIO_TEMP_DIR"] = str(gradio_tmp)
    _seed_laws(app_root / "data/processed/laws.jsonl", max_records=150)
    db_path = work_dir / "w86_live.sqlite3"
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    os.environ["CONTRACT_REVIEW_JWT_SECRET"] = secrets.token_urlsafe(48)

    db = Database.for_sqlite_fixture(db_path)
    db.migrate()
    service = ReviewService(root=app_root, llm_runtime_config=LLMRuntimeConfig(enabled=False, api_key=None))
    ready = service.prepare_index()
    assert ready.get("status") == "ready", f"index not ready: {ready}"
    app = create_workspace_app(service=service, database=db, with_ui=True, prepare=False)

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    srv_thread = threading.Thread(target=server.run, daemon=True)
    srv_thread.start()

    report = {"base_url": base_url, "checks": {}, "screenshots": {}, "all_passed": False}
    try:
        _wait_ready(base_url, timeout=60.0)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            context = browser.new_context(viewport={"width": 1380, "height": 960}, accept_downloads=True)
            page = context.new_page()

            # 1. 创建一份样本审查，并验证 04-collaboration 可观测性面板 & 05-report 红绿预览 + 条款库
            page.goto(f"{base_url}/ui/02-upload/", wait_until="domcontentloaded")
            page.get_by_text("合同包批量审查").first.click()
            page.locator("#workspace-batch-review [data-batch-stance]").wait_for(state="attached", timeout=15000)

            sample_txt = (
                "甲方：测试买方有限公司\n乙方：测试供方有限公司\n"
                "合同总价款：人民币 200000 元，合同期限自2026年12月01日至2027年11月30日。\n"
                "第1条 甲方有权随时单方解除合同且不承担任何责任。\n"
                "第2条 乙方逾期每日按合同总额的0.5%支付违约金。"
            )
            seed_resp = page.evaluate(
                """async (content) => {
                  const blob = new Blob([content], { type: 'text/plain' });
                  const fd = new FormData();
                  fd.append('file', blob, 'w86-sample-contract.txt');
                  fd.append('mode', 'rule_based');
                  fd.append('stance', 'party_a');
                  fd.append('rag_calibrate', 'true');
                  const r = await fetch('/api/review', { method: 'POST', body: fd, credentials: 'same-origin' });
                  return { ok: r.ok, status: r.status, body: await r.json() };
                }""",
                sample_txt,
            )
            assert seed_resp["ok"], f"seed review failed: {seed_resp}"
            rid = seed_resp["body"]["review_id"]
            report["checks"]["seed_review_rag_policy"] = {
                "passed": seed_resp["body"].get("rag_policy") == "topic_calibrated",
                "rag_policy": seed_resp["body"].get("rag_policy"),
            }

            # 2. 02-upload 批量审查参数对齐 + 导出合同包 ZIP
            batch_check = page.evaluate(
                """async () => {
                  const host = document.querySelector('#workspace-batch-review');
                  const hasStance = Boolean(host && host.querySelector('[data-batch-stance]'));
                  const hasRag = Boolean(host && host.querySelector('[data-batch-rag-calibrate]'));
                  const hasExport = Boolean(host && host.querySelector('[data-batch-export-zip]'));
                  const b1 = new Blob(['甲方：甲公司\\n乙方：乙公司\\n总价：50000元。'], { type: 'text/plain' });
                  // 使用真实接口 /api/review/batch 验证 docx 批量
                  return { hasStance, hasRag, hasExport };
                }"""
            )
            docx_a = _make_docx_bytes(["甲方：买方有限公司\n乙方：供方有限公司\n合同总价：人民币 80000 元。"])
            docx_b = _make_docx_bytes(["双方约定延长交付期限至2026年12月28日。"])
            import httpx
            cookies_map = {c["name"]: c["value"] for c in context.cookies()}
            with httpx.Client(base_url=base_url, cookies=cookies_map, timeout=20.0) as hc:
                b_resp = hc.post(
                    "/api/review/batch",
                    files=[
                        ("files", ("主合同.docx", docx_a, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")),
                        ("files", ("补充协议.docx", docx_b, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")),
                    ],
                    data={"inspect_only": "false", "stance": "party_a", "rag_calibrate": "true"},
                )
                assert b_resp.status_code == 200
                b_data = b_resp.json()
                b_rids = [it["review_id"] for it in b_data["items"] if it["status"] == "ok"]
                z_resp = hc.post(
                    "/api/review/batch/export.zip",
                    json={"review_ids": b_rids, "batch_overview": b_data["overview"]},
                )
                assert z_resp.status_code == 200 and z_resp.content[:2] == b"PK"
                from io import BytesIO
                with zipfile.ZipFile(BytesIO(z_resp.content)) as zf:
                    zip_members = zf.namelist()
            report["checks"]["batch_params_and_zip"] = {
                "passed": (
                    batch_check["hasStance"]
                    and batch_check["hasRag"]
                    and batch_check["hasExport"]
                    and b_data["overview"]["stance"] == "party_a"
                    and b_data["overview"]["rag_policy"] == "topic_calibrated"
                    and "00-合同包审查汇总报告.docx" in zip_members
                ),
                "ui_controls": batch_check,
                "zip_members_count": len(zip_members),
            }

            # 3. 04-collaboration 执行可观测性面板 + 截图
            page.goto(f"{base_url}/ui/04-collaboration/?review_id={rid}", wait_until="domcontentloaded")
            page.locator("#workspace-collaboration-observability .od-obs-waterfall").wait_for(state="visible", timeout=15000)
            obs_text = page.locator("#workspace-collaboration-observability").inner_text()
            collab_shot = EVIDENCE_DIR / "w86_collaboration.png"
            page.locator("#workspace-collaboration-observability").scroll_into_view_if_needed()
            page.screenshot(path=str(collab_shot), full_page=False)
            report["screenshots"]["collaboration"] = str(collab_shot.relative_to(ROOT)).replace("\\", "/")
            report["checks"]["collaboration_observability"] = {
                "passed": ("执行可观测性与护栏拦截明细" in obs_text and "主题校准重排" in obs_text and "分阶段执行耗时瀑布图" in obs_text),
            }

            # 4. 05-report 红绿预览手风琴 + 标准条款库预设加载与插入补全定稿 + 截图
            page.goto(f"{base_url}/ui/05-report/?review_id={rid}&tab=drafting", wait_until="domcontentloaded")
            page.locator("#clause-library-section").wait_for(state="visible", timeout=15000)
            page.locator("#clause-lib-preset-btn").click()
            page.locator("#clause-lib-list .od-clause-lib-card").first.wait_for(state="visible", timeout=10000)
            page.locator("#clause-lib-insert-btn").click()
            page.wait_for_timeout(1200)
            draft_text = page.locator("#draft-result").inner_text()
            redline_acc_visible = page.locator("#report-redline-accordion").is_visible()
            page.locator("#clause-library-section").scroll_into_view_if_needed()
            rep_shot = EVIDENCE_DIR / "w86_report_redline.png"
            page.screenshot(path=str(rep_shot), full_page=False)
            report["screenshots"]["report_clause_library"] = str(rep_shot.relative_to(ROOT)).replace("\\", "/")
            report["checks"]["report_redline_and_clause_library"] = {
                "passed": (redline_acc_visible and "赔偿责任上限" in draft_text),
                "redline_accordion_visible": redline_acc_visible,
            }

            # 5. 09-obligation 录入 2 条真实履约事项 -> 验证时间轴 -> .ics 导出 -> 批量完成 + 截图
            with httpx.Client(base_url=base_url, cookies=cookies_map, timeout=15.0) as hc:
                contracts = hc.get("/api/contracts").json()["items"]
                target_cid = contracts[0]["id"]
                ob1 = hc.post("/api/obligations", json={
                    "contract_id": target_cid,
                    "description": "第一期验收付款节点（W86验收）",
                    "due_date": "2026-12-12",
                    "source_note": "合同第3条人工录入验收",
                }).json()
                ob2 = hc.post("/api/obligations", json={
                    "contract_id": target_cid,
                    "description": "年度续约书面通知截止（W86验收）",
                    "due_date": "2027-01-25",
                    "source_note": "合同第6条人工录入验收",
                }).json()
                ics_res = hc.get("/api/obligations/calendar.ics")
                ics_ok = (ics_res.status_code == 200 and b"BEGIN:VCALENDAR" in ics_res.content and ob1["id"].encode() in ics_res.content)
                batch_ob_res = hc.post("/api/obligations/batch", json={
                    "obligation_ids": [ob2["id"]],
                    "action": "shift_days",
                    "shift_days": 5,
                    "source_note": "W86验收顺延测试",
                })
                shift_ok = (batch_ob_res.status_code == 200 and batch_ob_res.json()["updated"][0]["due_date"] == "2027-01-30")

            page.goto(f"{base_url}/ui/09-obligation/", wait_until="domcontentloaded")
            page.locator("#obligation-timeline .od-timeline-bucket").first.wait_for(state="visible", timeout=15000)
            tl_text = page.locator("#obligation-timeline").inner_text()
            ics_href_visible = page.locator("#obligation-ics-link a").is_visible()
            page.locator("#obligation-timeline").scroll_into_view_if_needed()
            ob_shot = EVIDENCE_DIR / "w86_obligation_timeline.png"
            page.screenshot(path=str(ob_shot), full_page=False)
            report["screenshots"]["obligation_timeline"] = str(ob_shot.relative_to(ROOT)).replace("\\", "/")
            report["checks"]["obligation_ics_timeline_batch"] = {
                "passed": (ics_ok and shift_ok and ics_href_visible and "第一期验收付款节点" in tl_text and "2027-01-30" in tl_text),
                "ics_ok": ics_ok,
                "shift_ok": shift_ok,
                "ics_button_visible": ics_href_visible,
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
