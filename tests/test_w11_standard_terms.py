import json
from pathlib import Path
import unittest

from scripts.w11_extend_standard_terms import EDITS, extend


class StandardTermsCoverageTests(unittest.TestCase):
    def test_substantive_revisions_preserve_the_original_24_cases(self):
        original = json.loads((Path(__file__).resolve().parents[1]/'data/eval/w11_version_pairs.json').read_text('utf-8'))
        result = extend(original)
        self.assertEqual(result['cases'][:24], original['cases'])
        self.assertEqual(result['case_count'], 28)
        self.assertEqual(sum(len(c['oracle']) for c in result['cases']), 30)
        for case, (token, replacement, _) in zip(result['cases'][24:], EDITS):
            self.assertEqual(case['right_text'], case['left_text'].replace(token, replacement, 1))
            self.assertEqual(case['human_review_status'], 'pending')
            self.assertFalse(case['real_transaction_revision'])

    def test_mismatched_originals_are_rejected_before_labeling(self):
        original = json.loads((Path(__file__).resolve().parents[1]/'data/eval/w11_version_pairs.json').read_text('utf-8'))
        original['cases'][1]['left_text'] += 'different source'
        with self.assertRaises(ValueError): extend(original)
