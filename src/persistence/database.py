"""Lazy local MySQL access with safe errors and forward-only initialization."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import logging
import json
import os
from pathlib import Path
import re
import threading

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateTable

from src.runtime import ROOT
from .models import Base, SchemaMigration
from .review_workflow import ReviewWorkflowBase, WORKFLOW_CHECKSUM, WORKFLOW_VERSION
from .schema import model_checksum, schema_differences

logger = logging.getLogger(__name__)


class StoreError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code, self.code, self.message = status_code, code, message


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _local_or_container_host(host) -> bool:
    """本机回环地址，或单标签服务名（如 mysql、db）。

    带点的域名一律拒绝，避免把凭据发给外部主机。
    """
    if not isinstance(host, str) or not host:
        return False
    if host in {"127.0.0.1", "localhost"}:
        return True
    return re.fullmatch(r"[a-z][a-z0-9-]{0,30}", host) is not None


LEGACY_MIGRATION_CHECKSUM = hashlib.sha256(b"contract-review-w4-initial-schema-v1").hexdigest()
METADATA_VERSION = 3  # Version 2 belongs to the independent authentication migration.


class _ModelChecksum:
    def __get__(self, instance, owner):
        return model_checksum(Base.metadata)


class Database:
    """Production accepts only this project's local MySQL database."""
    _MIGRATION_CHECKSUM = _ModelChecksum()

    def __init__(self, url=None, *, fixture: bool = False):
        self._url = make_url(url) if url else None
        self.fixture = fixture
        self._engine = None
        self.write_lock = threading.RLock()
        self._isolated_database_name = None
        self._owns_isolated_database = False
        if self._url is not None and not fixture:
            if (self._url.drivername != "mysql+pymysql" or self._url.database != "contract_review"
                    or not _local_or_container_host(self._url.host)):
                raise StoreError(503, "database_configuration", "数据库只允许本机或容器内服务名的 mysql+pymysql 的 contract_review 库。")

    @classmethod
    def from_environment(cls):
        raw = os.environ.get("CONTRACT_REVIEW_DATABASE_URL")
        try:
            if raw:
                return cls(raw)
            prefix = "CONTRACT_REVIEW_DB_"
            fields = ("HOST", "PORT", "USER", "NAME", "PASSWORD")
            if not any(prefix + field in os.environ for field in fields):
                return cls()
            if prefix + "PASSWORD" not in os.environ:
                raise StoreError(503, "database_configuration", "分段数据库配置缺少 CONTRACT_REVIEW_DB_PASSWORD；空密码也须显式设置。")
            # URL.create accepts the raw password and safely handles reserved chars.
            return cls(URL.create("mysql+pymysql",
                username=os.environ.get(prefix + "USER", "root"),
                password=os.environ[prefix + "PASSWORD"],
                host=os.environ.get(prefix + "HOST", "127.0.0.1"),
                port=int(os.environ.get(prefix + "PORT", "3306")),
                database=os.environ.get(prefix + "NAME", "contract_review")))
        except StoreError:
            raise
        except Exception:
            raise StoreError(503, "database_configuration", "数据库连接配置格式无效；请检查专用环境变量。") from None

    @classmethod
    def for_mysql_isolated(cls, url):
        """Explicit e2e injection only; ordinary environment configuration stays main-only."""
        candidate = make_url(url)
        if (candidate.drivername != "mysql+pymysql" or candidate.host not in {"127.0.0.1", "localhost"}
                or not re.fullmatch(r"contract_review_e2e_[a-f0-9]{16,32}", candidate.database or "")):
            raise StoreError(503, "isolated_database_required", "MySQL验收只允许本机独占的 contract_review_e2e_ 随机隔离库。")
        database = cls()
        database._url = candidate
        database._isolated_database_name = candidate.database
        return database

    def _isolated_name(self):
        name = self._isolated_database_name
        if (not name or self._url is None or self._url.database != name
                or self._url.host not in {"127.0.0.1", "localhost"}
                or self._url.drivername != "mysql+pymysql"
                or not re.fullmatch(r"contract_review_e2e_[a-f0-9]{16,32}", name)):
            raise StoreError(503, "isolated_database_required", "拒绝对主库或未证明归属的数据库执行隔离库清理。")
        return name

    @classmethod
    def for_sqlite_fixture(cls, path):
        if str(path) == ":memory:":
            return cls("sqlite+pysqlite:///:memory:", fixture=True)
        resolved = Path(path).resolve()
        if not resolved.is_relative_to(ROOT / ".runtime"):
            raise ValueError("SQLite 隔离测试夹具必须位于项目 .runtime。")
        resolved.parent.mkdir(parents=True, exist_ok=True)
        return cls("sqlite+pysqlite:///" + resolved.as_posix(), fixture=True)

    @property
    def engine(self):
        if self._url is None:
            raise StoreError(503, "database_unconfigured", "未配置项目数据库；匿名离线审查仍可使用。")
        if self._engine is None:
            options = {"echo": False, "pool_pre_ping": True}
            if self.fixture:
                options.update(connect_args={"check_same_thread": False})
                if self._url.database == ":memory:":
                    options["poolclass"] = StaticPool
            else:
                options.update(pool_recycle=1800,
                               connect_args={"connect_timeout": 2, "read_timeout": 3, "write_timeout": 3,
                                             "charset": "utf8mb4"})
            self._engine = create_engine(self._url, **options)
        return self._engine

    def create_database(self) -> dict:
        if self.fixture:
            return {"database": "explicit_sqlite_test_fixture", "created_or_existing": True}
        if self._url is None:
            raise StoreError(503, "database_unconfigured", "请配置专用数据库环境变量。")
        isolated = self._isolated_database_name is not None
        target = self._isolated_name() if isolated else "contract_review"
        statement = (f"CREATE DATABASE `{target}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci" if isolated else
                     "CREATE DATABASE IF NOT EXISTS contract_review CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci")
        server = create_engine(self._url._replace(database=None), echo=False,
                               connect_args={"connect_timeout": 2, "read_timeout": 3, "write_timeout": 3})
        try:
            with server.connect() as connection:
                connection.execute(text(statement))
                if isolated:
                    # No IF NOT EXISTS: an existing database is never adopted for deletion.
                    self._owns_isolated_database = True
                connection.commit()
        except SQLAlchemyError:
            raise StoreError(503, "database_unavailable", "无法初始化指定数据库；未认领任何既有隔离库，请核对本机MySQL与专用凭据。") from None
        finally:
            server.dispose()
        return {"database": target, "created_or_existing": True, "statement": statement, "isolated": isolated}

    def drop_owned_isolated_database(self) -> dict:
        target = self._isolated_name()
        if not self._owns_isolated_database:
            raise StoreError(503, "isolated_database_not_owned", "未由本实例成功新建的数据库不得清理。")
        self.dispose()
        server = create_engine(self._url._replace(database=None), echo=False,
                               connect_args={"connect_timeout": 2, "read_timeout": 3, "write_timeout": 3})
        try:
            with server.connect() as connection:
                connection.execute(text(f"DROP DATABASE `{target}`"))
                connection.commit()
                exists = connection.execute(text("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=:name"),
                                            {"name": target}).first() is not None
            if not exists:
                self._owns_isolated_database = False
            return {"database": target, "dropped": True, "verified_absent": not exists}
        except SQLAlchemyError:
            raise StoreError(503, "isolated_cleanup_failed", "隔离库清理未能确认，请按记录的隔离库名人工核对；禁止改删主库。") from None
        finally:
            server.dispose()

    @contextmanager
    def session(self):
        try:
            with Session(self.engine, expire_on_commit=False) as session:
                with session.begin():
                    yield session
        except StoreError:
            raise
        except SQLAlchemyError as error:
            # Keep the driver cause (e.g. MySQL 1038), without SQL parameters,
            # connection userinfo, or credentials in operator logs.
            original = getattr(error, "orig", None) or error
            message = str(original)
            secrets = [self._url.password if self._url else None]
            secrets.extend(value for key, value in os.environ.items()
                           if any(part in key.upper() for part in ("PASSWORD", "API_KEY", "JWT_SECRET", "TOKEN")))
            for secret in sorted({str(value) for value in secrets if value}, key=len, reverse=True):
                message = message.replace(secret, "[REDACTED]")
            message = re.sub(r"([a-zA-Z][a-zA-Z0-9+.-]*://)[^\s/@]+(?::[^\s/@]*)?@", r"\1[REDACTED]@", message)
            logger.error("Database operation failed (%s): %s", type(original).__name__, message)
            if isinstance(error, OperationalError) and getattr(original, "args", ())[:1] in ((1205,), (1213,)):
                raise StoreError(503, "database_write_conflict", "数据库写入遇到并发冲突，请重试。") from None
            raise StoreError(503, "database_unavailable", "项目数据库暂不可用；匿名离线审查仍可使用。") from None

    def _schema_state(self, session) -> dict:
        initial = session.get(SchemaMigration, 1)
        recorded = session.get(SchemaMigration, METADATA_VERSION)
        checksum = self._MIGRATION_CHECKSUM
        if initial is None:
            raise StoreError(503, "migration_required", "尚未初始化业务结构；请运行 scripts/prepare_database.py。")
        if recorded is not None:
            if recorded.checksum != checksum or initial.checksum not in {LEGACY_MIGRATION_CHECKSUM, checksum}:
                raise StoreError(503, "migration_checksum", "模型元数据与迁移标记不符；须备份并编写显式升级脚本，未重置数据库。")
        elif initial.checksum == LEGACY_MIGRATION_CHECKSUM:
            raise StoreError(503, "legacy_schema_upgrade_required",
                "已识别旧版常量迁移标记；请先备份，再运行 .venv/Scripts/python.exe -B scripts/migrate_w15_schema.py --plan；经授权后使用 --apply-authorized。未修改既有数据库。")
        elif initial.checksum != checksum:
            raise StoreError(503, "migration_checksum", "模型元数据校验变化；须核对结构并执行显式升级脚本，不能只改 checksum。")
        return {"schema_version": METADATA_VERSION if recorded else 1, "model_checksum": checksum}

    def business_schema_state(self) -> dict:
        with self.session() as session:
            return self._schema_state(session)

    def validate_business_schema(self) -> None:
        differences = schema_differences(self.engine, Base.metadata)
        if differences:
            raise StoreError(503, "migration_required", "现有表结构与模型不符；需显式升级，未覆盖或删除表："
                             + json.dumps(differences[:3], ensure_ascii=False, sort_keys=True))

    def legacy_upgrade_plan(self) -> dict:
        self.validate_business_schema()
        with self.session() as session:
            initial = session.get(SchemaMigration, 1)
            recorded = session.get(SchemaMigration, METADATA_VERSION)
            checksum = self._MIGRATION_CHECKSUM
            if initial is None or initial.checksum not in {LEGACY_MIGRATION_CHECKSUM, checksum}:
                raise StoreError(503, "unsupported_schema_version", "未识别的业务迁移来源；拒绝自动改写版本标记。")
            if recorded is not None and recorded.checksum != checksum:
                raise StoreError(503, "migration_checksum", "已有版本3与当前模型不符；本脚本不能覆盖它，须提供后续显式迁移。")
            needed = recorded is None and initial.checksum == LEGACY_MIGRATION_CHECKSUM
            return {"database": self._url.database, "model_checksum": checksum,
                    "from_checksum": initial.checksum, "schema_version": METADATA_VERSION if needed or recorded else 1,
                    "requires_apply": needed, "original_version_1_preserved": True, "ddl": [],
                    "sql": ("INSERT INTO schema_migrations (version, checksum, applied_at_utc) "
                            "VALUES (3, :model_checksum, :applied_at_utc); -- after exact structure verification") if needed else None}

    def upgrade_legacy_schema(self) -> dict:
        with self.write_lock:
            plan = self.legacy_upgrade_plan()
            if plan["requires_apply"]:
                with self.session() as session:
                    session.add(SchemaMigration(version=METADATA_VERSION, checksum=plan["model_checksum"], applied_at_utc=utc_now()))
            return {**plan, "applied": plan["requires_apply"], "destructive": False}

    @staticmethod
    def review_workflow_ready(session, *, current=False) -> bool:
        marker = session.get(SchemaMigration, WORKFLOW_VERSION, with_for_update=current)
        if marker and marker.checksum != WORKFLOW_CHECKSUM:
            raise StoreError(503, "review_workflow_checksum", "审查工作流迁移校验不符，请核对表结构。")
        return marker is not None

    def _migrate_review_workflow(self) -> dict:
        with self.session() as session:
            already_recorded = self.review_workflow_ready(session)
        metadata = ReviewWorkflowBase.metadata
        differences = schema_differences(self.engine, metadata)
        if differences and (already_recorded or any(row["kind"] != "missing_table" for row in differences)):
            raise StoreError(503, "review_workflow_migration_required",
                             "审查工作流表结构需核对，未改写既有表：" + json.dumps(differences[:3], ensure_ascii=False))
        if differences:
            missing = {row["table"] for row in differences}
            with self.engine.begin() as connection:
                for table in metadata.sorted_tables:
                    if table.name in missing:
                        connection.execute(CreateTable(table, if_not_exists=True))
            if schema_differences(self.engine, metadata):
                raise StoreError(503, "review_workflow_migration_required", "新建的审查工作流表未通过结构核验。")
        applied = False
        if not already_recorded:
            with self.session() as session:
                try:
                    with session.begin_nested():
                        session.add(SchemaMigration(version=WORKFLOW_VERSION, checksum=WORKFLOW_CHECKSUM,
                                                    applied_at_utc=utc_now()))
                        session.flush()
                        applied = True
                except IntegrityError:
                    # A second initializer may have recorded this verified schema.
                    if not self.review_workflow_ready(session, current=True):
                        raise
        return {"schema_version": WORKFLOW_VERSION, "applied": applied}

    def migrate(self) -> dict:
        with self.write_lock:
            try:
                names = set(inspect(self.engine).get_table_names())
                fresh = not (set(Base.metadata.tables) & names)
                if fresh:
                    if any(name.startswith("auth_") for name in names) or names.intersection(ReviewWorkflowBase.metadata.tables):
                        raise StoreError(503, "migration_required", "发现缺少业务主表的扩展结构，拒绝自动重建。")
                    Base.metadata.create_all(self.engine)
                    self.validate_business_schema()
                    with self.session() as session:
                        session.add(SchemaMigration(version=1, checksum=self._MIGRATION_CHECKSUM, applied_at_utc=utc_now()))
                else:
                    # Read the marker before any DDL; existing schemas are never patched by create_all.
                    self.business_schema_state()
                    self.validate_business_schema()
                workflow = self._migrate_review_workflow()
                return {**self.business_schema_state(), "applied": fresh, "review_workflow": workflow,
                        "table_count": len(Base.metadata.tables), "destructive": False}
            except StoreError:
                raise
            except SQLAlchemyError:
                raise StoreError(503, "database_unavailable", "项目表初始化失败；请检查 MySQL 连接。") from None

    def health(self) -> dict:
        if self._url is None:
            return {"status": "unconfigured", "configured": False,
                    "message": "未配置项目数据库；匿名离线审查仍可使用。"}
        try:
            with self.session() as session:
                session.execute(text("SELECT 1"))
                state = self._schema_state(session)
            return {"status": "ready", "configured": True, **state,
                    "message": "项目数据库已就绪。", "backend": "sqlite_fixture" if self.fixture else "mysql"}
        except StoreError as error:
            status = "migration_required" if error.code in {"migration_required", "legacy_schema_upgrade_required", "migration_checksum"} else "unavailable"
            return {"status": status, "configured": True, "error_code": error.code, "message": error.message}

    def dispose(self):
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None
