"""W11 provenance controls; never fabricate transaction or human annotation status."""
from pathlib import Path
import json,tempfile,unittest
from scripts.w11_scan_corpus import destination,validate_annotations,obtain,sha256
ROOT=Path(__file__).resolve().parents[1]
class ScanProvenanceTests(unittest.TestCase):
    def test_path_traversal_and_existing_outputs_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for label in ('../raw','a/b','a\\b',''):
                with self.subTest(label=label),self.assertRaises(ValueError):destination(label,root)
            target=destination('new-source',root);target.mkdir(parents=True)
            with self.assertRaises(FileExistsError):destination('new-source',root)
    def test_cached_source_must_match_declared_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'one.pdf').write_bytes(b'%PDF-fixture')
            with self.assertRaisesRegex(ValueError,'SHA'):obtain({'id':'one','sha256':'wrong'},root,root)
    def test_ai_proposals_cannot_be_relabelled_as_human_gold(self):
        source=json.loads((ROOT/'data/eval/w11_scan_sources.json').read_text('utf-8'))['sources'][0]
        validate_annotations(source,source['expected_pages'])
        source['annotations'][0]['human_review_status']='approved'
        with self.assertRaisesRegex(ValueError,'human'):validate_annotations(source,source['expected_pages'])
    def test_outside_page_signature_boxes_are_rejected(self):
        source=json.loads((ROOT/'data/eval/w11_scan_sources.json').read_text('utf-8'))['sources'][0]
        source['annotations'][-1]['signature_regions'][0]['bbox_norm']=[.8,.1,.2,.3]
        with self.assertRaisesRegex(ValueError,'outside'):validate_annotations(source,source['expected_pages'])
