"""Metadata drift and explicit legacy upgrade checks using disposable SQLite."""
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import pytest
from sqlalchemy import Column, ForeignKey, Index, Integer, MetaData, String, Table, UniqueConstraint, event

from src.auth.security import auth_security_health, migrate_auth_v2
from src.persistence.database import Database, LEGACY_MIGRATION_CHECKSUM, StoreError, utc_now
from src.persistence.models import Base, SchemaMigration
from src.persistence.schema import model_checksum, schema_differences


def metadata(reverse=False, *, length=20, nullable=False, unique=True, index=True, foreign=True):
    result = MetaData()
    parent = Table('parent', result, Column('id', Integer, primary_key=True))
    cols = [Column('id', Integer, primary_key=True), Column('value', String(length), nullable=nullable),
            Column('parent_id', Integer, ForeignKey(parent.c.id)) if foreign else Column('parent_id', Integer)]
    table = Table('sample', result, *(list(reversed(cols)) if reverse else cols))
    if unique: table.append_constraint(UniqueConstraint('value', name='uq_sample_value'))
    if index: Index('ix_sample_parent', table.c.parent_id)
    return result


def test_metadata_digest_is_stable_across_declaration_order():
    assert model_checksum(metadata()) == model_checksum(metadata(reverse=True))


@pytest.mark.parametrize('change', [dict(length=21), dict(nullable=True), dict(unique=False), dict(index=False), dict(foreign=False)])
def test_column_type_nullability_constraints_and_index_each_change_digest(change):
    assert model_checksum(metadata()) != model_checksum(metadata(**change))


@pytest.mark.parametrize('change,kind', [(dict(length=21), 'type'), (dict(nullable=True), 'nullable'),
                                      (dict(unique=False), 'unique_constraints'), (dict(index=False), 'index'),
                                      (dict(foreign=False), 'foreign_keys')])
def test_reflection_detects_real_schema_drift_even_with_no_missing_columns(change, kind):
    db = Database.for_sqlite_fixture(':memory:')
    try:
        metadata(**change).create_all(db.engine)
        differences = schema_differences(db.engine, metadata())
        assert any(item['kind'] == kind for item in differences)
    finally:
        db.dispose()


def legacy_database():
    db = Database.for_sqlite_fixture(':memory:')
    Base.metadata.create_all(db.engine)
    with db.session() as session:
        session.add(SchemaMigration(version=1, checksum=LEGACY_MIGRATION_CHECKSUM, applied_at_utc=utc_now()))
    return db


def test_old_constant_marker_returns_actionable_upgrade_guidance_without_any_ddl():
    db = legacy_database()
    statements = []
    event.listen(db.engine, 'before_cursor_execute', lambda _c, _cu, sql, *_a: statements.append(sql))
    try:
        with pytest.raises(StoreError) as caught: db.migrate()
        assert caught.value.code == 'legacy_schema_upgrade_required'
        assert 'scripts/migrate_w15_schema.py --plan' in caught.value.message
        assert db.health()['status'] == 'migration_required'
        assert not any(sql.lstrip().upper().startswith(('CREATE', 'ALTER', 'DROP', 'INSERT', 'UPDATE')) for sql in statements)
        with db.session() as session: assert session.get(SchemaMigration, 3) is None
    finally:
        db.dispose()


def test_explicit_upgrade_preserves_old_marker_is_idempotent_and_auth_v2_still_works():
    db = legacy_database()
    try:
        before = db.legacy_upgrade_plan()
        assert before['requires_apply'] is True and before['ddl'] == []
        assert db.upgrade_legacy_schema()['applied'] is True
        assert db.upgrade_legacy_schema()['applied'] is False
        with db.session() as session:
            assert session.get(SchemaMigration, 1).checksum == LEGACY_MIGRATION_CHECKSUM
            assert session.get(SchemaMigration, 3).checksum == model_checksum(Base.metadata)
        assert db.migrate()['schema_version'] == 3
        migrate_auth_v2(db)
        assert auth_security_health(db)['status'] == 'ready'
        assert db.health()['status'] == 'ready'
    finally:
        db.dispose()


def test_changed_model_is_rejected_without_changing_existing_tables():
    db = Database.for_sqlite_fixture(':memory:')
    try:
        db.migrate()
        old = db._MIGRATION_CHECKSUM
        with patch.object(Base.metadata.tables['users'].c.email, 'type', String(253)):
            assert db._MIGRATION_CHECKSUM != old
            with pytest.raises(StoreError) as caught: db.migrate()
            assert caught.value.code == 'migration_checksum'
        assert db.health()['status'] == 'ready'
    finally:
        db.dispose()


def test_same_fingerprint_marker_does_not_hide_wrong_physical_column_type():
    db = Database.for_sqlite_fixture(':memory:')
    wrong = MetaData()
    for table in Base.metadata.sorted_tables: table.to_metadata(wrong)
    wrong.tables['users'].c.email.type = String(253)
    try:
        wrong.create_all(db.engine)
        with db.session() as session:
            session.add(SchemaMigration(version=1, checksum=model_checksum(Base.metadata), applied_at_utc=utc_now()))
        with pytest.raises(StoreError) as caught: db.migrate()
        assert caught.value.code == 'migration_required' and 'type' in caught.value.message
    finally:
        db.dispose()


def test_unknown_legacy_source_is_never_restamped():
    db = legacy_database()
    try:
        with db.session() as session: session.get(SchemaMigration, 1).checksum = 'unknown-fixture-source'
        with pytest.raises(StoreError) as caught: db.upgrade_legacy_schema()
        assert caught.value.code == 'unsupported_schema_version'
        with db.session() as session:
            assert session.get(SchemaMigration, 1).checksum == 'unknown-fixture-source'
            assert session.get(SchemaMigration, 3) is None
    finally:
        db.dispose()


def test_cli_legacy_example_runs_without_loading_production_configuration():
    result = subprocess.run([sys.executable, '-B', 'scripts/migrate_w15_schema.py', '--fixture-demo'],
                            capture_output=True, text=True, encoding='utf-8', timeout=30)
    assert result.returncode == 0, result.stderr
    assert '"original_version_1_preserved": true' in result.stdout
    assert 'sqlite_in_memory_not_production' in result.stdout
