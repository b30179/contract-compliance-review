"""W76 测试：质检反思专家（Critic）与四方交叉仲裁矩阵。"""
from __future__ import annotations

import pytest

from src.agents.critic_auditor import (
    build_arbitration_matrix,
    critic_auditor,
    critique_review,
)


def _sample_clauses() -> list[dict]:
    return [
        {"clause_index": 0, "text": "第一条 价款与支付：合同价款 100000 元，分期付款。"},
        {"clause_index": 1, "text": "第二条 免责条款：在任何情况下，甲方不承担任何赔偿责任。"},
        {"clause_index": 2, "text": "第三条 违约责任：乙方每日按合同总金额的 0.5% 支付违约金。"},
    ]


def test_critique_review_blocks_overreach_llm_claims():
    overreach_phrases = [
        "该条款必然违法，建议直接删除。",
        "此免责约定肯定无效。",
        "如涉诉对方必定败诉。",
        "违约责任100%由甲方承担。",
        "该行为属于绝对违法情形。",
        "此举已经构成犯罪。",
        "法院将直接认定无效。",
    ]
    for phrase in overreach_phrases:
        res = critique_review({
            "clauses": _sample_clauses(),
            "compliance_result": {
                "status": "success",
                "findings": [
                    {
                        "clause_index": 1,
                        "risk_level": "高",
                        "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION"}],
                        "opinion": "建议人工核查免责范围。",
                    }
                ],
            },
            "llm_result": {
                "status": "success",
                "suggestions": [
                    {
                        "clause_index": 1,
                        "risk_level": "高",
                        "evidence": "在任何情况下，甲方不承担任何赔偿责任。",
                        "opinion": phrase,
                    }
                ],
            },
        })
        assert res["status"] == "success"
        assert res["quality_verdict"] == "存在分歧需人工裁决"
        overreach_flags = [f for f in res["flags"] if f["kind"] == "overreach_claim"]
        assert len(overreach_flags) == 1
        assert overreach_flags[0]["severity"] == "高"
        assert overreach_flags[0]["clause_index"] == 1


def test_critique_review_checks_clause_index_bounds_and_evidence():
    res = critique_review({
        "clauses": _sample_clauses(),
        "compliance_result": {"status": "success", "findings": []},
        "llm_result": {
            "status": "success",
            "suggestions": [
                {
                    "clause_index": 9,
                    "risk_level": "中",
                    "evidence": "在任何情况下，甲方不承担任何赔偿责任。",
                    "opinion": "建议核对免责边界。",
                },
                {
                    "clause_index": 0,
                    "risk_level": "低",
                    "evidence": "   ",
                    "opinion": "建议确认付款日期。",
                },
                {
                    "clause_index": True,
                    "risk_level": "低",
                    "evidence": "合同价款",
                    "opinion": "建议核对。",
                },
            ],
        },
    })
    assert res["status"] == "success"
    assert res["quality_verdict"] == "存在分歧需人工裁决"
    ev_flags = [f for f in res["flags"] if f["kind"] == "missing_or_invalid_evidence"]
    assert len(ev_flags) == 3
    assert all(f["severity"] == "中" for f in ev_flags)
    assert ev_flags[0]["clause_index"] == 9
    assert ev_flags[1]["clause_index"] == 0
    assert ev_flags[2]["clause_index"] is None


def test_critique_review_flags_rule_llm_divergence_and_missing_fallback_notice():
    res = critique_review({
        "rule_result": {
            "extraction_result": {"status": "success", "clauses": _sample_clauses()},
            "compliance_result": {
                "status": "success",
                "findings": [
                    {
                        "clause_index": 1,
                        "risk_level": "高",
                        "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION"}],
                        "opinion": "免责范围过宽。",  # 刻意不带“人工/核对/确认”兜底提示
                    },
                    {
                        "clause_index": 2,
                        "risk_level": "中",
                        "matched_rules": [{"rule_id": "R-DAILY-PENALTY"}],
                        "opinion": "请人工复核每日违约金比例。",
                    },
                ],
            },
        },
        "completeness_result": {"status": "success", "items": [], "missing_labels": []},
        "stance_result": {
            "status": "success",
            "focused_findings": [
                {"clause_index": 1, "impact": "counterparty_side"},
            ],
        },
        "llm_result": {
            "status": "success",
            "suggestions": [
                {
                    "clause_index": 1,
                    "risk_level": "低",
                    "evidence": "甲方不承担任何赔偿责任。",
                    "opinion": "一般格式表述，建议沟通。",
                },
                {
                    "clause_index": 2,
                    "risk_level": "未判定",
                    "evidence": "每日按合同总金额的 0.5% 支付违约金。",
                    "opinion": "建议核实违约金上限。",
                },
            ],
        },
    })
    assert res["status"] == "success"
    assert res["quality_verdict"] == "存在分歧需人工裁决"
    div_flags = [f for f in res["flags"] if f["kind"] == "rule_llm_divergence"]
    assert len(div_flags) == 2
    assert {f["clause_index"] for f in div_flags} == {1, 2}
    assert all(f["severity"] == "中" for f in div_flags)

    fallback_flags = [f for f in res["flags"] if f["kind"] == "missing_human_fallback_notice"]
    assert len(fallback_flags) == 1
    assert fallback_flags[0]["clause_index"] == 1


def test_critique_review_passes_consistent_review_and_handles_skip_and_node():
    clean = critique_review({
        "clauses": _sample_clauses(),
        "compliance_result": {
            "status": "success",
            "findings": [
                {
                    "clause_index": 1,
                    "risk_level": "高",
                    "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION"}],
                    "opinion": "人工核查免责范围及格式条款提示义务。",
                }
            ],
        },
        "llm_result": {
            "status": "success",
            "suggestions": [
                {
                    "clause_index": 1,
                    "risk_level": "高",
                    "evidence": "在任何情况下，甲方不承担任何赔偿责任。",
                    "opinion": "建议人工核对绝对免责表述并明确过错责任边界。",
                }
            ],
        },
    })
    assert clean["status"] == "success"
    assert clean["flags"] == []
    assert clean["quality_verdict"] == "通过核验"
    assert clean["checked_count"] == 2

    skipped = critique_review({
        "compliance_result": {"status": "skipped"},
        "completeness_result": {"status": "skipped", "items": [], "missing_labels": []},
        "llm_result": {"status": "skipped", "suggestions": []},
    })
    assert skipped["status"] == "skipped"
    assert skipped["flags"] == []
    assert skipped["checked_count"] == 0

    not_skipped = critique_review({
        "compliance_result": {"status": "error"},
        "completeness_result": {
            "status": "success",
            "missing_labels": ["争议解决与管辖法院/仲裁"],
            "items": [{"key": "dispute", "label": "争议解决与管辖法院/仲裁", "status": "missing"}],
        },
    })
    assert not_skipped["status"] == "success"

    node_out = critic_auditor({
        "clauses": _sample_clauses(),
        "compliance_result": {"status": "success", "findings": []},
    })
    assert "critic_auditor" in node_out["events"]
    assert node_out["critic_result"]["status"] == "success"


def test_build_arbitration_matrix_categorizes_all_four_experts():
    result = {
        "display_rule_result": {
            "extraction_result": {"status": "success", "clauses": _sample_clauses()},
            "compliance_result": {
                "status": "success",
                "findings": [
                    {
                        "clause_index": 0,
                        "risk_level": "未判定",
                        "text": "合同价款 100000 元，分期付款。",
                        "matched_rules": [],
                    },
                    {
                        "clause_index": 1,
                        "risk_level": "高",
                        "text": "在任何情况下，甲方不承担任何赔偿责任。",
                        "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION"}],
                        "opinion": "人工核查绝对免责范围。",
                    },
                    {
                        "clause_index": 2,
                        "risk_level": "中",
                        "text": "乙方每日按合同总金额的 0.5% 支付违约金。",
                        "matched_rules": [{"rule_id": "R-DAILY-PENALTY"}],
                        "opinion": "人工核查日违约金上限。",
                    },
                ],
            },
        },
        "completeness_result": {
            "status": "success",
            "missing_labels": ["争议解决与管辖法院/仲裁", "交付与验收标准/期限"],
            "items": [
                {
                    "key": "dispute_resolution",
                    "label": "争议解决与管辖法院/仲裁",
                    "status": "missing",
                    "risk_hint": "缺少管辖约定。",
                    "suggestion": "补充管辖法院或仲裁机构。",
                },
            ],
        },
        "stance_result": {
            "status": "success",
            "focused_findings": [
                {
                    "clause_index": 1,
                    "impact": "direct_risk",
                    "excerpt": "在任何情况下，甲方不承担任何赔偿责任。",
                    "negotiation_tip": "删除甲方绝对免责条款。",
                },
                {
                    "clause_index": 2,
                    "impact": "shared_or_unclear",
                    "excerpt": "乙方每日按合同总金额的 0.5% 支付违约金。",
                    "negotiation_tip": "核实违约金上限。",
                },
            ],
            "asymmetry_alerts": [
                {
                    "kind": "asymmetry_breach",
                    "priority": "高",
                    "title": "违约责任表述疑似单向倾斜（仅明确乙方违约）",
                    "detail": "仅约定乙方逾期违约金。",
                    "suggestion": "补充甲方逾期付款或逾期交付的对等责任。",
                }
            ],
        },
        "custom_rules_result": {
            "matches": [
                {
                    "clause_index": 0,
                    "rule_id": "CUSTOM-PREPAY-90",
                    "name": "预付款比例过高红线",
                    "risk_level": "高",
                    "description": "预付款超过合同总额 50%。",
                    "suggestion": "调整分期付款比例。",
                },
                {
                    "clause_index": 2,
                    "rule_id": "CUSTOM-CAP-PENALTY",
                    "name": "违约金未设封顶",
                    "risk_level": "中",
                },
            ]
        },
        "llm_result": {
            "status": "success",
            "suggestions": [
                {
                    "clause_index": 1,
                    "risk_level": "高",
                    "evidence": "甲方不承担任何赔偿责任。",
                    "opinion": "建议人工核实并修改绝对免责条款。",
                },
                {
                    "clause_index": 2,
                    "risk_level": "低",
                    "evidence": "每日按合同总金额的 0.5% 支付违约金。",
                    "opinion": "该条款必然违法。",
                },
            ],
        },
    }

    matrix = build_arbitration_matrix(result)

    # 共同标红：条款 #1（规则高 + 立场 direct_risk + LLM高），条款 #2（规则中 + 自定义红线）
    assert len(matrix["consensus_high_priority"]) == 2
    assert {item["clause_index"] for item in matrix["consensus_high_priority"]} == {1, 2}

    # 互补补漏：2 项完备性缺失（items 1 项 + missing_labels 额外 1 项去重）+ 1 项立场对等性 + 1 项条款 #0 自定义红线
    assert len(matrix["complementary_gaps"]) == 4
    gap_dims = {item["dimension"] for item in matrix["complementary_gaps"]}
    assert gap_dims == {"必备条款缺失", "违约对等性", "自定义红线"}

    # 分歧待裁：条款 #2 的 overreach_claim + rule_llm_divergence
    assert len(matrix["conflicts_for_human"]) == 2
    conflict_kinds = {item["kind"] for item in matrix["conflicts_for_human"]}
    assert conflict_kinds == {"overreach_claim", "rule_llm_divergence"}

    counts = matrix["counts"]
    assert counts["consensus_high_priority"] == 2
    assert counts["complementary_gaps"] == 4
    assert counts["conflicts_for_human"] == 2
    assert counts["total"] == 8
    assert len(matrix["rows"]) == 8

    for row in matrix["rows"]:
        assert set(row) >= {"dimension", "category", "target", "signals", "verdict", "action"}
        assert row["category"] in {"共同标红", "互补补漏", "分歧待裁"}
        assert isinstance(row["signals"], list) and len(row["signals"]) >= 1
    assert "共同标红 2 项" in matrix["summary"]
    assert "互补补漏 4 项" in matrix["summary"]
    assert "分歧待裁 2 项" in matrix["summary"]


def test_empty_and_malformed_inputs_safe_fallback():
    for bad in (None, {}, {"rule_result": None, "llm_result": None, "completeness_result": "bad"}):
        c_res = critique_review(bad)  # type: ignore[arg-type]
        assert c_res["status"] == "success"
        assert c_res["checked_count"] == 0
        assert c_res["flags"] == []
        assert c_res["quality_verdict"] == "通过核验"
        assert isinstance(c_res["summary"], str) and c_res["summary"]

        m_res = build_arbitration_matrix(bad)  # type: ignore[arg-type]
        assert m_res["consensus_high_priority"] == []
        assert m_res["complementary_gaps"] == []
        assert m_res["conflicts_for_human"] == []
        assert m_res["rows"] == []
        assert m_res["counts"] == {
            "consensus_high_priority": 0,
            "complementary_gaps": 0,
            "conflicts_for_human": 0,
            "total": 0,
        }
        assert isinstance(m_res["summary"], str) and m_res["summary"]
