"""容器启动入口：先建库建表，再起服务。

`src.api.app` 自己不做迁移（`Database.migrate()` 只有验收脚本调），
所以容器里必须有人先跑一次；否则 `docker compose up` 起来是个
`migration_required` 的空壳，登录和个人库全挂。

幂等：`CREATE DATABASE IF NOT EXISTS` + `create_all` + 版本行已存在就跳过，
重复启动不会动数据。没有配置数据库时直接跳过，让服务以匿名模式起来。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.runtime import configure_runtime

configure_runtime()


def prepare_database() -> None:
    from src.persistence.database import Database, StoreError

    try:
        database = Database.from_environment()
    except StoreError as error:
        print(f"[container] 数据库配置有误，跳过迁移：{error.message}", flush=True)
        return
    if database.health().get("status") == "unconfigured":
        print("[container] 未配置数据库，以匿名审查模式启动。", flush=True)
        return
    try:
        created = database.create_database()
        migrated = database.migrate()
        print(f"[container] {created['statement']}", flush=True)
        print(f"[container] 业务结构 schema_version={migrated['schema_version']} "
              f"applied={migrated['applied']} tables={migrated['table_count']}", flush=True)
    except StoreError as error:
        print(f"[container] 业务结构初始化失败（{error.code}）：{error.message}", flush=True)
        print("[container] 服务仍会启动，但登录/个人库/提醒不可用。", flush=True)
        database.dispose()
        return
    # 认证 v2 是第二套迁移（schema_migrations version=2，auth_* 三张表），
    # 不跑它登录链路会停在 migration_required。
    from src.auth.security import auth_security_health, migrate_auth_v2

    try:
        if auth_security_health(database).get("status") != "ready":
            auth = migrate_auth_v2(database)
            print(f"[container] 认证结构 schema_version={auth['schema_version']} "
                  f"applied={auth['applied']} created={auth['created_tables']}", flush=True)
    except StoreError as error:
        print(f"[container] 认证结构迁移失败（{error.code}）：{error.message}", flush=True)
    health = database.health()
    print(f"[container] database.health={health.get('status')} "
          f"auth={auth_security_health(database).get('status')}", flush=True)
    database.dispose()


def main() -> None:
    prepare_database()
    from src.api.app import main as serve

    serve()


if __name__ == "__main__":
    main()
