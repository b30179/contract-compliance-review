"""Prepare a dedicated runtime environment for this checkout."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
import venv


ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--with-ocr", action="store_true", help="Install the optional local structural OCR SDK.")
    args = parser.parse_args(argv)
    if sys.version_info < (3, 11):
        raise SystemExit("Run bootstrap.py with Python 3.11 or newer.")
    runtime = ROOT / ".runtime"
    temporary = runtime / "tmp"
    temporary.mkdir(parents=True, exist_ok=True)
    pip_cache = os.environ.get("PIP_CACHE_DIR") or str(runtime / "pip")
    os.environ.update({
        "TEMP": str(temporary), "TMP": str(temporary),
        "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1",
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        "PIP_CACHE_DIR": pip_cache,
        "GRADIO_TEMP_DIR": str(runtime / "gradio"),
        "GRADIO_ANALYTICS_ENABLED": "False",
        "HF_HOME": str(runtime / "huggingface"),
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "XDG_CACHE_HOME": str(runtime / "cache"),
        "MPLCONFIGDIR": str(runtime / "matplotlib"),
        "LANGSMITH_TRACING": "false", "LANGCHAIN_TRACING_V2": "false",
    })
    environment = runtime / "venv"
    config = environment / "pyvenv.cfg"
    if not environment.resolve().is_relative_to(ROOT):
        raise SystemExit("The project environment must stay inside this checkout.")
    if environment.exists():
        settings = config.read_text(encoding="utf-8") if config.is_file() else ""
        if "include-system-site-packages = false" not in settings.lower().splitlines():
            raise SystemExit("Existing .runtime/venv is not an isolated Python environment.")
    if not environment.exists():
        venv.EnvBuilder(with_pip=True).create(environment)
    python = environment / "Scripts" / "python.exe"
    subprocess.run([str(python), "-B", "-c",
                    "import sys; assert sys.version_info >= (3, 11), sys.version"],
                   cwd=ROOT, check=True)
    marker = environment / ".contract-review-ready"
    marker.unlink(missing_ok=True)
    command = [str(python), "-B", "-m", "pip", "--isolated",
               "--disable-pip-version-check", "--cache-dir", pip_cache, "install", "--no-user",
               "--index-url", "https://pypi.org/simple",
               "--no-compile", "-r", str(ROOT / "requirements.txt")]
    if args.with_ocr:
        command.extend(("-r", str(ROOT / "requirements-ocr.txt")))
    log_path = runtime / "bootstrap.log"
    with log_path.open("a", encoding="utf-8") as log:
        log.write("Command: " + subprocess.list2cmdline(command) + "\n")
        log.flush()
        result = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        if result.returncode == 0:
            result = subprocess.run([str(python), "-B", "-m", "pip", "--isolated", "check"], cwd=ROOT,
                                    stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        raise SystemExit("Environment verification failed; see .runtime/bootstrap.log")
    subprocess.run([str(python), "-B", "-c",
                    "import gradio, langgraph, grandalf, chromadb; "
                    "from importlib.metadata import version; "
                    "print('Ready:', ', '.join(p + '==' + version(p) "
                    "for p in ['gradio', 'langgraph', 'grandalf']))"],
                   cwd=ROOT, check=True)
    marker.write_text("Dependencies verified by pip check.\n", encoding="utf-8")
    print("Isolated environment ready in .runtime/venv. Run start.bat.")


if __name__ == "__main__":
    main()
