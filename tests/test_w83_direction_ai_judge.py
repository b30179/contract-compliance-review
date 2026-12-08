"""W83 方向层异构多模型交叉仲裁（LLM-as-a-Judge）与双口径评测单元测试。"""
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from scripts.w83_direction_ai_judge import (
    DEFAULT_BLIND_CSV,
    DEFAULT_LAWS_JSONL,
    DEFAULT_R2_CSV,
    DEFAULT_REGULATIONS_JSONL,
    DEFAULT_RULE_CARD,
    _read_csv_rows,
    adjudicate_benchmark,
    evaluate_predictions,
    load_statute_texts,
    validate_judge_decision,
    write_outputs,
)
from src.services.llm_engine import LLMRuntimeConfig


def test_validate_judge_decision_enforces_enums_and_exact_substring():
    clause = "在本合同效力中止期间，我们不承担保险责任。"
    valid = validate_judge_decision(
        {
            "obligor": "保险人",
            "direction": "免除",
            "condition": "不成立",
            "evidence": "我们不承担保险责任。",
            "chosen_option": "B",
            "rule_refs": ["规则2", "规则3"],
            "rationale": "第三十七条规范复效与满二年解除，而非第三十六条中止免责。",
        },
        clause,
    )
    assert valid["obligor"] == "保险人" and valid["evidence"] == "我们不承担保险责任。"

    # 三字段核心全不确定时强制清空 evidence
    cleared = validate_judge_decision(
        {
            "obligor": "不确定",
            "direction": "不确定",
            "condition": "不成立",
            "evidence": "任意摘录",
            "chosen_option": "A",
            "rationale": "依据不足。",
        },
        clause,
    )
    assert cleared["evidence"] == ""

    with pytest.raises(ValueError, match="obligor 越界"):
        validate_judge_decision(
            {"obligor": "第三方律师", "direction": "免除", "condition": "不成立", "rationale": "bad"},
            clause,
        )

    with pytest.raises(ValueError, match="非条款精确连续子串"):
        validate_judge_decision(
            {
                "obligor": "保险人",
                "direction": "免除",
                "condition": "不成立",
                "evidence": "编造的不存在条款原句",
                "rationale": "bad",
            },
            clause,
        )


def test_load_statute_texts_covers_both_laws_and_regulations():
    for source in (DEFAULT_LAWS_JSONL, DEFAULT_REGULATIONS_JSONL):
        with source.open(encoding="utf-8") as stream:
            assert stream.readline().strip(), source
    blind_rows = _read_csv_rows(DEFAULT_BLIND_CSV)
    statutes = load_statute_texts(blind_rows)
    for rid in (
        "china-law:1978",
        "china-law:1958",
        "china-law:1953",
        "china-law:2000",
        "yuki-regulation:688b7a5a89f0b7b1f48f190dbf3b0b50",
    ):
        assert rid in statutes
        assert len(statutes[rid]["text"]) >= 30
    assert "免除保险人责任的条款" in statutes["yuki-regulation:688b7a5a89f0b7b1f48f190dbf3b0b50"]["text"]


def test_adjudicate_conflicts_with_mock_transport_keeps_same_text_group_consistent(tmp_path):
    blind_rows = _read_csv_rows(DEFAULT_BLIND_CSV)
    r2_rows = _read_csv_rows(DEFAULT_R2_CSV)
    # 构造带 B-RS-02/D-002 冲突的合成 R1，检验同文本组必然一致且绝无 human_* 列
    r1_rows = []
    for row in r2_rows:
        r1_rows.append({
            "sample_id": row["sample_id"],
            "yuki_obligor": "不确定" if row["sample_id"] in {"B-RS-02", "D-002"} else row["codex_obligor"],
            "yuki_direction": "不确定" if row["sample_id"] in {"B-RS-02", "D-002"} else row["codex_direction"],
            "yuki_condition": row["codex_condition"],
            "yuki_evidence": row["codex_evidence"],
            "yuki_note": "合成测试对照项",
        })

    calls = 0

    def handler(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={
            "model": "deepseek-chat",
            "choices": [{"message": {"content": json.dumps({
                "obligor": "不确定",
                "direction": "不确定",
                "condition": "成立",
                "evidence": "",
                "chosen_option": "synthesis",
                "rule_refs": ["规则7"],
                "rationale": "该条为免责条款类型列举且无主体承担义务，故方向与主体判不确定，但对应司法解释条文前提成立。",
            }, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 200, "completion_tokens": 80, "total_tokens": 280},
        })

    statutes = load_statute_texts(blind_rows)
    consensus_rows, logs = adjudicate_benchmark(
        blind_rows=blind_rows,
        r1_rows=r1_rows,
        r2_rows=r2_rows,
        statutes=statutes,
        rule_card_text=DEFAULT_RULE_CARD.read_text(encoding="utf-8"),
        config=LLMRuntimeConfig(enabled=True, provider="deepseek", model="deepseek-chat", api_key="sk-w83-test"),
        transport=httpx.MockTransport(handler),
    )

    assert len(consensus_rows) == 20
    # B-RS-02 与 D-002 同文本仅发起 1 次裁判调用且结果完全一致
    assert calls == 1 and len(logs) == 1
    by_id = {r["sample_id"]: r for r in consensus_rows}
    assert by_id["B-RS-02"]["ai_consensus_obligor"] == by_id["D-002"]["ai_consensus_obligor"] == "不确定"
    assert by_id["B-RS-02"]["ai_consensus_condition"] == by_id["D-002"]["ai_consensus_condition"] == "成立"

    payload = {
        "benchmark_type": "model_judge_consensus",
        "is_human_ground_truth": False,
        "human_accuracy": None,
        "api_leak": "sk-w83-test",
    }
    csv_path, json_path = write_outputs(tmp_path, consensus_rows, payload, api_key="sk-w83-test")
    csv_header = csv_path.read_text(encoding="utf-8-sig").splitlines()[0]
    assert "human_" not in csv_header
    saved_json = json.loads(json_path.read_text(encoding="utf-8"))
    assert saved_json["is_human_ground_truth"] is False
    assert saved_json["human_accuracy"] is None
    assert "sk-w83-test" not in json_path.read_text(encoding="utf-8")


def test_metrics_calculation_reports_both_row_and_unique_group_denominators():
    blind_rows = _read_csv_rows(DEFAULT_BLIND_CSV)
    r2_rows = _read_csv_rows(DEFAULT_R2_CSV)
    r2_map = {r["sample_id"]: r for r in r2_rows}
    consensus = [
        {
            "sample_id": r["sample_id"],
            "dataset": r["dataset"],
            "clause_text": r["clause_text"],
            "candidate_record_id": r["candidate_record_id"],
            "ai_consensus_obligor": r2_map[r["sample_id"]]["codex_obligor"],
            "ai_consensus_direction": r2_map[r["sample_id"]]["codex_direction"],
            "ai_consensus_condition": r2_map[r["sample_id"]]["codex_condition"],
        }
        for r in blind_rows
    ]
    preds = {
        r["sample_id"]: {
            "obligor": r["ai_consensus_obligor"],
            "direction": r["ai_consensus_direction"],
            "condition": r["ai_consensus_condition"],
        }
        for r in consensus
    }
    # 让重复组 B-RS-01/D-001 一处预测偏差，验证 20 行 vs 15 组去重数学差异
    preds["B-RS-01"]["direction"] = "限制"
    preds["D-001"]["direction"] = "限制"
    metrics = evaluate_predictions(consensus, preds)
    assert metrics["row_level_20"]["count"] == 20
    assert metrics["row_level_20"]["direction_hits"] == 18
    assert metrics["unique_group_level_15"]["count"] == 15
    assert metrics["unique_group_level_15"]["direction_hits"] == 14
