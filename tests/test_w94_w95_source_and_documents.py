"""履约证据、商业口径与 Word 安全落位的回归验证。"""
from datetime import datetime, timedelta
from io import BytesIO
import json

from docx import Document

from src.notify.service import SHANGHAI
from src.services.clause_library import render_rewrites_redline_preview_html
from src.services.contract_matrix import build_contract_matrix
from src.services.docx_export import build_completed_docx, build_revised_docx, preview_docx_rewrites
from src.services.source_evidence import evidence_url
from src.services.statute_lookup import render_statute_lookup_html, search_local_statutes
from tests.test_w90_matrix_amendment_statutes_backup import _isolated_app, _register_and_login


def _ok(response):
    assert response.is_success, response.text
    return response.json()


def test_obligation_keeps_review_link_and_history_after_reschedule_and_archive(monkeypatch):
    monkeypatch.setenv("CONTRACT_REVIEW_SMTP_ENABLED", "0")
    due = datetime.now(SHANGHAI).date() + timedelta(days=10)
    clause = f"第一条 甲方应于{due.year}年{due.month}月{due.day}日支付服务费。"
    with _isolated_app() as (client, *_):
        _register_and_login(client, "w94-history")
        uid = _ok(client.post("/api/review/text", json={"title": "隔离履约验证", "text": clause,
                                                        "mode": "rule_based"}))["review_id"]
        review = _ok(client.get(f"/api/review/{uid}"))
        contract = review["db_contract_id"]
        payload = {"contract_id": contract, "description": "支付服务费", "due_date": due.isoformat(),
                   "source_note": "已核对测试合同原文第一条", "source_review_id": uid, "source_clause_index": 0}
        assert client.post("/api/obligations", json={**payload, "contract_id": "wrong-contract"}).status_code == 422
        saved = _ok(client.post("/api/obligations", json=payload))
        oid = saved["id"]
        evidence = saved["source_evidence"]
        assert evidence["excerpt"] == clause and "clause_index=0" in evidence_url(evidence)
        calendar = client.get("/api/obligations/calendar.ics")
        assert calendar.is_success and f"DTSTART;VALUE=DATE:{due:%Y%m%d}" in calendar.text
        assert f"UID:{oid}@contract-compliance.local" in calendar.text and "SEQUENCE:0" in calendar.text
        assert "X-WR-TIMEZONE:Asia/Shanghai" in calendar.text

        endpoint = "/api/reminders/run"
        assert _ok(client.post(endpoint))["created_count"] == 1
        assert _ok(client.post(endpoint))["created_count"] == 0
        batch = _ok(client.post("/api/obligations/batch", json={"obligation_ids": [oid, "missing"],
                    "action": "shift_days", "shift_days": 2, "source_note": "已核对变更通知"}))
        assert batch["updated_count"] == 1 and batch["skipped"][0]["reason"] == "not_found_or_unauthorized"
        calendar = client.get("/api/obligations/calendar.ics").text
        assert f"UID:{oid}@contract-compliance.local" in calendar and "SEQUENCE:1" in calendar
        assert f"DTSTART;VALUE=DATE:{due + timedelta(days=2):%Y%m%d}" in calendar
        obligations = _ok(client.get("/api/obligations"))
        assert obligations["items"][0]["source_evidence"] == evidence
        _ok(client.patch(f"/api/obligations/{oid}", json={"action": "cancel", "expected_revision": 2}))
        closed = client.get("/api/obligations/calendar.ics", params={"include_closed": True}).text
        assert "STATUS:CANCELLED" in closed and "VALARM" not in closed
        assert f"UID:{oid}" not in client.get("/api/obligations/calendar.ics").text

        _ok(client.delete(f"/api/contracts/{contract}", params={"confirmed": True}))
        archived = _ok(client.get("/api/obligations"))
        assert archived["items"] == [] and len(archived["notifications"]) == 1
        assert archived["notifications"][0]["contract_archived"] is True
        assert _ok(client.post(endpoint))["created_count"] == 0


def test_matrix_preserves_amounts_and_blocks_incompatible_or_ocr_comparison():
    def review(rid, clause, *, ocr=False):
        return {"review_id": rid, "filename": rid + ".txt", "rule_result": {"text": clause,
            "input_ocr_used": ocr, "clauses": [{"text": clause, "start_offset": 0, "end_offset": len(clause)}]}}

    first = review("left", "合同总价（含税）人民币100元。")
    for right, inspect in [
        (review("right", "合同总价（不含税）100美元。"), "100美元"),
        (review("right", "合同总价（含税）人民币100元，预付款人民币20元。"), "人民币20元"),
    ]:
        result = build_contract_matrix([first, right])
        amount = next(row for row in result["rows"] if row["key"] == "contract_amount")
        assert amount["needs_review"] and not amount["has_diff"]
        assert inspect in amount["evidence"][1]["amount_candidates"]
        assert "review_id=right" in evidence_url(amount["evidence"][1]["sources"][0])
    same = review("right", "合同总价（含税）人民币110元。")
    comparable = next(row for row in build_contract_matrix([first, same])["rows"] if row["key"] == "contract_amount")
    assert comparable["has_diff"] and not comparable["needs_review"]
    same["rule_result"]["input_text_source"] = "mixed_ocr"
    scanned = next(row for row in build_contract_matrix([first, same])["rows"] if row["key"] == "contract_amount")
    assert scanned["needs_review"]


def test_statutes_keep_version_views_and_full_hit_count(tmp_path):
    fp = tmp_path / "data/processed/laws.jsonl"
    fp.parent.mkdir(parents=True)
    rows = [{"record_id": f"law-{i}", "article_number": "第一条", "text": "同名法规 测试条文 <b>",
             "law_metadata": {"law_name": "同名法规", "status": state, "version_date": f"202{i}-01-01"},
             "source": {"dataset": "隔离夹具", "upstream_url": "https://example.invalid/law"}}
            for i, state in [(1, "失效"), (2, "有效")]]
    fp.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows), encoding="utf-8")
    capped = search_local_statutes("测试 条文", root=tmp_path, limit=1)
    assert capped["total_hits"] == 2 and len(capped["items"]) == 1
    all_hits = search_local_statutes("测试 条文", root=tmp_path)
    html = render_statute_lookup_html(all_hits)
    assert all(label in html for label in ("失效", "有效", "2021-01-01", "2022-01-01", "时效待核", "&lt;b&gt;"))
    assert not search_local_statutes("不存在的夹具词", root=tmp_path)["items"]


def test_word_preview_and_exports_share_the_safe_plan():
    repeated = "第一条 重复的交付条件。"
    unique = "第二条 唯一的完整正文。"
    document = Document()
    document.add_paragraph(repeated)
    document.add_table(rows=1, cols=1).cell(0, 0).text = repeated
    document.add_paragraph(unique)
    document.add_paragraph("签署日期：____年____月____日")
    document.add_paragraph("交付地点：____")
    source = BytesIO()
    document.save(source)
    clauses = [repeated, unique, "第三条 文档中没有这个段落。"]
    result = {"rule_result": {"clauses": [{"text": line} for line in clauses]}, "llm_multi_agent": {"rewrites": [
        {"clause_index": i, "original_excerpt": line, "proposed_clause": f"测试修订 {i}"}
        for i, line in enumerate(clauses)]}}
    original = source.getvalue()
    options = {"source_docx_bytes": original, "selected_rewrite_indices": [0, 1, 2]}
    plan = preview_docx_rewrites(result, **options)
    preview = render_rewrites_redline_preview_html(result, applications=plan)
    revised = Document(BytesIO(build_revised_docx(result, **options)))
    assert "未应用 · 完整段落重复" in preview and "未应用 · 无法确认完整段落" in preview
    assert "替换正文" in preview and revised.paragraphs[1].text == "测试修订 1"
    assert revised.paragraphs[0].text == repeated and revised.tables[0].cell(0, 0).text == repeated
    assert all(p.text not in {"测试修订 0", "测试修订 2"} for p in revised.paragraphs)
    follow_up = Document(BytesIO(build_completed_docx(result, **options,
                         blank_fills={"签署日期": "2026-12-01", "交付地点": r"C:\\交付点"})))
    assert "签署日期：____年____月____日" in [p.text for p in follow_up.paragraphs]
    assert r"交付地点：C:\\交付点" in [p.text for p in follow_up.paragraphs]
