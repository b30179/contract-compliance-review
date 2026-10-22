"""Prepare the W1 environment without installing outside this project."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import venv


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    if sys.version_info < (3, 11):
        raise SystemExit("Run bootstrap.py with Python 3.11 or newer.")
    runtime = ROOT / ".runtime"
    temporary = runtime / "tmp"
    temporary.mkdir(parents=True, exist_ok=True)
    os.environ.update({
        "TEMP": str(temporary), "TMP": str(temporary),
        "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1",
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        "PIP_NO_CACHE_DIR": "1", "PIP_CACHE_DIR": str(runtime / "pip"),
        "GRADIO_TEMP_DIR": str(runtime / "gradio"),
        "GRADIO_ANALYTICS_ENABLED": "False",
        "HF_HOME": str(runtime / "huggingface"),
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "XDG_CACHE_HOME": str(runtime / "cache"),
        "MPLCONFIGDIR": str(runtime / "matplotlib"),
        "LANGSMITH_TRACING": "false", "LANGCHAIN_TRACING_V2": "false",
    })
    environment = ROOT / ".venv"
    if environment.exists() and not (environment / "pyvenv.cfg").is_file():
        raise SystemExit("Existing .venv has no pyvenv.cfg; refusing to overwrite it.")
    if not environment.exists():
        venv.EnvBuilder(system_site_packages=True, with_pip=False).create(environment)
    python = environment / "Scripts" / "python.exe"
    subprocess.run([str(python), "-B", "-c",
                    "import sys; assert sys.version_info >= (3, 11), sys.version"],
                   cwd=ROOT, check=True)
    command = [str(python), "-B", "-m", "pip", "--isolated",
               "--disable-pip-version-check", "install", "--no-user",
               "--index-url", "https://pypi.org/simple", "--no-cache-dir",
               "--no-compile", "-r", str(ROOT / "requirements.txt")]
    evidence = ROOT / "docs" / "reports" / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    with (evidence / "bootstrap.log").open("a", encoding="utf-8") as log:
        log.write("Command: " + subprocess.list2cmdline(command) + "\n")
        log.flush()
        result = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        raise SystemExit("Installation failed; see docs/reports/evidence/bootstrap.log")
    subprocess.run([str(python), "-B", "-c",
                    "import gradio, langgraph, grandalf; "
                    "from importlib.metadata import version; "
                    "print('Ready:', ', '.join(p + '==' + version(p) "
                    "for p in ['gradio', 'langgraph', 'grandalf']))"],
                   cwd=ROOT, check=True)
    print("Project environment ready. Run start.bat.")


if __name__ == "__main__":
    main()
