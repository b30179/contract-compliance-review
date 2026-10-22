"""Record public FLK download attempts without modifying existing raw files.

Usage: python scripts/recover_flk.py LABEL URL
Only standard-library HTTP requests are used; no login/challenge is bypassed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "flk_npc"
DEST = RAW / "recovery"
LOG = DEST / "recovery_attempts.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def validate_saved_log(log: dict) -> dict:
    """Validate saved bodies and originals without making more HTTP requests."""
    metadata_ids = set()
    for entry in log["attempts"]:
        entry.setdefault("method", "GET")
        relative = entry.get("response_file")
        if not relative:
            continue
        body = (ROOT / relative).read_bytes()
        if len(body) != entry["response_bytes"] or hashlib.sha256(body).hexdigest() != entry["sha256"]:
            raise ValueError(f"saved response does not match its logged size/hash: {relative}")
        if "javascript" in (entry.get("content_type") or "").lower():
            entry["failure_reason"] = "public application JavaScript asset; source discovery only, not law data"
        if "json" not in (entry.get("content_type") or "").lower():
            continue
        parsed = json.loads(body)
        if not isinstance(parsed, dict):
            continue
        rows = parsed.get("rows")
        if parsed.get("code") == 200 and isinstance(rows, list) and rows and all(isinstance(row, dict) and row.get("bbbs") and row.get("title") for row in rows):
            entry.update(usable_data=True, record_kind="statute_metadata_only", record_count=len(rows), reported_total=parsed.get("total"))
            entry.pop("failure_reason", None)
            entry["limitation"] = "law titles and metadata only; no contract or statutory article text"
            metadata_ids.update(row["bbbs"] for row in rows)
        elif parsed.get("code") == 200 and isinstance(parsed.get("data"), dict) and isinstance(parsed["data"].get("content"), dict):
            entry["failure_reason"] = "statute details contain metadata and a table-of-contents tree; no statutory article text"
    for original in log["original_files"]:
        body = (ROOT / original["path"]).read_bytes()
        original["unchanged_after_recovery"] = len(body) == original["bytes"] and hashlib.sha256(body).hexdigest() == original["sha256"]
        if not original["unchanged_after_recovery"]:
            raise ValueError(f"existing original was changed: {original['path']}")
    log["recovered_statute_metadata_records"] = len(metadata_ids)
    log["usable_law_text_records"] = 0
    log["usable_contract_records"] = 0
    log.pop("usable_law_records", None)
    log["status"] = "partial_metadata_only" if metadata_ids else "no_verified_data_recovered"
    log["validated_at_utc"] = utc_now()
    return log


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label", nargs="?")
    parser.add_argument("url", nargs="?")
    parser.add_argument("--validate-only", action="store_true", help="verify saved bodies, counts and original-file hashes without network access")
    parser.add_argument("--contract-search", action="store_true", help="POST the public search form for 合同")
    parser.add_argument("--page-size", type=int, default=20)
    args = parser.parse_args()
    if args.validate_only:
        log = validate_saved_log(json.loads(LOG.read_text(encoding="utf-8")))
        LOG.write_text(json.dumps(log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({key: value for key, value in log.items() if key != "attempts"}, ensure_ascii=False, indent=2))
        return
    if not args.label or not args.url:
        parser.error("label and URL are required unless --validate-only is used")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", args.label):
        parser.error("label may only contain ASCII letters, numbers, _ and -")
    if not args.url.startswith("https://flk.npc.gov.cn/"):
        parser.error("only the official HTTPS FLK origin is permitted")

    DEST.mkdir(parents=True, exist_ok=True)
    if LOG.exists():
        log = json.loads(LOG.read_text(encoding="utf-8"))
    else:
        log = {
            "source": "https://flk.npc.gov.cn/",
            "original_files": [],
            "attempts": [],
            "usable_law_records": 0,
            "status": "no_verified_data_recovered",
        }
        for name in ("contract_links.json", "homepage.html"):
            path = RAW / name
            body = path.read_bytes()
            original = {
                "path": path.relative_to(ROOT).as_posix(),
                "bytes": len(body),
                "sha256": hashlib.sha256(body).hexdigest(),
            }
            if name.endswith(".json"):
                parsed = json.loads(body)
                original["json_type"] = type(parsed).__name__
                original["record_count"] = len(parsed)
            log["original_files"].append(original)

    previous = sum(a["requested_url"] == args.url for a in log["attempts"])
    if previous >= 2:
        parser.error("already attempted this URL twice; stopping before a third failure")
    attempt = {
        "label": args.label,
        "requested_url": args.url,
        "started_at_utc": utc_now(),
        "http_status": None,
        "final_url": None,
        "content_type": None,
        "response_bytes": 0,
        "usable_data": False,
        "method": "POST" if args.contract_search else "GET",
    }
    payload = None
    if args.contract_search:
        query = {"searchContent": "合同", "searchType": 2, "searchRange": 1, "pageNum": 1, "pageSize": args.page_size}
        attempt["request_json"] = query
        payload = json.dumps(query, ensure_ascii=False).encode("utf-8")
    body = b""
    try:
        headers = {"User-Agent": "Mozilla/5.0", "Accept": "*/*"}
        if payload:
            headers["Content-Type"] = "application/json;charset=utf-8"
        request = Request(args.url, data=payload, headers=headers)
        with urlopen(request, timeout=25) as response:
            attempt["http_status"] = response.status
            attempt["final_url"] = response.url
            attempt["content_type"] = response.headers.get("Content-Type", "")
            body = response.read(10 * 1024 * 1024 + 1)
            if len(body) > 10 * 1024 * 1024:
                raise ValueError("response exceeded 10 MiB read limit")
    except HTTPError as exc:
        attempt["http_status"] = exc.code
        attempt["final_url"] = exc.url
        attempt["content_type"] = exc.headers.get("Content-Type", "")
        body = exc.read(10 * 1024 * 1024)
        attempt["error"] = str(exc)
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        attempt["error"] = f"{type(exc).__name__}: {exc}"

    attempt["completed_at_utc"] = utc_now()
    attempt["response_bytes"] = len(body)
    if body:
        suffix = ".json" if "json" in (attempt["content_type"] or "").lower() else ".txt"
        if "html" in (attempt["content_type"] or "").lower():
            suffix = ".html"
        target = DEST / f"{len(log['attempts']) + 1:02d}_{args.label}{suffix}"
        target.write_bytes(body)
        attempt["response_file"] = target.relative_to(ROOT).as_posix()
        attempt["sha256"] = hashlib.sha256(body).hexdigest()
        decoded = body.decode("utf-8", errors="replace")
        title = re.search(r"<title[^>]*>(.*?)</title>", decoded, re.I | re.S)
        if title:
            attempt["html_title"] = title.group(1).strip()
        if "javascript" in (attempt["content_type"] or "").lower():
            attempt["failure_reason"] = "public application JavaScript asset; source discovery only, not law data"
        elif any(marker in decoded.lower() for marker in ("captcha", "验证码", "访问验证", "安全验证", "var arg1=", "waf", "acw_sc__")):
            attempt["failure_reason"] = "response appears to be a verification or anti-bot page; not treated as data"
        elif re.search(r"<div\s+id=[\"']app[\"']", decoded):
            attempt["failure_reason"] = "JavaScript application shell contains no law list/full text"
        else:
            attempt["failure_reason"] = "no verified law records extracted; response retained for inspection"
        if "json" in (attempt["content_type"] or "").lower():
            try:
                parsed = json.loads(decoded)
                attempt["json_type"] = type(parsed).__name__
                if isinstance(parsed, dict):
                    attempt["json_keys"] = list(parsed)
                    rows = parsed.get("rows")
                    if parsed.get("code") == 200 and isinstance(rows, list) and rows and all(isinstance(row, dict) and row.get("bbbs") and row.get("title") for row in rows):
                        attempt["usable_data"] = True
                        attempt["record_kind"] = "statute_metadata_only"
                        attempt["record_count"] = len(rows)
                        attempt["reported_total"] = parsed.get("total")
                        attempt.pop("failure_reason", None)
                        attempt["limitation"] = "law titles and metadata only; no contract or statutory article text"
                    elif parsed.get("code") == 200 and isinstance(parsed.get("data"), dict) and isinstance(parsed["data"].get("content"), dict):
                        attempt["failure_reason"] = "statute details contain metadata and a table-of-contents tree; no statutory article text"
                elif isinstance(parsed, list):
                    attempt["json_length"] = len(parsed)
            except json.JSONDecodeError as exc:
                attempt["failure_reason"] = f"invalid JSON: {exc}"
    else:
        attempt["failure_reason"] = attempt.get("error", "empty response body")
    log["attempts"].append(attempt)
    # Count distinct statute IDs rather than adding overlapping search pages.
    metadata_ids = set()
    for entry in log["attempts"]:
        if entry.get("response_file") and entry.get("record_kind") == "statute_metadata_only":
            result = json.loads((ROOT / entry["response_file"]).read_text(encoding="utf-8"))
            metadata_ids.update(row["bbbs"] for row in result["rows"])
    log["recovered_statute_metadata_records"] = len(metadata_ids)
    log["usable_law_text_records"] = 0
    log["usable_contract_records"] = 0
    log.pop("usable_law_records", None)
    log["status"] = "partial_metadata_only" if metadata_ids else "no_verified_data_recovered"
    LOG.write_text(json.dumps(log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(attempt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
