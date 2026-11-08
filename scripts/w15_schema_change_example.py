"""Demonstrate explicit column/index/table evolution and backup restore in memory."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def run_example():
    from sqlalchemy import Column, ForeignKey, Index, Integer, MetaData, String, Table, inspect, text
    from sqlalchemy.schema import CreateIndex, CreateTable
    from src.persistence.database import Database
    from src.persistence.schema import model_checksum, schema_differences
    db = Database.for_sqlite_fixture(':memory:')
    backup = sqlite3.connect(':memory:')
    try:
        old = MetaData()
        Table('w15_example_records', old, Column('id', Integer, primary_key=True), Column('title', String(40), nullable=False))
        old.create_all(db.engine)
        with db.engine.begin() as connection:
            connection.execute(text("INSERT INTO w15_example_records (id,title) VALUES (1,'synthetic-fixture')"))
        connection = db.engine.raw_connection()
        try: connection.driver_connection.backup(backup)
        finally: connection.close()
        new = MetaData()
        table = Table('w15_example_records', new, Column('id', Integer, primary_key=True),
                      Column('title', String(40), nullable=False), Column('review_note', String(120), nullable=True))
        index = Index('ix_w15_example_note', table.c.review_note)
        new.create_all(db.engine)
        automatic_column_added = 'review_note' in {c['name'] for c in inspect(db.engine).get_columns(table.name)}
        audit = Table('w15_example_audits', new, Column('id', Integer, primary_key=True),
                      Column('record_id', ForeignKey(table.c.id), nullable=False))
        ddl = ['ALTER TABLE w15_example_records ADD COLUMN review_note VARCHAR(120) NULL',
               str(CreateIndex(index).compile(dialect=db.engine.dialect)),
               str(CreateTable(audit).compile(dialect=db.engine.dialect))]
        with db.engine.begin() as connection:
            for statement in ddl: connection.exec_driver_sql(statement)
        differences = schema_differences(db.engine, new)
        with db.engine.connect() as connection:
            preserved_rows = connection.execute(text('SELECT COUNT(*) FROM w15_example_records')).scalar_one()
        connection = db.engine.raw_connection()
        try: backup.backup(connection.driver_connection)
        finally: connection.close()
        restored = schema_differences(db.engine, old)
        restored_tables = set(inspect(db.engine).get_table_names())
        with db.engine.connect() as connection:
            restored_title = connection.execute(text('SELECT title FROM w15_example_records WHERE id=1')).scalar_one()
        passed = (not automatic_column_added and not differences and preserved_rows == 1 and not restored
                  and restored_tables == {'w15_example_records'} and restored_title == 'synthetic-fixture')
        return {'status': 'PASS' if passed else 'FAIL', 'backend': 'disposable_sqlite_in_memory',
                'production_accessed': False, 'create_all_added_existing_column': automatic_column_added,
                'old_model_checksum': model_checksum(old), 'new_model_checksum': model_checksum(new),
                'explicit_ddl': ddl, 'post_migration_differences': differences, 'preserved_rows': preserved_rows,
                'restore_differences': restored, 'restored_tables': sorted(restored_tables),
                'restored_original_row': restored_title == 'synthetic-fixture'}
    finally:
        backup.close()
        db.dispose()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path)
    args = parser.parse_args(argv)
    target = args.evidence.resolve() if args.evidence else None
    if target is not None and (target.exists() or not target.is_relative_to(ROOT / 'docs/reports/evidence/W15')):
        parser.error('Evidence must be a NEW W15 file')
    result = run_example()
    output = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if target:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('x', encoding='utf-8', newline='\n') as stream: stream.write(output)
    print(output, end='')
    return 0 if result['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
