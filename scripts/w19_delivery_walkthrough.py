"""在全新 Git 源码目录与独占 MySQL 中验证首次交付的审查链路。"""
from __future__ import annotations

from argparse import ArgumentParser
import ctypes
from ctypes import wintypes
from importlib.util import find_spec
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import zipfile

if __package__:
    from . import w16_delivery_walkthrough as shared
else:
    import w16_delivery_walkthrough as shared

PRIMARY_PORT = 3306
LISTENER_QUERY = "Windows GetExtendedTcpTable(TCP_TABLE_OWNER_PID_LISTENER, IPv4/IPv6)"
TCP_TABLE_OWNER_PID_LISTENER = 3
ERROR_INSUFFICIENT_BUFFER = 122
# MIB_TCPROW_OWNER_PID and MIB_TCP6ROW_OWNER_PID have DWORD-aligned fields.
TCP_ROWS = (
    (socket.AF_INET, struct.Struct("<I4sI4sII"), 1),
    (socket.AF_INET6, struct.Struct("<16sII16sIIII"), 0),
)


class DeliveryWalkthrough(shared.Walkthrough):
    def __init__(self, output, base, *, timeout):
        super().__init__(output, base, timeout=timeout)
        self.isolation = {
            "reserved_primary_port": PRIMARY_PORT,
            "listener_query": LISTENER_QUERY,
            "primary_port_observation": "Windows 监听表，只读取操作系统状态",
            "mysql_connections_checked": [],
        }
        self.state["isolation"] = self.isolation

    @staticmethod
    def listeners(port):
        query = ctypes.WinDLL("iphlpapi").GetExtendedTcpTable
        query.argtypes = (ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), wintypes.BOOL,
                          wintypes.ULONG, ctypes.c_int, wintypes.ULONG)
        query.restype = wintypes.DWORD
        listeners = []
        for family, layout, address_index in TCP_ROWS:
            size = wintypes.DWORD()
            buffer = None
            for _ in range(4):
                code = query(buffer, ctypes.byref(size), False, family, TCP_TABLE_OWNER_PID_LISTENER, 0)
                if code == 0:
                    break
                if code != ERROR_INSUFFICIENT_BUFFER:
                    raise ctypes.WinError(code)
                buffer = ctypes.create_string_buffer(size.value)
            else:
                raise RuntimeError("读取 Windows TCP 监听表时缓冲区持续变化。")
            count = struct.unpack_from("<I", buffer)[0]
            for row in layout.iter_unpack(buffer.raw[4:4 + count * layout.size]):
                if socket.ntohs(row[2] & 0xFFFF) == port:
                    address = socket.inet_ntop(family, row[address_index])
                    host = f"[{address}]" if family == socket.AF_INET6 else address
                    listeners.append({"endpoint": f"{host}:{port}", "pid": row[-1]})
        return sorted(listeners, key=lambda item: (item["endpoint"], item["pid"]))

    def preflight(self):
        with self.step("预检输入和独占端口", [LISTENER_QUERY]) as row:
            self.isolation["primary_listener_before"] = self.listeners(PRIMARY_PORT)
            if {self.db_port, self.app_port} & {0, PRIMARY_PORT} or self.db_port == self.app_port:
                raise RuntimeError("拒绝使用主库端口或冲突端口。")
            if self.listeners(self.db_port) or self.listeners(self.app_port):
                raise RuntimeError("本轮候选端口已被占用，请用新证据目录重跑。")
            for executable in (shared.MYSQL, shared.CHROME):
                if not executable.is_file():
                    raise FileNotFoundError(str(executable))
            for module in ("pymysql", "playwright"):
                if find_spec(module) is None:
                    raise RuntimeError(f"现有虚拟环境缺少走查工具 {module}。")
            laws = shared.ROOT / "data/processed/laws.jsonl"
            if not laws.is_file() or not laws.stat().st_size:
                raise FileNotFoundError(str(laws))
            row["mysql_version"] = self.run_command([str(shared.MYSQL), "--no-defaults", "--version"])
            row["chrome_path"] = shared.CHROME.as_posix()
            row["driver_sha256"] = shared.sha(__file__)
            row["shared_driver_sha256"] = shared.sha(shared.__file__)

    def mysql_listener(self):
        if not 1 <= self.db_port <= 65535 or self.db_port == PRIMARY_PORT:
            raise RuntimeError("拒绝连接主库端口或无效端口。")
        if self.mysql is None or self.mysql.poll() is not None:
            raise RuntimeError("独占 MySQL 进程未运行。")
        listeners = self.listeners(self.db_port)
        if not listeners:
            raise ConnectionRefusedError("等待本轮 MySQL 监听。")
        if len(listeners) != 1 or listeners[0]["endpoint"] != f"127.0.0.1:{self.db_port}":
            raise RuntimeError(f"独占 MySQL 的回环监听不符。{listeners}")
        listener = listeners[0]
        pid = listener["pid"]
        ownership = {**listener, "launch_pid": self.mysql.pid}
        if pid != self.mysql.pid:
            # Windows mysqld can fork a worker under its restart monitor.
            pid_file = self.base / "mysql.pid"
            if not pid_file.is_file():
                raise ConnectionRefusedError("等待本轮 MySQL 写入 PID 文件。")
            if pid != int(pid_file.read_text(encoding="ascii").strip()):
                raise RuntimeError("独占监听进程与新数据目录的 PID 文件不符。")
            query = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                     f'Get-CimInstance Win32_Process -Filter "ProcessId={pid}" -ErrorAction Stop | '
                     'Select-Object -ExpandProperty ParentProcessId']
            parent = int(self.run_command(query, timeout=15)["output"].strip())
            if parent != self.mysql.pid:
                raise RuntimeError("监听进程不是本轮 MySQL 启动进程的子进程。")
            ownership.update(pid_file=pid_file.as_posix(), parent_pid=parent, parent_query=query)
        return ownership

    def connection(self, password=None):
        self.isolation["mysql_connections_checked"].append(self.mysql_listener())
        return super().connection(password)

    def prepare(self):
        try:
            super().prepare()
        finally:
            if self.mysql is not None:
                startup = next(row for row in self.records if row["step"] == "启动独占MySQL并确认归属")
                startup["command"] = self.mysql.args
        with self.step("核对归档和应用连接配置", ["inspect source.zip", "validate isolated .env"]) as row:
            with zipfile.ZipFile(self.base / "source.zip") as archive:
                paths = [name.rstrip("/") for name in archive.namelist()]
            forbidden = (".env", ".runtime", "data/indexes")
            if any(path == prefix or path.startswith(prefix + "/") for prefix in forbidden for path in paths):
                raise RuntimeError("归档包含现有配置、运行时或索引。")
            if any((self.project / name).exists() for name in (".runtime", "data/indexes")):
                raise RuntimeError("应用启动前的目录出现运行时或索引。")
            expected = {
                "CONTRACT_REVIEW_HOST": "127.0.0.1",
                "CONTRACT_REVIEW_PORT": str(self.app_port),
                "CONTRACT_REVIEW_DB_HOST": "127.0.0.1",
                "CONTRACT_REVIEW_DB_PORT": str(self.db_port),
                "CONTRACT_REVIEW_DB_USER": "root",
                "CONTRACT_REVIEW_DB_NAME": "contract_review",
                "CONTRACT_REVIEW_DB_PASSWORD": self.db_password,
                "CONTRACT_REVIEW_JWT_SECRET": self.private[1],
                "CONTRACT_REVIEW_LLM_ENABLED": "0",
                "CONTRACT_REVIEW_LLM_APPROVED": "0",
                "CONTRACT_REVIEW_SMTP_ENABLED": "0",
                "CONTRACT_REVIEW_SMTP_APPROVED": "0",
                "CONTRACT_REVIEW_OCR_ENABLED": "0",
                "CONTRACT_REVIEW_VERIFY_NUMBERS": "0",
            }
            configured = dict(line.split("=", 1) for line in
                              (self.project / ".env").read_text(encoding="utf-8").splitlines()
                              if not line.startswith("#") and "=" in line)
            if configured.get("CONTRACT_REVIEW_DATABASE_URL") or any(
                configured.get(key) != value for key, value in expected.items()
            ):
                raise RuntimeError("归档项目的运行配置与独占参数不符。")
            # start.bat gives the process environment precedence over the temporary .env.
            self.environment.update(expected)
            self.environment.pop("PYTHONPATH", None)
            self.environment.pop("PYTHONHOME", None)
            self.environment["CONDA_BAT"] = str(self.base / "conda-not-used" / "conda.bat")
            owned_mysql = self.mysql_listener()
            if self.listeners(self.app_port):
                raise RuntimeError("应用端口在启动前已被占用。")
            row.update(archive_files=len(paths), archive_excluded=list(forbidden),
                       mysql_listener_before_app=owned_mysql,
                       runtime_before_start=False, indexes_before_start=False,
                       inherited_database_url=False, db_host="127.0.0.1", db_port=self.db_port,
                       db_name="contract_review", app_host="127.0.0.1", app_port=self.app_port)

    def start(self):
        super().start()
        with self.step("确认独占服务完成冷建", ["GET /api/health", "inspect fresh data/indexes", LISTENER_QUERY]) as row:
            health = self.request_health()
            if health.get("build_mode") != "fresh" or not (self.project / "data/indexes").is_dir():
                raise RuntimeError("本轮缺少冷建索引证据。")
            service_log = (self.logs / "service.txt").read_text(encoding="utf-8", errors="replace")
            server_pids = {int(pid) for pid in re.findall(r"Started server process \[(\d+)\]", service_log)}
            listeners = self.listeners(self.app_port)
            if len(listeners) != 1 or listeners[0]["pid"] not in server_pids:
                raise RuntimeError("应用端口与本轮启动日志的服务进程不符。")
            row.update(build_mode=health["build_mode"], indexed_count=health["indexed_count"],
                       preparation_seconds=health["preparation_seconds"], listeners=listeners)

    def stop_app(self):
        with self.step("停止本轮服务进程树", ["CTRL_BREAK_EVENT", "taskkill.exe /PID own_pid /T /F", LISTENER_QUERY]) as row:
            if self.app is None:
                row["started"] = False
                return
            row["pid"] = self.app.pid
            if self.app.poll() is None:
                try:
                    self.app.send_signal(signal.CTRL_BREAK_EVENT)
                    self.app.wait(timeout=15)
                    row["method"] = "CTRL_BREAK_EVENT"
                except (OSError, subprocess.TimeoutExpired) as error:
                    row["graceful_stop_error"] = str(error)
                    if self.app.poll() is None:
                        row["method"] = "taskkill_owned_tree"
                        row["result"] = self.run_command(
                            ["taskkill.exe", "/PID", str(self.app.pid), "/T", "/F"], timeout=30
                        )
                        self.app.wait(timeout=10)
            row["exit_code"] = self.app.returncode
            row["listeners_after"] = self.listeners(self.app_port)
            if row["listeners_after"]:
                raise RuntimeError("本轮应用端口在停止后仍有监听。")

    def stop_mysql(self):
        with self.step("停止独占 MySQL", ["SELECT @@datadir, @@port", "SHUTDOWN", LISTENER_QUERY]) as row:
            if self.mysql is None:
                row["started"] = False
                return
            row["pid"] = self.mysql.pid
            if self.mysql.poll() is None:
                try:
                    with self.connection() as connection:
                        row["identity"] = self.identity(connection)
                        with connection.cursor() as cursor:
                            cursor.execute("SHUTDOWN")
                    row["exit_code"] = self.mysql.wait(timeout=30)
                except (Exception, KeyboardInterrupt):
                    if self.mysql.poll() is None:
                        row["fallback"] = "taskkill owned MySQL process tree"
                        row["result"] = self.run_command(
                            ["taskkill.exe", "/PID", str(self.mysql.pid), "/T", "/F"], timeout=30
                        )
                        row["exit_code"] = self.mysql.wait(timeout=10)
                    row["listeners_after"] = self.listeners(self.db_port)
                    raise
            else:
                row["exit_code"] = self.mysql.returncode
            row["listeners_after"] = self.listeners(self.db_port)
            if row["listeners_after"] or row["exit_code"]:
                raise RuntimeError("独占 MySQL 未正常停止。")

    def record_unhandled(self, name, error, previous_count):
        if len(self.state["errors"]) == previous_count:
            detail = {"type": type(error).__name__, "message": str(error)}
            self.state["errors"].append({"step": name, **detail})
            if self.records and self.records[-1]["status"] == "running":
                self.records[-1].update(status="failed", error=detail)

    def execute(self):
        started = time.perf_counter()
        try:
            for phase in (self.preflight, self.prepare, self.start, self.browser):
                before = len(self.state["errors"])
                phase()
        except (Exception, KeyboardInterrupt) as error:
            self.record_unhandled(phase.__name__, error, before)
        finally:
            for cleanup in (self.stop_app, self.stop_mysql):
                before = len(self.state["errors"])
                try:
                    cleanup()
                except (Exception, KeyboardInterrupt) as error:
                    self.record_unhandled(cleanup.__name__, error, before)
            try:
                self.isolation["primary_listener_after"] = self.listeners(PRIMARY_PORT)
            except Exception as error:
                self.record_unhandled("读取结束时的主库监听表", error, len(self.state["errors"]))
            for source in self.logs.glob("*.txt"):
                try:
                    raw = source.read_text(encoding="utf-8", errors="replace")
                    (self.output / source.name).write_text(self.safe(raw), encoding="utf-8", newline="\n")
                except OSError as error:
                    self.record_unhandled(f"归档 {source.name}", error, len(self.state["errors"]))
            failed = bool(self.state["errors"])
            self.state.update(
                finished_at=shared.now(), completed=not failed, exit_code=int(failed),
                total_seconds=round(time.perf_counter() - started, 3),
                steps_seconds=round(sum(row.get("seconds", 0) for row in self.records), 3),
                log_sha256={path.name: shared.sha(path) for path in self.output.glob("*.txt")},
            )
            self.save()
        return self.state["exit_code"]


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="执行并记录隔离走查")
    parser.add_argument("--out-dir", type=Path, help="新的证据目录")
    parser.add_argument("--temp-root", type=Path, help="仓库外尚不存在的目录")
    parser.add_argument("--mysqld", type=Path, default=shared.MYSQL, help="现有 mysqld.exe")
    parser.add_argument("--chrome", type=Path, default=shared.CHROME, help="现有 chrome.exe")
    parser.add_argument("--index-timeout", type=int, default=1800, help="等待冷索引的秒数")
    args = parser.parse_args(argv)
    if not args.run:
        print("计划：全新 Git 归档 → 独占 MySQL → start.bat → 冷建索引 → 浏览器审查与报告 → 停止。")
        return 0
    if os.name != "nt" or args.out_dir is None or args.index_timeout <= 0:
        parser.error("--run 需要 Windows、新的 --out-dir 和正数 --index-timeout")
    output = args.out_dir.resolve()
    base = (args.temp_root or Path(tempfile.gettempdir()) / ("w19-delivery-" + secrets.token_hex(8))).resolve()
    if output.exists() or output.is_relative_to(base) or base.is_relative_to(output):
        parser.error("证据目录必须尚不存在，且与走查临时根不重叠")
    shared.MYSQL, shared.CHROME = args.mysqld.resolve(), args.chrome.resolve()
    try:
        return DeliveryWalkthrough(output, base, timeout=args.index_timeout).execute()
    except (Exception, KeyboardInterrupt) as error:
        output.mkdir(parents=True, exist_ok=True)
        receipt = output / "checks.json"
        if not receipt.exists():
            failure = {"completed": False, "exit_code": 1, "finished_at": shared.now(),
                       "errors": [{"step": "初始化走查", "type": type(error).__name__, "message": str(error)}]}
            with receipt.open("x", encoding="utf-8", newline="\n") as stream:
                json.dump(failure, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
        raise


if __name__ == "__main__":
    raise SystemExit(main())
