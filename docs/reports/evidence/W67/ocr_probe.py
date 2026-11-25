"""在独立副本复验实际 OCR 主链、降级、错误收口与导出。"""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

import fitz
from fastapi.testclient import TestClient

from src.api.workspace import create_workspace_app
from src.data_loader.ocr_runtime import get_ocr_runtime, OcrUnavailable
from src.persistence.database import Database
from src.services.review import ReviewService
from tests.test_w40_index_guard import fixture_law


out, source = map(Path,sys.argv[1:3])
assert Path.cwd().resolve().parent.name.startswith("codex-w67-ocr-") and not Path(".env").exists()
state = {"source_pages":[22,23],"source_sha256":sha256(source.read_bytes()).hexdigest(),
         "external_requests":0,"provider_calls":0,"official_db_access":0}
with fitz.open(source) as original, fitz.open() as image_pdf:
    for n in state["source_pages"]:
        page = original[n-1]
        assert not page.get_text().strip()
        image_pdf.insert_pdf(original, from_page=n-1, to_page=n-1)
    pdf = image_pdf.tobytes(garbage=3, deflate=True)
assert len(pdf) <= 5 * 1024 * 1024
state["input_sha256"] = sha256(pdf).hexdigest()
svc = ReviewService()
svc.laws_path.parent.mkdir(parents=True,exist_ok=True)
with svc.laws_path.open("x",encoding="utf-8") as stream:
    for i in range(3):
        stream.write(json.dumps(fixture_law(f"w67-ocr-{i}"),ensure_ascii=False)+"\n")
assert svc.prepare_index()["status"]=="ready"
db=Database.for_sqlite_fixture(":memory:")
db.migrate()
runtime = get_ocr_runtime()
app=create_workspace_app(svc,database=db,prepare=False,with_ui=False)
try:
    runtime.start()
    deadline = time.monotonic()+420
    while time.monotonic()<deadline:
        status=runtime.status()
        if status["table"]["state"]=="ready" and status["fallback"]=="ready":
            break
        time.sleep(1)
    else:
        raise TimeoutError("本机预置 OCR 模型未在时限内就绪：" + str(runtime.status()))
    state["runtime"] = {"primary":status["table"]["state"],"fallback":status["fallback"]}
    structure = runtime.workers["structure"]
    base = runtime.workers["rapid"]
    original_call=structure.call
    calls=0

    def break_second(*args, **kwargs):
        global calls
        calls+=1
        if calls==2:
            raise OcrUnavailable("W67 受控故障：第二页结构 OCR 不可用")
        return original_call(*args,**kwargs)

    with TestClient(app) as client:
        def post():
            return client.post("/api/review",files={"file":("scan.pdf",pdf)},data={"mode":"rule_based"},timeout=240)

        with patch.object(structure,"call",side_effect=break_second):
            fallback=post()
        state["mixed_http"]=fallback.status_code
        assert fallback.status_code==200, fallback.text[:300]
        result=fallback.json()
        rid=result["review_id"]
        fields=("input_text_source","structure_lost","input_ocr_pages","input_ocr_tables","input_warnings")
        loaded=client.get("/api/review/"+rid).json()
        observed=result["rule_result"]
        assert all(loaded["rule_result"][k]==observed[k] for k in fields)
        engines=[row["engine"] for row in observed["input_ocr_pages"]]
        assert engines==["pp_structure_v3_mobile","rapidocr_onnx"],engines
        assert observed["structure_lost"]
        html=client.get("/api/review/"+rid+"/report.html")
        assert html.status_code==200 and "OCR" in html.text
        state["mixed"]={"engines":engines,"stored_fields_equal":True,"tables":len(observed["input_ocr_tables"]),
                        "warnings":len(observed["input_warnings"]),"html_http":html.status_code}
        count=len(client.get("/api/contracts").json()["items"])
        failure=OcrUnavailable("W67 受控故障：两路识别均不可用")
        with patch.object(structure,"call",side_effect=failure), patch.object(base,"call",side_effect=failure):
            failed=post()
        state["dual_failure_http"]=failed.status_code
        assert failed.status_code==422
        assert len(client.get("/api/contracts").json()["items"])==count
        retry=post()
        state["retry_http"]=retry.status_code
        assert retry.status_code==200
        engines=[r["engine"] for r in retry.json()["rule_result"]["input_ocr_pages"]]
        assert engines==["pp_structure_v3_mobile"]*2,engines
        assert client.get("/api/review/"+rid+"/report.html").content==html.content
        state["retry"]={"engines":engines,"previous_export_unchanged":True,"failed_upload_not_listed":True}
    state["status"]="pass"
except Exception as error:
    state.update(status="failed",error_type=type(error).__name__,error=str(error)[:450])
    raise
finally:
    runtime.close()
    db.dispose()
    state["workers_closed"]=all(worker.process is None or worker.process.poll() is not None for worker in runtime.workers.values())
    out.write_text(json.dumps(state,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
