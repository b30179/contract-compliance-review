"""草案事实与单次云审查确认的隔离验收。"""
from io import BytesIO
from types import SimpleNamespace

import gradio as gr
import httpx
import pytest
from docx import Document

from src.services.llm_engine import LLMJsonClient, LLMRuntimeConfig
from src.ui.workspace import PAGE_PATHS, build_workspace
from tests.test_w4_readiness_ui import FixtureFacade
from tests.test_w90_matrix_amendment_statutes_backup import _isolated_app, _register_and_login


def test_amendment_draft_leaves_missing_facts_and_does_not_copy_rejected_conditions():
    with _isolated_app() as (client, _, _, _, _):
        _register_and_login(client, "w91-draft")
        source = client.post("/api/review/text", json={"text": "第一条 双方另行核对实际安排。"}).raise_for_status().json()
        base = f"/api/review/{source['review_id']}"
        path = base + "/amendment"
        assert client.post(base + "/signoff", json={"decision": "conditional_approve"}).status_code == 422
        saved = client.post(base + "/signoff", json={"decision": "reject", "conditions": ["拒绝状态的历史意见"]})
        assert saved.raise_for_status().json()["approver"] == ""

        supplement = client.post(path, json={}).raise_for_status().json()
        assert "[待填：生效日期]" in supplement["text"]
        assert "[待填：补充条款]" in supplement["text"]
        assert "责任上限" not in supplement["text"]
        assert "拒绝签署" in supplement["text"]
        assert "拒绝状态的历史意见" not in supplement["text"]
        assert "[待填：甲方]" in supplement["text"]

        renew = {"doc_type": "renewal"}
        draft = client.post(path, json=renew).raise_for_status().json()
        assert "[待填：续签月数]" in draft["text"] and "顺延 12 个月" not in draft["text"]
        for invalid in ({"extend_months": 0}, {"extend_months": 2.5}, {"extend_months": "bad"},
                        {"extend_months": True}, {"effective_date": "2027-02-29"}, {"facts_confirmed": True}):
            assert client.post(path, json={**renew, **invalid}).status_code == 422

        complete = {
            **renew, "effective_date": "2028-02-29", "extend_months": 6, "facts_confirmed": True,
            "facts": {"party_a": "甲公司", "party_b": "乙公司", "contract_amount": "按双方确认的价款附件",
                      "term_or_duration": "原期限截至 2028-02-28", "dispute_forum": "上海仲裁委员会"},
        }
        preview = client.post(path, json=complete).raise_for_status().json()
        assert not preview["missing_fields"] and preview["facts_confirmed"]
        assert preview["field_sources"]["party_a"] == {"label": "甲方", "value": "甲公司", "source": "用户填写"}
        assert "2028-02-29" in preview["text"] and "顺延 6 个月" in preview["text"]
        rendered = client.post(path, json={**complete, "output_format": "docx"}).raise_for_status()
        paragraphs = [p.text for p in Document(BytesIO(rendered.content)).paragraphs]
        assert paragraphs == [line.strip() for line in preview["text"].splitlines() if line.strip()]


def test_omitted_http_modes_are_local_and_explicit_cloud_uses_mock_transport(monkeypatch):
    outbound = []

    def transport(request):
        outbound.append(request.url.host)
        return httpx.Response(503, json={"error": "隔离替身故障"})

    original = LLMJsonClient.__init__
    monkeypatch.setattr(LLMJsonClient, "__init__",
                        lambda self, config=None, **_: original(self, config, transport=httpx.MockTransport(transport)))
    text = "第一条 责任限制：在任何情况下，甲方不承担任何责任。"
    with _isolated_app() as (client, service, _, _, _):
        service.llm_runtime_config = LLMRuntimeConfig(enabled=True, provider="deepseek", model="mock-only",
                                                      base_url="https://example.invalid/v1", api_key="fixture-only")
        for response in (
            client.post("/api/review", files={"file": ("w91.txt", text.encode(), "text/plain")}),
            client.post("/api/review/text", json={"text": text}),
            client.post("/api/templates/tpl-mutual-nda/render", json={"output_format": "review"}),
        ):
            assert response.status_code == 200, response.text
        assert outbound == []
        failed = client.post("/api/review/text", json={"text": text, "mode": "auto"}).raise_for_status().json()
        assert outbound and set(outbound) == {"example.invalid"}
        assert failed["mode"] == "rule_based"
        assert failed["rule_result"]["compliance_result"]["findings"]


def test_gradio_submission_refuses_cloud_without_current_confirmation():
    class ModeFacade(FixtureFacade):
        def upload(self, request, path, **kwargs):
            self.calls.append(kwargs["mode"])
            return {"review_id": "fixture", "rule_result": {}}

    facade = ModeFacade()
    page = build_workspace(facade)[PAGE_PATHS["upload"]]
    submit = next(fn.fn for fn in page.fns.values() if fn.fn.__name__ == "submit_upload")
    request = SimpleNamespace(query_params={})
    with pytest.raises(gr.Error, match="确认本次发送范围"):
        submit("test.txt", "auto", "", request)
    assert facade.calls == []
    submit("test.txt", "auto", "", request, confirmed_cloud=True)
    submit("test.txt", "rule_based", "", request, confirmed_cloud=False)
    assert facade.calls == ["auto", "rule_based"]
