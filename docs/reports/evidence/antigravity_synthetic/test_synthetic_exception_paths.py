"""Antigravity 合成异常路径与恢复边界测试套件（全离线、零外部请求、零正式库写入）。

说明：
- 为避让并行推进中的 Codex W62 过夜观测，本套件暂存于 ``docs/reports/evidence/antigravity_synthetic/``。
- 对本轮查出的 ``ReminderService`` 退避隐患（A1、A2），测试精确锁定当前实码行为，便于后续复核与决策修复。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import hashlib
from html.parser import HTMLParser
from io import BytesIO
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4
import webbrowser
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import launch_project as launcher  # noqa: E402
from scripts import w28_html_report as exporter  # noqa: E402
from src.data_loader.documents import DocumentOcrPreparing, _read_pdf, _render_pdf_page  # noqa: E402
from src.data_loader.ocr_runtime import OcrPreparing, OcrUnavailable  # noqa: E402
from src.data_loader.ocr_tables import StructuralEngine  # noqa: E402
from src.notify.service import DAILY_REMINDER_JOB_ID, ReminderService  # noqa: E402
from src.persistence import Database, Principal, Repository  # noqa: E402
from src.services.batch_review import inspect_batch, review_batch  # noqa: E402
from src.services.review import ReviewError, ReviewService  # noqa: E402
from src.ui.ocr_tables import ocr_tables_html  # noqa: E402
from tests.test_w4_persistence import fixture_result  # noqa: E402


def _make_sample_obligation(obligation_id: str, *, due_date: date, revision: int = 1) -> dict:
    return {
        "id": obligation_id,
        "contract_id": "contract-syn-1",
        "contract_title": "合成异常测试合同",
        "content": "支付阶段款项",
        "due_date": due_date,
        "revision": revision,
        "status": "open",
        "source_kind": "manual",
        "source_note": "人工录入测试备注",
        "owner_kind": "user",
        "owner_id": "user-syn-1",
    }


def _make_synthetic_pdf_bytes(text: str = "合成测试合同第一条 双方按约定履行义务。") -> bytes:
    """生成仅含 BMP 文本的单页合成 PDF，无第三方原文或外网下载。"""
    import fitz
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import NameObject

    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((50, 70), text, fontname="china-s", fontsize=10)
        raw = doc.tobytes()
    writer = PdfWriter()
    writer.clone_document_from_reader(PdfReader(BytesIO(raw)))
    for page in writer.pages:
        for font in (page.get("/Resources") or {}).get("/Font", {}).values():
            font.get_object()[NameObject("/Encoding")] = NameObject("/UniGB-UCS2-H")
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


class _InMemoryReminderRepo:
    """支持去重、邮件预留与故障注入的内存履约仓库替身。"""

    def __init__(self, obligations: list[dict], *, failing_obligation_ids: set[str] | None = None,
                 verified_owner: bool = True, fail_finish_email: bool = False):
        self.obligations = obligations
        self.failing_obligation_ids = set(failing_obligation_ids or ())
        self.verified_owner = verified_owner
        self.fail_finish_email = fail_finish_email
        self.in_app_keys: set[tuple[str, int, int, str]] = set()
        self.email_keys: set[tuple[str, int, int, str]] = set()
        self.finished_emails: list[dict] = []

    def list_active_obligations(self, principal=None) -> list[dict]:
        return [dict(row) for row in self.obligations]

    def insert_notification_if_absent(self, obligation_id, revision, threshold,
                                      channel="in_app", message=None) -> bool:
        if obligation_id in self.failing_obligation_ids:
            raise RuntimeError(f"postgresql://user:secret@10.0.0.1/prod db write error on {obligation_id}")
        key = (obligation_id, revision, threshold, channel)
        if key in self.in_app_keys:
            return False
        self.in_app_keys.add(key)
        return True

    def reserve_email_notification(self, obligation_id, revision, threshold, message=None) -> dict:
        if not self.verified_owner:
            return {"status": "unverified"}
        key = (obligation_id, revision, threshold, "email")
        if key in self.email_keys:
            return {"status": "duplicate"}
        self.email_keys.add(key)
        return {
            "status": "reserved",
            "notification_id": f"mail-{obligation_id}-{revision}-{threshold}",
            "recipient": "owner@example.com",
            "message": message or "",
        }

    def finish_email_notification(self, notification_id, *, accepted: bool, failure_reason=None) -> None:
        if self.fail_finish_email:
            raise RuntimeError("postgresql://user:secret@10.0.0.1/prod finish_email_notification failed")
        self.finished_emails.append({
            "notification_id": notification_id,
            "accepted": accepted,
            "failure_reason": failure_reason,
        })


# ---------------------------------------------------------------------------
# A 组：履约调度、退避、SMTP 与跨日异常
# ---------------------------------------------------------------------------


def test_a1_repeat_failure_after_first_row_dedupe_preserves_partial_backoff():
    """验证 W62 修复（A1）：第 1 轮部分写入后第 2 轮去重再失败，保持 partial 且退避升至 120 秒。"""
    today = date(2026, 11, 16)
    due = date(2026, 12, 1)
    repo = _InMemoryReminderRepo(
        [_make_sample_obligation("ob-1", due_date=due), _make_sample_obligation("ob-2", due_date=due)],
        failing_obligation_ids={"ob-2"},
    )
    service = ReminderService(repo)

    first = service.run_once(actor="scheduler", today=today)
    assert first["status"] == "partial"
    assert first["created_count"] == 1
    assert service.status()["consecutive_partial_runs"] == 1
    assert service.retry_delay_seconds() == 60

    second = service.run_once(actor="scheduler", today=today)
    assert second["created_count"] == 0
    assert second["duplicate_or_changed_count"] == 1
    # W62 在 src/notify/service.py:187-188 将已去重计入 processed，保持 partial 并升为 120 秒。
    assert second["status"] == "partial"
    assert service.status()["consecutive_partial_runs"] == 2
    assert service.retry_delay_seconds() == 120


def test_a2_manual_run_success_clears_scheduler_partial_backoff_state():
    """锁定隐患 A2：后台处于 partial 退避期间，用户手动检查成功会覆盖 _last_run 并清零 _consecutive_partial_runs。"""
    today = date(2026, 11, 16)
    due = date(2026, 12, 1)

    class _MixedRepo(_InMemoryReminderRepo):
        def list_active_obligations(self, principal=None):
            if principal is not None:
                return []
            return super().list_active_obligations(principal)

    repo = _MixedRepo(
        [_make_sample_obligation("ob-1", due_date=due), _make_sample_obligation("ob-2", due_date=due)],
        failing_obligation_ids={"ob-2"},
    )
    service = ReminderService(repo)

    sched = service.run_once(actor="scheduler", today=today)
    assert sched["status"] == "partial"
    assert service.status()["consecutive_partial_runs"] == 1
    assert service.retry_delay_seconds() == 60

    user = Principal("user", "u-1")
    manual = service.run_once(principal=user, actor="manual", today=today)
    assert manual["status"] == "success"
    # 当前实码 src/notify/service.py:189-193 未区分 actor，手动成功会清空后台退避状态。
    assert service.status()["consecutive_partial_runs"] == 0
    assert service.retry_delay_seconds() == 10


def test_a3_smtp_rejected_exception_and_finish_bookkeeping_failure_never_auto_retry():
    """覆盖本地 SMTP 替身的拒绝响应、异常不泄密不重发，以及写回邮件状态失败记为 partial。"""
    today = date(2026, 11, 16)
    due = date(2026, 12, 1)

    # 1. accepted=False 场景
    repo_rejected = _InMemoryReminderRepo([_make_sample_obligation("ob-rej", due_date=due)])
    mailer_rejected = Mock()
    mailer_rejected.status.return_value = {"status": "ready"}
    mailer_rejected.send.return_value = {"status": "sent", "accepted": False}
    svc_rejected = ReminderService(repo_rejected, mailer=mailer_rejected)
    res_rej = svc_rejected.run_once(actor="scheduler", today=today)
    assert res_rej["status"] == "success"
    assert res_rej["email_failed_count"] == 1
    assert res_rej["email_accepted_count"] == 0
    assert repo_rejected.finished_emails == [
        {"notification_id": "mail-ob-rej-1-30", "accepted": False, "failure_reason": "结果未确认"}
    ]

    # 2. mailer.send 抛出带连接串的异常：不泄漏原异常文本，且重跑不重复发送
    repo_exc = _InMemoryReminderRepo([_make_sample_obligation("ob-exc", due_date=due)])
    mailer_exc = Mock()
    mailer_exc.status.return_value = {"status": "ready"}
    mailer_exc.send.side_effect = RuntimeError("smtp://secret_user:secret_pass@internal-smtp:587 failed")
    svc_exc = ReminderService(repo_exc, mailer=mailer_exc)
    res_exc = svc_exc.run_once(actor="scheduler", today=today)
    assert res_exc["status"] == "success"
    assert res_exc["email_failed_count"] == 1
    assert "secret_pass" not in str(res_exc)
    assert repo_exc.finished_emails[0]["accepted"] is False
    assert repo_exc.finished_emails[0]["failure_reason"] == "发送异常"
    res_exc_repeat = svc_exc.run_once(actor="scheduler", today=today)
    assert res_exc_repeat["email_duplicate_or_changed_count"] == 1
    assert mailer_exc.send.call_count == 1

    # 3. 邮件已尝试发送但 finish_email_notification 写库失败 -> 记为 partial 且提示人工核对
    repo_finish_err = _InMemoryReminderRepo(
        [_make_sample_obligation("ob-fin", due_date=due)], fail_finish_email=True
    )
    mailer_ok = Mock()
    mailer_ok.status.return_value = {"status": "ready"}
    mailer_ok.send.return_value = {"status": "sent", "accepted": True}
    svc_fin = ReminderService(repo_finish_err, mailer=mailer_ok)
    res_fin = svc_fin.run_once(actor="scheduler", today=today)
    assert res_fin["status"] == "partial"
    assert res_fin["created_count"] == 1
    assert "邮件可能已尝试发送，待人工核对，不自动重试" in res_fin["message"]
    assert "secret" not in res_fin["message"]


def test_a4_cross_day_threshold_boundaries_and_scheduler_stop_race():
    """验证跨日窗口 60/30/0/-1 边界去重与 _run_scheduled 遇服务关闭时的竞争安全。"""
    due = date(2026, 12, 1)
    repo = _InMemoryReminderRepo([_make_sample_obligation("ob-win", due_date=due)])
    service = ReminderService(repo)

    r_31 = service.run_once(actor="scheduler", today=date(2026, 10, 31))  # 31 天 -> threshold=60
    r_30 = service.run_once(actor="scheduler", today=date(2026, 11, 1))   # 30 天 -> threshold=30
    r_0 = service.run_once(actor="scheduler", today=date(2026, 12, 1))    # 0 天 -> threshold=30（去重）
    r_over = service.run_once(actor="scheduler", today=date(2026, 12, 2)) # -1 天 -> threshold=-1
    assert [r_31["created_count"], r_30["created_count"], r_0["created_count"], r_over["created_count"]] == [1, 1, 0, 1]
    assert r_0["duplicate_or_changed_count"] == 1
    assert repo.in_app_keys == {
        ("ob-win", 1, 60, "in_app"),
        ("ob-win", 1, 30, "in_app"),
        ("ob-win", 1, -1, "in_app"),
    }

    # _run_scheduled 在跨线程 stop() 期间：先排空在途记账，再关停调度，且不调用 job.modify
    fake_job = Mock()
    fake_job.next_run_time = datetime.now(timezone.utc) + timedelta(hours=12)
    fake_scheduler = Mock()
    fake_scheduler.running = True
    fake_scheduler.get_job.return_value = fake_job
    service._scheduler = fake_scheduler

    entered, release = threading.Event(), threading.Event()
    results = []

    def _run_while_stopping(**_kwargs):
        entered.set()
        assert release.wait(3)
        return {"status": "unavailable"}

    def _worker():
        results.append(service._run_scheduled(fake_scheduler))

    with patch.object(service, "run_once", side_effect=_run_while_stopping):
        worker = threading.Thread(target=_worker)
        worker.start()
        assert entered.wait(3)
        stopper = threading.Thread(target=service.stop)
        stopper.start()
        deadline = time.monotonic() + 2
        while service._scheduler is not None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert service._scheduler is None
        fake_scheduler.shutdown.assert_not_called()
        release.set()
        worker.join(timeout=3)
        stopper.join(timeout=3)
    assert not worker.is_alive() and not stopper.is_alive()
    assert results == [{"status": "unavailable"}]
    fake_job.modify.assert_not_called()
    fake_scheduler.shutdown.assert_called_once_with(wait=False)
    assert DAILY_REMINDER_JOB_ID == "contract-review-in-app-obligations"


# ---------------------------------------------------------------------------
# B 组：复杂扫描件、OCR 降级预算与在线/离线表格渲染异常
# ---------------------------------------------------------------------------


def test_b1_mixed_pdf_header_merge_table_degraded_and_rapid_fallback_consistent_html():
    """合成 4 页混合 PDF（文字层+短页眉图像合并+结构降级+RapidOCR 降级），校验在线/离线 HTML 一致性。"""
    pages = [
        SimpleNamespace(extract_text=lambda: "第一条 完整文字层合同条款，约定违约金按日计算。" * 5, get=lambda _k: None),
        SimpleNamespace(extract_text=lambda: "甲方签字页头", get=lambda _k: None),
        SimpleNamespace(extract_text=lambda: "", get=lambda _k: None),
        SimpleNamespace(extract_text=lambda: "", get=lambda _k: None),
    ]
    reader = SimpleNamespace(is_encrypted=False, pages=pages)
    ocr_returns = [
        {"text": "第二条 图像补全正文<script>alert(1)</script>", "engine": "pp_structure_v3_mobile",
         "structure_lost": False, "tables": []},
        {"text": "第三条 交付清单表格正文", "engine": "pp_structure_v3_mobile", "structure_lost": True,
         "fallback_reason": "表格识别子流水线缺少OCR组件",
         "warnings": ["表格结构降级保留纯文本"],
         "tables": [{"rows": [["<b>项目</b>", "金额"], ["服务器", "1000元"]],
                     "cells": [{"row": 0, "text": "<b>项目</b>", "rowspan": 1, "colspan": 1},
                               {"row": 0, "text": "金额", "rowspan": 1, "colspan": 1},
                               {"row": 1, "text": "服务器", "rowspan": 1, "colspan": 1},
                               {"row": 1, "text": "1000元", "rowspan": 1, "colspan": 1}]}]},
        {"text": "第四条 RapidOCR 识别正文", "engine": "rapidocr_onnx", "structure_lost": True,
         "fallback_reason": "结构OCR超时切换RapidOCR", "tables": []},
    ]
    runtime = Mock()
    runtime.recognize.side_effect = ocr_returns

    runtime_tests = ROOT / ".runtime/tests"
    runtime_tests.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="syn-b1-", dir=runtime_tests) as folder, \
            patch.dict(os.environ, {"CONTRACT_REVIEW_OCR_ENABLED": "1"}), \
            patch("pypdf.PdfReader", return_value=reader), \
            patch("src.data_loader.documents._has_image", side_effect=[True]), \
            patch("src.data_loader.documents._render_pdf_page",
                  side_effect=lambda _p, _n, target: Path(target).write_bytes(b"PNG")), \
            patch("src.data_loader.ocr_runtime.get_ocr_runtime", return_value=runtime):
        text, warnings, meta = _read_pdf(Path(folder) / "mixed.pdf")

    assert meta["input_text_source"] == "mixed_ocr"
    assert meta["structure_lost"] is True
    assert "甲方签字页头\n第二条 图像补全正文" in text
    assert any("短文字层与OCR内容合并" in w for w in warnings)
    assert any("表格结构降级，表格正文按纯文本保留" in w for w in warnings)
    assert any("RapidOCR降级，表格结构已丢失" in w for w in warnings)

    state = {
        "title": "合成混合扫描测试",
        "review_date": "2026-11-24",
        "input_warnings": warnings,
        "input_ocr_tables": meta["input_ocr_tables"],
        "compliance_result": {"status": "success", "findings": []},
    }
    online_fragment = ocr_tables_html(state)
    offline_html = exporter.render_html(state, allow_default_map=False)
    assert online_fragment and online_fragment in offline_html
    assert "&lt;b&gt;项目&lt;/b&gt;" in offline_html
    assert "<b>项目</b>" not in offline_html
    for warning in warnings:
        assert warning in offline_html


def test_b2_ocr_page_limit_pixel_limit_and_preparing_blocks_review_completion():
    """验证 20 页 OCR 上限、单页 8,000,000 像素上限与 OcrPreparing 阻断语义。"""
    runtime_tests = ROOT / ".runtime/tests"
    runtime_tests.mkdir(parents=True, exist_ok=True)

    # 1. 第 21 页无文字层触发预算上限
    pages_21 = [SimpleNamespace(extract_text=lambda: "", get=lambda _k: None) for _ in range(21)]
    reader_21 = SimpleNamespace(is_encrypted=False, pages=pages_21)
    runtime_ok = Mock()
    runtime_ok.recognize.return_value = {"text": "第X页合同正文", "engine": "pp_structure_v3_mobile",
                                         "structure_lost": False, "tables": []}
    with tempfile.TemporaryDirectory(prefix="syn-b2-pages-", dir=runtime_tests) as folder, \
            patch.dict(os.environ, {"CONTRACT_REVIEW_OCR_ENABLED": "1"}), \
            patch("pypdf.PdfReader", return_value=reader_21), \
            patch("src.data_loader.documents._render_pdf_page",
                  side_effect=lambda _p, _n, target: Path(target).write_bytes(b"PNG")), \
            patch("src.data_loader.ocr_runtime.get_ocr_runtime", return_value=runtime_ok):
        with pytest.raises(ValueError, match="OCR文档页数或总时间预算已到"):
            _read_pdf(Path(folder) / "21pages.pdf")
    assert runtime_ok.recognize.call_count == 20

    # 2. 超大页面触发像素上限
    fake_page = Mock()
    fake_page.get_size.return_value = (1200, 1200)  # 1200*(200/72) ≈ 3333 -> 11.1M > 8M
    fake_doc = Mock()
    fake_doc.__getitem__ = Mock(return_value=fake_page)
    with tempfile.TemporaryDirectory(prefix="syn-b2-px-", dir=runtime_tests) as folder, \
            patch("pypdfium2.PdfDocument", return_value=fake_doc):
        with pytest.raises(ValueError, match="PDF单页超过OCR像素上限"):
            _render_pdf_page(Path(folder) / "huge.pdf", 1, Path(folder) / "out.png")
    fake_doc.close.assert_called_once()

    # 3. 预热中返回 DocumentOcrPreparing 且标记 review_completed=False
    reader_1 = SimpleNamespace(is_encrypted=False,
                               pages=[SimpleNamespace(extract_text=lambda: "", get=lambda _k: None)])
    runtime_prep = Mock()
    runtime_prep.recognize.side_effect = OcrPreparing("表格模型正在后台预热", retry_after_seconds=7, phase="table")
    with tempfile.TemporaryDirectory(prefix="syn-b2-prep-", dir=runtime_tests) as folder, \
            patch.dict(os.environ, {"CONTRACT_REVIEW_OCR_ENABLED": "1"}), \
            patch("pypdf.PdfReader", return_value=reader_1), \
            patch("src.data_loader.documents._render_pdf_page",
                  side_effect=lambda _p, _n, target: Path(target).write_bytes(b"PNG")), \
            patch("src.data_loader.ocr_runtime.get_ocr_runtime", return_value=runtime_prep):
        with pytest.raises(DocumentOcrPreparing) as exc_info:
            _read_pdf(Path(folder) / "prep.pdf")
    assert exc_info.value.details["review_completed"] is False
    assert exc_info.value.details["queue_state"] == "warming_not_submitted"
    assert exc_info.value.details["retry_after_seconds"] == 7


def test_b3_structural_engine_attribute_error_degrades_to_plain_text_and_cancels_cleanly():
    """验证 StructuralEngine 在表格识别抛 AttributeError 时降级纯文本，以及未就绪遇到表格页的阻断分支。"""
    inner = SimpleNamespace(
        create_pipeline=lambda _cfg: Mock(),
        layout_det_model=Mock(),
        use_table_recognition=True,
    )
    inner.layout_det_model.predict.return_value = [{"boxes": [{"label": "table"}]}]
    base = SimpleNamespace(
        paddlex_pipeline=SimpleNamespace(_pipeline=inner),
        _merged_paddlex_config={"SubPipelines": {"TableRecognition": {"model": "fake"}}},
        predict=Mock(),
        close=Mock(),
    )
    engine = StructuralEngine(base, ROOT / ".runtime/ocr-models")

    # 1. preparing 遇表格页 -> OcrPreparing
    engine.table_state = "preparing"
    with pytest.raises(OcrPreparing):
        list(engine.predict("page.png"))

    # 2. cancel_table_warmup 后状态为 failed 遇表格页 -> OcrUnavailable
    engine.cancel_table_warmup("预热取消")
    assert engine.table_state == "failed"
    assert inner.use_table_recognition is False
    with pytest.raises(OcrUnavailable, match="表格模型加载失败"):
        list(engine.predict("page.png"))

    # 3. ready 状态表格 branch 抛 AttributeError -> 降级为 use_table_recognition=False 并记录原因
    engine.table_state = "ready"
    engine._ocr_shared = True
    base.predict.side_effect = [AttributeError("text_rec_model"), [{"rec_texts": ["降级正文"]}]]
    out = list(engine.predict("page.png"))
    assert out == [{"rec_texts": ["降级正文"]}]
    assert base.predict.call_count == 2
    assert base.predict.call_args_list[0].kwargs["use_table_recognition"] is True
    assert base.predict.call_args_list[1].kwargs["use_table_recognition"] is False
    assert "本页表格结构降级为纯文本" in (engine.table_degraded_reason or "")


def test_b4_malformed_ocr_table_cells_fallback_to_plain_rows_consistently():
    """验证畸形 cells（越界 row、rowspan>200、colspan>50、长度不匹配）统一回退为 rows 并转义 XSS。"""
    rule = {
        "input_ocr_tables": [
            {
                "page": 2,
                "rows": [["<script>x</script>", "正常列"], ["第2行", "值2"]],
                "cells": [
                    {"row": 0, "text": "正常格", "rowspan": 1, "colspan": 1},
                    {"row": 99, "text": "越界行", "rowspan": 1, "colspan": 1},
                    {"row": 0, "text": "超大行跨", "rowspan": 201, "colspan": 1},
                    {"row": 1, "text": "超大列跨", "rowspan": 1, "colspan": 51},
                ],
            }
        ],
        "compliance_result": {"status": "success", "findings": []},
    }
    fragment = ocr_tables_html(rule)
    offline_html = exporter.render_html(rule, allow_default_map=False)
    assert fragment in offline_html
    assert "rowspan=" not in fragment
    assert "colspan=" not in fragment
    assert "<td>&lt;script&gt;x&lt;/script&gt;</td><td>正常列</td>" in fragment
    assert "<script>x</script>" not in offline_html


def _build_two_page_partial_ocr_meta():
    """构造 W62 续表合成用例：第 1 页结构 OCR 重建合并单元格，第 2 页结构引擎失败降级 RapidOCR。"""
    pages = [
        SimpleNamespace(extract_text=lambda: "", get=lambda _k: None),
        SimpleNamespace(extract_text=lambda: "", get=lambda _k: None),
    ]
    reader = SimpleNamespace(is_encrypted=False, pages=pages)
    ocr_returns = [
        {
            "text": "第一页 交付明细表",
            "engine": "pp_structure_v3_mobile",
            "structure_lost": False,
            "tables": [{
                "rows": [["阶段", "金额", "说明"], ["一期", "50万", "签约后"], ["二期", "50万", "验收后"]],
                "cells": [
                    {"row": 0, "text": "阶段", "rowspan": 1, "colspan": 1},
                    {"row": 0, "text": "金额", "rowspan": 1, "colspan": 1},
                    {"row": 0, "text": "说明", "rowspan": 1, "colspan": 1},
                    {"row": 1, "text": "一期", "rowspan": 1, "colspan": 1},
                    {"row": 1, "text": "50万", "rowspan": 2, "colspan": 1},
                    {"row": 1, "text": "签约后", "rowspan": 1, "colspan": 1},
                    {"row": 2, "text": "二期", "rowspan": 1, "colspan": 1},
                    {"row": 2, "text": "验收后", "rowspan": 1, "colspan": 1},
                ],
            }],
        },
        {
            "text": "第二页 续表三期 20万 质保期满",
            "engine": "rapidocr_onnx",
            "structure_lost": True,
            "fallback_reason": "结构OCR表格阶段失败，切换RapidOCR",
            "tables": [],
        },
    ]
    runtime = Mock()
    runtime.recognize.side_effect = ocr_returns
    runtime_tests = ROOT / ".runtime/tests"
    runtime_tests.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="syn-cont-", dir=runtime_tests) as folder, \
            patch.dict(os.environ, {"CONTRACT_REVIEW_OCR_ENABLED": "1"}), \
            patch("pypdf.PdfReader", return_value=reader), \
            patch("src.data_loader.documents._render_pdf_page",
                  side_effect=lambda _p, _n, target: Path(target).write_bytes(b"PNG")), \
            patch("src.data_loader.ocr_runtime.get_ocr_runtime", return_value=runtime):
        return _read_pdf(Path(folder) / "continued_partial.pdf")


def test_b5_continued_table_partial_ocr_preserves_page_geometry_without_cross_page_merge():
    """W62 补齐场景 1：2 页续表第 1 页有合并单元格、第 2 页降级 RapidOCR，按页保留几何而不伪造跨页拼接。"""
    text, warnings, meta = _build_two_page_partial_ocr_meta()
    assert meta["input_text_source"] == "ocr_only"
    assert meta["structure_lost"] is True
    assert len(meta["input_ocr_pages"]) == 2
    assert meta["input_ocr_pages"][0]["engine"] == "pp_structure_v3_mobile"
    assert meta["input_ocr_pages"][0]["structure_lost"] is False
    assert meta["input_ocr_pages"][1]["engine"] == "rapidocr_onnx"
    assert meta["input_ocr_pages"][1]["structure_lost"] is True
    # 仅保留第 1 页单页表格，绝不拼出跨页伪造表格
    assert [tbl["page"] for tbl in meta["input_ocr_tables"]] == [1]
    assert "三期" in text
    assert any("第2页无完整文字层" in w and "RapidOCR降级，表格结构已丢失" in w for w in warnings)


def test_b6_continued_table_stored_report_reopened_offline_preserves_tables_and_warnings(monkeypatch):
    """W62 补齐场景 2：存入隔离库的 2 页部分降级存档在完全断网下重开离线 HTML，表格、页码与警告一致且无外链。"""
    text, warnings, meta = _build_two_page_partial_ocr_meta()
    db = Database.for_sqlite_fixture(":memory:")
    db.migrate()
    try:
        repo = Repository(db)
        owner = Principal("anonymous", "c" * 64)
        payload = fixture_result(text.encode("utf-8"), identifier=str(uuid4()))
        payload["rule_result"].update({
            "title": "续表部分降级离线重开测试",
            "review_date": "2026-11-24",
            "input_warnings": warnings,
            "input_ocr_tables": meta["input_ocr_tables"],
            "input_ocr_pages": meta["input_ocr_pages"],
            "structure_lost": meta["structure_lost"],
        })
        repo.save_review(payload, owner)
        reopened = repo.get_review(payload["review_id"], owner)

        def deny_socket(*_args, **_kwargs):
            pytest.fail("offline report reopen attempted network access")

        monkeypatch.setattr(socket, "socket", deny_socket)
        html_a = exporter.render_html(reopened, allow_default_map=False)
        html_b = exporter.render_html(reopened, allow_default_map=False)
        assert html_a == html_b
        assert ocr_tables_html(reopened["rule_result"]) in html_a
        assert "第 1 页 · OCR 表格" in html_a
        assert 'rowspan="2" colspan="1">50万' in html_a
        assert "第2页无完整文字层，已用OCR识别（需人工核对，未做版面还原）；RapidOCR降级，表格结构已丢失。" in html_a

        external_tags = []

        class _ExternalTagFinder(HTMLParser):
            def handle_starttag(self, tag, attrs):
                if tag in {"link", "img", "script", "iframe"}:
                    external_tags.append((tag, attrs))

        _ExternalTagFinder().feed(html_a)
        assert external_tags == []
    finally:
        db.dispose()


def test_b7_intentional_rereview_after_ocr_recovery_creates_new_review_and_keeps_earlier_unchanged():
    """W62 补齐场景 3：结构 OCR 恢复后主动重审生成新 review_id 与双页独立表格，原降级审查存档与 HTML 字节保持不变。"""
    text_v1, warnings_v1, meta_v1 = _build_two_page_partial_ocr_meta()
    db = Database.for_sqlite_fixture(":memory:")
    db.migrate()
    runtime_tests = ROOT / ".runtime/tests"
    runtime_tests.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix="syn-b7-", dir=runtime_tests) as folder:
            _ = ReviewService(folder)  # 核实根目录边界与隔离存储构造可用
            repo = Repository(db)
            owner = Principal("anonymous", "d" * 64)

            rev1 = fixture_result(text_v1.encode("utf-8"), identifier=str(uuid4()))
            rev1["rule_result"].update({
                "title": "续表初次降级审查",
                "review_date": "2026-11-24",
                "input_warnings": warnings_v1,
                "input_ocr_tables": meta_v1["input_ocr_tables"],
                "input_ocr_pages": meta_v1["input_ocr_pages"],
                "structure_lost": True,
            })
            repo.save_review(rev1, owner)
            html_v1_before = exporter.render_html(repo.get_review(rev1["review_id"], owner), allow_default_map=False)
            sha_v1_before = hashlib.sha256(html_v1_before.encode("utf-8")).hexdigest()

            # 结构 OCR 恢复后对同一合同产生第二次主动重审（两页均结构化）
            rev2 = fixture_result((text_v1 + "\n[恢复重审]").encode("utf-8"), identifier=str(uuid4()))
            rev2["rule_result"].update({
                "title": "续表恢复后主动重审",
                "review_date": "2026-11-24",
                "input_warnings": [
                    "本份含OCR识别内容，所有文字、阅读顺序与表格关系均需人工核对。",
                    "第1页无完整文字层，已用OCR识别；版面与表格为模型重建，未经人工核验。",
                    "第2页无完整文字层，已用OCR识别；版面与表格为模型重建，未经人工核验。",
                ],
                "input_ocr_tables": [
                    *meta_v1["input_ocr_tables"],
                    {"page": 2, "engine": "pp_structure_v3_mobile",
                     "rows": [["三期", "20万", "质保期满"]],
                     "cells": [{"row": 0, "text": "三期", "rowspan": 1, "colspan": 1},
                               {"row": 0, "text": "20万", "rowspan": 1, "colspan": 1},
                               {"row": 0, "text": "质保期满", "rowspan": 1, "colspan": 1}]},
                ],
                "input_ocr_pages": [
                    {"page": 1, "source": "ocr", "engine": "pp_structure_v3_mobile", "structure_lost": False},
                    {"page": 2, "source": "ocr", "engine": "pp_structure_v3_mobile", "structure_lost": False},
                ],
                "structure_lost": False,
            })
            repo.save_review(rev2, owner)

            assert rev2["review_id"] != rev1["review_id"]
            stored_v1_after = repo.get_review(rev1["review_id"], owner)
            stored_v2 = repo.get_review(rev2["review_id"], owner)
            html_v1_after = exporter.render_html(stored_v1_after, allow_default_map=False)
            html_v2 = exporter.render_html(stored_v2, allow_default_map=False)

            # 旧存档完全未受重审影响，新存档独立保留第 1 页与第 2 页表格
            assert hashlib.sha256(html_v1_after.encode("utf-8")).hexdigest() == sha_v1_before
            assert stored_v1_after["rule_result"]["structure_lost"] is True
            assert [t["page"] for t in stored_v2["rule_result"]["input_ocr_tables"]] == [1, 2]
            assert "第 1 页 · OCR 表格" in html_v2 and "第 2 页 · OCR 表格" in html_v2
    finally:
        db.dispose()


# ---------------------------------------------------------------------------
# C 组：批量合同包与快捷启动干净环境异常
# ---------------------------------------------------------------------------


def test_c1_batch_upload_rejects_mixed_zip_traversal_and_isolates_corrupt_member():
    """验证批量上传混传拦截、路径穿越拦截与同包单件损坏隔离。"""
    good_pdf = _make_synthetic_pdf_bytes("合成批量合同正文。")

    def _zip_bytes(items: list[tuple[str, bytes]]) -> bytes:
        buf = BytesIO()
        with ZipFile(buf, "w") as zf:
            for name, content in items:
                zf.writestr(name, content)
        return buf.getvalue()

    # 1. ZIP 与 PDF 混传被拒绝
    with pytest.raises(ReviewError) as mixed_err:
        inspect_batch([("pkg.zip", _zip_bytes([("a.pdf", good_pdf)])), ("b.pdf", good_pdf)])
    assert mixed_err.value.code == "batch_zip_mixed"

    # 2. ZIP 含 ../ 路径穿越或空字节被拒绝
    with pytest.raises(ReviewError) as trav_err:
        inspect_batch([("evil.zip", _zip_bytes([("../escape.pdf", good_pdf)]))])
    assert trav_err.value.code == "unsafe_zip_member"

    # 3. 同包内混合 正常PDF + 损坏PDF + 非PDF -> 仅异常件标错，正常件保留有效页数与角色
    mixed_zip = _zip_bytes([
        ("主合同.pdf", good_pdf),
        ("损坏附件.pdf", b"%PDF-1.4\ncorrupted-body-not-readable"),
        ("说明.docx", b"PK\x03\x04fake-docx"),
    ])
    items = inspect_batch([("mixed.zip", mixed_zip)])
    by_name = {item["filename"]: item for item in items}
    assert by_name["主合同.pdf"]["error"] is None
    assert by_name["主合同.pdf"]["page_count"] == 1
    assert by_name["主合同.pdf"]["role"] == "primary"
    assert "损坏或加密" in (by_name["损坏附件.pdf"]["error"] or "")
    assert "仅支持可核页数的PDF" in (by_name["说明.docx"]["error"] or "")

    # 校验 review_batch 对损坏件只标记该件失败，不阻塞正常件执行
    runtime_tests = ROOT / ".runtime/tests"
    runtime_tests.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="syn-c1-", dir=runtime_tests) as folder:
        fake_service = Mock()
        fake_service.storage = Path(folder) / "reviews"
        fake_service.storage.mkdir(parents=True, exist_ok=True)
        fake_service.review_bytes.side_effect = lambda _d, _n, **kw: {
            "review_id": kw["_review_id"],
            "assessment_status": "completed",
            "report_markdown": "# 合成报告",
            "rule_result": {"compliance_result": {"risk_score": 10, "findings": []}},
        }
        batch_res = review_batch(fake_service, [("mixed.zip", mixed_zip)])
    assert batch_res["status"] == "partial"
    assert batch_res["overview"]["ok_count"] == 1
    assert batch_res["overview"]["failed_count"] == 2
    statuses = {row["filename"]: row["status"] for row in batch_res["items"]}
    assert statuses == {"主合同.pdf": "ok", "损坏附件.pdf": "failed", "说明.docx": "failed"}
    assert fake_service.review_bytes.call_count == 1


def test_c2_launcher_rejects_non_utf8_env_non_integer_port_and_handles_early_child_exit(capsys):
    """验证 launch_project.py 对非 UTF-8 .env、非整数端口、子进程提前退出和浏览器回退提示的防御。"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / ".env").write_bytes(b"\xff\xfeCONTRACT_REVIEW_PORT=17860\n")
        with pytest.raises(ValueError, match="UTF-8"):
            launcher.address(root, {})

        (root / ".env").write_text("CONTRACT_REVIEW_PORT=not-a-number\n", encoding="utf-8")
        with pytest.raises(ValueError, match="1024 至 65535"):
            launcher.address(root, {})

    dead_child = Mock()
    dead_child.poll.return_value = 1
    with pytest.raises(RuntimeError, match="启动进程已退出"):
        launcher.wait_for_page(dead_child, "http://127.0.0.1:17860", timeout=5)

    with patch.object(launcher.webbrowser, "open", side_effect=webbrowser.Error("no browser")):
        launcher.open_dashboard("http://127.0.0.1:17860")
    out = capsys.readouterr().out
    assert "未能自动打开默认浏览器" in out
    assert "http://127.0.0.1:17860/ui/01-dashboard/" in out
