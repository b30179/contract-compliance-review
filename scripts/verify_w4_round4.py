"""Real W4 history comparison checks in this round's own runtime directory."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import getpass
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.verify_w4_round3 import guard_indexes, SAMPLES, upload

RUNTIME = ROOT / ".runtime/w4-round4-20261029"
APP_ROOT = RUNTIME / "app"
EVIDENCE = ROOT / "docs/reports/evidence/W4/round4-20261029"
BASE = "http://127.0.0.1:17864"


def write(name, payload):
    with (EVIDENCE / name).open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b""):
            value.update(chunk)
    return value.hexdigest()


def copy_previous_runtime_snapshot():
    """Copy only Codex round-three files; never access the prohibited roots."""
    previous = ROOT / ".runtime/w4-round3-20261029/app/data"
    source = previous / "indexes/round3-snapshot"
    target = APP_ROOT / "data/indexes/round4-snapshot"
    manifests = list(source.glob("snapshot-*/manifest.json"))
    if len(manifests) != 1 or target.exists():
        raise SystemExit("Expected one previous runtime snapshot and an unused round-four destination.")
    before = {str(p.relative_to(source)): digest(p) for p in source.rglob("*") if p.is_file()}
    shutil.copytree(source, target)
    laws = APP_ROOT / "data/processed/laws.jsonl"
    laws.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(previous / "processed/laws.jsonl", laws)
    assert digest(laws) == digest(ROOT / "data/processed/laws.jsonl")
    copied = {str(p.relative_to(target)): digest(p) for p in target.rglob("*") if p.is_file()}
    assert copied == before
    for original in manifests:
        copied_manifest = target / original.relative_to(source)
        payload = json.loads(copied_manifest.read_text(encoding="utf-8"))
        payload.update(laws_path=str(laws), index_directory=str(copied_manifest.parent))
        copied_manifest.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    assert before == {str(p.relative_to(source)): digest(p) for p in source.rglob("*") if p.is_file()}
    write("snapshot-copy.json", {"source": str(source.relative_to(ROOT)), "target": str(target.relative_to(ROOT)),
        "copied_files": len(before), "copied_bytes": sum((source/name).stat().st_size for name in before),
        "copy_hashes_match_before_relocation": True, "source_hashes_unchanged": True,
        "relocation": "Only the copy's manifest laws_path/index_directory changed; runtime worker must validate it and query the real collection."})


def serve():
    if "CONTRACT_REVIEW_DB_PASSWORD" not in os.environ:
        if not (sys.stdin.isatty() and sys.stderr.isatty()):
            raise SystemExit("Missing project DB password and no interactive terminal.")
        os.environ["CONTRACT_REVIEW_DB_PASSWORD"] = getpass.getpass("Project DB password (hidden): ")
    os.environ.pop("CONTRACT_REVIEW_DATABASE_URL", None)
    os.environ.update(CONTRACT_REVIEW_DB_HOST="127.0.0.1", CONTRACT_REVIEW_DB_PORT="3306",
        CONTRACT_REVIEW_DB_USER="root", CONTRACT_REVIEW_DB_NAME="contract_review",
        CONTRACT_REVIEW_JWT_SECRET=secrets.token_urlsafe(48), CONTRACT_REVIEW_JWT_EPHEMERAL="1")
    from src.persistence.database import Database
    from src.persistence.models import Base, Contract
    from sqlalchemy import select, func
    database = Database.from_environment()
    if database.health().get("status") != "ready":
        raise SystemExit("Existing database unavailable; no schema operations attempted.")
    with database.session() as session:
        rows = {table.name: session.scalar(select(func.count()).select_from(table)) for table in Base.metadata.sorted_tables}
        owners = dict(session.execute(select(Contract.owner_kind, func.count()).group_by(Contract.owner_kind)).all())
    write("environment.json", {"created_at_utc": datetime.now(timezone.utc).isoformat(),
        "interpreter": sys.executable, "database": database.health(), "rows_before": rows,
        "contract_owner_kinds": owners, "schema_operations": "none", "llm_enabled": False,
        "runtime_root": str(APP_ROOT.relative_to(ROOT)), "python_file_access_guard": True,
        "guard_limit": "Python guard does not cover native I/O; service/worker explicitly use only this round's copied runtime snapshot."})
    copy_previous_runtime_snapshot()
    from src.services.review import ReviewService
    from src.api.workspace import create_workspace_app
    import uvicorn
    service = ReviewService(root=APP_ROOT)
    service.index_path = APP_ROOT / "data/indexes/round4-snapshot"
    uvicorn.run(create_workspace_app(service, database=database), host="127.0.0.1", port=17864,
                access_log=False, log_level="warning")


def client():
    import httpx
    value = httpx.Client(base_url=BASE, trust_env=False, timeout=180)
    value.cookies.set("contract_anon", (RUNTIME/"session-cookie.txt").read_text(encoding="utf-8"),
                      domain="127.0.0.1", path="/")
    return value


def seed():
    with client() as value:
        health = value.get("/api/health").json()
        assert health["status"] == "ready", health
        response, left = upload(value, SAMPLES[0]); response.raise_for_status()
        library = value.get("/api/contracts").json()
        contract = next(row for row in library["items"] if row["latest_review_id"] == left["review_id"])
        response, right = upload(value, SAMPLES[1], contract["id"]); response.raise_for_status()
        detail = value.get("/api/contracts/" + contract["id"]).json()
        assert left["input_sha256"] != right["input_sha256"] and detail["distinct_input_count"] == 2
        result = {"initial_health": health, "contract_id": contract["id"], "uploads": [left,right],
            "contract_detail": detail, "sample_meaning": "同一现有公开采购模板TXT与DOCX，不推定已签修订事实。"}
        (RUNTIME/"seed.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"contract_id":contract["id"],"reviews":[left["review_id"],right["review_id"]]},ensure_ascii=False))


def compare():
    seed = json.loads((RUNTIME/"seed.json").read_text(encoding="utf-8"))
    with client() as value:
        left, right = [row["review_id"] for row in seed["uploads"]]
        response = value.post("/api/compare", json={"left_id":left, "right_id":right})
        result = {**seed, "http_status":response.status_code, "difference_count":None}
        if response.status_code == 200:
            comparison = response.json()
            result.update(comparison=comparison, difference_count=sum(comparison["counts"][key] for key in ("added","removed","modified")))
        else:
            result["error"] = response.text
        write("version-compare.json", result)
        print(json.dumps({"http_status":response.status_code,"difference_count":result["difference_count"]},ensure_ascii=False))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("serve","seed","compare"))
    arguments=parser.parse_args()
    for name in ("HTTP_PROXY","HTTPS_PROXY","ALL_PROXY","http_proxy","https_proxy","all_proxy"):
        os.environ.pop(name,None)
    os.environ.update(NO_PROXY="127.0.0.1,localhost",no_proxy="127.0.0.1,localhost",
        CONTRACT_REVIEW_LLM_ENABLED="0",CONTRACT_REVIEW_LLM_APPROVED="0",PYTHONDONTWRITEBYTECODE="1")
    guard_indexes()
    from src.runtime import configure_runtime
    configure_runtime()
    EVIDENCE.mkdir(parents=True,exist_ok=True);RUNTIME.mkdir(parents=True,exist_ok=True)
    {"serve":serve,"seed":seed,"compare":compare}[arguments.action]()
