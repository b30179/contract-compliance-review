"""W5 local MySQL operator; hidden credentials, explicit new runtime snapshot only."""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.verify_w4_round3 import guard_indexes

RUNTIME = ROOT / ".runtime/w5-round1-20261029"
APP_ROOT = RUNTIME / "app"
EVIDENCE = ROOT / "docs/reports/evidence/W5"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_new(name, payload):
    with (EVIDENCE / name).open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def database_snapshot(database):
    from src.persistence.models import Base
    from sqlalchemy import select
    result = {}
    with database.session() as session:
        for table in Base.metadata.sorted_tables:
            rows = session.execute(select(table)).mappings().all()
            hashes = {}
            for row in rows:
                key = "|".join(str(row[c.name]) for c in table.primary_key.columns)
                hashes[key] = hashlib.sha256(json.dumps(dict(row), ensure_ascii=False,
                                    sort_keys=True, default=str).encode("utf-8")).hexdigest()
            result[table.name] = {"rows": len(rows), "row_sha256": hashes}
    return result


def copy_snapshot():
    source = ROOT / ".runtime/w4-round4-20261029/app/data/indexes/round4-snapshot"
    target = APP_ROOT / "data/indexes/w5-snapshot-20261029"
    before = {p.relative_to(source).as_posix(): sha(p) for p in source.rglob("*") if p.is_file()}
    if not before or target.exists():
        raise SystemExit("Expected existing own W4 runtime snapshot and a new W5 destination.")
    shutil.copytree(source, target)
    copied = {p.relative_to(target).as_posix(): sha(p) for p in target.rglob("*") if p.is_file()}
    assert before == copied
    laws = APP_ROOT / "data/processed/laws.jsonl"
    laws.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "data/processed/laws.jsonl", laws)
    for path in target.glob("snapshot-*/manifest.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        data.update(laws_path=str(laws), index_directory=str(path.parent))
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    assert before == {p.relative_to(source).as_posix(): sha(p) for p in source.rglob("*") if p.is_file()}
    write_new("runtime_snapshot_copy.json", {"source": source.relative_to(ROOT).as_posix(),
        "target": target.relative_to(ROOT).as_posix(), "copied_files": len(before),
        "copied_bytes": sum((source / name).stat().st_size for name in before),
        "copy_sha256_equal_before_relocation": True, "source_unchanged": True,
        "relocation": "Only new copy manifest paths adjusted; actual worker validates/query collection.",
        "protected_indexes_traversed": False})
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", action="store_true", help="Reuse only this round's already copied snapshot")
    parser.add_argument("--label", default="resume1", help="New evidence label for a resumed server")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9-]{1,40}", args.label):
        parser.error("Invalid evidence label")
    suffix = "_" + args.label if args.resume else ""
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        os.environ.pop(name, None)
    os.environ.update(NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost",
        CONTRACT_REVIEW_LLM_ENABLED="0", CONTRACT_REVIEW_LLM_APPROVED="0", PYTHONDONTWRITEBYTECODE="1")
    guard_indexes()
    from src.runtime import configure_runtime
    configure_runtime()
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    RUNTIME.mkdir(parents=True, exist_ok=True)
    # ReviewService(root=APP_ROOT) accepts only uploads beneath that same root.
    upload_cache = APP_ROOT / ".runtime/gradio"
    upload_cache.mkdir(parents=True, exist_ok=True)
    os.environ["GRADIO_TEMP_DIR"] = str(upload_cache)
    if "CONTRACT_REVIEW_DB_PASSWORD" not in os.environ:
        if not (sys.stdin.isatty() and sys.stderr.isatty()):
            raise SystemExit("Missing project DB environment credential and no hidden input terminal.")
        os.environ["CONTRACT_REVIEW_DB_PASSWORD"] = getpass.getpass("Project DB credential (hidden): ")
    os.environ.pop("CONTRACT_REVIEW_DATABASE_URL", None)
    os.environ.update(CONTRACT_REVIEW_DB_HOST="127.0.0.1", CONTRACT_REVIEW_DB_PORT="3306",
        CONTRACT_REVIEW_DB_USER="root", CONTRACT_REVIEW_DB_NAME="contract_review")
    if not os.environ.get("CONTRACT_REVIEW_JWT_SECRET"):
        os.environ["CONTRACT_REVIEW_JWT_SECRET"] = secrets.token_urlsafe(48)
        os.environ["CONTRACT_REVIEW_JWT_EPHEMERAL"] = "1"
    from src.persistence.database import Database
    db = Database.from_environment()
    if db.health().get("status") != "ready":
        raise SystemExit("Existing database unavailable. No create/migrate/reset attempted.")
    before = database_snapshot(db)
    if before["obligations"]["rows"]:
        raise SystemExit("Existing obligations require separate scheduler scope review; no app started.")
    write_new("production_before" + suffix + ".json", {"database": db.health(), "tables": before,
        "schema_operations": "none", "authorized_writes": "one validation user, two public-template reviews, explicit claim/archive/export of new records only",
        "password_storage": "process environment only; never output", "jwt_key": "process generated; restart requires login",
        "llm_enabled": False, "interpreter": sys.executable,
        "upload_cache": upload_cache.relative_to(ROOT).as_posix()})
    if args.resume:
        index = APP_ROOT / "data/indexes/w5-snapshot-20261029"
        manifests = list(index.glob("snapshot-*/manifest.json"))
        if len(manifests) != 1:
            raise SystemExit("Expected this round's one existing runtime snapshot; no rebuild attempted.")
        copied = json.loads(manifests[0].read_text(encoding="utf-8"))
        assert Path(copied["index_directory"]) == manifests[0].parent
        assert Path(copied["laws_path"]) == APP_ROOT / "data/processed/laws.jsonl"
    else:
        index = copy_snapshot()
    from src.services.review import ReviewService
    from src.api.workspace import create_workspace_app
    # These compatibility/UI modules call configure_runtime() on their first
    # import. Import them before the final validation-only cache override.
    from src.api.app import UploadBodyLimit
    from src.ui.workspace import build_workspace
    os.environ["GRADIO_TEMP_DIR"] = str(upload_cache)
    import uvicorn
    service = ReviewService(root=APP_ROOT)
    service.index_path = index
    app = create_workspace_app(service, database=db)
    caches = set()
    for route in app.routes:
        if str(getattr(route, "path", "")).startswith("/ui/") and hasattr(getattr(route, "app", None), "get_blocks"):
            caches.add(route.app.uploaded_file_dir)
            for block in route.app.get_blocks().blocks.values():
                caches.add(block.GRADIO_CACHE)
    assert caches and all(Path(value).resolve().is_relative_to(APP_ROOT.resolve()) for value in caches)
    write_new("ui_upload_cache_check" + suffix + ".json", {"cache_roots": sorted(caches),
              "all_under_review_service_root": True, "service_root": str(APP_ROOT),
              "business_code_changes": False})
    # Hash-only evidence is produced after every normal shutdown, without changing rows.
    try:
        uvicorn.run(app, host="127.0.0.1", port=17865, access_log=False, log_level="warning")
    finally:
        write_new("production_after_interactions" + suffix + ".json", {"tables": database_snapshot(db)})
        db.dispose()


if __name__ == "__main__":
    main()
