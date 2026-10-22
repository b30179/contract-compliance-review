"""Keep application temporary/cache writes inside this checkout."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def configure_runtime() -> None:
    paths = {
        "TEMP": ".runtime/tmp", "TMP": ".runtime/tmp",
        "GRADIO_TEMP_DIR": ".runtime/gradio", "HF_HOME": ".runtime/huggingface",
        "XDG_CACHE_HOME": ".runtime/cache", "MPLCONFIGDIR": ".runtime/matplotlib",
        "PIP_CACHE_DIR": ".runtime/pip",
    }
    for name, relative in paths.items():
        directory = ROOT / relative
        directory.mkdir(parents=True, exist_ok=True)
        os.environ[name] = str(directory)
    tempfile.tempdir = str(ROOT / ".runtime/tmp")
    os.environ.update(GRADIO_ANALYTICS_ENABLED="False", HF_HUB_DISABLE_TELEMETRY="1",
                      LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false",
                      PYTHONDONTWRITEBYTECODE="1")
