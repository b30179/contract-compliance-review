"""Exercise the actual human-review page with one isolated synthetic reviewer."""
from __future__ import annotations

from argparse import ArgumentParser
from collections import Counter
from contextlib import contextmanager
import csv
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
from threading import Thread
import time
from types import SimpleNamespace
from urllib.parse import urlsplit
from zipfile import ZipFile

ROOT = next(path for path in Path(__file__).resolve().parents if (path / "src/services/human_review.py").is_file())
ACTOR = "w20-drill-fixture"
ROUTE = "/ui/10-human-review/"


def dump(path, data):
    path.write_bytes((json.dumps(data,ensure_ascii=False,indent=2)+"\n").encode("utf-8"))


def digest(raw):
    return sha256(raw).hexdigest()


@contextmanager
def serve(app):
    import uvicorn

    with socket.socket() as listener:
        listener.bind(("127.0.0.1",0))
        port = listener.getsockname()[1]
        if port==3306:
            raise RuntimeError("拒绝使用主库端口")
        server = uvicorn.Server(uvicorn.Config(app,log_level="warning",access_log=False))
        worker = Thread(target=server.run,kwargs={"sockets":[listener]},daemon=True)
        worker.start()
        try:
            deadline = time.monotonic()+30
            while not server.started:
                if not worker.is_alive() or time.monotonic()>=deadline:
                    raise RuntimeError("隔离工作台启动失败")
                time.sleep(0.1)
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit=True
            worker.join(timeout=20)
            if worker.is_alive():
                raise RuntimeError("隔离工作台未在时限内关闭")


def exercise(page, store, batch, edit_id, record):
    from playwright.sync_api import TimeoutError as BrowserTimeout, expect

    response = page.goto(record["origin"]+ROUTE,wait_until="domcontentloaded",timeout=60000)
    assert response.status==200
    expect(page.get_by_role("button",name="导出本批标注包",exact=True)).to_be_visible(timeout=45000)
    progress = page.locator("#human-review-batch-progress")
    expect(progress).to_contain_text(re.compile(r"已复核\s*0\s*/\s*\d+"),timeout=45000)
    record["steps"].append({"step":"打开空台账","status":response.status,
                            "visible_progress":progress.inner_text(),"ledger_created":store.csv_path.exists()})
    assert not store.csv_path.exists()

    page.get_by_text("导入批次清单",exact=True).click()
    page.locator("#human-review-batch-file input[type=file]").set_input_files(str(batch))
    expect(page.get_by_text(batch.name,exact=False).first).to_be_visible(timeout=30000)
    page.get_by_role("button",name="添加批次",exact=True).click()
    expect(page.get_by_text(f"已导入 {len(store.edits)} 条。",exact=True)).to_be_visible(timeout=45000)
    record["steps"].append({"step":"导入批次","edits":len(store.edits),"batch_sha256":digest(batch.read_bytes())})

    case = store.view(edit_id,actor_user_id=ACTOR)
    expect(page.get_by_label("原文片段（带行号）",exact=True)).to_have_value(case["snippets"]["left"],timeout=30000)
    expect(page.get_by_label("修改后片段（带行号）",exact=True)).to_have_value(case["snippets"]["right"],timeout=30000)
    record["steps"].append({"step":"打开并核对原文","edit_id":edit_id,
                            "snippet_sha256":{side:digest(text.encode("utf-8")) for side,text in case["snippets"].items()}})

    page.get_by_label("复核者姓名或代号",exact=True).fill(ACTOR)
    page.get_by_label("实际复核角色",exact=True).fill("隔离自动演练")
    page.get_by_role("radio",name="对",exact=True).check()
    page.get_by_label("本人确认的差异范围 JSON 数组（必填）",exact=True).fill(json.dumps([case["proposal"]]))
    page.get_by_label("人工备注",exact=True).fill("自动化演练夹具，不计入人工复核。")
    page.get_by_label("我已亲自核对原文、修改文本和范围，确认提交本人标签",exact=True).check()
    page.get_by_role("button",name="保存本人人工判定",exact=True).click()
    expect(progress).to_contain_text(re.compile(r"已复核\s*1\s*/\s*\d+"),timeout=45000)
    rows, revision = store.read()
    assert len(rows)==1 and rows[0]["actor_user_id"]==ACTOR
    record["steps"].append({"step":"填写并保存隔离演练标签","fixture_rows":len(rows),"revision":revision})

    try:
        with page.expect_download(timeout=15000) as wait:
            page.get_by_role("button",name="导出本批标注包",exact=True).click()
    except BrowserTimeout:
        link = page.locator("#human-review-download a[download]")
        expect(link).to_be_visible(timeout=30000)
        with page.expect_download(timeout=15000) as wait:
            link.click()
    output = batch.parent / wait.value.suggested_filename
    assert output.name=="human-review-annotations.zip"
    wait.value.save_as(output)
    record["steps"].append({"step":"下载标注包","archive":output.as_posix(),
                            "sha256":digest(output.read_bytes()),"bytes":output.stat().st_size})
    return output


def drill(base, out, chrome):
    sys.path.insert(0,str(ROOT))
    os.environ.update(GRADIO_TEMP_DIR=str(base/"gradio"),GRADIO_ANALYTICS_ENABLED="False",
                      HF_HUB_DISABLE_TELEMETRY="1",LANGSMITH_TRACING="false")
    from fastapi import FastAPI
    import gradio as gr
    from playwright.sync_api import sync_playwright
    from scripts.w20_build_delivery import pii_text
    import src.services.human_review as review
    from src.ui.human_review import build_human_review_page

    source, ledger = review.DATASET, review.HUMAN_CSV
    original = source.read_bytes()
    before = ledger.read_bytes() if ledger.is_file() else None
    production = review.HumanReviewStore(source,ledger).summary()
    fixture = base/"dataset.json"
    fixture.write_bytes(original)
    store = review.HumanReviewStore(fixture,base/"fixture_labels.csv",adoption_path=base/"fixture_adoptions.jsonl")
    edit_id = next(iter(store.edits))
    case, _ = store.edits[edit_id]
    occurrences = Counter(item["id"] for item,_ in store.edits.values())
    assert case["synthetic_revision"] and not case["real_transaction_revision"]
    assert occurrences[case["id"]]==1
    identity_source = (ROOT/"README.md").read_text(encoding="utf-8")
    names = set(re.findall(r"作者[：:]\s*([\u3400-\u9fff]{2,4})(?=\s|·|$)",identity_source))
    assert not any(pii_text(text,names) for text in store.snippets(edit_id).values())
    batch = base/"drill_batch.json"
    dump(batch,{"name":"W20 隔离演练","edit_ids":list(store.edits)})

    class FixtureFacade:
        @staticmethod
        def principal(_request):
            return SimpleNamespace(kind="user",id=ACTOR)

    record = {
        "completed":False,"steps":[],"error":None,
        "dataset_sha256":digest(original),"source_pairs":store.summary()["total_pairs"],
        "source_edits":len(store.edits),
        "actual_reviewed_pairs":production["reviewed_pairs"],
        "actual_agreement":production["agreement"],
        "fixture_identity":ACTOR,"temporary_root":base.as_posix(),
    }
    original_root = review.ROOT
    try:
        review.ROOT = base  # Keep the temporary ledger and lock together.
        page = build_human_review_page(FixtureFacade(),store)
        app = gr.mount_gradio_app(FastAPI(),page,path=ROUTE.rstrip("/"),show_error=True)
        with serve(app) as origin, sync_playwright() as engine:
            record["origin"]=origin
            browser=engine.chromium.launch(executable_path=str(chrome),headless=True,
                                           args=["--disable-background-networking","--disable-component-update"])
            context=browser.new_context(accept_downloads=True)
            blocked = set()
            def local_only(route):
                address=urlsplit(route.request.url)
                if address.scheme in {"about","blob","data"} or (address.hostname=="127.0.0.1" and address.port==urlsplit(origin).port):
                    route.continue_()
                else:
                    blocked.add(address.hostname or address.scheme)
                    route.abort()
            context.route("**/*",local_only)
            tab=context.new_page()
            errors=[]
            tab.on("pageerror",lambda error: errors.append(str(error)))
            try:
                zip_path=exercise(tab,store,batch,edit_id,record)
            finally:
                record.update(page_errors=errors,blocked_external_domains=sorted(blocked))
                context.close()
                browser.close()
        with ZipFile(zip_path) as bundle:
            assert set(bundle.namelist())=={"annotations.json","annotations.csv"}
            data=json.loads(bundle.read("annotations.json"))
            exported=list(csv.DictReader(io.StringIO(bundle.read("annotations.csv").decode("utf-8-sig"))))
        assert len(data["annotations"])==len(exported)==1
        assert data["annotations"][0]["actor_user_id"]==exported[0]["actor_user_id"]==ACTOR
        assert data["annotations"][0]["edit_id"]==exported[0]["edit_id"]==edit_id
        assert not any(pii_text(row["left_snippet"]+row["right_snippet"],names) for row in exported)
        command=[sys.executable,"-B","scripts/w12_human_review.py","--dataset",fixture.as_posix(),
                 "--csv",store.csv_path.as_posix(),"--batch",batch.as_posix(),"--progress"]
        cli=subprocess.check_output(command,cwd=ROOT,env=dict(os.environ,PYTHONUTF8="1"))
        (base/"fixture_progress.json").write_bytes(cli.replace(b"\r\n",b"\n"))
        summary=json.loads(cli)
        reviewers={row["actor_user_id"] for row in exported}
        assert len(reviewers)==1 and summary["reviewed_pairs"]==1 and summary["agreement"]["rate"] is None
        assert summary["agreement"]["comparable_pairs"]==0
        record["steps"].append({"step":"复算一致率","command":command,"fixture_distinct_reviewers":len(reviewers),
                                "agreement":summary["agreement"],"fixture_reviewed_pairs":summary["reviewed_pairs"]})
        record["completed"]=True
    except Exception as error:
        record["error"]={"type":type(error).__name__,"message":str(error)}
        raise
    finally:
        review.ROOT = original_root
        after=ledger.read_bytes() if ledger.is_file() else None
        record.update(original_dataset_unchanged=source.read_bytes()==original,
                      actual_ledger_unchanged=after==before,actual_ledger_exists=after is not None)
        dump(out/"checks.json",record)
        assert record["original_dataset_unchanged"] and record["actual_ledger_unchanged"]
    return record


def main(argv=None):
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--temp-dir",required=True,type=Path)
    parser.add_argument("--out-dir",required=True,type=Path)
    parser.add_argument("--chrome",type=Path,default=Path("C:/Program Files/Google/Chrome/Application/chrome.exe"))
    args=parser.parse_args(argv)
    base,out=args.temp_dir.resolve(),args.out_dir.resolve()
    if not base.is_relative_to(ROOT/".runtime") or base.exists() or out.exists() or not args.chrome.is_file():
        parser.error("需要新 .runtime 隔离目录、新证据目录与本机 Chrome")
    base.mkdir(parents=True,exist_ok=False)
    out.mkdir(parents=True,exist_ok=False)
    result=drill(base,out,args.chrome.resolve())
    print(json.dumps({"completed":result["completed"],"actual_reviewed_pairs":result["actual_reviewed_pairs"],
                      "actual_agreement":result["actual_agreement"],"steps":len(result["steps"])},ensure_ascii=False))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
