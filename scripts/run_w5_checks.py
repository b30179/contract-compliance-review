"""Capture bounded W5 test evidence without printing fixture bearer values."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True)
    parser.add_argument("tests", nargs="*")
    args = parser.parse_args()
    if not args.label.replace("-", "").isalnum():
        parser.error("Invalid label")
    target = ROOT / "docs/reports/evidence/W5" / (args.label + ".txt")
    summary = target.with_suffix(".json")
    if target.exists() or summary.exists():
        parser.error("Evidence already exists")
    env = dict(os.environ, NO_PROXY="*", no_proxy="*", PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    command = [sys.executable, "-B", "-m", "pytest", *args.tests, "-q", "--tb=short"]
    start = time.perf_counter()
    run = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    text = run.stdout + run.stderr
    target.write_text(text, encoding="utf-8")
    result = {"command": command, "exit_code": run.returncode, "elapsed_seconds": round(time.perf_counter()-start, 6),
              "output": target.relative_to(ROOT).as_posix(), "last_lines": text.splitlines()[-12:]}
    summary.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return run.returncode


if __name__ == "__main__":
    raise SystemExit(main())
