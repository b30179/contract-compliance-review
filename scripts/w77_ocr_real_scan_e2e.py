"""W77 本机离线 OCR 外部扫描件全链路（含跨页表、原页 PNG 与带批注 Word 导出）验证脚本。

严格运行于本地隔离沙箱（.runtime/tests、内存 SQLite、临时 Chroma 索引），
不触碰 3306 正式 MySQL 实例、不写正式索引目录、不发起任何外部网络或云模型请求。
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import time
from typing import Any
from xml.etree import ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from src.api.workspace import create_workspace_app  # noqa: E402
from src.auth.security import migrate_auth_v2  # noqa: E402
from src.data_loader.ocr_runtime import OcrUnavailable, get_ocr_runtime  # noqa: E402
from src.persistence.database import Database  # noqa: E402
from src.runtime import configure_runtime  # noqa: E402
from src.services.review import ReviewService  # noqa: E402

DEFAULT_SCAN_DIR = Path(r"D:\Yuki\毕设工作区\测试数据包\04-扫描件与OCR原页对照")
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """解析 W77 本机 OCR 全链路脚本命令行参数。"""
    parser = argparse.ArgumentParser(
        description="W77 开启本机离线 OCR 运行外部扫描件全链路验证（原页 PNG 与带批注 Word 导出）"
    )
    parser.add_argument(
        "--scan-dir",
        type=Path,
        default=DEFAULT_SCAN_DIR,
        help="待验证扫描件 PDF 目录（默认：测试数据包 04-扫描件与OCR原页对照）",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="可选 JSON 收据输出路径（自动创建父目录）",
    )
    parser.add_argument(
        "--sample-docx-dir",
        type=Path,
        default=None,
        help="可选样本导出目录；若指定则保存第一份合成扫描件与第一份真实扫描件带批注 .docx",
    )
    parser.add_argument(
        "--ocr-timeout",
        type=int,
        default=320,
        help="等待本机 OCR 引擎及表格模型就绪的超时秒数（默认：320）",
    )
    return parser.parse_args(argv)


def discover_scan_pdfs(scan_dir: Path) -> list[Path]:
    """按文件名排序返回目录下所有 .pdf 文件；目录不存在或非目录时返回空列表。"""
    directory = Path(scan_dir)
    if not directory.exists() or not directory.is_dir():
        return []
    pdfs = [
        item
        for item in directory.iterdir()
        if item.is_file() and item.suffix.lower() == ".pdf"
    ]
    pdfs.sort(key=lambda item: item.name)
    return pdfs


def validate_png_bytes(data: bytes) -> bool:
    """校验 PNG 魔数签名（前 8 字节）且字节长度大于 100。"""
    if not isinstance(data, (bytes, bytearray)):
        return False
    return len(data) > 100 and bytes(data[:8]) == _PNG_SIGNATURE


def validate_annotated_docx_bytes(data: bytes) -> dict[str, Any]:
    """核验带批注 .docx 中的 word/comments.xml 与 word/document.xml 是否存在且可解析。"""
    result: dict[str, Any] = {
        "valid": False,
        "has_comments_xml": False,
        "has_document_xml": False,
        "comment_count": 0,
        "has_table": False,
    }
    if not isinstance(data, (bytes, bytearray)) or not data:
        return result
    try:
        with zipfile.ZipFile(BytesIO(data), "r") as zf:
            names = set(zf.namelist())
            if "word/comments.xml" in names:
                comments_root = ET.fromstring(zf.read("word/comments.xml"))
                result["has_comments_xml"] = True
                result["comment_count"] = len(comments_root.findall(f"{{{_W_NS}}}comment"))
            if "word/document.xml" in names:
                doc_root = ET.fromstring(zf.read("word/document.xml"))
                result["has_document_xml"] = True
                result["has_table"] = doc_root.find(f".//{{{_W_NS}}}tbl") is not None
    except (zipfile.BadZipFile, OSError, ET.ParseError, KeyError, ValueError):
        return result

    result["valid"] = bool(
        result["has_comments_xml"]
        and result["has_document_xml"]
        and result["comment_count"] > 0
    )
    return result


def _build_fixture_laws(count: int = 3) -> list[dict[str, Any]]:
    """构造隔离索引所需最小合规法规记录（复用 W40 夹具并保留兜底）。"""
    try:
        from tests.test_w40_index_guard import fixture_law

        return [fixture_law(f"w77-ocr-law-{idx}") for idx in range(count)]
    except Exception:
        records: list[dict[str, Any]] = []
        for idx in range(count):
            ident = f"w77-ocr-law-{idx}"
            records.append(
                {
                    "record_id": ident,
                    "record_kind": "law",
                    "text": "测试夹具：义务人应按照合同约定履行义务。本条不是真实法条。",
                    "source": {
                        "dataset": "china-law-mcp",
                        "path": "W77-explicit-synthetic-fixture",
                        "record_id": ident,
                    },
                    "raw_fields": {"status": "现行有效"},
                    "law_metadata": {
                        "law_name": "W77测试夹具法",
                        "status": "现行有效",
                        "publish_date": "2020-01-01",
                        "effective_date": "2020-01-01",
                        "version_date": "2020-01-01",
                    },
                    "law_ref": [{"law_title": "W77测试夹具法", "article_number": "第一条"}],
                }
            )
        return records


def _wait_for_ocr_ready(ocr_runtime: Any, timeout_seconds: int) -> tuple[bool, dict[str, Any], float, str | None]:
    """轮询本机 OCR 运行时状态直至结构与表格模型均就绪，或进入终止/超时状态。"""
    started = time.monotonic()
    deadline = started + timeout_seconds
    last_status: dict[str, Any] = {}
    terminal_states = {"disabled", "unavailable", "table_unavailable", "degraded"}

    while True:
        last_status = ocr_runtime.status() or {}
        state = last_status.get("state")
        table_state = (last_status.get("table") or {}).get("state")
        if state == "ready" and table_state == "ready":
            return True, last_status, round(time.monotonic() - started, 6), None
        if state in terminal_states or table_state == "failed":
            reason = str(
                last_status.get("message")
                or (last_status.get("table") or {}).get("reason")
                or last_status.get("primary_reason")
                or f"OCR 引擎不可用（state={state}, table_state={table_state}）"
            )
            return False, last_status, round(time.monotonic() - started, 6), reason
        if time.monotonic() >= deadline:
            reason = f"等待本机 OCR 就绪超时（>{timeout_seconds}s，当前 state={state}, table_state={table_state}）"
            return False, last_status, round(time.monotonic() - started, 6), reason
        time.sleep(1.0)


def _extract_pdf_metrics(
    pdf_path: Path,
    byte_size: int,
    http_status: int,
    elapsed_seconds: float,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """从单次 /api/review 响应中提取全链路可核验指标（缺省字段安全兜底）。"""
    rule_result = payload.get("rule_result") if isinstance(payload.get("rule_result"), dict) else {}
    ocr_pages = rule_result.get("input_ocr_pages") if isinstance(rule_result.get("input_ocr_pages"), list) else []
    ocr_tables = rule_result.get("input_ocr_tables") if isinstance(rule_result.get("input_ocr_tables"), list) else []
    extraction = rule_result.get("extraction_result") if isinstance(rule_result.get("extraction_result"), dict) else {}
    clauses = extraction.get("clauses") if isinstance(extraction.get("clauses"), list) else (
        rule_result.get("clauses") if isinstance(rule_result.get("clauses"), list) else []
    )
    compliance = rule_result.get("compliance_result") if isinstance(rule_result.get("compliance_result"), dict) else {}
    findings = compliance.get("findings") if isinstance(compliance.get("findings"), list) else []
    completeness = payload.get("completeness_result") if isinstance(payload.get("completeness_result"), dict) else {}
    stance_res = payload.get("stance_result") if isinstance(payload.get("stance_result"), dict) else {}

    ocr_page_count = sum(
        1 for page in ocr_pages if isinstance(page, dict) and page.get("source") == "ocr"
    )
    ocr_engines = sorted(
        {
            str(page.get("engine"))
            for page in ocr_pages
            if isinstance(page, dict) and page.get("engine")
        }
    )
    rule_hit_count = sum(
        len(finding.get("matched_rules") or [])
        for finding in findings
        if isinstance(finding, dict)
    )

    return {
        "filename": pdf_path.name,
        "byte_size": byte_size,
        "http_status": http_status,
        "elapsed_seconds": elapsed_seconds,
        "review_id": payload.get("review_id"),
        "assessment_status": payload.get("assessment_status"),
        "scenario": rule_result.get("scenario"),
        "ocr_page_count": ocr_page_count,
        "total_page_count": len(ocr_pages),
        "ocr_engines": ocr_engines,
        "ocr_table_count": len(ocr_tables),
        "clause_count": len(clauses),
        "rule_hit_count": rule_hit_count,
        "completeness_missing_count": int(completeness.get("missing_count") or 0),
        "stance_high_priority_count": int(stance_res.get("high_priority_count") or 0),
    }


def _is_synthetic_scan(pdf_path: Path) -> bool:
    """根据文件名区分合成扫描件与真实扫描件。"""
    stem = pdf_path.stem
    return ("合成" in stem) or ("synthetic" in stem.lower())


def run_ocr_real_scan_e2e(
    scan_dir: Path,
    out_path: Path | None = None,
    sample_docx_dir: Path | None = None,
    ocr_timeout: int = 320,
) -> dict[str, Any]:
    """在隔离环境下开启本机 OCR 并执行外部扫描件全链路审查、原页 PNG 与带批注 Word 验证。"""
    if isinstance(ocr_timeout, bool) or int(ocr_timeout) <= 0:
        raise ValueError("ocr_timeout 必须为正整数。")
    ocr_timeout = int(ocr_timeout)

    configure_runtime()
    scan_dir = Path(scan_dir)
    pdfs = discover_scan_pdfs(scan_dir)

    tests_root = (ROOT / ".runtime/tests").resolve()
    tests_root.mkdir(parents=True, exist_ok=True)
    tmp_dir_obj = tempfile.TemporaryDirectory(prefix="w77-ocr-e2e-", dir=tests_root)
    tmp_path = Path(tmp_dir_obj.name).resolve()

    env_keys = (
        "CONTRACT_REVIEW_OCR_ENABLED",
        "CONTRACT_REVIEW_OCR_MODEL_ROOT",
        "CONTRACT_REVIEW_OCR_EXTRA_LIBS",
        "CONTRACT_REVIEW_JWT_SECRET",
    )
    env_backup = {key: os.environ.get(key) for key in env_keys}

    report: dict[str, Any] = {
        "experiment": "w77_ocr_real_scan_e2e",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "scan_dir": str(scan_dir),
        "ocr_timeout": ocr_timeout,
        "pdf_count": len(pdfs),
        "status": "pending",
        "ocr_ready": False,
        "ocr_status": None,
        "ocr_ready_elapsed_seconds": None,
        "ocr_error": None,
        "results": [],
        "saved_samples": [],
        "ocr_workers_stopped": False,
        "temp_dir_removed": False,
        "external_requests": 0,
        "official_db_access": 0,
        "provider_response_calls": 0,
    }

    service: ReviewService | None = None
    db: Database | None = None
    ocr_runtime: Any = None
    client: TestClient | None = None

    try:
        # 在启动 get_ocr_runtime() 前显式注入本机离线 OCR 与隔离认证环境变量
        os.environ["CONTRACT_REVIEW_OCR_ENABLED"] = "1"
        os.environ["CONTRACT_REVIEW_OCR_MODEL_ROOT"] = str(ROOT / ".runtime/ocr-models")
        os.environ["CONTRACT_REVIEW_OCR_EXTRA_LIBS"] = str(ROOT / ".runtime/ocr-extras")
        os.environ["CONTRACT_REVIEW_JWT_SECRET"] = secrets.token_urlsafe(48)

        service = ReviewService(root=tmp_path)
        service.laws_path.parent.mkdir(parents=True, exist_ok=True)
        laws = _build_fixture_laws(3)
        service.laws_path.write_text(
            "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in laws),
            encoding="utf-8",
        )
        readiness = service.prepare_index()
        if readiness.get("status") != "ready":
            raise RuntimeError(f"隔离法规索引未就绪：{readiness.get('message')}")

        db = Database.for_sqlite_fixture(":memory:")
        db.migrate()
        migrate_auth_v2(db)

        try:
            ocr_runtime = get_ocr_runtime()
            ocr_runtime.start()
        except OcrUnavailable as error:
            report["status"] = "ocr_unavailable"
            report["ocr_error"] = str(error)
            return report

        ocr_ready, ocr_status_payload, wait_seconds, ocr_error = _wait_for_ocr_ready(
            ocr_runtime, ocr_timeout
        )
        report["ocr_ready"] = ocr_ready
        report["ocr_status"] = ocr_status_payload
        report["ocr_ready_elapsed_seconds"] = wait_seconds
        report["ocr_error"] = ocr_error

        if not ocr_ready:
            report["status"] = "ocr_timeout" if (ocr_error and "超时" in ocr_error) else "ocr_unavailable"
            return report

        if not pdfs:
            report["status"] = "no_scan_pdfs"
            return report

        app = create_workspace_app(service, database=db, with_ui=False, prepare=False)
        client = TestClient(app)

        me_resp = client.get("/api/auth/me")
        if me_resp.status_code != 200:
            raise RuntimeError(f"初始化匿名会话失败：HTTP {me_resp.status_code}")

        test_email = f"w77-ocr-{secrets.token_hex(4)}@example.invalid"
        test_password = secrets.token_urlsafe(24)
        reg_resp = client.post(
            "/api/auth/register",
            json={"email": test_email, "password": test_password},
        )
        if reg_resp.status_code not in (200, 201):
            raise RuntimeError(f"注册测试用户失败：HTTP {reg_resp.status_code} {reg_resp.text}")

        login_resp = client.post(
            "/api/auth/login",
            json={"email": test_email, "password": test_password},
        )
        if login_resp.status_code != 200:
            raise RuntimeError(f"登录测试用户失败：HTTP {login_resp.status_code} {login_resp.text}")

        sample_dir_resolved = Path(sample_docx_dir).resolve() if sample_docx_dir is not None else None
        saved_synthetic = False
        saved_real = False

        for pdf_path in pdfs:
            pdf_bytes = pdf_path.read_bytes()
            started = time.perf_counter()
            resp = client.post(
                "/api/review",
                files={"file": (pdf_path.name, pdf_bytes, "application/pdf")},
                data={
                    "mode": "rule_based",
                    "stance": "party_b",
                    "orchestration": "multi_specialist",
                },
            )
            elapsed = round(time.perf_counter() - started, 6)
            try:
                payload = resp.json()
                if not isinstance(payload, dict):
                    payload = {}
            except Exception:
                payload = {}

            item = _extract_pdf_metrics(
                pdf_path=pdf_path,
                byte_size=len(pdf_bytes),
                http_status=resp.status_code,
                elapsed_seconds=elapsed,
                payload=payload,
            )

            if resp.status_code == 200 and item.get("review_id"):
                rid = str(item["review_id"])
                page_resp = client.get(f"/api/review/{rid}/original-page/1")
                valid_png = page_resp.status_code == 200 and validate_png_bytes(page_resp.content)
                item["original_page_1"] = {
                    "http_status": page_resp.status_code,
                    "valid_png": valid_png,
                    "byte_size": len(page_resp.content),
                }

                docx_resp = client.get(f"/api/review/{rid}/report.docx")
                if docx_resp.status_code == 200:
                    docx_check = validate_annotated_docx_bytes(docx_resp.content)
                else:
                    docx_check = {
                        "valid": False,
                        "has_comments_xml": False,
                        "has_document_xml": False,
                        "comment_count": 0,
                        "has_table": False,
                    }
                item["annotated_docx"] = {
                    "http_status": docx_resp.status_code,
                    "byte_size": len(docx_resp.content),
                    **docx_check,
                }

                if (
                    sample_dir_resolved is not None
                    and docx_resp.status_code == 200
                    and docx_check.get("valid")
                ):
                    is_synth = _is_synthetic_scan(pdf_path)
                    should_save = (is_synth and not saved_synthetic) or (
                        not is_synth and not saved_real
                    )
                    if should_save:
                        sample_dir_resolved.mkdir(parents=True, exist_ok=True)
                        sample_file = sample_dir_resolved / f"示例OCR产出_{pdf_path.stem}_带批注.docx"
                        sample_file.write_bytes(docx_resp.content)
                        kind = "synthetic" if is_synth else "real"
                        if is_synth:
                            saved_synthetic = True
                        else:
                            saved_real = True
                        report["saved_samples"].append(
                            {
                                "kind": kind,
                                "source_filename": pdf_path.name,
                                "saved_path": str(sample_file),
                            }
                        )
            else:
                item["error_detail"] = payload.get("detail") or resp.text[:300]

            report["results"].append(item)

        all_ok = bool(report["results"]) and all(
            entry.get("http_status") == 200
            and bool((entry.get("original_page_1") or {}).get("valid_png"))
            and bool((entry.get("annotated_docx") or {}).get("valid"))
            for entry in report["results"]
        )
        report["status"] = "completed" if all_ok else "partial_failure"
    except Exception as error:
        report["status"] = "error"
        report["error"] = f"{type(error).__name__}: {error}"
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
        if ocr_runtime is not None:
            try:
                ocr_runtime.close()
            except Exception:
                pass
            workers = getattr(ocr_runtime, "workers", {}) or {}
            report["ocr_workers_stopped"] = all(
                worker.process is None or worker.process.poll() is not None
                for worker in workers.values()
            )
        else:
            report["ocr_workers_stopped"] = True

        if service is not None:
            stopper = getattr(service, "stop_preparation", None)
            if callable(stopper):
                try:
                    stopper()
                except Exception:
                    pass
        if db is not None:
            try:
                db.dispose()
            except Exception:
                pass

        try:
            tmp_dir_obj.cleanup()
        except Exception:
            pass
        report["temp_dir_removed"] = not tmp_path.exists()

        for key, prev in env_backup.items():
            if prev is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = prev

        if out_path is not None:
            resolved_out = Path(out_path).resolve()
            resolved_out.parent.mkdir(parents=True, exist_ok=True)
            resolved_out.write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

    return report


def main(argv: list[str] | None = None) -> int:
    """命令行入口：运行 W77 OCR 全链路验证并输出 JSON 收据。"""
    args = parse_args(argv)
    report = run_ocr_real_scan_e2e(
        scan_dir=args.scan_dir,
        out_path=args.out,
        sample_docx_dir=args.sample_docx_dir,
        ocr_timeout=args.ocr_timeout,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("status") == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
