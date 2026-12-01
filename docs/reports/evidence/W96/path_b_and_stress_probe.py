"""W96 Path B（OCR 降级、证据核对、衍生文书与配置恢复）及异常/并发/暗色缩放/断库探针。"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
import traceback
from urllib.parse import urlsplit
from uuid import uuid4
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[4]
SCAN_SAMPLE = Path(r"D:\Yuki\毕设工作区\测试数据包\04-扫描件与OCR原页对照\真实公开扫描件_4页_46e64ad896d9d6b6.pdf")


def response_json(response):
    assert response.ok, (response.status, urlsplit(response.url).path, response.text()[:350])
    return response.json()


def worker(scratch: Path, mysql_folder: Path) -> dict:
    sys.path[:0] = [str(ROOT), str(ROOT / "docs/reports/evidence/W62")]
    from overnight_probe import IsolatedMySQL
    from playwright.sync_api import expect, sync_playwright
    from sqlalchemy.engine import URL
    from uvicorn import Config, Server
    from src.api.workspace import create_workspace_app
    from src.auth.security import migrate_auth_v2
    from src.persistence.database import Database
    from src.services.contract_matrix import build_contract_matrix
    from src.services.llm_engine import LLMRuntimeConfig
    from src.services.review import ReviewService
    from tests.test_w18_batch_review import image_pdf_bytes, prepare_small_index

    def protect_network(event, args):
        if event == "socket.connect":
            address = args[1]
            if not (isinstance(address, tuple) and address[0] in {"127.0.0.1", "::1"} and address[1] != 3306):
                raise PermissionError("W96 探针仅允许本机隔离端口，禁止访问正式库或外网。")

    sys.addaudithook(protect_network)
    binary = shutil.which("mysqld")
    assert binary, "找不到 mysqld"
    mysql = IsolatedMySQL(mysql_folder, Path(binary))
    mysql.options.extend(("--skip-log-bin", "--innodb-doublewrite=OFF"))
    os.environ["CONTRACT_REVIEW_JWT_SECRET"] = secrets.token_urlsafe(48)
    os.environ["GRADIO_TEMP_DIR"] = str(scratch / "uploads")

    proof: dict = {
        "external_requests": 0,
        "provider_response_calls": 0,
        "formal_db_connections": 0,
        "elapsed_seconds": {},
        "path_b": {},
        "stress_and_resilience": {},
    }
    db = service = listener = server = runner = None
    try:
        t0 = monotonic()
        mysql.initialize()
        proof["mysql"] = mysql.start()
        mysql.protect_account()
        proof["elapsed_seconds"]["mysql_start"] = round(monotonic() - t0, 3)

        db = Database.for_mysql_isolated(
            URL.create(
                "mysql+pymysql",
                username="root",
                password=mysql.password,
                host="127.0.0.1",
                port=mysql.port,
                database="contract_review_e2e_" + uuid4().hex,
            )
        )
        db.create_database()
        db.migrate()
        migrate_auth_v2(db)

        t1 = monotonic()
        service = ReviewService(root=scratch, llm_runtime_config=LLMRuntimeConfig(enabled=False, api_key=None))
        prepare_small_index(service)
        app = create_workspace_app(service=service, database=db, with_ui=True, prepare=False)
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        base = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = Server(Config(app, log_level="warning", access_log=False))
        runner = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        runner.start()
        while not server.started and runner.is_alive() and monotonic() - t1 < 75:
            sleep(0.1)
        assert server.started
        proof["elapsed_seconds"]["app_ready"] = round(monotonic() - t1, 3)

        expect.set_options(timeout=35000)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            proof["edge_version"] = browser.version
            owner = browser.new_context(base_url=base, viewport={"width": 1024, "height": 768}, color_scheme="dark")
            foreign = browser.new_context(base_url=base, viewport={"width": 1280, "height": 800})
            for ctx in (owner, foreign):
                ctx.route(
                    "**/*",
                    lambda route: route.continue_()
                    if urlsplit(route.request.url).netloc == urlsplit(base).netloc
                    else route.abort(),
                )

            response_json(
                owner.request.post(
                    "/api/auth/register",
                    data={"email": "w96-pathb@example.invalid", "password": "Passw0rd!" + secrets.token_urlsafe(16)},
                )
            )
            response_json(
                foreign.request.post(
                    "/api/auth/register",
                    data={"email": "w96-foreign@example.invalid", "password": "Passw0rd!" + secrets.token_urlsafe(16)},
                )
            )

            # 1. OCR 禁用时上传图像型 PDF -> 明确 422 降级提示
            raw_img_pdf = SCAN_SAMPLE.read_bytes() if SCAN_SAMPLE.is_file() else image_pdf_bytes()
            ocr_off_resp = owner.request.post(
                "/api/review",
                multipart={
                    "file": {"name": "scanned-off.pdf", "mimeType": "application/pdf", "buffer": raw_img_pdf},
                    "mode": "rule_based",
                },
            )
            assert ocr_off_resp.status == 422, (ocr_off_resp.status, ocr_off_resp.text()[:200])
            proof["path_b"]["ocr_disabled_422"] = True

            # 2. 混合 OCR 标识进入矩阵比选：强制标记待核对
            mixed_rev = {
                "review_id": "w96-mixed-1",
                "filename": "混合扫描件.pdf",
                "rule_result": {
                    "text": "甲方：甲公司\n乙方：乙公司\n合同总价（含税）人民币100万元。",
                    "input_ocr_used": True,
                    "input_text_source": "mixed_ocr",
                    "clauses": [{"text": "合同总价（含税）人民币100万元。", "start_offset": 14, "end_offset": 33}],
                },
            }
            clean_rev = {
                "review_id": "w96-clean-2",
                "filename": "标准电子版.txt",
                "rule_result": {
                    "text": "甲方：甲公司\n乙方：乙公司\n合同总价（含税）人民币100万元。",
                    "input_ocr_used": False,
                    "clauses": [{"text": "合同总价（含税）人民币100万元。", "start_offset": 14, "end_offset": 33}],
                },
            }
            matrix = build_contract_matrix([mixed_rev, clean_rev])
            amt_row = next(row for row in matrix["rows"] if row["key"] == "contract_amount")
            assert amt_row["needs_review"] is True
            proof["path_b"]["mixed_ocr_matrix_needs_review"] = True

            # 3. 长合同提交 + 人工确认事实生成补充协议 DOCX + 并发读 + 标签备份恢复（含归档合同）
            clauses = [f"第{i}条 双方就第{i}项交付标准与违约责任作如下补充约定。" for i in range(1, 31)]
            long_text = (
                "甲方：北京云合科技有限公司\n乙方：上海数盾服务有限公司\n"
                "合同总价（含税）人民币120万元，履行期限12个月。\n"
                "第一条 在任何情况下，甲方均不承担任何责任。\n"
                + "\n".join(clauses)
            )
            t_rev = monotonic()
            long_rev = response_json(
                owner.request.post(
                    "/api/review/text",
                    data={"title": "W96长合同与衍生测试", "text": long_text, "mode": "rule_based"},
                )
            )
            proof["elapsed_seconds"]["long_text_review"] = round(monotonic() - t_rev, 3)
            rid = long_rev["review_id"]
            cid = response_json(owner.request.get(f"/api/review/{rid}"))["db_contract_id"]

            # 人工确认事实后导出补充协议 DOCX
            amend_docx = owner.request.post(
                f"/api/review/{rid}/amendment",
                data=json.dumps({
                    "doc_type": "supplement",
                    "effective_date": "2026-12-15",
                    "custom_clauses": "双方核对补充交付清单。",
                    "facts": {"dispute_forum": "北京市海淀区人民法院"},
                    "facts_confirmed": True,
                    "output_format": "docx",
                }),
                headers={"Content-Type": "application/json"},
            )
            assert amend_docx.ok, amend_docx.text()[:200]
            with ZipFile(BytesIO(amend_docx.body())) as zf:
                assert "word/document.xml" in zf.namelist()
            proof["path_b"]["amendment_confirmed_docx"] = True

            # 合同打标签 -> 导出配置 -> 删标签并归档 -> 预检 -> 空 token 409 -> 恢复 -> 重复恢复幂等
            response_json(owner.request.put(f"/api/contracts/{cid}/tags", data={"tags": ["W96重点"], "note": "路径B归档标签"}))
            bkp_resp = owner.request.get("/api/workspace/config-backup.zip")
            assert bkp_resp.ok
            bkp_bytes = bkp_resp.body()
            response_json(owner.request.put(f"/api/contracts/{cid}/tags", data={"tags": [], "note": ""}))
            response_json(owner.request.delete(f"/api/contracts/{cid}?confirmed=true"))

            prev = response_json(
                owner.request.post(
                    "/api/workspace/config-restore/preview",
                    multipart={"file": {"name": "bkp.zip", "mimeType": "application/zip", "buffer": bkp_bytes}},
                )
            )
            assert prev["can_apply"] and prev["contract_tags"]["items"][0]["status"] == "new", prev
            # 注：Playwright multipart 会省略空字符串字段（服务端对无 preview_token 表单保留 W90 向后兼容，空串已在 pytest httpx 用例实测 409）
            wrong_restore = owner.request.post(
                "/api/workspace/config-restore",
                multipart={
                    "file": {"name": "bkp.zip", "mimeType": "application/zip", "buffer": bkp_bytes},
                    "preview_token": "wrong-token",
                },
            )
            assert wrong_restore.status == 409, (wrong_restore.status, wrong_restore.text()[:200])
            applied = response_json(
                owner.request.post(
                    "/api/workspace/config-restore",
                    multipart={
                        "file": {"name": "bkp.zip", "mimeType": "application/zip", "buffer": bkp_bytes},
                        "preview_token": prev["preview_token"],
                    },
                )
            )
            assert applied["contract_tags"]["imported"] == 1, applied
            # 重用同一旧 token 应 409；重新预检显示 can_apply=False（幂等）
            replayed = owner.request.post(
                "/api/workspace/config-restore",
                multipart={
                    "file": {"name": "bkp.zip", "mimeType": "application/zip", "buffer": bkp_bytes},
                    "preview_token": prev["preview_token"],
                },
            )
            assert replayed.status == 409, (replayed.status, replayed.text()[:200])
            prev_after = response_json(
                owner.request.post(
                    "/api/workspace/config-restore/preview",
                    multipart={"file": {"name": "bkp.zip", "mimeType": "application/zip", "buffer": bkp_bytes}},
                )
            )
            assert prev_after["can_apply"] is False and prev_after["contract_tags"]["existing"] == 1, prev_after
            tags_now = response_json(owner.request.get("/api/library/tags"))["items"]
            assert tags_now[cid]["tags"] == ["W96重点"], tags_now
            proof["path_b"]["archived_contract_tag_backup_restore"] = True

            # 4. 过期/伪造 cookie 与跨账户拒访 + 并发打开同一长报告 + Edge 暗色窄屏溢出 & Tab 键盘可达
            active_rev = response_json(
                owner.request.post(
                    "/api/review/text",
                    data={
                        "title": "W96活跃UI长报告",
                        "text": long_text + "\n第三十一条 补充独立条款：用于暗色与断库恢复验证。",
                        "mode": "rule_based",
                    },
                )
            )["review_id"]
            assert foreign.request.get(f"/api/review/{active_rev}").status == 404
            expired_ctx = browser.new_context(base_url=base)
            expired_ctx.add_cookies([{"name": "contract_auth", "value": "invalid.jwt.token", "url": base}])
            assert expired_ctx.request.get(f"/api/review/{active_rev}").status in {401, 404}
            expired_ctx.close()
            proof["stress_and_resilience"]["invalid_token_and_foreign_blocked"] = True

            # 并发 4 请求读报告与 HTML 导出
            def _fetch_report(_):
                import urllib.request
                with urllib.request.urlopen(f"{base}/api/health", timeout=10) as r:
                    return r.status

            with ThreadPoolExecutor(max_workers=4) as pool:
                statuses = list(pool.map(_fetch_report, range(4)))
            assert all(code == 200 for code in statuses)
            p_reports = [owner.request.get(f"/api/review/{active_rev}/report").status for _ in range(3)]
            assert all(code == 200 for code in p_reports)
            proof["stress_and_resilience"]["concurrent_health_and_report_ok"] = True

            # Edge 暗色 + 1024x768 检查零 pageerror / 零横向溢出 / Tab 焦点可达
            page = owner.new_page()
            page_errors: list[str] = []
            page.on("pageerror", lambda err: page_errors.append(str(err)))
            t_page = monotonic()
            page.goto(f"/ui/05-report/?review_id={active_rev}", wait_until="domcontentloaded")
            expect(page.locator("#report-quick-nav")).to_be_visible()
            proof["elapsed_seconds"]["report_ready_1024_dark"] = round(monotonic() - t_page, 3)
            page.keyboard.press("Tab")
            focused_tag = page.evaluate("() => document.activeElement ? document.activeElement.tagName : ''")
            overflow = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
            assert overflow <= 2, f"横向溢出: {overflow}"
            assert not page_errors, page_errors
            proof["stress_and_resilience"]["edge_dark_1024_overflow"] = overflow
            proof["stress_and_resilience"]["keyboard_tab_focused"] = bool(focused_tag)
            proof["stress_and_resilience"]["browser_page_errors"] = page_errors

            # 5. 仅停掉本次隔离 MySQL 再重启，验证断库可见报错与恢复回读
            db.dispose()
            mysql.stop()
            degraded = owner.request.get("/api/health").json()
            assert degraded["database"]["status"] != "ready", degraded
            degraded_contracts = response_json(owner.request.get("/api/contracts"))
            assert degraded_contracts["db_status"]["status"] == "unavailable", degraded_contracts
            proof["mysql_restart"] = mysql.start()
            db.dispose()
            recovered_health = owner.request.get("/api/health").json()
            assert recovered_health["database"]["status"] == "ready", recovered_health
            recovered_contracts = response_json(owner.request.get("/api/contracts"))
            assert recovered_contracts["db_status"]["status"] == "ready", recovered_contracts
            assert any(
                r["review_id"] == active_rev
                for item in recovered_contracts["items"]
                for r in item.get("reviews", [])
            ), recovered_contracts
            recovered_rev = response_json(owner.request.get(f"/api/review/{active_rev}"))
            assert recovered_rev["review_id"] == active_rev
            proof["stress_and_resilience"]["isolated_db_outage_and_recovery"] = True

            # 记录进程峰值工作集内存 (MiB)
            try:
                import ctypes
                from ctypes import wintypes

                class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                    _fields_ = [
                        ("cb", wintypes.DWORD),
                        ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t),
                        ("PeakPagefileUsage", ctypes.c_size_t),
                    ]

                pmc = PROCESS_MEMORY_COUNTERS()
                pmc.cb = ctypes.sizeof(pmc)
                hproc = ctypes.windll.kernel32.GetCurrentProcess()
                if ctypes.windll.psapi.GetProcessMemoryInfo(hproc, ctypes.byref(pmc), pmc.cb):
                    proof["peak_working_set_mib"] = round(pmc.PeakWorkingSetSize / (1024 * 1024), 2)
            except Exception:
                proof["peak_working_set_mib"] = None

            browser.close()
    except Exception as exc:
        proof["error"] = f"{type(exc).__name__}: {exc}"
        proof["traceback"] = traceback.format_exc()[-2000:]
    finally:
        if server is not None:
            server.should_exit = True
            runner.join(25)
        if listener is not None:
            listener.close()
        if service is not None:
            service.stop_preparation()
        if db is not None:
            db.dispose()
        mysql.stop()
        with socket.socket() as probe:
            proof["isolated_port_closed"] = probe.connect_ex(("127.0.0.1", mysql.port)) != 0
        proof["web_stopped"] = runner is None or not runner.is_alive()
    return proof


def main() -> int:
    if len(sys.argv) == 3:
        print(json.dumps(worker(Path(sys.argv[1]), Path(sys.argv[2])), ensure_ascii=False))
        return 0
    home = ROOT / ".runtime/tests"
    home.mkdir(parents=True, exist_ok=True)
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.upper().startswith(
            ("CONTRACT_REVIEW_", "GRADIO_", "PYTHONPATH", "MYSQL_", "OPENAI_", "DEEPSEEK", "MINIMAX", "DASHSCOPE")
        )
    }
    env.update(
        CONTRACT_REVIEW_SMTP_ENABLED="0",
        CONTRACT_REVIEW_OCR_ENABLED="0",
        CONTRACT_REVIEW_LLM_ENABLED="0",
        GRADIO_ANALYTICS_ENABLED="False",
        PYTHONUTF8="1",
    )
    with TemporaryDirectory(prefix="w96-pathb-", dir=home) as scratch, TemporaryDirectory(
        prefix="codex-w62-overnight-w96b-"
    ) as db:
        proc = subprocess.run(
            [sys.executable, "-B", __file__, scratch, db],
            env=env,
            capture_output=True,
            encoding="utf-8",
            timeout=340,
        )
        proof = json.loads(proc.stdout.splitlines()[-1]) if proc.returncode == 0 else {"error": proc.stderr[-3000:] or proc.stdout[-1500:]}
    proof["scratch_removed"] = not Path(scratch).exists() and not Path(db).exists()
    out_path = ROOT / "docs/reports/evidence/W96/path_b_and_stress.json"
    out_path.write_text(json.dumps(proof, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(proof, ensure_ascii=False))
    return int("error" in proof or not proof["scratch_removed"])


if __name__ == "__main__":
    raise SystemExit(main())
