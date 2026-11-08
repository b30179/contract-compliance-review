"""Preview the legacy business checksum upgrade; apply only with explicit authorization."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def load_database_environment():
    env = ROOT / '.env'
    if env.exists():
        for line in env.read_text(encoding='utf-8-sig').splitlines():
            key, separator, value = line.strip().partition('=')
            if separator and (key.startswith('CONTRACT_REVIEW_DB_') or key == 'CONTRACT_REVIEW_DATABASE_URL'):
                os.environ.setdefault(key, value)


def fixture_demo():
    from src.persistence.database import Database, LEGACY_MIGRATION_CHECKSUM, StoreError, utc_now
    from src.persistence.models import Base, SchemaMigration
    db = Database.for_sqlite_fixture(':memory:')
    try:
        Base.metadata.create_all(db.engine)
        with db.session() as session:
            session.add(SchemaMigration(version=1, checksum=LEGACY_MIGRATION_CHECKSUM, applied_at_utc=utc_now()))
        refusal = None
        try:
            db.migrate()
        except StoreError as error:
            refusal = {'code': error.code, 'message': error.message}
        first = db.upgrade_legacy_schema()
        second = db.upgrade_legacy_schema()
        with db.session() as session:
            original_preserved = session.get(SchemaMigration, 1).checksum == LEGACY_MIGRATION_CHECKSUM
        result = {'fixture': 'sqlite_in_memory_not_production', 'before_upgrade_refusal': refusal,
                  'first': first, 'idempotent_second': second, 'original_version_1_preserved': original_preserved,
                  'health': db.health(), 'post_upgrade_migrate': db.migrate()}
        if not refusal or refusal['code'] != 'legacy_schema_upgrade_required' or not original_preserved or second['applied']:
            raise AssertionError('Legacy upgrade fixture failed')
        return result
    finally:
        db.dispose()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', action='store_true', help='Read-only preview (the default)')
    parser.add_argument('--apply-authorized', action='store_true')
    parser.add_argument('--fixture-demo', action='store_true', help='Run the complete example in disposable in-memory SQLite')
    parser.add_argument('--evidence', type=Path)
    args = parser.parse_args(argv)
    if args.apply_authorized and (args.plan or args.fixture_demo or not args.evidence):
        parser.error('Apply requires a NEW evidence file, and cannot combine with plan/fixture-demo')
    output = None
    if args.evidence:
        target = args.evidence.resolve()
        if not target.is_relative_to(ROOT / 'docs/reports/evidence/W15') or target.exists():
            parser.error('Evidence must be a NEW file below docs/reports/evidence/W15')
        target.parent.mkdir(parents=True, exist_ok=True)
        output = target.open('x', encoding='utf-8', newline='\n')
    from src.persistence.database import Database, StoreError
    db = None
    try:
        if args.fixture_demo:
            result = fixture_demo()
        else:
            load_database_environment()
            db = Database.from_environment()
            result = db.upgrade_legacy_schema() if args.apply_authorized else db.legacy_upgrade_plan()
        result = {'status': 'PASS', 'apply_authorized': args.apply_authorized, **result}
        code = 0
    except StoreError as error:
        result = {'status': 'FAIL', 'error_code': error.code, 'message': error.message}
        code = 1
    finally:
        if db is not None:
            db.dispose()
    raw = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if output:
        with output:
            output.write(raw)
    print(raw, end='')
    return code


if __name__ == '__main__':
    raise SystemExit(main())
