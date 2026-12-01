"""修订版来源、签核隔离与版本待办验收。"""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Event
from uuid import uuid4

from src.version_diff.service import compare_reviews
from tests.test_w90_matrix_amendment_statutes_backup import _isolated_app, _register_and_login


RISK_TEXT = "第一条 责任限制：在任何情况下，甲方不承担任何责任。"


def submit_text(client, title, text, **fields):
    return client.post("/api/review/text", json={"title": title, "text": text, **fields})


def test_revision_tracks_exact_pair_signoff_and_pending_review(monkeypatch):
    with _isolated_app() as (client, service, _, _, _):
        _register_and_login(client, "w93-owner")
        first = submit_text(client, "第一稿", RISK_TEXT).raise_for_status().json()["review_id"]
        first_path = f"/api/review/{first}"
        contract = client.get(first_path).json()["db_contract_id"]
        first_finding = client.get(first_path + "/findings").raise_for_status().json()["items"][0]["finding_id"]
        signed = client.post(first_path + "/signoff", json={
            "decision": "conditional_approve", "conditions": ["核对原版交付记录"],
        }).raise_for_status().json()

        def actions():
            return client.get("/api/dashboard/action-center").raise_for_status().json()["groups"]

        pending = actions()["pending_reviews"]
        assert len(pending) == 1 and pending[0]["review_id"] == first
        assert f"finding_id={first_finding}" in pending[0]["action_url"]
        client.put(f"{first_path}/findings/{first_finding}/human-review",
                   json={"note": "仅对第一稿有效的复核意见", "confirmed": True}).raise_for_status()
        assert actions()["pending_reviews"] == []
        assert actions()["high_medium_reviews"][0]["review_id"] == first

        second = submit_text(client, "第二稿", "第一条 责任限制：双方按约定承担违约责任。",
                             contract_id=contract, base_review_id=first).raise_for_status().json()["review_id"]
        assert client.get(f"/api/review/{second}").json()["version_origin"]["source_review_id"] == first
        assert client.get(f"/api/review/{second}/signoff").json()["decision"] == "pending"
        assert client.get(first_path + "/signoff").json()["conditions"] == signed["conditions"]

        entered, resume = Event(), Event()
        original = service.review_bytes

        def pause_on_third(data, filename, **kwargs):
            if filename == "第三稿.txt":
                entered.set()
                assert resume.wait(30)
            return original(data, filename, **kwargs)

        monkeypatch.setattr(service, "review_bytes", pause_on_third)
        with ThreadPoolExecutor(max_workers=1) as executor:
            submitted = executor.submit(submit_text, client, "第三稿", RISK_TEXT + "\n第二条 另行核对验收。",
                                        contract_id=contract, base_review_id=second)
            try:
                assert entered.wait(30)
                pair = {"left_id": first, "right_id": second}
                saved = client.post("/api/compare", json=pair).raise_for_status().json()
            finally:
                resume.set()
            third = submitted.result().raise_for_status().json()["review_id"]
        assert saved["comparison_saved"]
        reopened = client.get("/api/compare", params=pair).raise_for_status().json()
        assert reopened == saved
        assert [reopened[side]["review_id"] for side in ("left", "right")] == [first, second]
        assert client.get(first_path + "/findings").json()["items"][0]["note"] == "仅对第一稿有效的复核意见"
        assert client.get(f"/api/review/{third}/findings").json()["items"][0]["status"] == "pending"
        pending = actions()["pending_reviews"]
        assert [item["review_id"] for item in pending] == [third]
        assert first in {item["review_id"] for item in actions()["high_medium_reviews"]}

        due = (date.today() + timedelta(days=5)).isoformat()
        obligation = client.post("/api/obligations", json={
            "contract_id": contract, "description": "按约定验收", "due_date": due, "source_note": "测试日期依据",
        }).raise_for_status().json()
        assert actions()["due_obligations"][0]["action_url"].endswith("obligation_id=" + obligation["id"])

        unrelated = submit_text(client, "其他合同", "第一条 另一主体签约。").raise_for_status().json()["review_id"]
        assert submit_text(client, "错绑", "正文", contract_id=contract, base_review_id=unrelated).status_code == 422
        assert submit_text(client, "错号", "正文", contract_id=contract, base_review_id=str(uuid4())).status_code == 404
        _register_and_login(client, "w93-foreign")
        assert submit_text(client, "越权", "正文", contract_id=contract, base_review_id=first).status_code == 404
        assert client.get("/api/compare", params=pair).status_code == 404


def test_amendment_explicitly_links_or_creates_standalone_with_source():
    with _isolated_app() as (client, _, _, _, _):
        _register_and_login(client, "w93-amend")
        original = submit_text(client, "原合同", RISK_TEXT).raise_for_status().json()["review_id"]
        contract = client.get(f"/api/review/{original}").json()["db_contract_id"]
        request = f"/api/review/{original}/amendment"
        body = {"output_format": "review", "custom_clauses": "双方核对交付记录。"}
        for association in ("linked", "standalone"):
            draft = client.post(request, json={**body, "association": association}).raise_for_status().json()["review_id"]
            persisted = client.get(f"/api/review/{draft}").raise_for_status().json()
            assert (persisted["db_contract_id"] == contract) == (association == "linked")
            assert persisted["version_origin"] == {"kind": "supplement", "association": association,
                                                  "source_review_id": original, "source_contract_id": contract}
            assert client.get(f"/api/review/{draft}/signoff").json()["decision"] == "pending"
        assert client.post(request, json={**body, "association": "other"}).status_code == 422


def test_comparison_marks_uncertain_basis_and_repeated_clause_alignment():
    def review(identifier, mode, law_date, text):
        return {"review_id": identifier, "db_contract_id": "fixture", "mode": mode,
                "rule_result": {"text": text, "compliance_result": {"rag": {"as_of": law_date}}}}

    left = review("v1", "rule_based", "2026-12-01", "第一条 设备验收。\n第一条 资料交付。")
    right = review("v2", "llm", "2026-12-02", "第一条 设备验收。\n第一条 交付后确认。")
    result = compare_reviews(left, right)
    assert result["risk_comparable"] is False
    assert len(result["comparability_warnings"]) == 3
    assert any(row["alignment_needs_review"] for row in result["clause_diff"])
    assert all(row["risk_changed"] is None for row in result["clause_diff"])
