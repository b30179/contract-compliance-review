"""Read-only CI checks; all generated logs go into a new output directory."""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def run_command(command, root, output, name, environment=None):
    before = time.perf_counter()
    process = subprocess.run(command, cwd=root, env=environment, capture_output=True,
                             text=True, encoding="utf-8", errors="replace")
    for suffix, value in (("stdout.txt", process.stdout), ("stderr.txt", process.stderr)):
        with (output / f"{name}.{suffix}").open("x", encoding="utf-8") as stream:
            stream.write(value)
    return {"exit_code": process.returncode, "seconds": round(time.perf_counter() - before, 3),
            "stdout": process.stdout, "stderr": process.stderr}


def evaluate_numbers(payload, exit_code=0):
    checks, withdrawn = payload.get("checks", []), payload.get("withdrawn", [])
    valid = (exit_code == 0 and len(checks) == 41 and len(withdrawn) == 2
             and payload.get("matches") == 41 and payload.get("mismatches") == 0
             and payload.get("withdrawn_count") == 2
             and all(row.get("status") == "MATCH" for row in checks)
             and {row.get("id") for row in withdrawn} == {"reuse-5", "rebuild"})
    return {"status": "PASS" if valid else "FAIL", "total": len(checks) + len(withdrawn),
            "matches": payload.get("matches"), "mismatches": payload.get("mismatches"),
            "withdrawn_count": len(withdrawn),
            "differences": [row for row in checks if row.get("status") != "MATCH"],
            "withdrawn": [{**row, "status": "WITHDRAWN"} for row in withdrawn]}


def numbers_group(root, output):
    result = run_command([sys.executable, "-B", "scripts/w13_verify_numbers.py", "--format", "json"],
                         root, output, "numbers")
    try:
        checked = evaluate_numbers(json.loads(result["stdout"]), result["exit_code"])
    except (ValueError, TypeError, AttributeError):
        checked = {"status": "FAIL", "reason": "数字核对未返回有效 JSON。"}
    return {**checked, "seconds": result["seconds"], "exit_code": result["exit_code"]}


def classify_reports(events):
    resources = {}
    skipped = {}
    failed = []
    passed = set()
    for row in events:
        if row["kind"] == "resource":
            resources.setdefault(row["nodeid"], []).append(row)
        elif row["kind"] == "report":
            if row["outcome"] == "skipped":
                skipped[row["nodeid"]] = row.get("reason")
            elif row["outcome"] == "failed":
                failed.append({"nodeid": row["nodeid"], "when": row["when"]})
            elif row["when"] == "call":
                passed.add(row["nodeid"])
    result = {"passed_nodeids": sorted(passed), "failed": failed,
              "skipped_requires_model": [], "skipped_requires_data": [],
              "skipped_requires_optional_sdk": [], "skipped_other": []}
    for nodeid, reason in sorted(skipped.items()):
        attempts = resources.get(nodeid, [])
        kinds = {row["resource_kind"] for row in attempts}
        kind = next((key for key in ("requires_model", "requires_optional_sdk", "requires_data") if key in kinds), None)
        if kind is None:
            kind = next((key for key in ("requires_model", "requires_optional_sdk", "requires_data")
                         if "W14 " + key + ":" in (reason or "")), None)
        if kind is None and any(word in (reason or "") for word in ("Chinese source", "Derived CCL")):
            kind = "requires_data"
        result["skipped_" + kind if kind else "skipped_other"].append(
            {"nodeid": nodeid, "reason": reason, "observed_resource_requests": attempts})
    return result


def resource_profile(root, nodes):
    path = root / "docs/ci/resource_profile.json"
    if not path.is_file():
        return []
    profile = json.loads(path.read_text(encoding="utf-8"))
    excluded = profile["excluded"]
    for row in excluded:
        source = root / row["nodeid"].split("::", 1)[0]
        content = source.read_bytes() if source.is_file() else b""
        lf = content.replace(b"\r\n", b"\n")
        # Windows Git checkout can change line endings. Keep the original probe
        # hashes immutable, accepting only equivalent LF/CRLF representations.
        hashes = {hashlib.sha256(value).hexdigest() for value in (content, lf, lf.replace(b"\n", b"\r\n"))}
        if row["nodeid"] not in nodes or not source.is_file() or row["source_sha256"] not in hashes:
            raise ValueError("资源试跑清单已过期，须重新实际探测：" + row["nodeid"])
        if row["resource_kind"] not in {"requires_model", "requires_data", "requires_optional_sdk"}:
            raise ValueError("资源试跑清单含未知跳过类别。")
    return excluded


def regression_group(root, output):
    environment = dict(os.environ)
    for key in list(environment):
        if key.startswith(("CONTRACT_REVIEW_", "GIT_CONFIG_")):
            environment.pop(key)
    observations = output / "test_observations.jsonl"
    observations.touch(exist_ok=False)
    bootstrap = output / "bootstrap"
    bootstrap.mkdir()
    (bootstrap / "sitecustomize.py").write_text(
        "import sys\nsys.path.insert(0, " + repr(str(root)) + ")\n"
        "from scripts.w14_ci_probe import install_guard\ninstall_guard()\n", encoding="utf-8")
    environment.update(PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
                       W14_CI_MODE="1", W14_CI_ROOT=str(root), W14_CI_OBSERVATIONS=str(observations),
                       PYTHONPATH=str(bootstrap) + os.pathsep + str(root),
                       HF_HUB_OFFLINE="1", PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True")
    before = time.perf_counter()
    collected = run_command([sys.executable, "-B", "-m", "pytest", "--collect-only", "-q"],
                            root, output, "collect", environment)
    nodes = [line.strip() for line in collected["stdout"].splitlines() if line.startswith("tests/") and "::" in line]
    (output / "collected_nodeids.json").write_text(json.dumps(nodes, indent=2), encoding="utf-8")
    if collected["exit_code"] != 0 or not nodes:
        return {"status": "FAIL", "seconds": round(time.perf_counter() - before, 3),
                "exit_code": collected["exit_code"], "reason": "用例收集失败或没有用例", "skipped_requires_model": []}
    excluded = resource_profile(root, nodes)
    command = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "scripts.w14_ci_probe"]
    command.extend("--deselect=" + row["nodeid"] for row in excluded)
    result = run_command(command,
                         root, output, "regression", environment)
    events = [json.loads(line) for line in observations.read_text(encoding="utf-8").splitlines() if line.strip()]
    classified = classify_reports(events)
    for row in excluded:
        classified["skipped_" + row["resource_kind"]].append(row)
    summary = next((line for line in reversed(result["stdout"].splitlines())
                    if re.search(r"\d+ (?:passed|failed|skipped).* in [\d.]+s", line)), None)
    return {"status": "PASS" if result["exit_code"] == 0 and summary and not classified["failed"] else "FAIL",
            "seconds": round(time.perf_counter() - before, 3), "exit_code": result["exit_code"],
            "collected": len(nodes), "deselected_from_observed_profile": len(excluded),
            "summary": summary, **classified,
            "basis": "实际 collect-only + 资源不可用环境逐用例执行；没有按模块名排除，跳过不计通过"}


def run_groups(root, output, selected):
    groups = {}
    for name in selected:
        before = time.perf_counter()
        try:
            if name == "numbers":
                result = numbers_group(root, output)
            elif name == "regression":
                result = regression_group(root, output)
            elif name == "references":
                from scripts.w14_audit_refs import audit
                result = audit(root)
            else:
                from scripts.w14_check_docx_tables import audit
                result = audit(root / "docs")
        except (OSError, ValueError, KeyError, ImportError) as error:
            result = {"status": "FAIL", "error_type": type(error).__name__, "reason": str(error)}
        result.setdefault("seconds", round(time.perf_counter() - before, 3))
        result.setdefault("exit_code", int(result["status"] == "FAIL"))
        groups[name] = result
        print(f"{name}: {result['status']} ({result['seconds']:.3f}s)", flush=True)
    return groups


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=("numbers", "regression", "references", "docx"))
    parser.add_argument("--out-dir", type=Path, help="新输出目录；默认 .runtime/ci/时间戳")
    args = parser.parse_args(argv)
    output = (args.out_dir or ROOT / ".runtime/ci" / datetime.now().strftime("%Y%m%d_%H%M%S_%f")).resolve()
    if output.exists():
        parser.error("输出目录已存在，请换新标签；既有证据不覆盖。")
    output.mkdir(parents=True)
    started = time.perf_counter()
    selected = [args.only] if args.only else ["regression", "numbers", "references", "docx"]
    groups = run_groups(ROOT, output, selected)
    ok = all(row["status"] in {"PASS", "NOT_APPLICABLE"} for row in groups.values())
    receipt = {"status": "PASS" if ok else "FAIL", "seconds": round(time.perf_counter() - started, 3),
               "groups": groups, "skipped_requires_model": groups.get("regression", {}).get("skipped_requires_model", []),
               "limitations": ["本 CI 不含 PaddleX 模型实测；模型实测以仓库归档原始日志为准",
                               "源数据/可选 SDK/平台跳过各自列出，不算通过", "数字核对读取冻结证据，不代替当前机器性能实测"]}
    with (output / "checks.json").open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, ensure_ascii=False, indent=2)
    print("checks.json: " + (output / "checks.json").as_posix(), flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
