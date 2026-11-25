"""在两个端口独占的 MySQL 中复验重启、备份、恢复。"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

PARENT=Path("D:/Yuki/tmp").resolve()
OUT=Path(__file__).resolve().parent if len(sys.argv)==1 else Path(sys.argv[2])


def parent():
    from launch_isolated import stage
    scratch=Path(tempfile.mkdtemp(prefix="codex-w67-restore-",dir=PARENT)).resolve()
    project=scratch/"project"
    try:
        stage(Path.cwd(),project)
        shutil.copy2(__file__,project/"recovery_probe.py")
        args=[sys.executable,"-B","recovery_probe.py","--worker",str(OUT)]
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(("CONTRACT_REVIEW_","PYTHONPATH","OPENAI_","MINIMAX","DASHSCOPE","DEEPSEEK"))}
        env.update(PYTHONUTF8="1",GRADIO_ANALYTICS_ENABLED="False",ANONYMIZED_TELEMETRY="False",
                   HF_HUB_OFFLINE="1",CONTRACT_REVIEW_LLM_ENABLED="0",CONTRACT_REVIEW_OCR_ENABLED="0",
                   CONTRACT_REVIEW_SMTP_ENABLED="0")
        with (OUT/"recovery-final.log").open("xb") as log:
            child=subprocess.run(args,cwd=project,env=env,stdout=log,stderr=subprocess.STDOUT)
        print("recovery returncode",child.returncode)
    finally:
        assert scratch.resolve().parent==PARENT and scratch.name.startswith("codex-w67-restore-")
        def unlock(remove,path,_):
            os.chmod(path,stat.S_IWRITE)
            remove(path)
        for attempt in range(3):
            try:
                shutil.rmtree(scratch,onerror=unlock)
                break
            except OSError:
                if attempt==2:raise
                time.sleep(1)
        (OUT/"recovery-final-cleanup.json").write_text(json.dumps({"directory_removed":not scratch.exists()})+"\n","utf-8")


def worker():
    from fastapi.testclient import TestClient
    from sqlalchemy.engine import URL
    from mysql_fixture import IsolatedMySQL
    from src.api.workspace import create_workspace_app
    from src.auth.security import migrate_auth_v2
    from src.persistence.database import Database
    from src.services.review import ReviewService

    root=Path.cwd().resolve()
    own=root.parent
    assert own.parent==PARENT and own.name.startswith("codex-w67-restore-")
    def local(event,args):
        if event=="socket.connect" and (not isinstance(args[1],tuple) or args[1][0] not in ("127.0.0.1","::1") or args[1][1]==3306):
            raise PermissionError("W67 recovery localhost only")
    sys.addaudithook(local)
    os.environ["CONTRACT_REVIEW_JWT_SECRET"]=secrets.token_urlsafe(48)
    owner_mail="restore-fixture@example.invalid"
    owner_pwd=secrets.token_urlsafe(24)
    schema="contract_review_e2e_"+uuid4().hex
    binary=Path(shutil.which("mysqld"))
    databases=[]
    instances=[]
    checks={"formal_db_connections":0,"external_requests":0,"provider_calls":0}

    def database(mysql):
        item=Database.for_mysql_isolated(URL.create("mysql+pymysql",username="root",password=mysql.password,
                host="127.0.0.1",port=mysql.port,database=schema))
        databases.append(item)
        return item

    def app(svc, db):
        return create_workspace_app(svc,database=db,with_ui=False,prepare=False)

    def ok(r):
        assert r.status_code==200,(r.status_code,r.request.url.path)
        return r.json()

    def sql_command(tool,mysql):
        return [str(binary.with_name(tool+".exe")),"--no-defaults","--protocol=TCP","--host=127.0.0.1",
                f"--port={mysql.port}","--user=root","--default-character-set=utf8mb4"]

    def sql_env(mysql):
        return {**os.environ,"MYSQL_PWD":mysql.password}

    try:
        for label in ("source","target"):
            folder=own/f"codex-w62-overnight-w67-{label}"
            folder.mkdir()
            instance=IsolatedMySQL(folder,binary)
            instance.options.extend(("--skip-log-bin","--innodb-doublewrite=OFF"))
            instances.append(instance)
        source,target=instances
        assert source.port!=target.port
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda instance: instance.initialize(),instances))
        checks["source"]=source.start()
        source.protect_account()
        src=database(source)
        src.create_database()
        src.migrate()
        migrate_auth_v2(src)
        svc=ReviewService()
        assert svc.prepare_index()["status"]=="ready"
        with TestClient(app(svc,src)) as client:
            ok(client.post("/api/auth/register",json={"login":owner_mail,"password":owner_pwd}))
            text=("验收采购合同\n采购人：甲方，供货方：乙方。\n第一条 甲方向乙方采购设备两台，人民币2000元。"
                  "\n第二条 交付后验收。乙方未按约定交付，应承担违约责任。")
            response=client.post("/api/review",files={"file":("W67-recovery-fixture.txt",text.encode())},
                                 data={"mode":"rule_based"})
            review=ok(response)
            assert response.headers["x-persisted"]=="true"
            rid=review["review_id"]
            ref=client.get(f"/api/review/{rid}/report.html")
            assert ref.status_code==200
            archived_bytes = sha256(ref.content).hexdigest()
        src.dispose()
        source.stop()
        checks["mysql_restarted"]=source.start()
        restarted=database(source)
        with TestClient(app(ReviewService(),restarted)) as client:
            ok(client.post("/api/auth/login",json={"login":owner_mail,"password":owner_pwd}))
            assert ok(client.get(f"/api/review/{rid}"))["review_id"]==rid
        checks["owned_report_after_service_db_restart"]=True
        dump=own/"isolated-backup.sql"
        subprocess.run(sql_command("mysqldump",source)+["--single-transaction","--no-tablespaces",
                       "--set-gtid-purged=OFF","--hex-blob",f"--result-file={dump}",schema],
                       env=sql_env(source),check=True,timeout=100)
        checks["backup_bytes"]=dump.stat().st_size
        checks["target"]=target.start()
        target.protect_account()
        dest=database(target)
        dest.create_database()
        with dump.open("rb") as stream:
            subprocess.run(sql_command("mysql",target)+["--binary-mode=1",schema],
                           stdin=stream,env=sql_env(target),check=True,timeout=100)
        restored=root/"restored-files"
        restored.mkdir()
        new=ReviewService(restored)
        shutil.copytree(svc.storage,new.storage)
        with TestClient(app(new,dest)) as client:
            ok(client.post("/api/auth/login",json={"login":owner_mail,"password":owner_pwd}))
            assert ok(client.get(f"/api/review/{rid}"))["review_id"]==rid
            assert len(ok(client.get("/api/contracts"))["items"])==1
            restored_html=client.get(f"/api/review/{rid}/report.html")
            assert restored_html.status_code==200 and sha256(restored_html.content).hexdigest()==archived_bytes
        with TestClient(app(new,dest)) as unknown:
            assert unknown.get(f"/api/review/{rid}").status_code==404
        checks.update(restored_accounts=True,restored_report_matches=True,guest_denied=True,status="pass")
    except Exception as e:
        checks.update(status="failed",error_type=type(e).__name__,error=str(e)[:300])
        raise
    finally:
        for item in databases:
            item.dispose()
        for instance in instances:
            instance.stop()
        ports=[]
        for instance in instances:
            with closing(socket.socket()) as sock:
                sock.settimeout(0.2)
                ports.append({"port":instance.port,"closed":sock.connect_ex(("127.0.0.1",instance.port))!=0})
        checks["ports"]=ports
        with (OUT/"recovery-final.json").open("x",encoding="utf-8") as result:
            json.dump(checks,result,indent=2,ensure_ascii=False)


if __name__=="__main__":
    worker() if "--worker" in sys.argv else parent()
