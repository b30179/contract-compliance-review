from pathlib import Path
import tempfile
from copy import deepcopy

from fastapi.testclient import TestClient
from src.api.workspace import create_workspace_app
from src.persistence import Database
from src.runtime import ROOT
from src.services.review import ReviewService
from src.services.workspace import ANON_COOKIE
from tests.test_w4_persistence import fixture_result


def test_owner_direction_reads_do_not_mutate_the_saved_review_and_other_identity_is_denied():
    parent=ROOT/'.runtime/tests';parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='w32-api-',dir=parent) as folder:
        database=Database.for_sqlite_fixture(':memory:');database.migrate()
        app=create_workspace_app(ReviewService(Path(folder)),database=database,with_ui=False,prepare=False)
        with TestClient(app) as owner,TestClient(app) as other:
            owner.get('/api/auth/me').raise_for_status()
            facade=app.state.workspace
            principal=facade.auth.anonymous_principal(owner.cookies.get(ANON_COOKIE))
            payload=fixture_result('隔离方向接口测试，甲方承担维修费用。'.encode())
            finding=payload['rule_result']['compliance_result']['findings'][0]
            finding['candidates']=[{'record_id':'fixture-law-only','law_title':'测试条文','article_number':'第一条',
                'text':'本数据只用于接口边界测试。','candidate_only':True}]
            facade.repository.save_review(payload,principal)
            url='/api/review/'+payload['review_id']
            before=owner.get(url).json()
            result=owner.get(url+'/direction')
            assert result.status_code==200
            value=result.json()
            assert value['pair_count']==1 and value['provider_response_calls']==0
            assert all(value['items'][0][field]=='不确定' for field in ('obligor','direction','condition'))
            assert owner.get(url).json()==before
            assert other.get(url+'/direction').status_code==404
            assert other.get(url+'/direction.html').status_code==404
            html=owner.get(url+'/direction.html')
            assert html.status_code==200 and '<script' not in html.text and '不确定' in html.text
            assert html.headers['cache-control']=='no-store'
        database.dispose()


def test_direction_view_escapes_untrusted_source_text_and_keeps_uncertainty():
    from src.ui.direction import panel,offline_html
    value={'items':[{'clause_index':0,'law_title':'<script>bad()</script>','article_number':'第一条',
        'obligor':'不确定','direction':'不确定','condition':'不确定','evidence':'<img src=x onerror=bad()>'}],
        'uncovered_clauses':[{'clause_index':1}]}
    html=offline_html(value)
    assert '<script>' not in html and '<img ' not in html
    assert '&lt;script&gt;' in html and '没有候选' in html
