"""对本轮独占应用执行实际 HTTP 用例。每个用例单独留结果。"""
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
import json
import secrets
import sys
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from zipfile import ZipFile

from docx import Document
import fitz
import httpx
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject

OUT = Path(__file__).resolve().parent
run = sys.argv[1] if len(sys.argv) > 1 else "api"
ready = json.loads((OUT / "audit-app/app-ready.json").read_text("utf-8"))
url = ready["url"]
assert urlsplit(url).hostname == "127.0.0.1" and urlsplit(url).port == ready["app_port"] != 17860
t = datetime.now(ZoneInfo("Asia/Shanghai")).date()
due = (t + timedelta(days=20)).isoformat()
suffix = secrets.token_hex(4)
pwd = secrets.token_urlsafe(24)
owner_mail = f"audit-{suffix}@example.invalid"
peer_mail = f"peer-{suffix}@example.invalid"
prefix = f"验收采购合同-{suffix}"
text = (f"{prefix}\n采购人：甲方，供货方：乙方。\n第一条　采购标的与价款\n乙方供货十台，价款合计人民币10000元。\n"
        f"第二条　履约期限\n合同到期日：{due}。乙方在到期日前交付并提交验收清单。\n"
        "第三条　违约责任\n乙方逾期交付的，每逾期一日按未交货价款的10%支付违约金。\n"
        "第四条　责任免除\n无论任何原因，乙方概不承担任何责任。\n")
cases, state = [], {}


def client():
    return httpx.Client(base_url=url, trust_env=False, timeout=200)


def request(c, method, path, *statuses, **kwargs):
    assert path.startswith("/") and not path.startswith("//")
    response = c.request(method, path, **kwargs)
    if response.status_code not in (statuses or (200,)):
        try:
            detail = response.json().get("detail")
            code = detail.get("code") if isinstance(detail, dict) else ""
        except (TypeError, ValueError):
            code = ""
        raise AssertionError(f"{method} {path.split('?')[0]} HTTP {response.status_code} {code or ''}; 预期 {statuses or (200,)}")
    return response


def case(name, function):
    try:
        result = function()
        cases.append({"name": name, "status": "issue" if result.get("finding") else "pass", "result": result})
    except Exception as error:
        message = str(error).replace(pwd, "已遮盖")
        cases.append({"name": name, "status": "failed", "error": type(error).__name__, "detail": message[:550]})
    print(cases[-1]["status"], name, flush=True)


def review(c, name, content, *, contract_id="", mode="rule_based", scenario="", codes=(200,)):
    return request(c, "POST", "/api/review", *codes, files={"file": (name, content)},
                   data={"mode": mode, "contract_id": contract_id, "scenario": scenario})


def register(c, email):
    return request(c, "POST", "/api/auth/register", json={"login": email, "password": pwd}).json()


def saved(c, review_id):
    return request(c, "GET", "/api/review/" + review_id).json()


def pdf_bytes(scanned=False):
    with fitz.open() as pdf:
        page = pdf.new_page()
        page.insert_text((42, 65), text, fontsize=12, fontname="china-s")
        if scanned:
            with fitz.open() as raster:
                img = raster.new_page()
                img.insert_image(img.rect, stream=page.get_pixmap(dpi=100).tobytes("png"))
                return raster.tobytes(deflate=True)
        page_data = pdf.tobytes()
    # 同 W18 的本地 BMP 字符夹具，显式声明 CJK 编码。
    writer = PdfWriter()
    writer.clone_document_from_reader(PdfReader(BytesIO(page_data)))
    for page in writer.pages:
        for font in (page.get('/Resources') or {}).get('/Font', {}).values():
            font.get_object()[NameObject('/Encoding')] = NameObject('/UniGB-UCS2-H')
    stream = BytesIO()
    writer.write(stream)
    return stream.getvalue()


with client() as owner, client() as peer:
    entry = ("/ui/01-dashboard/","/ui/02-upload/","/ui/03-review/","/ui/04-collaboration/","/ui/05-report/",
             "/ui/06-version-diff/","/ui/07-analytics/","/ui/08-auth-library/","/ui/09-obligation/","/ui/10-human-review/")
    case("健康检查、认证迁移和全部实际页面", lambda: {
        "index": request(owner,"GET","/api/health").json()["status"],
        "db": request(owner,"GET","/api/health").json()["database"]["status"],
        "auth": request(owner,"GET","/api/auth/security").json().get("status"),
        "routes": {path: request(owner,"GET",path).status_code for path in (*entry, "/account", "/account/security")}})
    case("游客可匿名使用且认领须登录", lambda: {
        "identity": request(owner,"GET","/api/auth/me").json()["kind"],
        "guest_claim": request(owner,"POST","/api/auth/claim",401).status_code,
        "guest_library_items": len(request(owner,"GET","/api/contracts").json()["items"])})
    case("无效注册及错误密码明确拒绝", lambda: {
        "invalid_email": request(owner,"POST","/api/auth/register",422,json={"login":"invalid","password":pwd}).status_code,
        "invalid_login": request(owner,"POST","/api/auth/login",401,json={"login":owner_mail,"password":pwd}).status_code,
        "page_retry": "account-error" in request(owner,"POST","/api/auth/login",401,
                        data={"from_account":"1","login":owner_mail,"password":pwd}).text})
    def first():
        response=review(owner,prefix+".txt",text.encode())
        result=response.json()
        state["a"]=result["review_id"]
        row=request(owner,"GET","/api/contracts").json()["items"][0]
        state["contract"]=row["id"]
        checks=result["rule_result"]
        assert response.headers["x-persisted"]=="true" and checks.get("scenario")=="采购"
        raw=checks["compliance_result"]
        assert len(raw.get("findings",[]))>0, "审查未返回条款级记录"
        return {"scenario":checks["scenario"],"method":checks.get("scenario_method"),
                "findings":len(raw["findings"]), "risk_score_state":raw.get("risk_score_state"),
                "extraction":checks["extraction_result"]["status"],"report":checks["report_result"]["status"]}
    case("游客 TXT → 场景路由 → 多 Agent 审查 → MySQL 入库",first)
    def reports():
        a=state["a"]
        report=request(owner,"GET",f"/api/review/{a}/report")
        offline=request(owner,"GET",f"/api/review/{a}/report.html")
        assert prefix in report.text and prefix in offline.text
        assert "Content-Security-Policy" in offline.headers
        assert "候选" in offline.text
        return {"md_bytes":len(report.content),"html_bytes":len(offline.content),"csp":True}
    case("原报告在线回读、Markdown 与离线 HTML 导出",reports)
    def owner_claim():
        register(peer,peer_mail)
        register(owner,owner_mail)
        a, cid=state["a"], state["contract"]
        assert request(owner,"GET",f"/api/review/{a}",404).status_code==404
        assert request(owner,"GET","/api/auth/me").json()["claimable_contracts"]>=1
        gained=request(owner,"POST","/api/auth/claim").json()
        assert gained["claimed_reviews"]>=1
        assert saved(owner,a)["review_id"]==a
        no_change=request(owner,"POST","/api/auth/claim").json()
        assert no_change["claimed_contracts"]==no_change["claimed_reviews"]==0
        assert request(peer,"GET",f"/api/contracts/{cid}",404).status_code==404
        duplicates=request(owner,"POST","/api/auth/register",409,json={"login":owner_mail,"password":pwd})
        return {"claimed":gained,"repeat":no_change,"duplicate_registration":duplicates.status_code}
    case("注册前后归属、手动认领、不重复转移及账户隔离",owner_claim)
    def upload_invalid():
        return {name: review(owner,filename,data,codes=(status,)).status_code for name,filename,data,status in
                [("unsupported","unsupported.bin",b"not a contract",415),("empty","empty.txt",b"",422),
                 ("damaged_pdf","damaged.pdf",b"%PDF-bad",422),("oversize","large.txt",b"A"*(5*1024*1024+1),413),
                 ("scanned_ocr_disabled","scanned.pdf",pdf_bytes(True),422)]}
    case("上传异常、超 5 MiB 与关闭 OCR 的扫描件",upload_invalid)
    def other_formats():
        doc=Document()
        for line in text.splitlines():
            doc.add_paragraph(line)
        stream=BytesIO()
        doc.save(stream)
        results={}
        for name,content in (("docx",stream.getvalue()),("pdf",pdf_bytes())):
            result=review(owner,f"{prefix}-格式.{name}",content).json()
            rule=result["rule_result"]
            assert "10000" in "".join(rule["text"].split()) and rule.get("scenario")=="采购", (name, rule.get("scenario"))
            results[name]={"scenario":rule["scenario"],"extract_status":rule["extraction_result"]["status"]}
        return results
    case("DOCX 与有文字层 PDF 的内容抽取",other_formats)
    def batch():
        stream=BytesIO()
        with ZipFile(stream,"w") as archive:
            archive.writestr("采购主合同.pdf",pdf_bytes())
            archive.writestr("附件.pdf",pdf_bytes())
        payload={"files":("合同包.zip",stream.getvalue())}
        roles=json.dumps({"采购主合同.pdf":"primary","附件.pdf":"attachment"},ensure_ascii=False)
        request(owner,"POST","/api/review/batch",422,files=payload,data={"roles":"[]","inspect_only":"true"})
        inspected=request(owner,"POST","/api/review/batch",files=payload,
                          data={"roles":roles,"inspect_only":"true"}).json()
        assert inspected["review_started"] is False
        assert {r["role"] for r in inspected["items"]}=={"primary","attachment"}
        result=request(owner,"POST","/api/review/batch",files=payload,data={"roles":roles}).json()
        return {"inspection_roles":[r["role"] for r in inspected["items"]],"result_keys":sorted(result),
                "batch_status":result.get("status"),"items":[{k:r.get(k) for k in ('role','status','error_code')}
                                                              for r in result.get("items",[])]}
    case("PDF 合同包预检、角色校验、主附件分支",batch)
    def versions():
        a, cid=state["a"], state["contract"]
        duplicate=review(owner,prefix+".txt",text.encode(),contract_id=cid).json()
        history=duplicate.get("same_content_history")
        assert history and history.get("review_id")==a
        new=review(owner,prefix+"-修订.txt",text.replace("10000","12000").encode(),contract_id=cid,
                   scenario="采购").json()
        b=new["review_id"]
        state["b"]=b
        method=new["rule_result"]["scenario_method"]
        assert method=="manual_selection"
        diff=request(owner,"POST","/api/compare",json={"left_id":a,"right_id":b}).json()
        assert diff["counts"]["modified"]>0
        loaded=request(owner,"GET","/api/compare",params={"left_id":a,"right_id":b}).json()
        assert diff["counts"]==loaded["counts"]
        reversed_result=request(owner,"POST","/api/compare",json={"left_id":b,"right_id":a}).json()
        assert reversed_result["counts"]["modified"]>0
        request(owner,"POST","/api/compare",422,json={"left_id":a,"right_id":a})
        request(peer,"GET",f"/api/review/{b}/report.html",404)
        return {"repeat_hint":bool(history),"override":method,"counts":diff["counts"],"readback":True}
    case("同内容提示、新版沿用合同、双向比较和保存回读",versions)
    def analysis():
        owned=request(owner,"GET","/api/analytics").json()
        other=request(peer,"GET","/api/analytics").json()
        overview=request(owner,"GET","/api/dashboard").json()["metrics"]
        assert owned["summary"]["review_count"]>0
        assert other["summary"]["review_count"]==0
        assert overview["today_review_count"]>0
        return {"owner_reviews":owned["summary"]["review_count"],"peer_reviews":other["summary"]["review_count"],
                "overview_metrics":overview}
    case("看板、风险统计及零数据账户",analysis)
    def finding():
        a=state["b"]
        result=request(owner,"GET",f"/api/review/{a}/findings").json()["items"]
        row=result[0]
        identifier=row.get("finding_id",row.get("id"))
        assert identifier is not None
        path=f"/api/review/{a}/findings/{identifier}/human-review"
        request(owner,"PUT",path,422,json={"note":"隔离测试意见","confirmed":False})
        saved_result=request(owner,"PUT",path,json={"note":"隔离测试意见","confirmed":True}).json()
        request(peer,"PUT",path,404,json={"note":"隔离测试意见","confirmed":True})
        observed=request(owner,"GET",f"/api/review/{a}/findings").json()["items"]
        assert "隔离测试意见" in json.dumps(observed,ensure_ascii=False)
        return {"items":len(result),"saved":bool(saved_result),"ownership":404}
    case("人工复核意见保存、确认和权限校验",finding)
    def due_tasks():
        cid=state["contract"]
        candidate=request(owner,"GET",f"/api/contracts/{cid}/due-date").json()
        payload={"contract_id":cid,"description":"验收前交付并提交清单","due_date":due,
                 "source_note":"隔离合成合同第二条，合同到期日和交付要求"}
        request(owner,"POST","/api/obligations",422,json={**payload,"source_note":""})
        request(owner,"POST","/api/obligations",422,json={**payload,"due_date":"2026-02-30"})
        request(peer,"POST","/api/obligations",404,json=payload)
        added=request(owner,"POST","/api/obligations",json=payload).json()
        repeat=request(owner,"POST","/api/obligations",json=payload).json()
        state["task"]=added
        before=request(owner,"POST","/api/reminders/run").json()
        again=request(owner,"POST","/api/reminders/run").json()
        view=request(owner,"GET","/api/obligations").json()
        other=request(peer,"GET","/api/obligations").json()
        assert before["created_count"]>0 and again["created_count"]==0 and not other["notifications"]
        assert any(item["id"]==added["id"] for item in view["items"])
        assert repeat["id"]==added["id"], "重复提交同一履约事项得到两个 ID"
        return {"date_candidate":{k:candidate.get(k) for k in ("status","due_date","persisted")},
                "first":before["created_count"],"repeat":again["created_count"],"peer_notices":len(other["notifications"])}
    case("履约候选、日期与依据校验、重复提交和通知去重",due_tasks)
    def archive():
        cid,a=state["contract"],state["a"]
        request(owner,"GET",f"/api/contracts/{cid}/export",422)
        received=request(owner,"GET",f"/api/contracts/{cid}/export",params={"confirmed":"true"})
        assert received.headers.get("content-disposition")
        request(owner,"DELETE",f"/api/contracts/{cid}",422)
        request(peer,"DELETE",f"/api/contracts/{cid}",404,params={"confirmed":"true"})
        request(owner,"DELETE",f"/api/contracts/{cid}",params={"confirmed":"true"})
        remaining=request(owner,"GET","/api/contracts").json()["items"]
        assert cid not in {row["id"] for row in remaining}
        archived_review=request(owner,"GET",f"/api/review/{a}",200,404)
        archived_html=request(owner,"GET",f"/api/review/{a}/report.html",200,404)
        package=request(owner,"GET",f"/api/contracts/{cid}/export",params={"confirmed":"true"})
        return {"export":received.status_code,"archived_absent_from_list":True,
                "prior_report_http":archived_review.status_code,"prior_html_http":archived_html.status_code,
                "archived_contract_export_http":package.status_code,
                "finding":"归档后从资料库消失且历史报告不可直接读取" if archived_html.status_code==404 else None}
    case("合同导出确认、软归档、既有报告留档",archive)
    def disabled_models():
        r=review(owner,prefix+"-自动.txt",text.encode(),mode="auto").json()
        llm=r.get("llm_result") or {}
        direction=request(owner,"GET",f"/api/review/{r['review_id']}/direction",200,422)
        accuracy=direction.json().get("accuracy")
        assert accuracy is None or (isinstance(accuracy,dict) and all(v is None for v in accuracy.values())),accuracy
        return {"model_status":llm.get("status"),"direction_http":direction.status_code,
                "accuracy":accuracy,"fallback":llm.get("fallback_reason"),"attempted_calls":llm.get("attempted_calls"),
                "successful_calls":llm.get("successful_calls"),"response_calls":llm.get("provider_response_calls"),
                "finding":"关闭 LLM 时界面仍记录发起模型调用" if llm.get("attempted_calls") else None}
    case("自动审查模型关停降级与方向层无虚假准确率",disabled_models)
    def auth_session():
        refreshed=request(owner,"POST","/api/auth/refresh").json()
        assert refreshed.get("user")
        request(owner,"POST","/api/auth/logout",303)
        assert request(owner,"GET","/api/auth/me").json()["kind"]=="anonymous"
        request(owner,"GET",f"/api/review/{state['a']}",404)
        request(owner,"POST","/api/auth/login",json={"login":owner_mail,"password":pwd})
        assert request(owner,"GET","/api/auth/me").json()["kind"]=="user"
        return {"refresh":True,"logout_guest":True,"relogin":True}
    case("续期、退出与重新登录",auth_session)

with (OUT / f"{run}.json").open("x",encoding="utf-8") as stream:
    json.dump({"scope":"隔离 MySQL HTTP 接口", "cases":cases},stream,ensure_ascii=False,indent=2)
