"""Present optional owner-scoped history without changing the current review."""
from datetime import datetime, timedelta, timezone
import re


def same_content_message(hint: dict | None) -> str:
    if not isinstance(hint, dict):
        return ""
    prefix = hint.get("result_sha256_prefix")
    if not isinstance(prefix, str) or not re.fullmatch(r"[a-f0-9]{12}", prefix):
        return ""
    try:
        stamp = datetime.fromisoformat(hint.get("created_at_utc"))
    except (TypeError, ValueError):
        return ""
    if stamp.tzinfo is None:
        return ""
    local = stamp.astimezone(timezone(timedelta(hours=8))).isoformat(sep=" ", timespec="seconds")
    return (f"本内容此前于 {local} 审查过（结果哈希 {prefix}），可在版本对比中查看差异。"
            "本次审查独立执行。")


def report_with_history(markdown: str, message: str) -> str:
    title, separator, body = markdown.partition("\n")
    if separator and title.startswith("# "):
        return title + "\n\n> " + message + "\n\n" + body.lstrip("\n")
    return "> " + message + "\n\n" + markdown
