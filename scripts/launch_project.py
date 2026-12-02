"""双击启动入口：复用 start.bat，页面可访问后打开本机工作台。"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import time
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
import webbrowser


ROOT = Path(__file__).resolve().parents[1]
DASHBOARD = "/ui/01-dashboard/"


def project_python(root: Path) -> Path:
    isolated = root / ".runtime" / "venv"
    python = isolated / "Scripts" / "python.exe"
    if (isolated / ".contract-review-ready").is_file() and python.is_file():
        return python
    return root / ".venv" / "Scripts" / "python.exe"


def address(root: Path, environment: dict[str, str]) -> tuple[str, int]:
    """Only read public bind settings; leave secret loading to start.bat."""
    settings = {key: environment.get(key, "") for key in
                ("CONTRACT_REVIEW_HOST", "CONTRACT_REVIEW_PORT")}
    env_file = root / ".env"
    if env_file.is_file():
        try:
            lines = env_file.read_text(encoding="utf-8-sig").splitlines()
        except UnicodeError:
            raise ValueError("项目 .env 需要使用 UTF-8 编码。") from None
        for line in lines:
            key, separator, value = line.partition("=")
            if separator and key in settings and value and not settings[key]:
                settings[key] = value
    host = (settings["CONTRACT_REVIEW_HOST"] or "127.0.0.1").strip()
    try:
        port = int(settings["CONTRACT_REVIEW_PORT"] or "17860")
    except ValueError:
        raise ValueError("CONTRACT_REVIEW_PORT 必须填写 1024 至 65535 的整数。") from None
    if host not in {"127.0.0.1", "localhost", "0.0.0.0", "::"} or not 1024 <= port <= 65535:
        raise ValueError("请检查 .env 的 CONTRACT_REVIEW_HOST 和 CONTRACT_REVIEW_PORT。")
    # Always browse locally, including when the server listens on all interfaces.
    return ("::1" if host == "::" else "127.0.0.1" if host == "0.0.0.0" else host), port


def base_url(host: str, port: int) -> str:
    return f"http://{'[' + host + ']' if ':' in host else host}:{port}"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def project_available(url: str) -> bool:
    # Do not send loopback probes through a system/HTTP proxy or follow redirects.
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        with opener.open(Request(url + "/api/health"), timeout=1) as response:
            health = json.loads(response.read(65536))
        if not (isinstance(health, dict) and health.get("mode") in ("rule_based", "auto")
                and health.get("status") in {"ready", "preparing", "failed"}
                and isinstance(health.get("database"), dict)
                and isinstance(health.get("scheduler"), dict)):
            return False
        with opener.open(Request(url + DASHBOARD), timeout=2) as response:
            html = response.read(2 * 1024 * 1024).decode("utf-8")
        return "合同合规审查" in html and "gradio_config" in html
    except (OSError, HTTPException, URLError, ValueError, UnicodeError):
        return False


def port_occupied(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


@contextmanager
def startup_lock(url: str):
    """A Windows mutex prevents two clicks starting two index-owning processes."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.restype = wintypes.BOOL
    name = "Local\\ContractReviewLauncher_" + hashlib.sha256(url.encode()).hexdigest()[:24]
    handle = kernel.CreateMutexW(None, False, name)
    if not handle:
        raise OSError("无法建立启动锁。")
    exists = ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS
    try:
        yield not exists
    finally:
        kernel.CloseHandle(handle)


def open_dashboard(url: str) -> None:
    target = url + DASHBOARD
    print("[启动] 工作台地址：" + target, flush=True)
    try:
        opened = webbrowser.open(target, new=2)
    except (OSError, webbrowser.Error):
        opened = False
    if not opened:
        print("[启动] 未能自动打开默认浏览器，请复制上面的地址打开。", flush=True)


def wait_for_page(child: subprocess.Popen, url: str, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if child.poll() is not None:
            raise RuntimeError("启动进程已退出，请查看上方日志。")
        if project_available(url):
            return
        time.sleep(1)
    raise RuntimeError("等待页面超时，请检查上方启动日志和本机配置。")


def stop_owned_process(child: subprocess.Popen) -> None:
    if child.poll() is not None:
        return
    try:
        child.send_signal(signal.CTRL_BREAK_EVENT)
        child.wait(timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        # Only this launcher's own process tree; never target a port owner or name.
        subprocess.run(["taskkill.exe", "/PID", str(child.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=subprocess.CREATE_NO_WINDOW, check=False)
        child.wait(timeout=5)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="只检查启动文件及页面地址，不启动服务。")
    parser.add_argument("--timeout", type=int, default=180, help="等待网页可访问的秒数，默认 180。")
    args = parser.parse_args(argv)
    child = None
    try:
        if os.name != "nt":
            raise RuntimeError("请在 Windows 中使用此快捷启动入口。")
        host, port = address(ROOT, os.environ)
        url = base_url(host, port)
        if args.timeout <= 0:
            raise ValueError("等待秒数必须大于 0。")
        if not project_python(ROOT).is_file() or not (ROOT / "start.bat").is_file():
            raise RuntimeError("缺少项目 Python 环境或 start.bat，请按运行手册准备环境。")
        if args.check:
            print("[启动检查] 项目启动文件齐全。", flush=True)
            print("[启动检查] 页面地址：" + url + DASHBOARD, flush=True)
            return 0
        with startup_lock(url) as acquired:
            if project_available(url):
                print("[启动] 系统已经运行，直接打开工作台。", flush=True)
                open_dashboard(url)
                return 0
            if not acquired:
                print("[启动] 已有启动窗口正在准备系统，请等待该窗口自动打开页面。", flush=True)
                return 0
            if port_occupied(host, port):
                raise RuntimeError(f"端口 {port} 已被其他服务占用；请检查该服务或调整 .env 中的端口。")
            print("[启动] 正在启动合同合规审查系统，页面可访问后自动打开浏览器。", flush=True)
            print("[启动] 此窗口显示服务日志；按 Ctrl+C 停止本次启动的系统。", flush=True)
            child = subprocess.Popen([os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", r".\start.bat"],
                                     cwd=ROOT, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
            wait_for_page(child, url, args.timeout)
            open_dashboard(url)
            print("[启动] 工作台已打开。法规索引显示就绪后可审查；扫描件另请核对 OCR 状态。", flush=True)
            return child.wait()
    except KeyboardInterrupt:
        print("\n[启动] 正在停止本次启动的服务……", flush=True)
        return 0
    except (OSError, ValueError, RuntimeError) as error:
        # These errors are launcher/configuration errors, never connection strings.
        print("[启动失败] " + str(error), flush=True)
        return 1
    finally:
        if child is not None:
            stop_owned_process(child)


if __name__ == "__main__":
    raise SystemExit(main())
