"""Preview auth v2 SQL; apply only after explicit production migration approval."""
import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan-file", type=Path)
    parser.add_argument("--apply-authorized", action="store_true")
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    from src.auth.security import auth_v2_sql, migrate_auth_v2, auth_security_health
    if not args.apply_authorized:
        sql = "-- Preview only: no connection, no DDL executed.\n" + "\n\n".join(auth_v2_sql()) + "\n"
        if args.plan_file:
            target = args.plan_file.resolve()
            if not target.is_relative_to(ROOT / "docs/reports") or target.exists():
                parser.error("Plan must be a new project docs/reports file")
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("x", encoding="utf-8") as stream:
                stream.write(sql)
        print(sql)
        return 0
    if not args.evidence:
        parser.error("Authorized apply requires a new evidence file")
    target = args.evidence.resolve()
    if not target.is_relative_to(ROOT / "docs/reports/evidence/W5") or target.exists():
        parser.error("Apply evidence must be a NEW W5 file; nothing executed")
    if "CONTRACT_REVIEW_DB_PASSWORD" not in os.environ:
        if not (sys.stdin.isatty() and sys.stderr.isatty()):
            parser.error("Missing dedicated DB credential and no hidden input terminal")
        os.environ["CONTRACT_REVIEW_DB_PASSWORD"] = getpass.getpass("Project DB credential (hidden): ")
    os.environ.update(CONTRACT_REVIEW_DB_HOST="127.0.0.1", CONTRACT_REVIEW_DB_PORT="3306",
        CONTRACT_REVIEW_DB_USER="root", CONTRACT_REVIEW_DB_NAME="contract_review")
    from src.persistence.database import Database
    from scripts.verify_w5_runtime import database_snapshot
    db = Database.from_environment()
    try:
        before = database_snapshot(db)
        first = migrate_auth_v2(db)
        second = migrate_auth_v2(db)
        after = database_snapshot(db)
        changes = [[table, key] for table, value in before.items()
                   for key, sha in value["row_sha256"].items()
                   if after[table]["row_sha256"].get(key) != sha]
        evidence = {"first": first, "idempotent_second": second, "auth_health": auth_security_health(db),
            "old_business_rows_changed_or_missing": changes,
            "before_rows": {k: v["rows"] for k, v in before.items()},
            "after_rows": {k: v["rows"] for k, v in after.items()},
            "sql_sha256": hashlib.sha256("\n\n".join(auth_v2_sql()).encode()).hexdigest(),
            "new_schema_only": "three auth tables and schema_migrations version 2; no ALTER/DROP/DELETE"}
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("x", encoding="utf-8") as stream:
            json.dump(evidence, stream, ensure_ascii=False, indent=2)
        print(json.dumps(evidence, ensure_ascii=False))
        return 1 if changes else 0
    finally:
        db.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
