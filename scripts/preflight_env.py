"""启动前自检：把「缺什么、哪条功能不可用」用中文讲清楚，不阻止启动。

只读环境变量，不写任何东西。start.bat 在拉起服务前调用一次。
退出码恒为 0：这里是提示，不是闸门。
"""
from __future__ import annotations

import os

DB_FIELDS = ("CONTRACT_REVIEW_DB_HOST", "CONTRACT_REVIEW_DB_PORT",
             "CONTRACT_REVIEW_DB_USER", "CONTRACT_REVIEW_DB_NAME",
             "CONTRACT_REVIEW_DB_PASSWORD")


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


def main() -> int:
    host = os.environ.get("CONTRACT_REVIEW_HOST") or "127.0.0.1"
    port = os.environ.get("CONTRACT_REVIEW_PORT") or "17860"
    warn = False

    db_status, db_where = database_state()
    if db_status == "ok":
        print(f"[W4] 数据库：已配置（{db_where}）——仅核对配置项，未做连库探测。", flush=True)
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

    if os.environ.get("CONTRACT_REVIEW_OCR_ENABLED") == "1":
        print("[W4] OCR：已启用；无文字层的扫描件将走 OCR，模型需已预置到 CONTRACT_REVIEW_OCR_MODEL_ROOT。", flush=True)
    else:
        print("[W4] OCR：未启用（默认）；仅支持带文字层的 PDF/TXT/DOCX。", flush=True)

    print(f"[W4] 监听地址：http://{host}:{port}", flush=True)
    if host not in {"127.0.0.1", "localhost"}:
        print(f"[W4] 注意：正在监听 {host}，局域网或外部可直接访问；"
              "请确认防火墙、反向代理与访问控制已就位。", flush=True)
    if warn:
        print("[W4] 以上只是提示，不阻止启动；对应功能会明确报 503 而不是静默降级。", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
