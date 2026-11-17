"""W31's exclusive MySQL lifecycle with W40's actual account/claim UI clicks."""
from __future__ import annotations
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import secrets
import sys
import time
from urllib.parse import parse_qs,urlsplit

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
ORIGINAL=Path(os.environ.get('W40_ORIGINAL_ROOT',str(ROOT))).resolve()
from scripts.w31_delivery_walkthrough import W31Walkthrough
from scripts import w16_delivery_walkthrough as shared
from scripts.w31_e2e_server import local_network_only


class W40Walkthrough(W31Walkthrough):
    def __init__(self,output,base):
        super().__init__(output,base,timeout=300)
        self.login='w40-'+secrets.token_hex(6)+'@example.invalid'
        self.sample=ROOT/'data/raw/chinese_contracts/beijing-market-contracts/texts/t20191129_722937.txt'
        self.state.update(scope='W40 external source copy + exclusive real MySQL + real Chrome account/claim/review clicks',
            project=str(ROOT),external_requests=0,provider_response_calls=0,actual_model=None,
            source_hashes={name:shared.sha(ROOT/name) for name in (
                'src/ui/app.py','src/ui/workspace.py','src/api/account.py','src/rag/index.py',
                'src/api/workspace.py','src/auth/service.py','scripts/w40_ui_acceptance.py')})
        self.save()

    def shot(self,page,name,expected,actual,*,full_page=False):
        path=self.output/(name+'.png')
        page.screenshot(path=str(path),full_page=full_page,timeout=30000)
        item={'step':name,'path':path.relative_to(ORIGINAL).as_posix(),'sha256':shared.sha(path)}
        self.state['shots'].append(item)
        self.state['expected_actual'].append({'step':name,'expected':expected,'actual':actual,'screenshot':item['path']})
        self.save()

    def browser(self):
        from playwright.sync_api import sync_playwright,expect
        from scripts.w30_demo import verify_offline
        blocked,errors=set(),[]
        downloaded=self.workspace/'downloaded-report.html'
        with sync_playwright() as engine:
            browser=engine.chromium.launch(executable_path=str(shared.CHROME),headless=True)
            context=browser.new_context(viewport={'width':1440,'height':1000},accept_downloads=True)
            def route(request):
                address=urlsplit(request.request.url)
                if address.scheme in {'file','data','blob','about'} or address.hostname in {'127.0.0.1','localhost'}:
                    request.continue_()
                else:
                    blocked.add(address.hostname or address.scheme);request.abort()
            context.route('**/*',route)
            page=context.new_page()
            page.on('pageerror',lambda error:errors.append(str(error)))
            def response_log(response):
                value=urlsplit(response.url)
                if value.hostname in {'127.0.0.1','localhost'}:
                    with (self.output/'requests.txt').open('a',encoding='utf-8') as log:
                        log.write(json.dumps({'method':response.request.method,'path':value.path,'status':response.status,'at':shared.now()})+'\n')
            page.on('response',response_log)
            try:
                with self.step('游客身份条与独立账户入口',['real Chrome /ui/02-upload/; same-origin /api/auth/me']) as row:
                    page.goto(self.origin+'/ui/02-upload/',wait_until='domcontentloaded',timeout=60000)
                    nav=page.locator('.topbar-meta [data-account-identity]')
                    expect(nav).to_contain_text('游客',timeout=60000)
                    expect(nav.get_by_role('link',name='登录/注册')).to_be_visible()
                    row['identity_kind']=context.request.get(self.origin+'/api/auth/me').json()['kind']
                    assert row['identity_kind']=='anonymous'
                    self.shot(page,'00-guest-header','顶部游客身份与可发现的登录入口',nav.inner_text())
                with self.step('游客真实上传并生成报告',['existing Gradio upload -> rule graph -> persisted review']) as row:
                    page.locator('#workspace-contract-file input[type=file]').set_input_files(str(self.sample))
                    expect(page.get_by_text(self.sample.name,exact=False).first).to_be_visible(timeout=30000)
                    started=time.perf_counter();page.locator('#workspace-review-submit').click()
                    link=page.locator('#workspace-review-result a[href*="/ui/05-report/?review_id="]')
                    expect(link).to_be_visible(timeout=180000)
                    rid=parse_qs(urlsplit(link.get_attribute('href')).query)['review_id'][0]
                    link.click();page.wait_for_url('**/ui/05-report/**',wait_until='domcontentloaded',timeout=60000)
                    expect(page.locator('#workspace-report-summary')).to_contain_text(self.sample.name,timeout=60000)
                    self.state['click_to_report_seconds']=round(time.perf_counter()-started,6)
                    payload=context.request.get(self.origin+'/api/review/'+rid).json()
                    findings=payload['rule_result']['compliance_result']['findings']
                    candidates=[item for finding in findings for item in finding.get('candidates',[])]
                    assert candidates and payload['llm_result']['attempted_calls']==0
                    assert all(item.get('ranking',{}).get('backend')=='topic-prior-law-article-v1' for item in candidates), 'candidate backend differs from current prior_law implementation'
                    self.state.update(review_id=rid,input_sha256=shared.sha(self.sample),candidate_occurrences=len(candidates),
                        clauses=len(payload['rule_result']['clauses']),llm_attempted_calls=0)
                    row.update(review_id=rid,input_sha256=shared.sha(self.sample),candidate_occurrences=len(candidates))
                    self.shot(page,'01-guest-report','游客真实规则报告；不在证据中保存全文',page.locator('#workspace-report-summary').inner_text())
                with self.step('导出原有离线报告',['confirm export; actual browser download to external workspace']) as row:
                    page.locator('#report-export-confirm input').check()
                    page.locator('#report-export').click()
                    link=page.locator('#workspace-report-download a[href$="/report.html"]')
                    expect(link).to_be_visible(timeout=30000)
                    with page.expect_download(timeout=30000) as event:link.click()
                    download=event.value;assert not download.failure();download.save_as(str(downloaded))
                    row.update(sha256=shared.sha(downloaded),bytes=downloaded.stat().st_size,external_path=str(downloaded))
                    self.state['download']={key:row[key] for key in ('sha256','bytes','external_path')}
                with self.step('独立页真实注册并保持既有身份会话',['header account link; native register form']) as row:
                    page.locator('[data-account-identity] a').click()
                    page.wait_for_url('**/account',wait_until='domcontentloaded')
                    expect(page.get_by_role('heading',name='登录注册与账户维护',exact=True)).to_be_visible()
                    assert all(page.locator('#'+name).count()==1 for name in ('verify','request-reset','reset','refresh'))
                    self.shot(page,'02-account-entry','独立账户页复用登录注册与原有安全操作','/account with native forms and maintenance actions')
                    form=page.locator('form[action="/api/auth/register"]')
                    form.locator('input[name=login]').fill(self.login)
                    form.locator('input[name=password]').fill(self.login_password)
                    with page.expect_response(lambda r:urlsplit(r.url).path=='/api/auth/register') as response:
                        form.get_by_role('button',name='注册',exact=True).click()
                    assert response.value.status==303
                    page.wait_for_url('**/ui/08-auth-library/**',wait_until='domcontentloaded',timeout=60000)
                    expect(page.locator('.topbar-meta [data-identity-name]')).to_have_text(self.login,timeout=60000)
                    identity=context.request.get(self.origin+'/api/auth/me').json()
                    assert identity['kind']=='user' and identity['claimable_contracts']==1
                    row.update(identity_kind=identity['kind'],claimable_contracts=identity['claimable_contracts'])
                    self.shot(page,'03-registered-header','顶部显示真实登录名和退出入口',page.locator('.topbar-meta [data-account-identity]').inner_text())
                with self.step('分离的登录与匿名认领页签',['native tabs; explicit claim confirmation']) as row:
                    page.get_by_role('tab',name='登录/注册',exact=True).click()
                    expect(page.locator('#workspace-auth-forms')).to_be_visible()
                    self.shot(page,'04-auth-tab','登录注册表单独立于认领操作','登录/注册 tab visible')
                    page.get_by_role('tab',name='认领匿名记录',exact=True).click()
                    expect(page.locator('#workspace-auth-forms')).to_be_hidden()
                    expect(page.locator('#library-claim-confirm')).to_be_visible()
                    page.locator('#library-claim-confirm input').check();page.locator('#library-claim').click()
                    expect(page.locator('#library-claim-result')).to_contain_text('认领',timeout=30000)
                    with self.connection() as connection:
                        row['identity']=self.identity(connection)
                        with connection.cursor() as cursor:
                            cursor.execute('SELECT owner_kind FROM contract_review.contracts WHERE id=(SELECT contract_id FROM contract_review.reviews WHERE id=%s)',(rid,))
                            owner=cursor.fetchone()[0]
                            cursor.execute('SELECT COUNT(*) FROM contract_review.users');users=cursor.fetchone()[0]
                    assert owner=='user' and users==1
                    assert context.request.get(self.origin+'/api/review/'+rid).status==200
                    row.update(owner_kind=owner,registered_users=users)
                    self.shot(page,'05-claim-tab','仅确认后将本浏览器匿名记录转给当前账户',page.locator('#library-claim-result').inner_text())
                with self.step('顶部退出和独立页再次登录',['existing logout; native login; no added login storage']) as row:
                    page.locator('[data-identity-logout] button').click()
                    page.wait_for_url('**/ui/08-auth-library/**',wait_until='domcontentloaded',timeout=60000)
                    expect(page.locator('.topbar-meta [data-identity-name]')).to_have_text('游客',timeout=60000)
                    assert context.request.get(self.origin+'/api/review/'+rid).status==404
                    page.locator('[data-account-identity] a').click();page.wait_for_url('**/account',wait_until='domcontentloaded')
                    form=page.locator('form[action="/api/auth/login"]')
                    form.locator('input[name=login]').fill(self.login);form.locator('input[name=password]').fill(self.login_password)
                    with page.expect_response(lambda r:urlsplit(r.url).path=='/api/auth/login') as response:
                        form.get_by_role('button',name='登录',exact=True).click()
                    assert response.value.status==303
                    page.wait_for_url('**/ui/08-auth-library/**',wait_until='domcontentloaded',timeout=60000)
                    expect(page.locator('.topbar-meta [data-identity-name]')).to_have_text(self.login,timeout=60000)
                    assert context.request.get(self.origin+'/api/review/'+rid).status==200
                    row.update(logout_review_status=404,login_review_status=200)
                    self.shot(page,'06-login-restored','同一账户重新登录后可访问已认领资料','existing cookie session restored')
                with self.step('旧安全路径兼容和登录续期',['/account/security; existing POST /api/auth/refresh']) as row:
                    page.goto(self.origin+'/account/security',wait_until='domcontentloaded')
                    expect(page.locator('[data-identity-name]')).to_have_text(self.login,timeout=30000)
                    with page.expect_response(lambda r:urlsplit(r.url).path=='/api/auth/refresh') as response:
                        page.locator('#refresh').click()
                    assert response.value.status==200
                    row['refresh_status']=response.value.status
                    self.shot(page,'07-account-compatibility','保留邮箱验证、找回密码、续期操作','/account/security alias; refresh HTTP 200')
                with self.step('人工复核页沿用同一身份条',['existing human-review native page; same cookie identity']) as row:
                    page.goto(self.origin+'/ui/10-human-review/',wait_until='domcontentloaded',timeout=60000)
                    expect(page.locator('.topbar-meta [data-identity-name]')).to_have_text(self.login,timeout=60000)
                    row['identity_kind']=context.request.get(self.origin+'/api/auth/me').json()['kind']
                    assert row['identity_kind']=='user'
                    self.shot(page,'08-human-review-identity','评测复核页保持同一公开账户标识','identity kind=user; no additional login storage')
                with self.step('跨身份隔离与离线下载核对',['new browser identity; offline HTML from actual download']) as row:
                    other=browser.new_context()
                    try:
                        denied=other.request.get(self.origin+'/api/review/'+rid+'/report.html')
                        assert denied.status==404;row['other_identity_status']=denied.status
                    finally:other.close()
                    offline=browser.new_context(viewport={'width':1440,'height':1000},offline=True)
                    try:
                        viewer=offline.new_page();external=[]
                        viewer.on('request',lambda request:external.append(request.url) if urlsplit(request.url).scheme in {'http','https'} else None)
                        viewer.goto(downloaded.as_uri(),wait_until='load')
                        assert viewer.evaluate('navigator.onLine') is False and not external
                        self.shot(viewer,'09-offline-report','真实下载的报告可断网阅读；只留视口截图','navigator_online=false; external_requests=0')
                    finally:offline.close()
                assert not blocked and not errors
                self.state.update(browser_version=browser.version,browser_page_errors=errors,blocked_external_domains=sorted(blocked))
            finally:
                if self.state['errors']:page.screenshot(path=str(self.output/'failure.png'),full_page=False)
                context.close();browser.close()
        with self.step('复用W30完整离线复核',['verify_offline external downloaded report']) as row:
            result=verify_offline(downloaded,len(candidates));self.state['offline']=result;row.update(**result)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true');parser.add_argument('--out-root',type=Path,required=True)
    parser.add_argument('--base-root',type=Path,required=True);args=parser.parse_args()
    if ROOT==ORIGINAL:parser.error('run the copied driver from the external verification project')
    out=args.out_root.resolve();base=args.base_root.resolve()
    if not out.is_relative_to(ORIGINAL/'docs/reports/evidence/W40') or base.is_relative_to(ORIGINAL):
        parser.error('W40 evidence and external temporary MySQL roots required')
    if not args.run:print('Plan: reuse W31 exclusive MySQL lifecycle, verify real account/claim/review UI, keep full download outside repository');return 0
    local_network_only()
    stamp=datetime.now().strftime('%Y%m%dT%H%M%S')+'-'+secrets.token_hex(4)
    value=W40Walkthrough(out/('e2e_'+stamp),base/('mysql-'+secrets.token_hex(8)))
    code=value.execute();print(json.dumps({'evidence':str(value.output),'exit_code':code},ensure_ascii=False));return code


if __name__=='__main__':raise SystemExit(main())
