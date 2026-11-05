import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile
from scripts.w12_package import allowed,build,git,verify_delivery

class PackageTests(unittest.TestCase):
    def test_allowlist_rejects_private_data_before_open(self):
        for name in ('data/indexes/laws-chroma/a','data/reviews/a','docs/plans/a','.env','src/../.env','src/x.key','.runtime/a','Dockerfile'):
            self.assertFalse(allowed(name),name)
        self.assertTrue(allowed('docs/reports/evidence/W12/a.json'));self.assertTrue(allowed('src/ui/human_review.py'))

    def test_full_history_checksums_and_tamper_detection(self):
        with tempfile.TemporaryDirectory(prefix='w12-package-fixture-') as directory:
            parent=Path(directory);repo=parent/'repo';repo.mkdir();git(repo,'init','--quiet')
            (repo/'README.md').write_bytes(b'fixture one\n');git(repo,'add','README.md')
            git(repo,'-c','user.name=fixture','-c','user.email=fixture@example.invalid','commit','-qm','fixture one')
            (repo/'README.md').write_bytes(b'fixture two\n');git(repo,'add','README.md')
            git(repo,'-c','user.name=fixture','-c','user.email=fixture@example.invalid','commit','-qm','fixture two')
            git(repo,'tag','delivery-fixture')
            git(repo,'update-ref','refs/codex/internal-fixture',git(repo,'rev-parse','HEAD').decode().strip())
            out=parent/'delivery';result=build(repo,out,[],'20261105');self.assertTrue(result['ok'])
            receipt=json.loads((out/'PACKAGE_RECEIPT.json').read_text('utf-8'))
            refs=git(repo,'bundle','list-heads',str(out/receipt['bundle_name'])).decode()
            self.assertNotIn('refs/codex/',refs);self.assertIn('refs/tags/delivery-fixture',refs)
            self.assertEqual(receipt['payload_timestamp_policy'],'normalized to supplied date at midnight, not original file timestamps')
            clone=parent/'clone';git(parent,'clone','--quiet',str(out/receipt['bundle_name']),str(clone))
            self.assertEqual(git(clone,'rev-list','--count','HEAD').strip(),b'2')
            (out/'DELIVERY_CHECKLIST.md').write_bytes(b'tampered')
            with self.assertRaises(ValueError):verify_delivery(out)

    def test_missing_material_fails_before_creating_delivery(self):
        from scripts.w12_package import collect
        with tempfile.TemporaryDirectory() as directory:
            repo=Path(directory);git(repo,'init','--quiet')
            with self.assertRaises(ValueError):collect(repo,[{'role':'missing','path':str(repo/'absent.docx')}])
