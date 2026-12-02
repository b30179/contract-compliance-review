"""Launcher validation uses loopback fixtures, never the real database or index."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from scripts import launch_project as launcher


@contextmanager
def fixture_server(*, project=True, redirect=False, malformed_health=False, mode="auto"):
    hits = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            if malformed_health and self.path == "/api/health":
                self.wfile.write(b"not an HTTP response\r\n")
                return
            if redirect and self.path == "/api/health":
                self.send_response(302)
                self.send_header("Location", "/unexpected")
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            if self.path == "/api/health":
                body = {"status": "preparing", "mode": mode, "database": {}, "scheduler": {}}
                if not project:
                    body = {"status": "ready"}
                self.wfile.write(json.dumps(body).encode())
            else:
                self.wfile.write('<title>工作台总览｜合同合规审查系统</title>window.gradio_config={}'.encode())

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield server.server_port, hits
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=3)


class ProjectLauncherTests(unittest.TestCase):
    def test_process_address_wins_and_wildcard_browses_loopback(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".env").write_text("CONTRACT_REVIEW_PORT=18000\nCONTRACT_REVIEW_HOST=0.0.0.0\n"
                                       "CONTRACT_REVIEW_DB_PASSWORD=unused-secret\n", encoding="utf-8")
            self.assertEqual(launcher.address(root, {"CONTRACT_REVIEW_PORT": "18001"}),
                             ("127.0.0.1", 18001))
            (root / ".env").write_text("CONTRACT_REVIEW_HOST=::\n", encoding="utf-8")
            host, port = launcher.address(root, {})
            self.assertEqual(launcher.base_url(host, port), "http://[::1]:17860")

    def test_bad_address_is_rejected(self):
        for settings in ({"CONTRACT_REVIEW_PORT": "80"}, {"CONTRACT_REVIEW_HOST": "example.com"}):
            with self.assertRaises(ValueError):
                launcher.address(Path(tempfile.gettempdir()) / "nonexistent-launcher-root", settings)

    def test_project_page_is_available_while_index_prepares_without_proxy(self):
        with fixture_server() as (port, hits), patch.dict(os.environ, {
                "HTTP_PROXY": "http://127.0.0.1:1", "http_proxy": "http://127.0.0.1:1", "NO_PROXY": ""}):
            self.assertTrue(launcher.project_available(launcher.base_url("127.0.0.1", port)))
            self.assertEqual(hits, ["/api/health", launcher.DASHBOARD])

    def test_health_redirect_is_not_followed(self):
        with fixture_server(redirect=True) as (port, hits):
            self.assertFalse(launcher.project_available(launcher.base_url("127.0.0.1", port)))
            self.assertEqual(hits, ["/api/health"])

    def test_default_offline_mode_opens_dashboard_while_index_prepares(self):
        with fixture_server(mode="rule_based") as (port, hits):
            self.assertTrue(launcher.project_available(launcher.base_url("127.0.0.1", port)))
            self.assertEqual(hits, ["/api/health", launcher.DASHBOARD])

    def test_malformed_health_is_treated_as_unready(self):
        with fixture_server(malformed_health=True) as (port, hits):
            self.assertFalse(launcher.project_available(launcher.base_url("127.0.0.1", port)))
            self.assertEqual(hits, ["/api/health"])

    def launch_root(self, folder):
        root = Path(folder) / "中文项目 with spaces"
        (root / ".venv/Scripts").mkdir(parents=True)
        (root / ".venv/Scripts/python.exe").touch()
        (root / "start.bat").touch()
        return root

    @unittest.skipUnless(os.name == "nt", "Windows named mutex")
    def test_existing_project_opens_without_spawning(self):
        with tempfile.TemporaryDirectory() as folder, fixture_server() as (port, _hits):
            root = self.launch_root(folder)
            with patch.object(launcher, "ROOT", root), patch.dict(os.environ, {
                    "CONTRACT_REVIEW_PORT": str(port), "CONTRACT_REVIEW_HOST": "127.0.0.1"}), \
                    patch.object(launcher.subprocess, "Popen") as spawn, \
                    patch.object(launcher.webbrowser, "open", return_value=True) as browse:
                self.assertEqual(launcher.main([]), 0)
                spawn.assert_not_called()
                browse.assert_called_once_with(f"http://127.0.0.1:{port}" + launcher.DASHBOARD, new=2)

    @unittest.skipUnless(os.name == "nt", "Windows launcher")
    def test_other_service_is_not_reused_or_terminated(self):
        with tempfile.TemporaryDirectory() as folder, fixture_server(project=False) as (port, _hits):
            root = self.launch_root(folder)
            with patch.object(launcher, "ROOT", root), patch.dict(os.environ, {
                    "CONTRACT_REVIEW_PORT": str(port), "CONTRACT_REVIEW_HOST": "127.0.0.1"}), \
                    patch.object(launcher.subprocess, "Popen") as spawn, \
                    patch.object(launcher, "stop_owned_process") as stop, \
                    patch.object(launcher.webbrowser, "open") as browse:
                self.assertEqual(launcher.main([]), 1)
                spawn.assert_not_called()
                stop.assert_not_called()
                browse.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "Windows named mutex")
    def test_repeated_click_is_locked_until_original_exits(self):
        url = "launcher-unit-test-" + str(os.getpid())
        with launcher.startup_lock(url) as first:
            with launcher.startup_lock(url) as second:
                self.assertTrue(first)
                self.assertFalse(second)
        with launcher.startup_lock(url) as released:
            self.assertTrue(released)

    def test_waits_for_delayed_page_and_does_not_accept_exited_child(self):
        child = Mock()
        child.poll.return_value = None
        with patch.object(launcher, "project_available", side_effect=[False, False, True]) as probe, \
                patch.object(launcher.time, "sleep"):
            launcher.wait_for_page(child, "http://127.0.0.1:18000", 5)
            self.assertEqual(probe.call_count, 3)
        child.poll.return_value = 1
        with self.assertRaisesRegex(RuntimeError, "已退出"):
            launcher.wait_for_page(child, "http://127.0.0.1:18000", 5)

    def test_timeout_is_reported(self):
        child = Mock()
        child.poll.return_value = None
        with patch.object(launcher.time, "monotonic", side_effect=[0, 0, 2]), \
                patch.object(launcher.time, "sleep"), patch.object(launcher, "project_available", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "超时"):
                launcher.wait_for_page(child, "http://127.0.0.1:18000", 1)

    @unittest.skipUnless(os.name == "nt", "Windows launcher")
    def test_new_child_uses_project_cwd_with_chinese_spaces(self):
        with tempfile.TemporaryDirectory() as folder:
            root = self.launch_root(folder)
            child = Mock()
            child.wait.return_value = 0
            child.poll.return_value = 0
            with patch.object(launcher, "ROOT", root), \
                    patch.dict(os.environ, {"CONTRACT_REVIEW_PORT": "18001", "CONTRACT_REVIEW_HOST": "127.0.0.1"}), \
                    patch.object(launcher, "project_available", return_value=False), \
                    patch.object(launcher, "port_occupied", return_value=False), \
                    patch.object(launcher.subprocess, "Popen", return_value=child) as spawn, \
                    patch.object(launcher, "wait_for_page"), patch.object(launcher, "open_dashboard") as browse:
                self.assertEqual(launcher.main([]), 0)
                self.assertEqual(spawn.call_args.kwargs["cwd"], root)
                self.assertEqual(spawn.call_args.args[0][-3:], ["/d", "/c", r".\start.bat"])
                browse.assert_called_once_with("http://127.0.0.1:18001")

    @unittest.skipUnless(os.name == "nt", "Real Windows cmd launch")
    def test_real_cmd_startup_and_automatic_page_handoff(self):
        with tempfile.TemporaryDirectory() as folder:
            root = self.launch_root(folder)
            with socket.socket() as reservation:
                reservation.bind(("127.0.0.1", 0))
                port = reservation.getsockname()[1]
            (root / "fixture_server.py").write_text('''\
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import threading
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        if self.path == "/api/health":
            self.wfile.write(json.dumps({"status":"preparing","mode":"auto","database":{},"scheduler":{}}).encode())
        elif self.path == "/fixture-stop":
            threading.Thread(target=server.shutdown, daemon=True).start()
        else:
            self.wfile.write("<title>合同合规审查系统</title>window.gradio_config={}".encode())
    def log_message(self, *_args):
        pass
server = HTTPServer(("127.0.0.1", PORT), Handler)
server.serve_forever()
server.server_close()
'''.replace("PORT", str(port)), encoding="utf-8")
            # Keep the fixture batch pure ASCII: cmd.exe parses .bat bytes with the
            # active code page, so an embedded Chinese interpreter path gets mangled.
            (root / "start.bat").write_bytes(
                b'@echo off\r\npy -3 "%~dp0fixture_server.py"\r\n')
            (root / ".env").write_text(f"CONTRACT_REVIEW_PORT={port}\n", encoding="utf-8")
            visited = []

            def browse(url, new):
                opener = launcher.build_opener(launcher.ProxyHandler({}))
                with opener.open(url, timeout=3) as response:
                    self.assertIn("gradio_config", response.read().decode())
                visited.append(url)
                with opener.open(f"http://127.0.0.1:{port}/fixture-stop", timeout=3) as response:
                    response.read()
                return True

            with patch.object(launcher, "ROOT", root), patch.dict(os.environ, {
                    "CONTRACT_REVIEW_PORT": "", "CONTRACT_REVIEW_HOST": "127.0.0.1"}), \
                    patch.object(launcher.webbrowser, "open", side_effect=browse):
                self.assertEqual(launcher.main(["--timeout", "15"]), 0)
                self.assertEqual(visited, [f"http://127.0.0.1:{port}" + launcher.DASHBOARD])

    @unittest.skipUnless(os.name == "nt", "Windows process group shutdown")
    def test_shutdown_only_targets_owned_process_tree(self):
        child = Mock(pid=12345)
        child.poll.return_value = None
        child.wait.side_effect = [subprocess.TimeoutExpired("fixture", 15), 0]
        with patch.object(launcher.subprocess, "run") as terminate:
            launcher.stop_owned_process(child)
            child.send_signal.assert_called_once_with(launcher.signal.CTRL_BREAK_EVENT)
            self.assertEqual(terminate.call_args.args[0], ["taskkill.exe", "/PID", "12345", "/T", "/F"])


if __name__ == "__main__":
    unittest.main()
