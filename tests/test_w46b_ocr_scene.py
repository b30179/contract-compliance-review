from pathlib import Path
import time
from types import SimpleNamespace

from pypdf import PdfWriter
import pytest

from scripts import w46_demo_rehearsal as demo
from src.data_loader import documents, ocr_runtime


@pytest.fixture
def paths(tmp_path, monkeypatch):
    original, project = tmp_path / "original", tmp_path / "project"
    for root in (original, project):
        for directory in (".runtime/ocr-models", ".runtime/ocr-extras"):
            (root / directory).mkdir(parents=True)
    monkeypatch.setattr(demo, "ROOT", project)
    monkeypatch.setattr(demo, "windows_ocr_monitor", lambda _: None)
    monkeypatch.delenv(demo.SCAN_VARIABLE, raising=False)
    return original, project


def _scene(original, scan, threads="4"):
    rehearsal = demo.Rehearsal.__new__(demo.Rehearsal)
    rehearsal.state = {"scenes": []}
    rehearsal.scan, rehearsal.source_repo, rehearsal.ocr_threads = scan.resolve(), original, threads
    rehearsal.save = lambda: None
    rehearsal.safe = str
    with rehearsal.scene(5, (scan,)) as row:
        rehearsal.ocr(row)
    return row


def _blank_pdf(path):
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    with path.open("wb") as stream:
        writer.write(stream)
    return path


def _forbid_runtime(monkeypatch):
    def unexpected_call():
        pytest.fail("This input must not start OCR or resolve remote resources")

    monkeypatch.setattr(ocr_runtime, "get_ocr_runtime", unexpected_call)


def test_missing_default_scan_is_skipped_without_starting_ocr(paths, monkeypatch):
    original, _ = paths
    _forbid_runtime(monkeypatch)
    scan = demo.scan_input(original)
    assert scan == (original / demo.DEFAULT_SCAN).resolve()
    row = _scene(original, scan)
    assert row["status"] == "skipped_input_missing"
    assert row["failure"]["type"] == "FileNotFoundError"
    assert row["input_path"] == str(scan) and row["input_sha256"] is None
    assert row["prewarm_seconds"] is None and row["seconds"] is None


def test_scan_environment_overrides_default_with_absolute_path(paths, monkeypatch):
    original, project = paths
    scan = _blank_pdf(project / "configured.pdf")
    monkeypatch.setenv(demo.SCAN_VARIABLE, str(scan))
    assert demo.scan_input(original) == scan.resolve()
    monkeypatch.setenv(demo.SCAN_VARIABLE, "relative.pdf")
    with pytest.raises(ValueError, match="绝对路径"):
        demo.scan_input(original)


def test_model_paths_and_settings_reach_ocr_from_original_repository(paths, monkeypatch):
    original, project = paths
    scan = _blank_pdf(project / "scan.pdf")
    settings_seen = []

    def get_runtime():
        settings = ocr_runtime.OcrSettings.from_environment()
        settings_seen.append(settings)
        return SimpleNamespace(settings=settings, start=lambda: None, close=lambda: None,
                               status=lambda: {"state": "ready", "queue_state": "not_queued"})

    def recognize(input_path):
        assert input_path == scan.resolve()
        return {"input_sha256": demo.digest(scan), "text": "fixture OCR", "input_text_source": "ocr_only",
                "input_ocr_pages": [{"page": 1, "source": "ocr", "engine": "fixture"}],
                "input_unreviewed_pages": []}

    monkeypatch.setattr(ocr_runtime, "get_ocr_runtime", get_runtime)
    monkeypatch.setattr(documents, "load_contract", recognize)
    row = _scene(original, scan)
    assert row["status"] == "ok"
    settings, = settings_seen
    assert Path(settings.model_root) == original / ".runtime/ocr-models"
    assert Path(settings.extra_libs) == original / ".runtime/ocr-extras"
    assert row["model_root"] == settings.model_root and row["extra_libs"] == settings.extra_libs
    assert row["ocr_cpu_threads"] == 4
    assert row["prewarm_seconds"] is not None and row["seconds"] is not None

    rejected = _scene(project, scan)
    assert rejected["status"] == "failed"
    assert "演练副本路径" in rejected["failure"]["message"]
    assert len(settings_seen) == 1


def test_layered_pdf_fails_without_ocr(paths, monkeypatch):
    import pymupdf

    original, project = paths
    _forbid_runtime(monkeypatch)
    scan = project / "text-layer.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), "This page has a text layer.")
        doc.save(scan)
    row = _scene(original, scan)
    assert row["status"] == "failed" and row["text_layer_pages"] == 1
    assert row["ocr_pages"] == [] and row["input_sha256"] == demo.digest(scan)
    assert row["failure"]["type"] == "ValueError"


@pytest.mark.parametrize("threads", ["0", "9"])
def test_invalid_ocr_threads_use_existing_configuration_check(paths, threads):
    original, project = paths
    scan = _blank_pdf(project / "scan.pdf")
    row = _scene(original, scan, threads)
    assert row["status"] == "failed" and row["failure"]["type"] == "OcrUnavailable"
    assert "线程配置无效" in row["failure"]["message"]
    assert row["prewarm_seconds"] is None


def test_prewarm_timeout_retains_status_without_starting_scene_clock(paths, monkeypatch):
    original, project = paths
    scan = _blank_pdf(project / "scan.pdf")
    times = iter((12., 612., 612.))
    state = {"state": "text_ready", "queue_state": "warming_not_submitted",
             "primary_reason": "base ready", "fallback_reason": "pending", "init_seconds": {"table": None}}
    monkeypatch.setattr(demo, "time", SimpleNamespace(monotonic=lambda: next(times),
                         perf_counter=time.perf_counter, sleep=lambda _: pytest.fail("The prewarm budget is exhausted")))
    monkeypatch.setattr(ocr_runtime, "get_ocr_runtime", lambda: SimpleNamespace(
        settings=SimpleNamespace(cpu_threads=4), start=lambda: None, close=lambda: None, status=lambda: state))
    monkeypatch.setattr(documents, "load_contract", lambda _: pytest.fail("Recognition must not start"))
    row = _scene(original, scan)
    assert row["status"] == "failed" and row["failure"]["type"] == "TimeoutError"
    assert row["prewarm_seconds"] == 600 and row["seconds"] is None
    assert row["prewarm_runtime"] == state == row["runtime"]
