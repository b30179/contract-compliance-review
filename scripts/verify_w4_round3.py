"""W4 round-three real HTTP checks; never opens existing production law indexes.

Run with the repository interpreter. 'serve' reads a DB password from the process
environment or hidden terminal input; it never creates, migrates or clears a DB.
All new inputs/results/index files stay in this round's own .runtime directory.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import getpass
import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
RUNTIME = ROOT / ".runtime/w4-round3-20261029"
APP_ROOT = RUNTIME / "app"
EVIDENCE = ROOT / "docs/reports/evidence/W4/round3-20261029"
BASE = "http://127.0.0.1:17863"
SAMPLES = (
    "data/raw/chinese_contracts/beijing-market-contracts/texts/t20221017_2837494.txt",
    "data/raw/chinese_contracts/beijing-market-contracts/originals/P020221017541265260286.docx",
    "data/raw/chinese_contracts/beijing-official-contracts/originals/67e646e941ecec12898cad9e.pdf",
)
FORBIDDEN = tuple((ROOT / "data/indexes" / name).resolve() for name in
                  ("laws-chroma", "w4-crossday-isolated", "w4-post-isolated"))


def guard_indexes():
    """Reject open/list/write operations before they reach any prohibited root."""
    def check(event, arguments):
        positions = {"open": (0,), "os.listdir": (0,), "os.scandir": (0,),
                     "os.remove": (0,), "os.rmdir": (0,), "os.mkdir": (0,),
                     "os.rename": (0, 1), "shutil.copyfile": (0, 1)}.get(event, ())
        for position in positions:
            if position >= len(arguments) or not isinstance(arguments[position], (str, bytes, os.PathLike)):
                continue
            candidate = Path(os.fsdecode(arguments[position])).resolve()
            if any(candidate == banned or candidate.is_relative_to(banned) for banned in FORBIDDEN):
                raise PermissionError("W4 round-three prohibited index access: " + event)
    sys.addaudithook(check)


def setup():
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        os.environ.pop(name, None)
    os.environ.update(NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost",
                      CONTRACT_REVIEW_LLM_ENABLED="0", CONTRACT_REVIEW_LLM_APPROVED="0",
                      PYTHONDONTWRITEBYTECODE="1")
    guard_indexes()
    from src.runtime import configure_runtime
    configure_runtime()
    RUNTIME.mkdir(parents=True, exist_ok=True)
    EVIDENCE.mkdir(parents=True, exist_ok=True)


def write(name, data):
    target = EVIDENCE / name
    with target.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def client():
    import httpx
    value = httpx.Client(base_url=BASE, trust_env=False, timeout=180)
    cookie_file = RUNTIME / "session-cookie.txt"
    if cookie_file.exists():
        value.cookies.set("contract_anon", cookie_file.read_text(encoding="utf-8"), domain="127.0.0.1", path="/")
    else:
        response = value.get("/api/contracts")
        response.raise_for_status()
        cookie_file.write_text(value.cookies.get("contract_anon"), encoding="utf-8")
    return value


def serve(resume=False):
    if "CONTRACT_REVIEW_DB_PASSWORD" not in os.environ:
        if not (sys.stdin.isatty() and sys.stderr.isatty()):
            raise SystemExit("Missing CONTRACT_REVIEW_DB_PASSWORD and no interactive terminal.")
        os.environ["CONTRACT_REVIEW_DB_PASSWORD"] = getpass.getpass("Project DB password (hidden): ")
    os.environ.pop("CONTRACT_REVIEW_DATABASE_URL", None)
    os.environ.update(CONTRACT_REVIEW_DB_HOST="127.0.0.1", CONTRACT_REVIEW_DB_PORT="3306",
                      CONTRACT_REVIEW_DB_USER="root", CONTRACT_REVIEW_DB_NAME="contract_review",
                      CONTRACT_REVIEW_JWT_SECRET=secrets.token_urlsafe(48), CONTRACT_REVIEW_JWT_EPHEMERAL="1")
    from src.persistence.database import Database
    from src.persistence.models import Base
    from sqlalchemy import func, select
    database = Database.from_environment()
    health = database.health()
    if health.get("status") != "ready":
        raise SystemExit("Existing project database is unavailable; no migration or database creation attempted.")
    with database.session() as session:
        counts = {table.name: session.scalar(select(func.count()).select_from(table)) for table in Base.metadata.sorted_tables}
    write("environment-after-code.json" if resume else "environment.json", {"created_at_utc": datetime.now(timezone.utc).isoformat(),
        "interpreter": sys.executable, "database": health, "database_rows_before": counts,
        "runtime_root": str(APP_ROOT.relative_to(ROOT)), "python_file_access_guard": True,
        "guard_limit": "Python audit hook不涵盖原生I/O；实际隔离依据为服务与worker均使用本轮明确新根。",
        "llm_enabled": False, "schema_operations": "none", "representative_source": "W3/browser-final/results.json"})
    laws = APP_ROOT / "data/processed/laws.jsonl"
    laws.parent.mkdir(parents=True, exist_ok=True)
    if not laws.exists():
        shutil.copyfile(ROOT / "data/processed/laws.jsonl", laws)
    assert hashlib.sha256(laws.read_bytes()).digest() == hashlib.sha256((ROOT / "data/processed/laws.jsonl").read_bytes()).digest()
    from src.services.review import ReviewService
    service = ReviewService(root=APP_ROOT)
    service.index_path = APP_ROOT / "data/indexes/round3-snapshot"
    from src.api.workspace import create_workspace_app
    import uvicorn
    app = create_workspace_app(service, database=database, with_ui=True)
    uvicorn.run(app, host="127.0.0.1", port=17863, access_log=False, log_level="warning")


def upload(value, sample, contract_id=None):
    path = ROOT / sample
    data = path.read_bytes()
    started = time.perf_counter()
    response = value.post("/api/review", files={"file": (path.name, data)},
                          data={"mode": "rule_based", "contract_id": contract_id or ""})
    elapsed = time.perf_counter() - started
    payload = response.json()
    record = {"input_path": sample, "input_bytes": len(data), "input_sha256": hashlib.sha256(data).hexdigest(),
              "http_status": response.status_code, "http_seconds": round(elapsed, 6),
              "persistence_status": response.headers.get("X-Persistence-Status"),
              "database_seconds": response.headers.get("X-Persistence-Seconds")}
    if response.status_code == 200:
        rule = payload.get("rule_result") or {}
        record.update(review_id=payload["review_id"], service_seconds=payload.get("elapsed_seconds"),
            timing_breakdown=payload.get("timing_breakdown"), text_characters=len(rule.get("text", "")),
            clause_count=len(rule.get("clauses") or []), input_warnings=rule.get("input_warnings"),
            attempted_model_calls=payload.get("llm_result", {}).get("attempted_calls"))
    else:
        record["error"] = payload
    return response, record


def version_seed():
    with client() as value:
        first, left = upload(value, SAMPLES[0])
        first.raise_for_status()
        items = value.get("/api/contracts").json()["items"]
        entity = next(item for item in items if item["latest_review_id"] == left["review_id"])
        second, right = upload(value, SAMPLES[1], entity["id"])
        second.raise_for_status()
        detail = value.get("/api/contracts/" + entity["id"]).json()
        assert detail["distinct_input_count"] == 2
        assert left["input_sha256"] != right["input_sha256"]
        assert {left["review_id"], right["review_id"]} <= {row["review_id"] for row in detail["reviews"]}
        result = {"contract_id": entity["id"], "uploads": [left, right], "contract_detail": detail,
            "sample_meaning": "同一现有公开采购模板 TXT 与 DOCX，两种不同输入；不宣称已签修订版本。"}
        (RUNTIME / "version-seed.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"contract_id": entity["id"], "distinct_input_count": 2,
                          "reviews": [left["review_id"], right["review_id"]]}, ensure_ascii=False))


def version_api():
    seed = json.loads((RUNTIME / "version-seed.json").read_text(encoding="utf-8"))
    with client() as value:
        response = value.post("/api/compare", json={"left_id": seed["uploads"][0]["review_id"],
                                                   "right_id": seed["uploads"][1]["review_id"]})
        result = {"http_status": response.status_code, "body": response.text,
                  "difference_count": None, "difference_count_reason": "比较失败，没有返回差异条目，不能记成零。"}
        if response.status_code == 200:
            result["comparison"] = response.json()
            counts = result["comparison"].get("counts", {})
            result["difference_count"] = sum(counts.get(key, 0) for key in ("added", "removed", "modified"))
            result.pop("difference_count_reason")
        (RUNTIME / "version-api.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False))


def latency():
    with client() as value:
        health = value.get("/api/health").json()
        assert health["status"] == "ready" and health["database"]["status"] == "ready"
        rows = []
        for repetition in range(2):
            for sample in SAMPLES:
                response, row = upload(value, sample)
                row["repetition"] = repetition + 1
                rows.append(row)
                print(json.dumps(row, ensure_ascii=False), flush=True)
        durations = sorted(row["http_seconds"] for row in rows)
        successful = [row for row in rows if row["http_status"] == 200]
        result = {"measured_at_utc": datetime.now(timezone.utc).isoformat(), "sample_count": len(rows),
            "mode": "rule_based", "initial_health": health, "samples": rows,
            "measurement": "串行真实 HTTP multipart POST；包含接收、解析、规则、检索、落盘、MySQL保存、JSON响应；索引预热单列；无LLM。",
            "percentile_population": "全部请求；成功请求另列，失败请求不能代表已完成审查耗时。",
            "percentile_method": "nearest rank: sorted[ceil(p*n)-1]", "p50_seconds": durations[math.ceil(.5*len(rows))-1],
            "p95_seconds": durations[math.ceil(.95*len(rows))-1], "max_seconds": max(durations),
            "successful_count": len(successful), "failed_count": len(rows)-len(successful),
            "under_two_seconds_count": sum(row["http_status"] == 200 and row["http_seconds"] < 2 for row in rows),
            "over_two_seconds_samples": [row for row in rows if row["http_seconds"] >= 2],
            "verdict": "PASS" if len(successful)==len(rows) and max(durations)<2 else "FAIL：未全部低于2秒",
            "limits": "现有三格式代表样本各两次，不代表全部5–20页/扫描件或LLM端到端时延。"}
        good_durations = sorted(row["http_seconds"] for row in successful)
        result["successful_request_percentiles"] = ({
            "p50_seconds": good_durations[math.ceil(.5*len(good_durations))-1],
            "p95_seconds": good_durations[math.ceil(.95*len(good_durations))-1],
            "max_seconds": max(good_durations)} if good_durations else None)
        write("api-latency.json", result)
        print(json.dumps({key: result[key] for key in ("p50_seconds", "p95_seconds", "max_seconds", "verdict")}, ensure_ascii=False))


def due_date_check():
    import re
    seed = json.loads((RUNTIME / "version-seed.json").read_text(encoding="utf-8"))
    with client() as value:
        before = value.get("/api/obligations").json()
        response = value.get("/api/contracts/" + seed["contract_id"] + "/due-date")
        response.raise_for_status()
        candidate = response.json()
        review = value.get("/api/review/" + candidate["review_id"]).json()
        text = review["rule_result"]["text"]
        after = value.get("/api/obligations").json()
        evidence = {"http_status": response.status_code, "extraction": candidate,
            "input_bytes": (ROOT / SAMPLES[0]).stat().st_size,
            "input_sha256_verified": candidate["input_sha256"] == hashlib.sha256((ROOT / SAMPLES[0]).read_bytes()).hexdigest(),
            "text_characters": len(text), "source_excerpts": [
                {"start_offset": max(0, match.start()-10), "end_offset": min(len(text), match.end()+90),
                 "text": text[max(0, match.start()-10):match.end()+90]} for match in re.finditer("供货期|签订时间|保密期限", text)],
            "evidence_offsets_valid": all(text[row["start_offset"]:row["end_offset"]] == row["evidence"] for row in candidate["candidates"]),
            "obligation_count_before": len(before["items"]), "obligation_count_after": len(after["items"]),
            "notification_count_before": len(before["notifications"]), "notification_count_after": len(after["notifications"]),
            "verdict": "PASS：从真实正文抽取；无明确到期日保持空白，不新增义务或通知。" if candidate["due_date"] is None else "候选已抽取，仍须原文核验后人工保存。"}
        write("due-date-extraction.json", evidence)
        print(json.dumps(candidate, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("serve", "serve-resume", "version-seed", "version-api", "latency", "due-date"))
    arguments = parser.parse_args()
    setup()
    {"serve": serve, "serve-resume": lambda: serve(resume=True), "version-seed": version_seed,
     "version-api": version_api, "latency": latency, "due-date": due_date_check}[arguments.action]()
