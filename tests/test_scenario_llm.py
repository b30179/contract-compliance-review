"""Offline tests for the LLM scenario classification layer.

No network and no real provider call: the transport is injected and the ledger
is redirected to a throwaway directory under .runtime.
"""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
import shutil
import uuid

import pytest

from src.agents import scenario_llm
from src.services.llm import DEEPSEEK_BASE_URL, DEEPSEEK_MODEL, AdviceValidationError, LLMConfig

ROOT = Path(__file__).resolve().parents[1]
LABELS = ("销售", "采购", "服务", "雇佣", "合作")
CONTRACT = "甲方与乙方签订本技术服务合同，乙方提供系统开发与维护服务，甲方支付服务费。"


def _config(ledger_dir: Path, **overrides) -> LLMConfig:
    base = dict(enabled=True, approved=True, budget_cny=Decimal("2"), max_requests=5,
                api_key="test-key-not-a-real-secret", provider="deepseek", protocol="openai",
                model=DEEPSEEK_MODEL, base_url=DEEPSEEK_BASE_URL,
                ledger_dir=ledger_dir, timeout_seconds=5.0, authorization_scope="W3.1")
    base.update(overrides)
    return LLMConfig(**base)


def _answer(label: str = "服务", confidence: float = 0.8, evidence: str = "乙方提供系统开发与维护服务",
            reason: str = "合同标题与正文均为技术服务约定") -> str:
    return json.dumps({"classification": {"label": label, "confidence": confidence,
                                          "evidence": evidence, "reason": reason}},
                      ensure_ascii=False)


def _transport(content: str, recorder: list):
    def send(url, body, headers, timeout_seconds):
        recorder.append({"url": url, "body": body, "headers": headers})
        return {"model": DEEPSEEK_MODEL,
                "choices": [{"message": {"content": content}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150}}
    return send


def test_parse_classification_accepts_valid_answer():
    decision = scenario_llm.parse_classification(_answer(), CONTRACT, LABELS)
    assert decision["label"] == "服务"
    assert decision["confidence"] == 0.8
    assert decision["evidence"] in CONTRACT


@pytest.mark.parametrize("content,code", [
    ("not json at all", "scenario_invalid_json"),
    (json.dumps({"classification": {"label": "其他", "confidence": 0.5, "evidence": CONTRACT,
                                     "reason": "像其他类"}}), "scenario_invalid_label"),
    (json.dumps({"classification": {"label": "服务", "confidence": 0.5, "evidence": "合同里没有这句话",
                                     "reason": "猜测"}}), "scenario_evidence_not_substring"),
    (json.dumps({"classification": {"label": "服务", "confidence": 3, "evidence": CONTRACT,
                                     "reason": "把握很大"}}), "scenario_invalid_confidence"),
    (json.dumps({"classification": {"label": "服务", "confidence": 0.5, "evidence": CONTRACT,
                                     "reason": "该合同违法"}}), "scenario_reason_forbidden_conclusion"),
])
def test_parse_classification_rejects_bad_answers(content, code):
    with pytest.raises(AdviceValidationError) as error:
        scenario_llm.parse_classification(content, CONTRACT, LABELS)
    assert error.value.args[0] == code


def test_llm_classification_writes_ledger_and_returns_llm_method(tmp_path):
    ledger_dir = ROOT / ".runtime" / ("test-ledger-" + uuid.uuid4().hex)
    recorder: list = []
    try:
        decision = scenario_llm.classify_scenario_llm(
            CONTRACT, labels=LABELS, config=_config(ledger_dir),
            transport=_transport(_answer(), recorder))
        assert decision["method"] == scenario_llm.LLM_SCENARIO_METHOD
        assert decision["label"] == "服务"
        assert decision["evidence"][0]["source"] == "LLM 场景分类"
        assert decision["llm"]["succeeded"] is True
        assert decision["llm"]["ledger_record"] == "request-1.json"
        assert len(recorder) == 1
        assert recorder[0]["headers"]["Authorization"] == "Bearer test-key-not-a-real-secret"
        record = json.loads((ledger_dir / "request-1.json").read_text(encoding="utf-8"))
        assert record["status"] == "success"
        assert record["attempted_calls"] == 1
        assert record["successful_calls"] == 1
        assert record["authorization_scope"] == "W3.1"
    finally:
        shutil.rmtree(ledger_dir, ignore_errors=True)


def test_llm_classification_fallback_when_not_authorized():
    ledger_dir = ROOT / ".runtime" / ("test-ledger-" + uuid.uuid4().hex)
    try:
        decision = scenario_llm.classify_scenario_with_llm(
            CONTRACT, labels=LABELS,
            config=_config(ledger_dir, approved=False))
        assert decision["method"] == scenario_llm.FALLBACK_METHOD
        assert decision["fallback_reason"] == "scenario_llm_not_authorized"
        assert decision["llm"]["attempted"] is False
        assert not ledger_dir.exists()
    finally:
        shutil.rmtree(ledger_dir, ignore_errors=True)


def test_llm_classification_fallback_records_failure_code(tmp_path):
    ledger_dir = ROOT / ".runtime" / ("test-ledger-" + uuid.uuid4().hex)
    recorder: list = []
    try:
        decision = scenario_llm.classify_scenario_with_llm(
            CONTRACT, labels=LABELS, config=_config(ledger_dir),
            transport=_transport(_answer(label="其他"), recorder))
        assert decision["method"] == scenario_llm.FALLBACK_METHOD
        assert decision["fallback_reason"] == "scenario_invalid_label"
        assert decision["llm"]["attempted"] is True
        record = json.loads((ledger_dir / "request-1.json").read_text(encoding="utf-8"))
        assert record["status"] == "failed"
        assert record["failure_code"] == "scenario_invalid_label"
    finally:
        shutil.rmtree(ledger_dir, ignore_errors=True)


def test_parse_classification_accepts_whitespace_normalized_evidence():
    spaced = "乙方提供系统开发与维护服务"
    decision = scenario_llm.parse_classification(
        _answer(evidence=spaced), CONTRACT.replace("系统开发", "系统 开发"), LABELS)
    assert decision["evidence_match"] == "normalized"


def test_parse_classification_marks_exact_evidence():
    decision = scenario_llm.parse_classification(_answer(), CONTRACT, LABELS)
    assert decision["evidence_match"] == "exact"


def test_supervisor_routes_through_llm_classification_when_enabled(monkeypatch):
    from src.agents import supervisor
    calls: list = []

    def fake(text, **kwargs):
        calls.append(text)
        return {"label": "服务", "method": scenario_llm.LLM_SCENARIO_METHOD, "confidence": 0.9,
                "evidence": [{"signal": "技术开发", "source": "LLM 场景分类", "weight": 0.9}],
                "reason": "测试用假响应", "policy": supervisor.policy_for("服务"),
                "llm": {"attempted": True, "succeeded": True}}

    monkeypatch.setattr("src.agents.scenario_llm.classify_scenario_with_llm", fake)
    monkeypatch.setenv("CONTRACT_REVIEW_SCENARIO_LLM", "1")
    update = supervisor._resolve_scenario({"text": CONTRACT}, stage="unit")
    assert update["scenario"] == "服务"
    assert update["scenario_method"] == scenario_llm.LLM_SCENARIO_METHOD
    assert update["scenario_llm"]["succeeded"] is True
    assert calls == [CONTRACT]


def test_supervisor_keeps_deterministic_layer_when_flag_is_off(monkeypatch):
    from src.agents import supervisor

    def fake(text, **kwargs):
        raise AssertionError("LLM 路径不应被调用")

    monkeypatch.setattr("src.agents.scenario_llm.classify_scenario_with_llm", fake)
    monkeypatch.delenv("CONTRACT_REVIEW_SCENARIO_LLM", raising=False)
    update = supervisor._resolve_scenario({"text": CONTRACT}, stage="unit")
    assert update["scenario_method"] != scenario_llm.LLM_SCENARIO_METHOD
    assert update["scenario_llm"] == {}


def test_supervisor_honours_human_override_over_llm(monkeypatch):
    from src.agents import supervisor

    def fake(text, **kwargs):
        raise AssertionError("人工指定类型时不应调用 LLM")

    monkeypatch.setattr("src.agents.scenario_llm.classify_scenario_with_llm", fake)
    monkeypatch.setenv("CONTRACT_REVIEW_SCENARIO_LLM", "1")
    update = supervisor._resolve_scenario(
        {"text": CONTRACT, "scenario_override": "采购"}, stage="unit")
    assert update["scenario"] == "采购"
