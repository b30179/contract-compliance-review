"""Explicit, additive authentication migration; never runs during app startup."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib

from sqlalchemy import Integer, String, inspect
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.schema import CreateIndex, CreateTable

from src.persistence.database import Database, StoreError
from src.persistence.models import SchemaMigration
from .models import SecurityBase


AUTH_VERSION = 2
AUTH_CHECKSUM = hashlib.sha256(b"contract-review-auth-security-v2-three-tables-20261029").hexdigest()
AUTH_TABLES = tuple(table.name for table in SecurityBase.metadata.sorted_tables)


def _validate_tables(database, *, allow_missing=False):
    actual = inspect(database.engine)
    names = set(actual.get_table_names())
    if not allow_missing and not set(AUTH_TABLES).issubset(names):
        raise StoreError(503, "auth_migration_required", "认证安全表尚未就绪；须经授权显式执行认证 v2 迁移。")
    for table in SecurityBase.metadata.sorted_tables:
        if table.name not in names:
            continue
        columns = {column["name"]: column for column in actual.get_columns(table.name)}
        if not set(table.columns.keys()).issubset(columns):
            raise StoreError(503, "auth_schema_mismatch", "认证安全表字段不符；未覆盖或删除任何表。")
        expected = [column.name for column in table.primary_key.columns]
        if actual.get_pk_constraint(table.name).get("constrained_columns") != expected:
            raise StoreError(503, "auth_schema_mismatch", "认证安全表主键不符；未覆盖或删除任何表。")
        for column in table.columns:
            found = columns[column.name]
            if found.get("nullable") != column.nullable:
                raise StoreError(503, "auth_schema_mismatch", "认证安全表空值约束不符。")
            kind = found["type"]
            if ((isinstance(column.type, String) and
                 (not isinstance(kind, String) or kind.length != column.type.length))
                    or (isinstance(column.type, Integer) and not isinstance(kind, Integer))):
                raise StoreError(503, "auth_schema_mismatch", "认证安全表列类型不符。")
        foreign = {(tuple(item["constrained_columns"]), item["referred_table"], tuple(item["referred_columns"]))
                   for item in actual.get_foreign_keys(table.name)}
        for constraint in table.foreign_key_constraints:
            expected_fk = (tuple(item.parent.name for item in constraint.elements),
                           constraint.elements[0].column.table.name,
                           tuple(item.column.name for item in constraint.elements))
            if expected_fk not in foreign:
                raise StoreError(503, "auth_schema_mismatch", "认证安全表外键不符。")
        indexes = {item["name"]: tuple(item["column_names"]) for item in actual.get_indexes(table.name)}
        if any(indexes.get(index.name) != tuple(column.name for column in index.columns) for index in table.indexes):
            raise StoreError(503, "auth_schema_mismatch", "认证安全表索引不符。")


def auth_security_health(database: Database) -> dict:
    if database._url is None:
        return {"status": "migration_required", "enabled": False, "schema_version": None,
                "message": "未配置项目数据库，认证 v2 未启用。"}
    try:
        with database.session() as session:
            record = session.get(SchemaMigration, AUTH_VERSION)
        if record is None:
            if set(AUTH_TABLES) & set(inspect(database.engine).get_table_names()):
                raise StoreError(503, "auth_migration_integrity", "认证表已存在但迁移记录缺失；拒绝降级为旧登录策略。")
            return {"status": "migration_required", "enabled": False, "schema_version": None,
                    "message": "认证 v2 尚未迁移；保留既有短会话，验证、重置与刷新暂不可用。"}
        if record.checksum != AUTH_CHECKSUM:
            raise StoreError(503, "auth_migration_checksum", "认证迁移校验不符，认证安全功能未启用。")
        _validate_tables(database)
        return {"status": "ready", "enabled": True, "schema_version": AUTH_VERSION,
                "message": "认证 v2 已就绪；旧无会话标识的登录凭据需重新登录。"}
    except StoreError as error:
        return {"status": "unavailable", "enabled": False, "schema_version": None,
                "message": error.message}
    except Exception:
        return {"status": "unavailable", "enabled": False, "schema_version": None,
                "message": "无法核验认证安全结构，拒绝降级登录策略。"}


def auth_v2_sql(database: Database | None = None) -> list[str]:
    """Reviewable SQL only. No connection, DDL or migration is executed here."""
    dialect = database.engine.dialect if database is not None else mysql.dialect()
    statements = [str(CreateTable(table).compile(dialect=dialect)).strip() + ";"
                  for table in SecurityBase.metadata.sorted_tables]
    statements.extend(str(CreateIndex(index).compile(dialect=dialect)).strip() + ";"
                      for table in SecurityBase.metadata.sorted_tables
                      for index in sorted(table.indexes, key=lambda value: value.name))
    statements.append("INSERT INTO schema_migrations (version, checksum, applied_at_utc) "
                      f"VALUES (2, '{AUTH_CHECKSUM}', :applied_at_utc); -- only when version 2 is absent")
    return statements


def _migrate_auth_v2(database: Database) -> dict:
    """Call explicitly only after operator authorization; never drops/alters tables."""
    with database.write_lock:
        with database.session() as session:
            initial = session.get(SchemaMigration, 1)
            old = session.get(SchemaMigration, AUTH_VERSION)
        if initial is None or initial.checksum != Database._MIGRATION_CHECKSUM:
            raise StoreError(503, "business_migration_required", "须先具备原有 v1 业务结构；认证迁移不创建业务表。")
        if old is not None and old.checksum != AUTH_CHECKSUM:
            raise StoreError(503, "auth_migration_checksum", "认证迁移校验不符，未执行 DDL。")
        before = set(inspect(database.engine).get_table_names())
        # Existing incomplete tables are not repaired implicitly with ALTER.
        # Validate every existing auth table before creating any missing table.
        _validate_tables(database, allow_missing=True)
        SecurityBase.metadata.create_all(database.engine, tables=list(SecurityBase.metadata.sorted_tables), checkfirst=True)
        _validate_tables(database)
        with database.session() as session:
            record = session.get(SchemaMigration, AUTH_VERSION)
            if record is None:
                session.add(SchemaMigration(version=AUTH_VERSION, checksum=AUTH_CHECKSUM,
                    applied_at_utc=datetime.now(timezone.utc).isoformat()))
        return {"schema_version": AUTH_VERSION, "applied": old is None,
                "created_tables": sorted(set(AUTH_TABLES) - before), "destructive": False,
                "business_schema_unchanged": True}


def migrate_auth_v2(database: Database) -> dict:
    """Explicit authorized DDL only; database diagnostics never expose credentials."""
    try:
        return _migrate_auth_v2(database)
    except StoreError:
        raise
    except SQLAlchemyError:
        raise StoreError(503, "auth_migration_failed", "认证迁移未完成；未删除表，须核对结构后再显式重试。") from None
