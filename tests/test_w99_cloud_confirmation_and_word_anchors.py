"""验证云端接口逐次确认与 Word 改写建议的原文锚点。"""
from io import BytesIO
from unittest.mock import Mock
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from docx import Document

from src.services.docx_export import build_annotated_docx, preview_docx_rewrites
from tests.test_w90_matrix_amendment_statutes_backup import _isolated_app, _register_and_login


def test_seven_cloud_endpoints_validate_confirmation_for_every_request(monkeypatch):
    cases = (
        ("/api/analytics/executive-brief", "generate_executive_brief", {}),
        ("/api/compare/llm-analysis", "analyze_comparison_llm", {"left_id": "a", "right_id": "b"}),
        ("/api/review/a/qa", "ask_review_question", {"question": "如何修改？"}),
        ("/api/review/a/draft-missing", "draft_missing_clauses", {}),
        ("/api/review/batch/cross-analysis", "analyze_batch_conflicts", {"review_ids": ["a", "b"]}),
        ("/api/contracts/a/obligations-llm", "extract_contract_obligations_llm", {}),
        ("/api/review/a/negotiation-letter", "generate_negotiation_letter", {}),
    )
    with _isolated_app() as (client, _service, _db, app, _root):
        _register_and_login(client, "w99-consent")
        for url, method, payload in cases:
            handler = Mock(return_value={"status": "fixture"})
            monkeypatch.setattr(app.state.workspace, method, handler)
            unconfirmed = [client.post(url), client.post(url, json=payload)]
            unconfirmed.extend(client.post(url, json={**payload, "confirmed_cloud": value})
                               for value in (False, None, "true", 1))
            for response in unconfirmed:
                assert response.status_code == 422, (url, response.text)
                assert response.json()["detail"]["code"] == "cloud_confirmation_required"
            handler.assert_not_called()
            requested = client.post(url, json={**payload, "confirmed_cloud": True})
            assert requested.status_code == 200, (url, requested.text)
            assert client.post(url, json=payload).status_code == 422
            handler.assert_called_once()


def test_annotated_word_uses_the_preview_plan_and_retains_pending_suggestions():
    original = Document()
    title = "系统验收合同"
    repeated = "第一条 双方按约定交付。"
    unique = "第二条 甲方书面确认验收。"
    in_table = "第三条 表格中的条件。"
    competing = "第四条 同时勾选两条修改。"
    missing = "第五条 未出现在原文。"
    main_paragraphs = [title, repeated, repeated, unique, competing]
    for text in main_paragraphs:
        original.add_paragraph(text)
    original.add_table(rows=1, cols=1).cell(0, 0).text = in_table
    source = BytesIO()
    original.save(source)

    clauses = (repeated, unique, in_table, competing, missing)
    indices = (0, 1, 2, 3, 3, 4, None)
    result = {"rule_result": {"clauses": [{"text": text} for text in clauses]}, "llm_multi_agent": {"rewrites": [
        {"clause_index": index, "original_excerpt": clauses[index] if index is not None else "",
         "target_label": f"验收建议{n}", "proposed_clause": f"验收替换文字{n}"}
        for n, index in enumerate(indices)
    ]}}
    options = {"source_docx_bytes": source.getvalue(), "rewrite_overrides": {1: "人工调整后的验收条款"}}
    plan = preview_docx_rewrites(result, **options)
    annotated = build_annotated_docx(result, include_revision_appendix=False, **options)

    assert [p.text for p in Document(BytesIO(annotated)).paragraphs][:len(main_paragraphs)] == main_paragraphs
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with ZipFile(BytesIO(annotated)) as archive:
        xml = ET.fromstring(archive.read("word/document.xml"))
        comments = ET.fromstring(archive.read("word/comments.xml"))
    paragraphs = list(xml.find(w + "body").iter(w + "p"))
    anchors = {node.get(w + "id"): "".join(t.text or "" for t in p.iter(w + "t"))
               for p in paragraphs for node in p.findall(w + "commentRangeStart")}
    rewrites = [c for c in comments.findall(w + "comment") if c.get(w + "author", "").startswith("立场改写Agent")]
    assert len(rewrites) == len(indices)
    for n, comment in enumerate(rewrites):
        text = "".join(t.text or "" for t in comment.iter(w + "t"))
        anchor = anchors[comment.get(w + "id")]
        if n == 1:
            assert plan[n]["outcome"] == "替换正文" and anchor == unique
            assert "人工调整后的验收条款" in text
        else:
            assert anchor not in [*main_paragraphs, in_table]
            assert plan[n]["outcome"] in anchor and "请人工核对" in text
