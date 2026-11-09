"""W26 法条时效性措辞：报告必须声明所引条文的现行有效性未经核验。

覆盖口径：
- 报告「检索边界」段落明确写出所引条文的现行有效性未经核验，可能已被修订或废止；
- 出现候选法条时，条款级结果段落同样提示时效性未经核验并指回「检索边界」；
- 该措辞只是边界声明，不得变成「已核验现行有效」之类的肯定判断。
"""

import unittest

from src.agents.report_generator import report_generator

UNVERIFIED_NOTE = "现行有效性未经核验"


def _state(with_candidates: bool = False):
    compliance = {
        "status": "success",
        "findings": [],
        "law_ref": [],
        "risk_score": None,
        "risk_score_scale": {},
        "risk_distribution": {},
        "summary": "",
        "total_clauses": 0,
        "rag": {"top_k": 3},
    }
    if with_candidates:
        compliance["findings"] = [{
            "clause_type": "其他",
            "text": "保险人不承担任何责任。",
            "start_offset": 0,
            "end_offset": 10,
            "risk_level": "高",
            "opinion": "命中绝对免责信号，需人工复核。",
            "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION", "matched_text": "不承担任何责任"}],
            "candidates": [{
                "law_title": "中华人民共和国保险法",
                "article_number": "第十七条",
                "similarity": 0.42,
                "text": "订立保险合同应当遵循自愿原则。",
            }],
        }]
    return {
        "type": "采购",
        "original_type": "采购",
        "text": "采购合同正文",
        "clauses": [],
        "review_date": "2026-11-09",
        "mode": "rule_based",
        "scenario": "采购",
        "scenario_method": "text_evidence_v1",
        "scenario_confidence": 0.9,
        "scenario_evidence": [],
        "scenario_reason": "标题命中「采购合同」。",
        "scenario_policy": {},
        "compliance_result": compliance,
    }


class LawCurrencyNoteTests(unittest.TestCase):
    def test_boundary_section_declares_currency_not_verified(self):
        markdown = report_generator(_state())["report_result"]["markdown"]
        self.assertIn(UNVERIFIED_NOTE, markdown)
        self.assertIn("请人工确认", markdown)

    def test_candidate_block_points_back_to_boundary(self):
        markdown = report_generator(_state(with_candidates=True))["report_result"]["markdown"]
        self.assertIn("时效性同样未经核验", markdown)
        self.assertIn("检索边界", markdown)

    def test_note_does_not_claim_validity_is_confirmed(self):
        markdown = report_generator(_state(with_candidates=True))["report_result"]["markdown"]
        self.assertNotIn("已核验现行有效", markdown)
        self.assertNotIn("现行有效，可以直接引用", markdown)


if __name__ == "__main__":
    unittest.main()
