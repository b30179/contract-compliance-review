"""Family isolation and raw-text identity, using explicit synthetic fixtures."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from scripts.w5_family_split import Parameters, build, cluster, digest, normalize, run, ROOT


def row(identity, text, split="train", contract=None):
    return {"record_id": identity, "text": text, "type": "fixture", "original_split": split,
            "source_path": "fixture.jsonl", "source_line": 1, "contract_id": contract}


class FamilySplitTests(unittest.TestCase):
    def test_exact_duplicates_keep_every_source_member_in_one_family(self):
        rows = [row("a", "短原文"), row("b", "短原文", "test")]
        families, _, assignments, summary = build(rows, Parameters())
        self.assertEqual(len(families), 1)
        self.assertEqual(summary["exact_duplicate_rows"], 1)
        self.assertEqual(len(assignments), 2)
        self.assertEqual(len({a["split"] for a in assignments}), 1)

    def test_normalization_never_changes_original_sha_and_matches_similar_text(self):
        a = "仅测试合同第一条：甲方向乙方支付费用，共计人民币１００元。"
        b = "仅测试合同第一条：甲方向乙方支付费用，共计人民币100元。"
        self.assertEqual(normalize(a), normalize(b))
        families, pairs, assignments, _ = build([row("a", a), row("b", b, "test")], Parameters())
        self.assertEqual(len(families), 1)
        self.assertEqual(pairs[0]["hamming_distance"], 0)
        self.assertEqual(len({a["original_text_sha256"] for a in assignments}), 2)

    def test_short_nonidentical_texts_are_exact_only(self):
        families, pairs, _, stats = build([row("a", "ABC"), row("b", "ＡＢＣ")], Parameters())
        self.assertEqual((len(families), len(pairs), stats["short_exact_only_texts"]), (2, 0, 2))

    def test_band_recall_for_three_flips_and_chain_is_one_candidate_family(self):
        texts = ["测试原文" * 8 + str(i) for i in range(3)]
        values = {texts[0]: 0, texts[1]: (1 << 0) | (1 << 16) | (1 << 32),
                  texts[2]: (1 << 0) | (1 << 16) | (1 << 32) | (1 << 1) | (1 << 17) | (1 << 33)}
        with patch("scripts.w5_family_split.simhash", side_effect=lambda text, _: values[text]):
            families, pairs, _, summary = build([row(str(i), text) for i, text in enumerate(texts)], Parameters())
        self.assertEqual(len(pairs), 2)
        self.assertTrue(all(p["hamming_distance"] == 3 for p in pairs))
        self.assertEqual(len(families), 1)  # Endpoints are distance six: a human must inspect chaining.
        self.assertFalse(families[0]["human_confirmed"])

    def test_source_contract_is_not_split_even_for_different_clauses(self):
        rows = [row("a", "付款约定", contract="fixture-contract"), row("b", "交付约定", "test", "fixture-contract")]
        families, _, assignments, _ = build(rows, Parameters())
        self.assertEqual(len(families), 1)
        self.assertEqual(len({a["split"] for a in assignments}), 1)

    def test_order_independence_and_every_family_isolated(self):
        rows = [row(str(i), f"独立短文{i}", ("train", "dev", "test")[i % 3]) for i in range(100)]
        first = build(rows, Parameters())
        self.assertEqual(first, build(list(reversed(rows)), Parameters()))
        self.assertEqual(first[3]["actual_rows"], {"train": 70, "dev": 10, "test": 20})
        for family in first[0]:
            self.assertEqual(len({a["split"] for a in first[2] if a["family_id"] == family["family_id"]}), 1)

    def test_duplicate_identity_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate record_id"):
            build([row("a", "one"), row("a", "two")], Parameters())

    def test_existing_or_protected_output_rejected_before_read(self):
        for path in (ROOT / "docs/reports/evidence/W5", ROOT / "data/processed/new"):
            with self.subTest(path=str(path)), self.assertRaisesRegex(ValueError, "NEW directory"):
                run(path, Parameters())

    def test_unsupported_band_configuration_rejected(self):
        with self.assertRaises(ValueError):
            cluster([], replace(Parameters(), max_hamming=4))


if __name__ == "__main__":
    unittest.main()
