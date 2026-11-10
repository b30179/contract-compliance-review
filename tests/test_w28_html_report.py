from html.parser import HTMLParser
import json

from scripts import w28_html_report as exporter
from src.agents.report_generator import CANDIDATE_LAW_NOTICE, LAW_CURRENCY_NOTICE, report_generator


def state():
    return {"title": "公开条款测试", "mode": "rule_based", "review_date": "2026-11-01",
            "compliance_result": {"status": "success", "risk_score": 80, "findings": [{
                "clause_type": "责任免除", "risk_level": "高", "text": "测试条款片段", "opinion": "待复核意见",
                "start_offset": 0, "end_offset": 6,
                "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION", "matched_text": "测试条款片段"}],
                "candidates": [{"candidate_only": True, "law_title": "示例法规", "article_number": "第一条",
                                "similarity": 0.7, "text": "候选条文片段",
                                "source": {"dataset": "fixture", "upstream_url": "https://example.invalid/public"}}],
            }]}}


def test_html_reuses_exact_markdown_warnings_and_basis():
    saved = state()
    markdown = report_generator(saved)["report_result"]["markdown"]
    html = exporter.render_html({"rule_result": saved})
    for note in (CANDIDATE_LAW_NOTICE, LAW_CURRENCY_NOTICE):
        assert note in markdown and note in html
    for value in ("规则风险指数：80/100", "测试条款片段", "待复核意见", "是否适用需人工确认", "未复核",
                  "候选条文片段", "R-ABSOLUTE-EXEMPTION", "src/agents/compliance_checker.py",
                  "https://example.invalid/public"):
        assert value in html


def test_source_text_is_escaped_and_has_no_active_elements():
    saved = state()
    saved["title"] = '"><script src="https://example.invalid/x"></script>'
    f = saved["compliance_result"]["findings"][0]
    f["text"] = '<img src="https://example.invalid/p" onerror="alert(1)">'
    f["candidates"][0]["text"] = "</style><iframe src=x></iframe>"
    html = exporter.render_html(saved)
    found = []

    class Tags(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag in {"script", "img", "iframe", "link", "form"}:
                found.append(tag)
            found.extend(key for key, _ in attrs if key in {"src", "href", "action"} or key.startswith("on"))

    Tags().feed(html)
    assert not found
    assert "&lt;script" in html and "&lt;img" in html and "&lt;iframe" in html
    assert "Content-Security-Policy" in html and "default-src" in html


def test_failed_review_shows_unknown_score_and_preserves_offline_status():
    failed = {"mode": "rule_based", "compliance_result": {"status": "skipped", "risk_score": None},
              "errors": [{"stage": "抽取", "message": "读取失败"}]}
    html = exporter.render_html(failed)
    assert "审查未完成" in html and "未判定（null）" in html
    assert "读取失败" in html and "未复核" in html
    assert LAW_CURRENCY_NOTICE in html


def test_cli_writes_only_a_new_local_html_file(tmp_path, monkeypatch):
    monkeypatch.setattr(exporter, "ROOT", tmp_path)
    monkeypatch.setattr(exporter, "OUTPUT_ROOT", tmp_path / ".runtime/reports")
    src = tmp_path / "public.json"
    src.write_bytes(json.dumps(state(), ensure_ascii=False).encode())
    assert exporter.main([str(src)]) == 0
    out = tmp_path / ".runtime/reports/public.html"
    first = out.read_bytes()
    assert exporter.main([str(src)]) == 2
    assert out.read_bytes() == first
    assert exporter.main([str(src), "--out", str(tmp_path / "outside.html")]) == 2
    assert not (tmp_path / "outside.html").exists()
