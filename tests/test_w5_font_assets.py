"""Public-font allowlist prototype; no private file/cache exposure."""
import hashlib
import unittest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.ui.layout import ROOT, register_font_assets


class FontAssetTests(unittest.TestCase):
    def test_only_three_expected_font_bytes_are_exposed(self):
        app = FastAPI()
        register_font_assets(app)
        with TestClient(app) as client:
            for name in ('InterVariable.woff2','SourceHanSansSC-Regular.otf','SourceHanSansSC-Bold.otf'):
                with self.subTest(name=name):
                    response = client.get('/assets/design/fonts/'+name)
                    self.assertEqual(response.status_code,200)
                    self.assertEqual(hashlib.sha256(response.content).digest(), hashlib.sha256((ROOT/'docs/design/components/fonts'/name).read_bytes()).digest())
                    self.assertEqual(response.headers['x-content-type-options'],'nosniff')
            for name in ('manifest.json','Inter-OFL.txt','result.json','%2e%2e%2fREADME.md','%2e%2e%5cREADME.md'):
                with self.subTest(name=name):
                    self.assertEqual(client.get('/assets/design/fonts/'+name).status_code,404)


if __name__=='__main__':
    unittest.main()
