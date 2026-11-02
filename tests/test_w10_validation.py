"""W10 D: reused validation snapshots must match and originals stay byte-identical."""
from pathlib import Path
import copy,json,tempfile,unittest
from scripts.w10_validation import ROOT,copy_snapshot,require_equivalent,tree_digest

class SnapshotReuseTests(unittest.TestCase):
    def data(self):
        return {'source_sha256':'same-source','vector_config':{'kind':'test'},
            'filter_policy':'test-filter','storage_policy':'test-storage',
            'fingerprint_version':'eligible-records-v2','record_hashes':{'law1':'hash1'},'indexed_count':1}

    def test_equivalent_eligible_set_can_be_reused(self):
        require_equivalent(self.data(),self.data())

    def test_changed_eligible_set_is_rejected_without_building(self):
        stored=self.data();current=copy.deepcopy(stored);current['record_hashes']['law2']='hash2'
        with self.assertRaisesRegex(RuntimeError,'refusing full rebuild'):require_equivalent(stored,current)

    def test_source_or_configuration_changes_are_not_silently_accepted(self):
        for key in ('source_sha256','vector_config','filter_policy','storage_policy'):
            with self.subTest(key=key):
                current=self.data();current[key]='different'
                with self.assertRaisesRegex(RuntimeError,key):require_equivalent(self.data(),current)

    def test_copy_rebases_only_the_new_manifest_and_preserves_source_bytes(self):
        parent=ROOT/'.runtime/tests';parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='w10-copy-test-',dir=parent) as folder:
            root=Path(folder);source=root/'source';source.mkdir()
            original=json.dumps({'index_directory':str(source),'fingerprint':'fixture'}).encode()
            (source/'manifest.json').write_bytes(original);(source/'native.bin').write_bytes(b'fixture-index-bytes')
            before=tree_digest(source);manifest,integrity=copy_snapshot(source,root/'target')
            self.assertEqual(tree_digest(source),before);self.assertEqual(integrity,before)
            self.assertEqual((source/'manifest.json').read_bytes(),original)
            self.assertEqual(manifest['index_directory'],str((root/'target').resolve()))
