"""Isolated date-extraction cases; fictional dates are test inputs only."""
from pathlib import Path
import unittest

from src.services.due_dates import extract_due_date


class DueDateExtractionTests(unittest.TestCase):
    def assert_unknown(self, text, status=None):
        result = extract_due_date(text)
        self.assertIsNone(result["due_date"])
        if status:
            self.assertEqual(result["status"], status)
        return result

    def test_empty_and_no_date_remain_unknown(self):
        for text in ("", "双方应按约付款。", "本合同到期日：____年__月__日。"):
            with self.subTest(text=text):
                result = self.assert_unknown(text, "not_found")
                self.assertEqual(result["candidates"], [])
                self.assertIn("未抽取到", result["message"])

    def test_full_chinese_date_is_normalized(self):
        result = extract_due_date("合同到期日期：2028年2月29日。")
        self.assertEqual(result["status"], "extracted")
        self.assertEqual(result["due_date"], "2028-02-29")
        self.assertIn("人工核验", result["message"])

    def test_iso_date_after_explicit_expiry_label(self):
        result = extract_due_date("终止日期为：2030-12-31。")
        self.assertEqual(result["due_date"], "2030-12-31")

    def test_invalid_calendar_dates_are_not_filled(self):
        for day in ("2027年2月29日", "2028年13月1日", "2028-04-31", "0000-01-01"):
            with self.subTest(day=day):
                self.assert_unknown("到期日：" + day + "。", "not_found")

    def test_explicit_term_until_date(self):
        result = extract_due_date("本合同有效期至2029年6月30日。")
        self.assertEqual(result["due_date"], "2029-06-30")

    def test_complete_date_range_uses_end_not_start(self):
        text = "供货期：自2027年1月1日起至2027年12月31日止。"
        result = extract_due_date(text)
        self.assertEqual(result["due_date"], "2027-12-31")
        self.assertEqual(len(result["candidates"]), 1)
        self.assertIn("2027年1月1日", result["candidates"][0]["evidence"])

    def test_invalid_or_reversed_range_requires_confirmation(self):
        for text in ("供货期自2027年2月30日至2027年12月31日。",
                     "合同期限自2028-01-01至2027-12-31。"):
            with self.subTest(text=text):
                self.assert_unknown(text, "needs_review")

    def test_multiple_different_dates_are_ambiguous(self):
        result = self.assert_unknown("到期日2028年1月1日。终止日期2028年2月1日。", "needs_review")
        self.assertEqual({item["due_date"] for item in result["candidates"]}, {"2028-01-01", "2028-02-01"})

    def test_invalid_competing_expiry_is_not_silently_discarded(self):
        self.assert_unknown("到期日2028-01-01。终止日期2028-02-30。", "needs_review")

    def test_repeated_same_day_has_one_evidence_candidate(self):
        result = extract_due_date("到期日2028年1月1日。合同有效期至2028-01-01。")
        self.assertEqual(result["due_date"], "2028-01-01")
        self.assertEqual(len(result["candidates"]), 1)

    def test_evidence_offsets_rebuild_exact_unicode_and_wrapped_lines(self):
        text = "😀合同\r\n合同有效期\n至\n2028 年 2 月 29 日。"
        result = extract_due_date(text)
        self.assertEqual(result["due_date"], "2028-02-29")
        for item in result["candidates"]:
            self.assertEqual(text[item["start_offset"]:item["end_offset"]], item["evidence"])
            self.assertIn("\n", item["evidence"])

    def test_relative_periods_never_use_current_date(self):
        for text in ("合同有效期三年，自签署之日起计算。", "验收后30日内付款。",
                     "供货期自签订之日起至一年后。", "到期日为签署日后365天。"):
            with self.subTest(text=text):
                self.assert_unknown(text, "not_found")

    def test_calendar_date_with_relative_suffix_is_not_exact_due_date(self):
        for suffix in ("之后30日", "前", "左右"):
            with self.subTest(suffix=suffix):
                self.assert_unknown("到期日2028-01-01" + suffix + "。", "needs_review")

    def test_signature_and_cover_dates_are_not_expiry_dates(self):
        for text in ("签署日期：2028年1月1日。", "签订于2028-01-01。",
                     "示范合同2022年9月。", "生效日期：2028-01-01。"):
            with self.subTest(text=text):
                self.assert_unknown(text, "not_found")

    def test_negation_and_reference_examples_are_not_auto_filled(self):
        for text in ("不得将到期日2028年1月1日作为依据。", "不是到期日2028-01-01。",
                     "到期日不是2028-01-01。", "例如：到期日2028-01-01。",
                     "原定到期日2028-01-01。", "无到期日2028-01-01。",
                     "不设到期日2028-01-01。", "尚未确认到期日2028-01-01。"):
            with self.subTest(text=text):
                self.assert_unknown(text)

    def test_unrelated_prior_sentence_negation_does_not_cancel_evidence(self):
        result = extract_due_date("不得泄露秘密。到期日2028-01-01。")
        self.assertEqual(result["due_date"], "2028-01-01")

    def test_conditional_extension_prevents_autofill(self):
        for text in ("到期日2028-01-01，如需延期由双方协商。",
                     "到期日2028-01-01；若未提出异议则自动续约一年。",
                     "供货期自2027-01-01至2028-01-01，遇节假日顺延。"):
            with self.subTest(text=text):
                self.assert_unknown(text, "needs_review")

    def test_unlabelled_alternative_date_prevents_autofill(self):
        for joiner in ("或", "/", "、", "以及"):
            with self.subTest(joiner=joiner):
                self.assert_unknown("到期日2028-01-01" + joiner + "2028-02-01。", "needs_review")

    def test_real_public_template_has_no_explicit_full_due_date(self):
        root = Path(__file__).resolve().parents[1]
        source = root / "data/raw/chinese_contracts/beijing-market-contracts/texts/t20221017_2837494.txt"
        result = self.assert_unknown(source.read_bytes().decode("utf-8-sig"), "not_found")
        self.assertEqual(result["candidates"], [])

    def test_non_string_is_rejected(self):
        with self.assertRaises(TypeError):
            extract_due_date(None)
