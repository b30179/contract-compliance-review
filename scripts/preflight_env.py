"""默认提示启动配置。--check 额外只读探测 MySQL 和账户结构。"""
from __future__ import annotations

import argparse
from importlib.machinery import PathFinder
from importlib.metadata import PackageNotFoundError
from importlib.util import find_spec
import json
import logging
import os
from pathlib import Path
import subprocess
import sys

DB_FIELDS = ("CONTRACT_REVIEW_DB_HOST", "CONTRACT_REVIEW_DB_PORT",
             "CONTRACT_REVIEW_DB_USER", "CONTRACT_REVIEW_DB_NAME",
             "CONTRACT_REVIEW_DB_PASSWORD")
ROOT = Path(__file__).resolve().parents[1]


def verify_numbers() -> bool:
    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from scripts.ci_local import evaluate_numbers
    try:
        process = subprocess.run(
            [sys.executable, "-B", (root / "scripts/w13_verify_numbers.py").as_posix(), "--format", "json"],
            cwd=root, capture_output=True, text=True, encoding="utf-8", timeout=30,
        )
        payload = json.loads(process.stdout)
        result = evaluate_numbers(payload, process.returncode)
    except (OSError, ValueError, TypeError, AttributeError, subprocess.TimeoutExpired) as error:
        print("[数字守门] 核对未完成，拒绝启动（" + type(error).__name__ + "）。", flush=True)
        return False
    if result["status"] == "PASS":
        print("[数字守门] 43 项：41 MATCH / 0 MISMATCH / 2 WITHDRAWN。", flush=True)
        return True
    print("[数字守门] 核对不通过，拒绝启动；期望 43 项 / 41 MATCH / 0 MISMATCH / 2 WITHDRAWN。", flush=True)
    print(json.dumps({"checker_exit_code": process.returncode,
                      **{key: result.get(key) for key in ("total", "matches", "mismatches", "withdrawn_count")}},
                     ensure_ascii=False), flush=True)
    for row in result.get("differences", []):
        print(json.dumps({key: row.get(key) for key in ("id", "claim", "evidence_value", "status", "reason")},
                         ensure_ascii=False), flush=True)
    return False


def database_state() -> tuple[str, str]:
    url = os.environ.get("CONTRACT_REVIEW_DATABASE_URL", "").strip()
    if url:
        return "ok", "CONTRACT_REVIEW_DATABASE_URL"
    if any(os.environ.get(field) is not None for field in DB_FIELDS):
        if os.environ.get("CONTRACT_REVIEW_DB_PASSWORD") is None:
            return ("broken",
                    "已设置 CONTRACT_REVIEW_DB_* 但缺少 CONTRACT_REVIEW_DB_PASSWORD。"
                    "cmd 无法把变量设成空字符串，所以密码真的是空的时候，"
                    "请改用 CONTRACT_REVIEW_DATABASE_URL=mysql+pymysql://root:@127.0.0.1:3306/contract_review")
        return "ok", "CONTRACT_REVIEW_DB_*"
    return "none", ""


def jwt_state() -> tuple[str, int]:
    secret = os.environ.get("CONTRACT_REVIEW_JWT_SECRET")
    if not secret:
        return "missing", 0
    size = len(secret.encode("utf-8"))
    return ("ok" if size >= 32 else "short"), size


def probe_database() -> bool:
    from sqlalchemy import inspect
    from src.auth.security import auth_security_health
    from src.persistence.database import Database
    from src.persistence.models import Base

    database = Database.from_environment()
    try:
        health = database.health()
        if health["status"] != "ready":
            print("[自检] MySQL：" + health["message"], flush=True)
            return False
        missing = set(Base.metadata.tables) - set(inspect(database.engine).get_table_names())
        if missing:
            print("[自检] MySQL 缺少业务表：" + "、".join(sorted(missing)), flush=True)
        else:
            print(f"[自检] MySQL 已连通，业务表 {len(Base.metadata.tables)} 张齐全。", flush=True)
        auth = auth_security_health(database)
        print("[自检] 认证：" + auth["message"], flush=True)
        return not missing and auth["enabled"]
    finally:
        database.dispose()


def check_workspace(host: str, port: str, jwt_status: str) -> int:
    try:
        from src.agents.supervisor import configured_orchestration
        plan = configured_orchestration()
        valid_address = (host.strip() in {"127.0.0.1", "localhost", "0.0.0.0", "::"}
                         and 1024 <= int(port) <= 65535)
    except (ImportError, ValueError):
        print("[自检] 请检查项目依赖、规则编排、监听地址和端口。", flush=True)
        return 1
    print(f"[自检] 当前规则编排：{plan}。", flush=True)
    database_logger = logging.getLogger("src.persistence.database")
    was_disabled = database_logger.disabled
    database_logger.disabled = True
    try:
        database_ready = probe_database()
    except Exception:
        # Do not echo driver messages or connection settings into a check log.
        print("[自检] MySQL 检查失败，请核对专用数据库配置和项目依赖。", flush=True)
        database_ready = False
    finally:
        database_logger.disabled = was_disabled
    if not valid_address:
        print("[自检] 监听地址或端口无效。", flush=True)
    return 0 if database_ready and valid_address and jwt_status == "ok" else 1


def check_runtime_files(root: Path) -> bool:
    from src.services.human_review import optional_human_review_store

    laws = root / "data/processed/laws.jsonl"
    try:
        with laws.open("rb") as source:
            law_source_present = bool(source.read(1))
    except OSError:
        law_source_present = False
    if law_source_present:
        print("[自检] 法规源可读取；法规索引需在服务启动后核验。", flush=True)
    else:
        print("[自检] 法规源 data/processed/laws.jsonl 缺失、为空或不可读；审查尚不可用。", flush=True)
    if optional_human_review_store() is None:
        print("[自检] 复核台账不可用；第十页将提示补齐评测文件。", flush=True)
    return law_source_present


def check_ocr() -> bool:
    from src.data_loader.ocr_runtime import OcrSettings, OcrUnavailable, missing_ocr_models
    from src.data_loader.ocr_tables import validate_sdk

    if os.environ.get("CONTRACT_REVIEW_OCR_ENABLED") != "1":
        print("[自检] OCR 未启用；文字层读取仍可用。", flush=True)
        return True
    try:
        settings = OcrSettings.from_environment()
        validate_sdk()
    except (OcrUnavailable, ValueError, PackageNotFoundError):
        print("[自检] 结构 OCR 的配置或 SDK 不齐，请核对模型设置和 requirements-ocr.txt。", flush=True)
        return False
    missing_models = missing_ocr_models(settings.model_root)
    missing_modules = [name for name in ("rapidocr_onnxruntime", "latex2mathml", "premailer")
                       if find_spec(name) is None and PathFinder.find_spec(name, [settings.extra_libs]) is None]
    if missing_models:
        print("[自检] 未完整预置的 OCR 模型：" + "、".join(missing_models), flush=True)
    if missing_modules:
        print("[自检] 缺少 OCR 模块：" + "、".join(missing_modules), flush=True)
    if missing_models or missing_modules:
        return False
    print("[自检] OCR SDK 和本地模型文件已找到；结构和表格是否就绪以服务状态为准。", flush=True)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="只读核对运行文件、已启用的 OCR、规则编排、监听配置、MySQL 与认证。")
    args = parser.parse_args(argv)
    if os.environ.get("CONTRACT_REVIEW_VERIFY_NUMBERS") == "1" and not verify_numbers():
        return 1
    host = os.environ.get("CONTRACT_REVIEW_HOST") or "127.0.0.1"
    port = os.environ.get("CONTRACT_REVIEW_PORT") or "17860"
    warn = False

    db_status, db_where = database_state()
    if db_status == "ok":
        print(f"[W4] 数据库配置来源：{db_where}。", flush=True)
    elif db_status == "broken":
        print(f"[W4] 数据库：配置不完整 —— {db_where}", flush=True)
        warn = True
    else:
        print("[W4] 数据库：未配置。个人库、履约提醒、统计不可用，仅匿名审查可用。", flush=True)
        print("[W4]       配置方式见 env.example 的 CONTRACT_REVIEW_DB_* 一节。", flush=True)
        warn = True

    jwt_status, jwt_size = jwt_state()
    if jwt_status == "ok":
        print(f"[W4] JWT 密钥：已配置（{jwt_size} 字节）", flush=True)
    elif jwt_status == "missing":
        print("[W4] JWT 密钥：未配置 CONTRACT_REVIEW_JWT_SECRET。", flush=True)
        print("[W4]       注册/登录需要签发令牌，会返回 503 authentication_unconfigured；未登录的匿名作用域（健康检查、匿名审查）不校验 JWT，照常可用。", flush=True)
        print("[W4]       生成：.venv\\Scripts\\python.exe -c \"import secrets;print(secrets.token_urlsafe(48))\"", flush=True)
        warn = True
    else:
        print(f"[W4] JWT 密钥：只有 {jwt_size} 字节，要求至少 32 字节。", flush=True)
        print("[W4]       注册/登录需要签发令牌，会返回 503 authentication_unconfigured；未登录的匿名作用域（健康检查、匿名审查）不校验 JWT，照常可用。", flush=True)
        print("[W4]       生成：.venv\\Scripts\\python.exe -c \"import secrets;print(secrets.token_urlsafe(48))\"", flush=True)
        warn = True

    sys.path.insert(0, str(ROOT))
    files_present = check_runtime_files(ROOT)
    ocr_available = check_ocr()
    if args.check:
        workspace_status = check_workspace(host, port, jwt_status)
        rc = int(workspace_status != 0 or not files_present or not ocr_available)
        if rc != 0 and (ROOT / ".env").is_file() and (db_status == "none" or jwt_status == "missing"):
            print("[自检] 检测到项目根存在 .env；直接运行 preflight_env.py 不会自动加载 .env，请使用 start.bat --check 或先加载 .env 后再核验。", flush=True)
        return rc
    print(f"[W4] 监听地址：http://{host}:{port}", flush=True)
    if host not in {"127.0.0.1", "localhost"}:
        print(f"[W4] 注意：正在监听 {host}，局域网或外部可直接访问；"
              "请确认防火墙、反向代理与访问控制已就位。", flush=True)
    if warn:
        print("[W4] 以上只是提示，不阻止启动；对应功能会明确报 503 而不是静默降级。", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
