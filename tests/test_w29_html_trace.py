from html.parser import HTMLParser
import json
import socket

import pytest

from scripts import w28_html_report as exporter


def snapshot(query, law, number):
    return {"title": "公开溯源测试", "review_date": "2026-11-01", "mode": "rule_based",
            "compliance_result": {"status": "success", "findings": [{
                "text": query, "clause_index": 0, "clause_type": "其他",
                "start_offset": 12, "end_offset": 12 + len(query),
                "candidates": [{"candidate_only": True, "law_title": law, "article_number": number,
                                "as_of": "2026-11-01", "source_fingerprint": "b" * 64, "similarity": 0.35,
                                "matched_bigrams": ["依照", "条例"], "bigram_overlap_count": 3,
                                "law_metadata": {"status": "现行有效", "publish_date": "2019-04-23",
                                                 "effective_date": "2019-11-01", "version_date": "2019-04-23"},
                                "text": "公开候选条文。"}],
            }]}}


@pytest.mark.parametrize(("query", "title", "number", "label"), [
    ("依照《保险法》第17条。", "中华人民共和国保险法", "第十七条", "直配（同一标题与条号）"),
    ("依照《征补条例》第三条。", "国有土地上房屋征收与补偿条例", "第三条", "alias（标题别名）"),
    ("依照《合同法》第三条。", "中华人民共和国民法典", "第六条", "supersession（继受标题线索，条号另核）"),
    ("依照《农村土地承包法（2018修正）》第六条。", "中华人民共和国农村土地承包法", "第七条", "version（时点版本线索，条号另核）"),
    ("依照《保险法》第十六条。", "中华人民共和国保险法", "第十七条", "词法召回（未关联引用规则）"),
    ("依照《商标法（2013修正）》第七条。", "中华人民共和国商标法", "第七条", "词法召回（未关联引用规则）"),
])
def test_citation_trace_preserves_query_rank_similarity_and_confirmation(query, title, number, label):
    html = exporter.render_html(snapshot(query, title, number))
    for token in (label, query, "条款记录 1 · 原文召回 · 第 1 位", "0.35", "字符 [12, ",
                  "b" * 64, "候选 ·", "是否适用需人工确认", "未复核"):
        assert token in html


def test_missing_citation_map_keeps_offline_report_and_marks_unresolved_trace(monkeypatch):
    def missing_map():
        raise FileNotFoundError("测试夹具缺少引用映射")

    monkeypatch.setattr(exporter, "load_citation_map", missing_map)
    state = snapshot("依照《保险法》第17条。", "中华人民共和国保险法", "第十七条")
    html = exporter.render_html(state)
    assert "引用映射文件缺失，未重新解析" in html
    assert "中华人民共和国保险法 第十七条" in html
    assert "公开候选条文。" in html
    assert "b" * 64 in html
    assert "是否适用需人工确认" in html
    assert "直配（同一标题与条号）" not in html


def test_scenario_extra_displays_saved_query_without_guessing_original_rank():
    state = snapshot("原文依照本合同。", "中华人民共和国民法典", "第六条")
    candidates = state["compliance_result"]["findings"][0]["candidates"]
    candidates.append({**candidates[0], "scenario_extra": True, "scenario_term": "费用支付"})
    html = exporter.render_html(state)
    assert "场景词补充召回 · 列表第 2 位 · 原召回位次未记录" in html
    assert "场景查询词</dt><dd>费用支付" in html
    assert html.count("词法相似度 0.35 · 是否适用需人工确认") == 2


def test_future_version_is_not_shown_as_a_verified_version_trace():
    state = snapshot("依照《农村土地承包法（2018修正）》第六条。", "中华人民共和国农村土地承包法", "第七条")
    candidate = state["compliance_result"]["findings"][0]["candidates"][0]
    candidate["law_metadata"]["effective_date"] = "2027-01-01"
    html = exporter.render_html(state)
    assert "version（时点版本线索" not in html
    assert "词法召回（未关联引用规则）" in html


def test_export_is_readable_with_network_disabled_and_has_no_resources(tmp_path, monkeypatch):
    monkeypatch.setattr(exporter, "ROOT", tmp_path)
    monkeypatch.setattr(exporter, "OUTPUT_ROOT", tmp_path / ".runtime/reports")

    def deny(*args, **kwargs):
        pytest.fail("offline export tried to open a socket")

    monkeypatch.setattr(socket, "socket", deny)
    state = snapshot("依照《合同法》第三条。", "中华人民共和国民法典", "第六条")
    path = tmp_path / "state.json"
    path.write_bytes(json.dumps(state, ensure_ascii=False).encode("utf-8"))
    assert exporter.main([str(path)]) == 0
    html = (exporter.OUTPUT_ROOT / "state.html").read_text(encoding="utf-8")
    found = []

    class Resources(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag in {"link", "img", "script", "iframe", "object", "embed", "form", "audio", "video"}:
                found.append(tag)
            found.extend(key for key, _ in attrs if key in {"src", "href", "srcset", "action"}
                         or key.startswith("on"))

    Resources().feed(html)
    assert not found
    assert "default-src" in html and "是否适用需人工确认" in html
    assert "https://www.court.gov.cn/zixun/xiangqing/233181.html" in html
