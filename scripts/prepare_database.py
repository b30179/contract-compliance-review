"""启动前的数据库准备：建库、业务结构迁移、认证结构迁移。

`src.api.app` 自己不做迁移（`Database.migrate()` 只有验收脚本调），
所以本机直接部署时必须有人先跑一次；否则起来是个 `migration_required`
的空壳，登录和个人库全挂。`start.bat` 在启动服务前会调用本脚本。

幂等：`CREATE DATABASE IF NOT EXISTS` + `create_all` + 版本行已存在就跳过，
重复启动不会动数据。没有配置数据库时直接跳过，让服务以匿名模式起来。
"""

from __future__ import annotations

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
        print(f"[db] 数据库配置有误，跳过迁移：{error.message}", flush=True)
        return
    if database.health().get("status") == "unconfigured":
        print("[db] 未配置数据库，以匿名审查模式启动。", flush=True)
        return
    try:
        created = database.create_database()
        migrated = database.migrate()
        print(f"[db] {created['statement']}", flush=True)
        print(f"[db] 业务结构 schema_version={migrated['schema_version']} "
              f"applied={migrated['applied']} tables={migrated['table_count']}", flush=True)
        workflow = migrated["review_workflow"]
        print(f"[db] 审查工作流 schema_version={workflow['schema_version']} applied={workflow['applied']}", flush=True)
    except StoreError as error:
        print(f"[db] 业务结构初始化失败（{error.code}）：{error.message}", flush=True)
        print("[db] 服务仍会启动，但登录/个人库/提醒不可用。", flush=True)
        database.dispose()
        return
    # 认证 v2 是第二套迁移（schema_migrations version=2，auth_* 三张表），
    # 不跑它登录链路会停在 migration_required。
    from src.auth.security import auth_security_health, migrate_auth_v2

    try:
        if auth_security_health(database).get("status") != "ready":
            auth = migrate_auth_v2(database)
            print(f"[db] 认证结构 schema_version={auth['schema_version']} "
                  f"applied={auth['applied']} created={auth['created_tables']}", flush=True)
    except StoreError as error:
        print(f"[db] 认证结构迁移失败（{error.code}）：{error.message}", flush=True)
    health = database.health()
    print(f"[db] database.health={health.get('status')} "
          f"auth={auth_security_health(database).get('status')}", flush=True)
    database.dispose()


def main() -> None:
    prepare_database()


if __name__ == "__main__":
    main()
