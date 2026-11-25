"""在独占的本机 MySQL 上观察默认 09:00 履约作业自然触发。"""
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
from queue import Queue
import secrets
import shutil
import socket
import subprocess
import sys
import time
from uuid import uuid4

from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_EXECUTED, EVENT_JOB_MISSED
from fastapi.testclient import TestClient
import pymysql
from sqlalchemy.engine import URL

from src.api.workspace import create_workspace_app
from src.notify.service import DAILY_REMINDER_JOB_ID, SHANGHAI
from src.persistence.database import Database
from src.persistence.repository import Principal
from src.services.review import ReviewService
from tests.test_w4_persistence import fixture_result


def local_now():
    return datetime.now(SHANGHAI)


def write_receipt(path, record):
    staged = path.with_suffix(".tmp")
    staged.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    staged.replace(path)


class ProbeCancelled(Exception):
    """由隔离探针目录内的停止标记触发。"""


def wait_until(when, cancel):
    while (remaining := (when - local_now()).total_seconds()) > 0:
        if cancel.exists():
            raise ProbeCancelled("用户或负责人停止隔离观测")
        time.sleep(min(remaining, 15))


class IsolatedMySQL:
    def __init__(self, root, binary):
        self.root = root.resolve()
        assert self.root.name.startswith("codex-w62-overnight-")
        self.data = self.root / "mysql-data"
        assert not self.data.exists()
        self.binary = binary.resolve()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        assert self.port != 3306
        self.process = None
        self.password = ""
        self.options = [str(self.binary), "--no-defaults",
                        f"--basedir={self.binary.parents[1]}", f"--datadir={self.data}"]

    def initialize(self):
        with (self.root / "mysql-init.log").open("xb") as stream:
            subprocess.run(self.options + ["--initialize-insecure", "--console"],
                           stdout=stream, stderr=subprocess.STDOUT, check=True, timeout=150,
                           creationflags=subprocess.CREATE_NO_WINDOW)

    def connect(self):
        return pymysql.connect(host="127.0.0.1", port=self.port, user="root",
                               password=self.password,
                               connect_timeout=2, read_timeout=3, write_timeout=3)

    def protect_account(self):
        password = secrets.token_urlsafe(32)
        with self.connect() as conn, conn.cursor() as cursor:
            cursor.execute("ALTER USER 'root'@'localhost' IDENTIFIED BY %s", (password,))
        self.password = password

    def start(self):
        args = self.options + ["--bind-address=127.0.0.1", f"--port={self.port}", "--mysqlx=OFF",
                               "--innodb-flush-log-at-trx-commit=2", "--sync-binlog=0",
                               f"--pid-file={self.root / 'mysql.pid'}", "--console"]
        with (self.root / "mysql.log").open("ab") as stream:
            self.process = subprocess.Popen(args, stdout=stream, stderr=subprocess.STDOUT,
                                            creationflags=subprocess.CREATE_NO_WINDOW)
        end = time.monotonic() + 45
        while self.process.poll() is None and time.monotonic() < end:
            try:
                with self.connect() as conn, conn.cursor() as cursor:
                    cursor.execute("SELECT @@datadir, @@port, @@version")
                    directory, port, version = cursor.fetchone()
                    assert Path(directory).resolve() == self.data and port == self.port
                    return {"pid": self.process.pid, "port": port, "version": version}
            except pymysql.OperationalError:
                time.sleep(0.2)
        raise RuntimeError("独占 MySQL 启动超时")

    def stop(self):
        if self.process is None or self.process.poll() is not None:
            return
        try:
            with self.connect() as conn, conn.cursor() as cursor:
                cursor.execute("SELECT @@datadir")
                assert Path(cursor.fetchone()[0]).resolve() == self.data
                cursor.execute("SHUTDOWN")
            self.process.wait(timeout=20)
        except (pymysql.OperationalError, subprocess.TimeoutExpired):
            self.process.terminate()
            self.process.wait(timeout=15)


def snapshots(repo, owner):
    return sorted((row["due_date"], row["threshold"]) for row in repo.list_notifications(owner))


def observe(receipt, binary, scratch):
    # 仅隔离进程环境，SMTP 与外部模型保持关闭。
    os.environ.update(CONTRACT_REVIEW_SMTP_ENABLED="0", CONTRACT_REVIEW_SMTP_APPROVED="0",
                      CONTRACT_REVIEW_LLM_ENABLED="0", CONTRACT_REVIEW_LLM_APPROVED="0",
                      GRADIO_ANALYTICS_ENABLED="False", HF_HUB_DISABLE_TELEMETRY="1")
    mysql = IsolatedMySQL(scratch, binary)
    denied = []

    def network_guard(event, args):
        # Windows 的事件循环也会使用临时回环套接字。
        if event == "socket.connect" and (not isinstance(args[1], tuple)
                                          or args[1][0] not in {"127.0.0.1", "::1"}
                                          or args[1][1] == 3306):
            denied.append("连接被隔离探针拒绝")
            raise PermissionError("隔离探针禁止连接正式库或外部网络")

    sys.addaudithook(network_guard)
    db = None
    app = None
    record = {"status": "starting", "observer_pid": os.getpid(), "clock": "Asia/Shanghai",
              "started": local_now().isoformat(), "actual_clock": True,
              "isolated_mysql_settings": {"innodb_flush_log_at_trx_commit": 2, "sync_binlog": 0},
              "external_requests": 0, "provider_response_calls": 0, "formal_db_connections": 0}
    try:
        mysql.initialize()
        record["first_mysql"] = mysql.start()
        mysql.protect_account()
        db = Database.for_mysql_isolated(URL.create("mysql+pymysql", username="root", password=mysql.password,
                                                    host="127.0.0.1", port=mysql.port,
                                                    database=f"contract_review_e2e_{uuid4().hex}"))
        db.create_database()
        db.migrate()
        service = ReviewService()
        # 本探针验收履约调度，健康接口不触发法规索引准备。
        readiness = service.readiness
        service.readiness = lambda: readiness(start_if_needed=False)
        app = create_workspace_app(service, database=db, with_ui=False, prepare=False)
        repo = app.state.workspace.repository
        owner = Principal("anonymous", "a" * 64)
        contract = repo.save_review(fixture_result(), owner)
        initial_day = local_now().date()
        for offset in (0, 10, 31):
            day = initial_day + timedelta(days=offset)
            repo.save_obligation(owner, contract["id"], f"隔离履约事项 {offset}",
                                 day.isoformat(), "验收夹具日期")
        with TestClient(app, base_url="http://127.0.0.1") as client:
            reminder = app.state.reminders
            scheduler = reminder._scheduler
            job = scheduler.get_job(DAILY_REMINDER_JOB_ID)
            target = job.next_run_time
            assert target.date() == initial_day + timedelta(days=1) and target.hour == 9
            assert target.minute == target.second == 0
            assert client.get("/api/health").status_code == 200
            events = Queue()
            scheduler.add_listener(events.put, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR | EVENT_JOB_MISSED)
            initial = snapshots(repo, owner)
            assert len(initial) == 3 and sorted(item[1] for item in initial) == [30, 30, 60]
            record.update(status="waiting", startup=reminder.status(), before=initial,
                          planned_natural_trigger=target.isoformat())
            write_receipt(receipt, record)
            wait_until(target - timedelta(seconds=40), scratch / "cancel")
            assert local_now() < target - timedelta(seconds=5), "主机错过断库时点"
            record["outage_started"] = local_now().isoformat()
            mysql.stop()
            assert mysql.process.poll() is not None and local_now() < target
            failure = events.get(timeout=max(5, (target - local_now()).total_seconds() + 20))
            assert failure.scheduled_run_time == target and failure.code == EVENT_JOB_EXECUTED
            assert failure.retval["status"] == "unavailable"
            record["failure"] = {"status": failure.retval["status"], "actor": failure.retval["actor"],
                                 "scheduled": failure.scheduled_run_time.isoformat(),
                                 "observed": local_now().isoformat()}
            record["retry_planned"] = scheduler.get_job(DAILY_REMINDER_JOB_ID).next_run_time.isoformat()
            record["status"] = "recovering"
            write_receipt(receipt, record)
            record["restarted_mysql"] = mysql.start()
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                recovered = events.get(timeout=max(0.1, deadline - time.monotonic()))
                assert recovered.code == EVENT_JOB_EXECUTED
                if recovered.retval["status"] == "success":
                    break
            else:
                raise TimeoutError("隔离 MySQL 恢复后未观察到补检成功")
            result = recovered.retval
            assert (result["created_count"], result["duplicate_or_changed_count"]) == (2, 1)
            after = snapshots(repo, owner)
            assert sorted(item[1] for item in after) == [-1, 30, 30, 30, 60]
            next_normal = scheduler.get_job(DAILY_REMINDER_JOB_ID).next_run_time
            assert next_normal == target + timedelta(days=1)
            assert client.get("/api/health").status_code == 200
            record.update(status="passed", after=after, application_process_unchanged=True,
                          resumed_daily_time=next_normal.isoformat(),
                          recovered={"scheduled": recovered.scheduled_run_time.isoformat(),
                                     "as_of": result["as_of"], "actor": result["actor"],
                                     "created": result["created_count"],
                                     "duplicates": result["duplicate_or_changed_count"]})
    except ProbeCancelled as error:
        record.update(status="cancelled", reason=str(error))
    except Exception as error:
        record.update(status="failed", error_type=type(error).__name__, error=str(error))
        raise
    finally:
        try:
            if db is not None:
                db.dispose()
            mysql.stop()
            if mysql.data.exists():
                assert mysql.data.resolve().parent == mysql.root and mysql.root == scratch.resolve()
                shutil.rmtree(mysql.data)
        finally:
            with socket.socket() as sock:
                listener_closed = sock.connect_ex(("127.0.0.1", mysql.port)) != 0
            record.update(ended=local_now().isoformat(), blocked_network=len(denied),
                          app_scheduler_stopped=app is None or not app.state.reminders.status()["running"],
                          mysql_process_stopped=mysql.process is None or mysql.process.poll() is not None,
                          listener_closed=listener_closed, owned_datadir_removed=not mysql.data.exists())
            if record["status"] == "passed" and not all(record[key] for key in (
                    "app_scheduler_stopped", "mysql_process_stopped", "listener_closed", "owned_datadir_removed")):
                record["status"] = "cleanup_failed"
            write_receipt(receipt, record)


if __name__ == "__main__":
    observe(*(Path(arg).resolve() for arg in sys.argv[1:]))
