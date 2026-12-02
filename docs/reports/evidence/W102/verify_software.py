"""验证实际交付 ZIP，复用 W100 的隔离 Windows 工作流。"""
from argparse import ArgumentParser
from functools import partial
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import traceback
import venv
from zipfile import ZipFile


EVIDENCE = Path(__file__).resolve().parent
ROOT = EVIDENCE.parents[3]
sys.path[:0] = [str(ROOT), str(EVIDENCE.parent / "W100")]

import clean_acceptance as acceptance
from freeze_w100 import RECEIPT
from scripts.package_release import TITLE, verify_archive


def stage(archive, scratch, out, proof):
    proof["package"] = verify_archive(archive)
    assert proof["package"]["target"] == "software"
    assert archive.with_suffix(".zip.sha256").read_text("ascii").strip() == proof["package"]["zip_sha256"]
    with ZipFile(archive) as package:
        package.extractall(scratch)
    project = scratch / TITLE
    forbidden = (".env", ".runtime", ".venv", "data/indexes", "data/reviews", "docs/plans", "docs/labels",
                 "data/raw/chinese_contracts", "src/services/law_sync.py")
    assert not any((project / name).exists() for name in forbidden)

    version = json.loads((project / "交付版本.json").read_bytes())
    frozen = json.loads(RECEIPT.read_bytes())
    assert (version["git_base"], version["source_snapshot_sha256"], version["frozen_paths_verified"]) == (
        frozen["head"], acceptance.digest(RECEIPT), len(frozen["files"]),
    )
    packaged_sources = {path.relative_to(project).as_posix() for path in (project / "src").rglob("*") if path.is_file()}
    assert packaged_sources == {name for name in frozen["files"] if name.startswith("src/")}
    for name, expected in frozen["files"].items():
        path = project / name
        if path.is_file():
            assert acceptance.digest(path) == expected, name
    proof["package"].update(bytes=archive.stat().st_size, packaged_source_files=len(packaged_sources),
                            forbidden_paths_absent=True, version=version)

    runtime = project / ".runtime"
    isolated_venv = runtime / "venv"
    venv.EnvBuilder(with_pip=True).create(isolated_venv)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(ROOT / ".runtime/venv/Lib/site-packages", isolated_venv / "Lib/site-packages",
                    dirs_exist_ok=True, ignore=ignore)
    for item in ("ocr-models", "ocr-extras"):
        shutil.copytree(ROOT / ".runtime" / item, runtime / item, ignore=ignore)
    python = isolated_venv / "Scripts/python.exe"
    env = {key: value for key, value in os.environ.items() if key.upper() in acceptance.ENV_KEYS}
    command = [str(python), "-B", "-m", "unittest", "discover", "-s", "tests", "-p", "test_project_launcher.py"]
    with (out / "package-launcher-tests.txt").open("xb") as log:
        result = subprocess.run(command, cwd=project, env={**env, "PYTHONUTF8": "1"},
                                stdout=log, stderr=subprocess.STDOUT, timeout=120)
    proof["package_launcher_tests"] = {"command": command, "exit_code": result.returncode}
    result.check_returncode()
    print(f"ZIP 校验通过，运行源码 {len(packaged_sources)} 个文件与 W100 指纹一致，包内启动回归通过。", flush=True)
    return project, python


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    out = args.out_dir.resolve()
    out.mkdir(parents=True, exist_ok=False)
    acceptance.stage = partial(stage, args.zip.resolve())
    proof = {"status": "failed", "host_scope": "本机实际 ZIP 解压和隔离新库，依赖本地复用",
             "command": acceptance.COMMAND, "formal_db_connections": 0,
             "external_requests": 0, "provider_response_calls": 0}
    parent = (Path(os.environ["LOCALAPPDATA"]) / "Temp").resolve()
    with TemporaryDirectory(prefix="w102-zip-", dir=parent) as folder:
        scratch = Path(folder).resolve()
        assert scratch.parent == parent and scratch.name.startswith("w102-zip-")
        try:
            acceptance.run(scratch, out, proof)
            assert proof["missing_ocr"] == {"exit_code": 1, "clear_message": True}
            assert proof["isolated_database_port_closed"]
            proof["status"] = "passed"
        except Exception as error:
            proof["error"] = f"{type(error).__name__}: {error}"
            traceback.print_exc()
    proof["scratch_removed"] = not scratch.exists()
    with (out / "verification.json").open("x", encoding="utf-8") as stream:
        json.dump(proof, stream, ensure_ascii=False, indent=2)
    return int(proof["status"] != "passed" or not proof["scratch_removed"])


if __name__ == "__main__":
    raise SystemExit(main())
