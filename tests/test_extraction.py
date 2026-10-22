"""Verify actual structural spans and explicit rule-mode semantics."""

import copy
import unittest

from src.agents.clause_extractor import clause_extractor


class RuleExtractionTests(unittest.TestCase):
    def extract(self, text):
        result = clause_extractor({"text": text, "mode": "rule_based"})
        previous_end = 0
        for clause in result["clauses"]:
            start, end = clause["start_offset"], clause["end_offset"]
            self.assertGreaterEqual(start, previous_end)
            self.assertGreater(end, start)
            self.assertEqual(text[start:end], clause["text"])
            self.assertGreater(clause["confidence"], 0)
            self.assertLessEqual(clause["confidence"], 1)
            self.assertIn("不是概率", clause["confidence_basis"])
            previous_end = end
        self.assertEqual(result["clauses"], result["extraction_result"]["clauses"])
        return result

    def test_article_boundaries_include_separate_line_titles_and_preamble(self):
        text = "合同原文\n甲方乙方\n第一条\n付款方式\n甲方支付价款。\n第二条\n违约责任\n违约应承担责任。"
        result = self.extract(text)
        self.assertEqual(len(result["clauses"]), 3)
        self.assertEqual(result["clauses"][1]["clause_type"], "付款")
        self.assertEqual(result["clauses"][2]["clause_type"], "违约责任")
        self.assertEqual(result["clauses"][1]["text"], "第一条\n付款方式\n甲方支付价款。")

    def test_unicode_crlf_and_repeated_text_keep_exact_original_offsets(self):
        text = "😀甲乙\r\n第一条 付款\r\n支付。\u2028同文\r\n第二条 付款\r\n支付。\u2028同文\r\n"
        result = self.extract(text)
        self.assertEqual(len(result["clauses"]), 3)
        self.assertEqual(result["clauses"][2]["start_offset"], text.index("第二条"))
        self.assertIn("\r\n", result["clauses"][1]["text"])

    def test_line_broken_article_number_has_its_own_exact_span_and_heading(self):
        text = "合同原文\n第一条 付款\n支付货款。\n第\n三条\n保密义务\n双方不得披露商业秘密。\n第\n十\n一\n条\n违约责任\n违反约定应承担赔偿责任。"
        result = self.extract(text)
        self.assertEqual(len(result["clauses"]), 4)
        third, eleventh = result["clauses"][2:]
        self.assertEqual(third["start_offset"], text.index("第\n三条"))
        self.assertEqual(third["text"], "第\n三条\n保密义务\n双方不得披露商业秘密。")
        self.assertEqual(third["clause_type"], "保密")
        self.assertEqual(eleventh["start_offset"], text.index("第\n十\n一\n条"))
        self.assertEqual(eleventh["clause_type"], "违约责任")

    def test_numbered_subitems_do_not_split_major_articles(self):
        result = self.extract("第一条 标的交付\n1. 交付货物\n2. 验收质量\n第二条 保密\n不得披露商业秘密。")
        self.assertEqual(len(result["clauses"]), 2)
        self.assertIn("2. 验收", result["clauses"][0]["text"])
        self.assertEqual(result["clauses"][1]["clause_type"], "保密")

    def test_chinese_numbering_fallback_uses_original_sections(self):
        result = self.extract("一、付款方式\n支付价款。\n二、争议解决\n申请仲裁。")
        self.assertEqual([c["clause_type"] for c in result["clauses"]], ["付款", "争议解决"])
        self.assertEqual(result["clauses"][0]["segmentation_method"], "chinese_numbered_heading")

    def test_arabic_numbering_does_not_treat_a_decimal_as_a_heading(self):
        result = self.extract("1. 付款方式\n金额为1.25万元。\n2. 期限终止\n合同有效期一年。")
        self.assertEqual(len(result["clauses"]), 2)
        self.assertEqual(result["clauses"][0]["segmentation_method"], "arabic_numbered_heading")

    def test_blank_paragraph_fallback_does_not_invent_missing_article_titles(self):
        result = self.extract("双方约定保密。\n\n发生纠纷可以协商。")
        self.assertEqual([c["text"] for c in result["clauses"]], ["双方约定保密。", "发生纠纷可以协商。"])
        self.assertEqual(result["clauses"][0]["segmentation_method"], "blank_line_paragraph")

    def test_single_line_sentence_fallback_keeps_punctuation(self):
        result = self.extract("甲方付款。乙方交付货物；双方保密！")
        self.assertEqual([c["text"] for c in result["clauses"]], ["甲方付款。", "乙方交付货物；", "双方保密！"])
        self.assertEqual(result["clauses"][0]["segmentation_method"], "sentence_fallback")

    def test_empty_input_is_empty_instead_of_success(self):
        result = self.extract(" \r\n\t\u3000")
        self.assertEqual(result["extraction_result"]["status"], "empty")
        self.assertEqual(result["clauses"], [])

    def test_existing_source_labels_and_risk_scores_are_never_used(self):
        state = {"mode": "rule_based", "text": "第一条 付款\n支付货款。",
                 "clauses": [{"text": "不存在的条款", "clause_type": "伪造标签"}], "risk_score": 4}
        before = copy.deepcopy(state)
        result = clause_extractor(state)
        self.assertEqual(state, before)
        self.assertEqual(len(result["clauses"]), 1)
        self.assertNotIn("不存在", result["clauses"][0]["text"])
        self.assertNotIn("risk_score", result)

    def test_legal_applicability_and_other_classification_remain_explicit(self):
        result = self.extract("第一条 法律适用\n本合同适用中华人民共和国法律。\n第二条 未分类事项\n某个说明。")
        self.assertEqual([c["clause_type"] for c in result["clauses"]], ["法律适用", "其他"])
        self.assertIn("未接 LLM", result["extraction_result"]["message"])

    def test_offline_stub_keeps_the_w1_result_contract(self):
        result = clause_extractor({"text": "第一条 付款", "mode": "offline_stub"})
        self.assertEqual(result["extraction_result"]["status"], "stub")
        self.assertEqual(result["extraction_result"]["clauses"], [])
        self.assertNotIn("clauses", result)

    def test_invalid_mode_or_non_text_input_does_not_silently_succeed(self):
        with self.assertRaises(ValueError):
            clause_extractor({"mode": "invented", "text": "原文"})
        with self.assertRaises(TypeError):
            clause_extractor({"mode": "rule_based", "text": None})


if __name__ == "__main__":
    unittest.main()
