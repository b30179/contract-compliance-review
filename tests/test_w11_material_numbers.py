"""Independent negative checks for source locators and quantitative report receipts."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from scripts.w11_materials import (json_locations, parse_pytest, pointer_value,
                                   rendered, transformed, unbound_numbers,
                                   validate_pytest_receipt)


class MaterialNumberTests(unittest.TestCase):
    def test_pointer_line_is_specific_to_array_member_not_repeated_value(self):
        text = '{\n  "rows": [\n    {"n": 5},\n    {"n": 5}\n  ]\n}\n'
        positions = json_locations(text)
        self.assertEqual(positions['/rows/0/n'], 3)
        self.assertEqual(positions['/rows/1/n'], 4)

    def test_escaped_keys_and_string_literals_do_not_confuse_json_locator(self):
        text = '{\n "a/b~": {"x": "brace } comma , colon : quote \\""}\n}'
        data = json.loads(text); pointer = '/a~1b~0/x'
        self.assertEqual(json_locations(text)[pointer], 2)
        self.assertEqual(pointer_value(data, pointer), 'brace } comma , colon : quote "')

    def test_report_numbers_require_fact_markers_while_code_and_paths_are_identifiers(self):
        text = '# W11\n样本 <span data-fact="scan.files">2</span>\n`file_20261105.json`\n'
        self.assertEqual(unbound_numbers(text), [])
        self.assertEqual(unbound_numbers(text + '另有99份未引用。'), ['99'])

    def test_failing_last_full_summary_is_not_replaced_by_prior_green_summary(self):
        text = '584 passed, 257 subtests passed in 1.20s\n1 failed, 584 passed in 2.30s\n'
        with self.assertRaises(ValueError): parse_pytest(text)

    def test_log_byte_mutation_invalidates_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); blob = b'584 passed, 257 subtests passed in 1.20s\n'
            (root/'log.txt').write_bytes(blob)
            receipt = dict(parse_pytest(blob.decode()), log_path='log.txt',
                           log_sha256=hashlib.sha256(blob).hexdigest(), exit_code=0,
                           source_hashes_unchanged=True, product_source_unchanged_from_W10_baseline=True,
                           working_tree_source_hashes={'fixture.py':hashlib.sha256(b'fixture').hexdigest()})
            (root/'fixture.py').write_bytes(b'fixture')
            (root/'receipt.json').write_bytes(json.dumps(receipt).encode())
            self.assertEqual(validate_pytest_receipt(root, Path('receipt.json'))['passed'], 584)
            (root/'log.txt').write_bytes(blob+b'changed\n')
            with self.assertRaises(ValueError): validate_pytest_receipt(root, Path('receipt.json'))

    def test_percent_scaling_is_explicit_and_failed_gate_is_not_hidden(self):
        self.assertEqual(rendered(0.5, '.4%'), '50.0000%')
        self.assertEqual(transformed({'cer': True, 'structure': False}, 'all_gates'), 'FAIL')
        self.assertEqual(transformed('1234567890abcdef', 'prefix12'), '1234567890ab')
