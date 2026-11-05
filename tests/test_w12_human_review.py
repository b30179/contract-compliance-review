"""All writes are synthetic fixtures, never human annotations in data/eval."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

from src.services.human_review import HumanReviewStore, KEYS


class HumanReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.dataset=self.root/'dataset.json';self.csv=self.root/'review.csv'
        self.range=dict(change='modified',left_start=0,left_end=1,right_start=0,right_end=1)
        # Deliberately wrong AI oracle; human-supplied positions must override it.
        bad=dict(self.range,left_start=1,left_end=2,right_start=1,right_end=2)
        case=dict(id='synthetic',left_text='A\nB\n',right_text='C\nB\n',oracle=[dict(bad,edit_id='synthetic-1')])
        self.dataset.write_bytes(json.dumps({'cases':[case]}).encode());self.store=HumanReviewStore(self.dataset,self.csv)
        self.actor=SimpleNamespace(kind='user',id='synthetic-test-not-human')

    def tearDown(self):self.tmp.cleanup()

    def save(self,**changes):
        args=dict(edit_id='synthetic-1',reviewer='synthetic fixture',role='test, not real human',decision='错',note='unit fixture',human_gold_json=json.dumps([self.range]),confirmed=True,revision='missing',actor=self.actor)
        args.update(changes);return self.store.save(**args)

    def test_unattended_read_and_cli_do_not_create_any_files(self):
        before=set(self.root.iterdir());s=self.store.summary();v=self.store.view('synthetic-1')
        self.assertEqual(s['reviewed_pairs'],0);self.assertIsNone(s['metrics']);self.assertIsNone(v['human'])
        p=subprocess.run([sys.executable,'-B','scripts/w12_human_review.py','--dataset',str(self.dataset),'--csv',str(self.csv)],capture_output=True)
        self.assertEqual(p.returncode,0,p.stderr);self.assertEqual(set(self.root.iterdir()),before)

    def test_save_refresh_uses_explicit_human_positions_not_wrong_ai_oracle(self):
        result=self.save();fresh=HumanReviewStore(self.dataset,self.csv)
        self.assertEqual(fresh.summary(),result);self.assertEqual(result['reviewed_pairs'],1)
        self.assertEqual(result['metrics']['recall'],1);self.assertEqual(result['metrics']['false_positive_rate'],0)
        self.assertEqual(fresh.view('synthetic-1')['human']['decision'],'错')

    def test_missing_confirmation_and_anonymous_actor_cannot_write(self):
        with self.assertRaises(ValueError):self.save(confirmed=False)
        with self.assertRaises(ValueError):self.save(actor=SimpleNamespace(kind='anonymous'))
        self.assertFalse(self.csv.exists());self.assertFalse(self.csv.with_suffix('.csv.lock').exists())

    def test_stale_submission_is_rejected_and_prior_human_decision_kept(self):
        self.save()
        with self.assertRaises(ValueError):self.save(decision='对')
        self.assertEqual(len(self.store.read()[0]),1)

    def test_partial_pair_is_not_counted_as_fully_reviewed(self):
        d=json.loads(self.dataset.read_text());d['cases'][0]['oracle'].append(dict(self.range,edit_id='synthetic-2'))
        self.dataset.write_bytes(json.dumps(d).encode());self.store=HumanReviewStore(self.dataset,self.csv)
        result=self.save();self.assertEqual(result['reviewed_pairs'],0);self.assertEqual(result['unreviewed_edits'],1)
        self.assertIsNone(result['metrics']);self.assertEqual(result['partial_pairs'],['synthetic'])

    def test_wrong_dataset_digest_and_outside_ranges_are_rejected(self):
        with self.assertRaises(ValueError):self.save(human_gold_json=json.dumps([dict(self.range,left_end=999)]))
        self.save();self.csv.write_bytes(self.csv.read_bytes().replace(self.store.dataset_sha.encode(),b'0'*64))
        with self.assertRaises(ValueError):self.store.summary()

    def test_native_page_opens_and_callbacks_roundtrip_only_in_fixture(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        import gradio as gr
        from src.ui.human_review import build_human_review_page
        from src.ui.workspace import PAGE_PATHS
        facade=SimpleNamespace(principal=lambda request:self.actor)
        page=build_human_review_page(facade,self.store)
        funcs={f.fn.__name__:f.fn for f in page.fns.values()}
        initial=funcs['load_record']('synthetic-1');self.assertIsNone(initial[6]);self.assertEqual(initial[7],'')
        self.assertFalse(self.csv.exists())
        app=gr.mount_gradio_app(FastAPI(),page,path=PAGE_PATHS['human-review'].rstrip('/'))
        with TestClient(app) as client:
            self.assertEqual(client.get(PAGE_PATHS['human-review']).status_code,200)
        saved=funcs['save_human']('synthetic-1','synthetic fixture','test only','错','fixture',json.dumps([self.range]),True,'missing',None)
        self.assertEqual(saved[6],'错');self.assertEqual(funcs['load_record']('synthetic-1')[7],saved[7])
