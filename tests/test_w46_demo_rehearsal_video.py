from hashlib import sha256
import importlib.util
import json
from pathlib import Path

import pytest


DEFAULT_SCENES_SHA256 = "8bcc1393e49a61bcd0a76ba10e6ba9fe6eb5df636b6a037cbf67c6c6746110fc"
EXPECTED_TOUR = (
    ("dashboard", "/ui/01-dashboard/"),
    ("upload", "/ui/02-upload/"),
    ("review", "/ui/03-review/"),
    ("collaboration", "/ui/04-collaboration/"),
    ("report", "/ui/05-report/"),
    ("version-diff", "/ui/06-version-diff/"),
    ("analytics", "/ui/07-analytics/"),
    ("auth-library", "/ui/08-auth-library/"),
    ("obligation", "/ui/09-obligation/"),
    ("human-review", "/ui/10-human-review/"),
)


@pytest.fixture
def rehearsal(tmp_path, monkeypatch):
    script = Path(__file__).resolve().parents[1] / "scripts/w46_demo_rehearsal.py"
    spec = importlib.util.spec_from_file_location("w46_video_test", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", tmp_path / "project")
    return module


class OfflineBrowser:
    video = None

    def __init__(self):
        self.options = {}
        self.pauses = []

    def new_context(self, **options):
        self.options = options
        return self

    def on(self, _event, _handler):
        pass

    def route(self, _url, _handler):
        pass

    def new_page(self):
        return self

    def goto(self, url, **_options):
        assert url == "about:blank"

    def evaluate(self, script):
        return False if script == "navigator.onLine" else 0

    def locator(self, selector):
        assert selector == ".trace"
        return self

    def count(self):
        return 0

    def wait_for_timeout(self, milliseconds):
        self.pauses.append(milliseconds)

    def close(self):
        pass


def run_recording_worker(rehearsal, monkeypatch, *arguments):
    from playwright.sync_api import Locator, Page

    browser = OfflineBrowser()

    class Worker:
        def __init__(self, *_paths, **_kwargs):
            pass

        def execute(self):
            rehearsal.offline_view(browser)
            return 0

    monkeypatch.setattr(Page, "click", Page.click)
    monkeypatch.setattr(Locator, "click", Locator.click)
    monkeypatch.setattr(rehearsal, "Rehearsal", Worker)
    monkeypatch.setattr(rehearsal, "local_network_only", lambda: None)
    scratch = rehearsal.ROOT.parent
    monkeypatch.setenv("W40_ORIGINAL_ROOT", str(scratch / "original"))
    assert rehearsal.main(["--worker", str(scratch / "worker"), "--scan-pdf", str(scratch / "input.pdf"),
                           "--video-dir", str(scratch / "clips"), *arguments]) == 0
    return browser


def test_default_plan_and_no_recording(rehearsal, monkeypatch):
    browser = OfflineBrowser()
    expected = {"navigator_online": False, "external_requests": 0, "resource_entries": 0, "trace_panels": 0}

    def check_default(_out):
        baseline = json.dumps(rehearsal.SCENES, ensure_ascii=False).encode("utf-8")
        assert len(rehearsal.SCENES) == 8
        assert sha256(baseline).hexdigest() == DEFAULT_SCENES_SHA256
        assert rehearsal.offline_view(browser) == expected
        return 0

    monkeypatch.setattr(rehearsal, "command_run", check_default)
    assert rehearsal.main(["--run"]) == 0
    assert browser.options == {"offline": True, "viewport": {"width": 1440, "height": 1000}, "service_workers": "block"}


def test_1920x1080_from_worker_command_line(rehearsal, monkeypatch):
    browser = run_recording_worker(rehearsal, monkeypatch, "--viewport", "1920x1080")
    assert browser.options["record_video_dir"] == str(rehearsal.ROOT.parent / "clips")
    assert browser.options["record_video_size"] == {"width": 1920, "height": 1080}


def test_tour_appends_all_ten_slugs(rehearsal, monkeypatch):
    def check_tour(_out):
        assert len(rehearsal.SCENES) == 18
        assert tuple((slug, route) for slug, route, *_ in rehearsal.TOUR) == EXPECTED_TOUR
        assert tuple(scene[0].removeprefix("tour-") for scene in rehearsal.SCENES[8:]) == tuple(
            slug for slug, _ in EXPECTED_TOUR)
        return 0

    monkeypatch.setattr(rehearsal, "command_run", check_tour)
    assert rehearsal.main(["--run", "--tour"]) == 0


def test_recorded_size_matches_a_different_viewport(rehearsal, monkeypatch):
    browser = run_recording_worker(rehearsal, monkeypatch, "--viewport", "1366x768")
    assert browser.options["viewport"] == browser.options["record_video_size"] == {"width": 1366, "height": 768}


def test_hold_time_defaults_to_zero(rehearsal, monkeypatch):
    browser = run_recording_worker(rehearsal, monkeypatch)
    assert rehearsal.VIDEO["hold"] == 0
    assert browser.pauses == []
