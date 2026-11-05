import tempfile
from pathlib import Path
import unittest
from scripts.w12_doc_assets import collect,publish,route_rows,model_rows,source_assets,diagrams

class DocAssetsTests(unittest.TestCase):
    def test_route_inventory_keeps_legacy_distinct_and_handles_multi_methods(self):
        text='@app.api_route("/x", methods=["GET","POST"])\ndef handler(): pass\n'
        rows=route_rows(text,'src/api/routes.py')
        self.assertEqual([r['method'] for r in rows],['GET','POST']);self.assertTrue(all(r['deployment']=='legacy' for r in rows))
        with self.assertRaises(ValueError):route_rows('@app.get(variable)\ndef f(): pass','fixture.py')

    def test_schema_includes_security_tables_and_mysql_longtext(self):
        from src.persistence.models import Base
        from src.auth.models import SecurityBase
        tables,columns=model_rows()
        self.assertEqual({t['table'] for t in tables},set(Base.metadata.tables)|set(SecurityBase.metadata.tables))
        self.assertEqual(next(c['mysql_type'] for c in columns if c['table']=='review_findings' and c['column']=='text'),'LONGTEXT')
        self.assertEqual(next(c['foreign_keys'] for c in columns if c['table']=='auth_sessions' and c['column']=='user_id'),['users.id'])
        er=diagrams(source_assets())['data_model.mmd'].decode('utf-8')
        self.assertIn('users ||--o| auth_user_state : user_id',er)
        self.assertIn('users ||..o{ auth_sessions : user_id',er)
        self.assertIn('auth_sessions |o..o{ auth_tokens : session_id',er)

    def test_repeat_generation_is_byte_stable_and_drift_is_rejected(self):
        first,checks=collect();second,_=collect();self.assertEqual(first,second);self.assertTrue(checks['ok'])
        with tempfile.TemporaryDirectory() as d:
            out=Path(d);publish(out,first);before={p.name:p.stat().st_mtime_ns for p in out.iterdir()}
            publish(out,second);self.assertEqual(before,{p.name:p.stat().st_mtime_ns for p in out.iterdir()})
            (out/'counts.json').write_bytes(b'changed')
            with self.assertRaises(ValueError):publish(out,first,verify=True)
