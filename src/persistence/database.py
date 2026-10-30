"""Lazy local MySQL access with safe errors and forward-only initialization."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import logging
import os
from pathlib import Path
import re
import threading

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from src.runtime import ROOT
from .models import Base, SchemaMigration

logger = logging.getLogger(__name__)


class StoreError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code, self.code, self.message = status_code, code, message


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _local_or_container_host(host) -> bool:
    """本机回环地址，或 docker compose 里的单标签服务名（如 mysql、db）。

    带点的域名一律拒绝，避免把凭据发给外部主机。
    """
    if not isinstance(host, str) or not host:
        return False
    if host in {"127.0.0.1", "localhost"}:
        return True
    return re.fullmatch(r"[a-z][a-z0-9-]{0,30}", host) is not None


class Database:
    """Production accepts only this project's local MySQL database."""
    _MIGRATION_CHECKSUM = hashlib.sha256(b"contract-review-w4-initial-schema-v1").hexdigest()

    def __init__(self, url=None, *, fixture: bool = False):
        self._url = make_url(url) if url else None
        self.fixture = fixture
        self._engine = None
        self.write_lock = threading.RLock()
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
        server = create_engine(self._url._replace(database=None), echo=False,
                               connect_args={"connect_timeout": 2, "read_timeout": 3, "write_timeout": 3})
        try:
            with server.connect() as connection:
                connection.execute(text("CREATE DATABASE IF NOT EXISTS contract_review CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"))
                connection.commit()
        except SQLAlchemyError:
            raise StoreError(503, "database_unavailable", "无法初始化项目数据库；请检查 MySQL 服务及专用凭据。") from None
        finally:
            server.dispose()
        return {"database": "contract_review", "created_or_existing": True,
                "statement": "CREATE DATABASE IF NOT EXISTS contract_review CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"}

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
            raise StoreError(503, "database_unavailable", "项目数据库暂不可用；匿名离线审查仍可使用。") from None

    def migrate(self) -> dict:
        with self.write_lock:
            try:
                Base.metadata.create_all(self.engine)
                actual = inspect(self.engine)
                for table in Base.metadata.sorted_tables:
                    present = {c["name"] for c in actual.get_columns(table.name)}
                    if not set(table.columns.keys()).issubset(present):
                        raise StoreError(503, "migration_required", "现有表结构与项目迁移不符；未覆盖或删除任何表。")
                with self.session() as session:
                    old = session.get(SchemaMigration, 1)
                    if old and old.checksum != self._MIGRATION_CHECKSUM:
                        raise StoreError(503, "migration_checksum", "迁移校验不一致；未重置已有数据库。")
                    if not old:
                        session.add(SchemaMigration(version=1, checksum=self._MIGRATION_CHECKSUM,
                                                    applied_at_utc=utc_now()))
                return {"schema_version": 1, "applied": not bool(old),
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
                version = session.get(SchemaMigration, 1)
            if version is None:
                return {"status": "migration_required", "configured": True, "message": "数据库可达，尚未执行项目迁移。"}
            return {"status": "ready", "configured": True, "schema_version": version.version,
                    "message": "项目数据库已就绪。", "backend": "sqlite_fixture" if self.fixture else "mysql"}
        except StoreError:
            return {"status": "unavailable", "configured": True,
                    "message": "项目数据库不可用；请检查服务、专用凭据及迁移。匿名离线审查仍可使用。"}

    def dispose(self):
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None
