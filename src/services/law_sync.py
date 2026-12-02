"""在线法规库状态检查与上游整理库同步服务。

安全与合规约束：
1. 从固定的上游整理库（thu-lawyer/china-law-mcp）读取提交与快照；下载按完整提交指纹固定。
2. 所有网络下载强制大小上限与 SQLite 魔数/表结构校验，并以只读模式读取临时数据库。
3. 同步写入前保留原 laws.jsonl 中非 china-law:* 来源条文（如 CCL-DRR、yuki-regulations），
   先备份原文件至 .runtime/law_sync_backups/，再通过同目录临时文件原子 os.replace 替换。
4. 有缺失的旧记录 ID 时拒绝发布。工作台在更换源文件时同步切换索引就绪状态。
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
import html
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
import threading
import time
from typing import Any, Callable
import xml.etree.ElementTree as ET

import httpx

from src.data_loader.preprocess import CHINA, base_record, source as build_source
from src.rag.index import eligible_law
from src.runtime import ROOT


UPSTREAM_SOURCE_KEY = "china-law-mcp"
UPSTREAM_REPO = "thu-lawyer/china-law-mcp"
UPSTREAM_COMMIT_API = (
    "https://api.github.com/repos/thu-lawyer/china-law-mcp/commits?path=data/laws.db&per_page=1"
)
UPSTREAM_COMMIT_ATOM = (
    "https://github.com/thu-lawyer/china-law-mcp/commits/main/data/laws.db.atom"
)
UPSTREAM_RAW_DB_URLS: tuple[str, ...] = (
    "https://raw.githubusercontent.com/thu-lawyer/china-law-mcp/{commit}/data/laws.db",
    "https://cdn.jsdelivr.net/gh/thu-lawyer/china-law-mcp@{commit}/data/laws.db",
)
SQLITE_MAGIC = b"SQLite format 3\x00"
DEFAULT_MAX_DB_BYTES = 64 * 1024 * 1024  # 64 MiB 安全上限
_USER_AGENT = "ContractComplianceReview-LawSync/1.0"
_TZ_BJ = timezone(timedelta(hours=8))

_SYNC_LOCK = threading.Lock()


class LawSyncBusyError(RuntimeError):
    """已有在线法规同步任务正在执行。"""


class LawSyncValidationError(ValueError):
    """上游下载的法规库格式或内容校验未通过。"""


def _now_iso() -> str:
    return datetime.now(_TZ_BJ).isoformat(timespec="seconds")


def _today_iso() -> str:
    return datetime.now(_TZ_BJ).date().isoformat()


def _laws_path(root: Path | None) -> Path:
    base = Path(root) if root is not None else ROOT
    return base / "data" / "processed" / "laws.jsonl"


def _state_path(root: Path | None) -> Path:
    base = Path(root) if root is not None else ROOT
    return base / ".runtime" / "law_sync_state.json"


def _backup_dir(root: Path | None) -> Path:
    base = Path(root) if root is not None else ROOT
    return base / ".runtime" / "law_sync_backups"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_sync_state(root: Path | None) -> dict[str, Any]:
    sp = _state_path(root)
    if not sp.is_file():
        return {}
    try:
        data = json.loads(sp.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_sync_state(root: Path | None, payload: dict[str, Any]) -> None:
    sp = _state_path(root)
    sp.parent.mkdir(parents=True, exist_ok=True)
    tmp = sp.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, sp)


def inspect_local_laws_status(
    root: Path | None = None,
    *,
    index_readiness: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """只读统计本地 data/processed/laws.jsonl 法规库规模、现行有效数与最新生效日期。"""
    path = _laws_path(root)
    last_sync = _read_sync_state(root)
    if not path.is_file():
        return {
            "exists": False,
            "laws_path": str(path),
            "total_records": 0,
            "distinct_laws": 0,
            "current_effective_records": 0,
            "non_current_records": 0,
            "eligible_today_records": 0,
            "latest_effective_date": "",
            "source_counts": {},
            "file_size_mb": 0.0,
            "file_sha256_prefix": "",
            "updated_at_local": "",
            "as_of": _today_iso(),
            "index_readiness": index_readiness or {},
            "last_sync": last_sync,
        }

    today = _today_iso()
    total = 0
    current_effective = 0
    non_current = 0
    eligible_today = 0
    latest_eff = ""
    distinct_titles: set[str] = set()
    sources: Counter[str] = Counter()

    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            raw = line.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(obj, dict):
                continue
            total += 1
            src = str((obj.get("source") or {}).get("dataset") or "unknown")
            sources[src] += 1
            meta = obj.get("law_metadata") if isinstance(obj.get("law_metadata"), dict) else {}
            status_val = str(meta.get("status") or "").strip()
            if status_val == "现行有效":
                current_effective += 1
            elif status_val:
                non_current += 1
            eff = str(meta.get("effective_date") or "").strip()
            if eff and len(eff) >= 10 and eff[:10] > latest_eff:
                latest_eff = eff[:10]
            lr = obj.get("law_ref") or []
            first = lr[0] if isinstance(lr, list) and lr and isinstance(lr[0], dict) else {}
            title = str(first.get("law_title") or meta.get("law_name") or obj.get("title") or "").strip()
            if title:
                distinct_titles.add(title)
            allowed, _ = eligible_law(obj, today)
            if allowed:
                eligible_today += 1

    stat = path.stat()
    mtime_str = datetime.fromtimestamp(stat.st_mtime, tz=_TZ_BJ).isoformat(timespec="seconds")
    sha_prefix = _sha256_file(path)[:12]
    return {
        "exists": True,
        "laws_path": str(path),
        "total_records": total,
        "distinct_laws": len(distinct_titles),
        "current_effective_records": current_effective,
        "non_current_records": non_current,
        "eligible_today_records": eligible_today,
        "latest_effective_date": latest_eff,
        "source_counts": dict(sources),
        "file_size_mb": round(stat.st_size / (1024 * 1024), 2),
        "file_sha256_prefix": sha_prefix,
        "updated_at_local": mtime_str,
        "as_of": today,
        "index_readiness": index_readiness or {},
        "last_sync": last_sync,
    }


def _commit_sha(value: str) -> str:
    sha = value.strip().lower()
    if re.fullmatch(r"[0-9a-f]{40}", sha) is None:
        raise ValueError("上游提交记录缺少有效的完整 SHA。")
    return sha


def _parse_commit_atom(xml_text: str) -> dict[str, Any]:
    """解析 GitHub Commits Atom XML（当 REST API 匿名限流时作免 Token 兜底）。"""
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(xml_text)
    entry = root.find("atom:entry", ns)
    if entry is None:
        entry = root.find("entry")
    if entry is None:
        raise ValueError("上游 Atom 提交订阅未包含有效 entry。")

    def _txt(tag: str) -> str:
        node = entry.find(f"atom:{tag}", ns)
        if node is None:
            node = entry.find(tag)
        return str(node.text or "").strip() if node is not None and node.text else ""

    raw_id = _txt("id")
    link_el = entry.find("atom:link", ns)
    if link_el is None:
        link_el = entry.find("link")
    href = str(link_el.attrib.get("href") or "") if link_el is not None else ""
    sha_full = ""
    for candidate in (raw_id, href):
        if "/commit/" in candidate:
            sha_full = candidate.rsplit("/commit/", 1)[-1].strip()
            break
        if "Commit/" in candidate:
            sha_full = candidate.rsplit("Commit/", 1)[-1].strip()
            break
    sha_full = _commit_sha(sha_full)

    title_line = " ".join(_txt("title").split())[:120]
    return {
        "repo": UPSTREAM_REPO,
        "commit_sha": sha_full[:12],
        "commit_sha_full": sha_full,
        "commit_date": _txt("updated"),
        "commit_message": title_line,
        "html_url": href or f"https://github.com/{UPSTREAM_REPO}/commit/{sha_full}",
    }


def _fetch_upstream_commit(
    *,
    timeout: float = 15.0,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    headers = {"User-Agent": _USER_AGENT, "Accept": "application/vnd.github+json"}
    api_error: Exception | None = None
    with httpx.Client(timeout=timeout, follow_redirects=True, transport=transport, headers=headers) as client:
        try:
            resp = client.get(UPSTREAM_COMMIT_API)
            resp.raise_for_status()
            rows = resp.json()
            if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
                raise ValueError("上游提交记录返回为空或结构异常。")
            top = rows[0]
            sha = _commit_sha(str(top.get("sha") or ""))
            commit_obj = top.get("commit") if isinstance(top.get("commit"), dict) else {}
            committer = commit_obj.get("committer") if isinstance(commit_obj.get("committer"), dict) else {}
            author = commit_obj.get("author") if isinstance(commit_obj.get("author"), dict) else {}
            return {
                "repo": UPSTREAM_REPO,
                "commit_sha": sha[:12],
                "commit_sha_full": sha,
                "commit_date": str(committer.get("date") or author.get("date") or ""),
                "commit_message": str(commit_obj.get("message") or "").split("\n", 1)[0][:120],
                "html_url": str(top.get("html_url") or f"https://github.com/{UPSTREAM_REPO}"),
            }
        except Exception as exc:
            api_error = exc

        atom_resp = client.get(
            UPSTREAM_COMMIT_ATOM,
            headers={"User-Agent": _USER_AGENT, "Accept": "application/atom+xml, application/xml"},
        )
        atom_resp.raise_for_status()
        try:
            return _parse_commit_atom(atom_resp.text)
        except Exception as atom_exc:
            raise api_error or atom_exc


def check_online_law_updates(
    root: Path | None = None,
    *,
    timeout: float = 15.0,
    transport: httpx.BaseTransport | None = None,
    index_readiness: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """联网检查上游整理库是否有更新的法规库快照（只读，不落盘）。"""
    started = time.perf_counter()
    local = inspect_local_laws_status(root, index_readiness=index_readiness)
    checked_at = _now_iso()
    try:
        upstream = _fetch_upstream_commit(timeout=timeout, transport=transport)
    except Exception as exc:
        return {
            "status": "unreachable",
            "checked_at": checked_at,
            "elapsed_seconds": round(time.perf_counter() - started, 3),
            "upstream_source": UPSTREAM_SOURCE_KEY,
            "has_update": None,
            "upstream": None,
            "local": local,
            "message": f"暂无法读取上游整理库（{UPSTREAM_REPO}）：{type(exc).__name__}。本地法规库保持完好，可稍后重试。",
        }

    last_sha = str((local.get("last_sync") or {}).get("upstream_commit_sha_full") or "").strip()
    remote_sha = str(upstream.get("commit_sha_full") or "").strip()
    if last_sha and remote_sha and last_sha == remote_sha:
        has_update = False
        msg = f"当前本地法规库已与上游最新提交（{upstream['commit_sha']}，{upstream['commit_date']}）保持一致，无需重复同步。"
    else:
        has_update = True
        msg = (
            f"检测到上游整理库快照（提交 {upstream['commit_sha']}，日期 {upstream['commit_date'] or '未知'}）："
            f"「{upstream['commit_message'] or '更新法规数据'}」。可点击「在线法规更新/同步工具」执行增量更新。"
        )
    return {
        "status": "checked",
        "checked_at": checked_at,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "upstream_source": UPSTREAM_SOURCE_KEY,
        "has_update": has_update,
        "upstream": upstream,
        "local": local,
        "message": msg,
    }


def _download_upstream_sqlite(
    dest_path: Path,
    *,
    commit: str,
    timeout: float = 60.0,
    transport: httpx.BaseTransport | None = None,
    max_db_bytes: int = DEFAULT_MAX_DB_BYTES,
) -> tuple[str, int, str]:
    headers = {"User-Agent": _USER_AGENT}
    errors: list[str] = []
    for template in UPSTREAM_RAW_DB_URLS:
        url = template.format(commit=commit)
        try:
            with httpx.Client(timeout=timeout, transport=transport, headers=headers) as client:
                with client.stream("GET", url) as resp:
                    resp.raise_for_status()
                    digest = hashlib.sha256()
                    total = 0
                    first_chunk = b""
                    with dest_path.open("wb") as fh:
                        for chunk in resp.iter_bytes(chunk_size=128 * 1024):
                            if not chunk:
                                continue
                            if not first_chunk:
                                first_chunk = chunk[:16]
                                if not first_chunk.startswith(SQLITE_MAGIC):
                                    raise LawSyncValidationError("下载内容不是有效的 SQLite 法规数据库文件。")
                            total += len(chunk)
                            if total > max_db_bytes:
                                raise LawSyncValidationError(
                                    f"上游法规库大小超过安全上限（{max_db_bytes // (1024 * 1024)} MiB），已拒绝写入。"
                                )
                            fh.write(chunk)
                            digest.update(chunk)
            if total < len(SQLITE_MAGIC):
                raise LawSyncValidationError("上游法规库文件内容过短或为空。")
            return url, total, digest.hexdigest()
        except LawSyncValidationError:
            raise
        except Exception as exc:
            errors.append(f"{url}: {type(exc).__name__}")
            if dest_path.exists():
                try:
                    dest_path.unlink()
                except OSError:
                    pass
    raise ConnectionError("上游快照下载失败：" + "；".join(errors))


def _parse_china_law_sqlite(db_file: Path, *, as_of: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """以只读方式解析 china-law-mcp 的 laws.db，按 preprocess.py 完全一致的 schema 输出标准法规记录。"""
    db_rel = CHINA / "data/laws.db"
    conn = sqlite3.connect(db_file.resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"laws", "articles"}.issubset(tables):
            raise LawSyncValidationError("上游 SQLite 缺少必需的 laws / articles 数据表。")
        if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise LawSyncValidationError("上游 SQLite 完整性校验未通过。")
        law_meta = {r["law_id"]: dict(r) for r in conn.execute("SELECT * FROM laws")}
        if not law_meta:
            raise LawSyncValidationError("上游 SQLite laws 表为空，已拒绝替换本地法规库。")

        records: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        statuses: Counter[str] = Counter()
        eligible_count = 0
        for item in conn.execute("SELECT * FROM articles ORDER BY id"):
            raw = dict(item)
            art_id = raw.get("id")
            law_id = raw.get("law_id")
            text_val = str(raw.get("article_text") or "").strip()
            if not text_val or law_id not in law_meta:
                continue
            rid = f"china-law:{art_id}"
            if rid in seen_ids:
                raise LawSyncValidationError(f"上游法规库存在重复条目编号：{rid}")
            seen_ids.add(rid)
            status_val = str(raw.get("status") or "")
            statuses[status_val] += 1
            meta = law_meta[law_id]
            row = base_record(rid, "law", text_val, "", build_source("china-law-mcp", db_rel, art_id))
            row.update(
                raw_fields=raw,
                law_metadata=meta,
                law_ref=[
                    {
                        "law_id": law_id,
                        "law_title": raw.get("law_name") or meta.get("law_name") or "",
                        "article_number": raw.get("article_no") or "",
                        "status": status_val,
                    }
                ],
            )
            allowed, _ = eligible_law(row, as_of)
            if allowed:
                eligible_count += 1
            records.append(row)
    except sqlite3.DatabaseError as exc:
        raise LawSyncValidationError(f"上游 SQLite 数据库损坏或无法读取：{exc}") from exc
    finally:
        conn.close()

    if not records or eligible_count <= 0:
        raise LawSyncValidationError("上游 SQLite 未解析出任何当日现行有效法条，已拒绝覆盖本地法规库。")

    return records, {
        "article_count": len(records),
        "law_count": len(law_meta),
        "eligible_today": eligible_count,
        "status_counts": dict(statuses),
    }


def _record_digest(row: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _invalidate_statute_lookup_cache() -> None:
    try:
        from src.services import statute_lookup

        with statute_lookup._CACHE_LOCK:
            statute_lookup._INDEX_CACHE.clear()
    except Exception:
        pass


def sync_online_laws(
    root: Path | None = None,
    *,
    timeout: float = 60.0,
    transport: httpx.BaseTransport | None = None,
    max_db_bytes: int = DEFAULT_MAX_DB_BYTES,
    publish_snapshot: Callable[[Path], dict[str, Any]] | None = None,
    index_readiness: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """将通过校验的上游整理库快照发布为本地法规源。"""
    if not _SYNC_LOCK.acquire(blocking=False):
        raise LawSyncBusyError("已有法规同步任务正在运行，请等待当前同步完成。")

    started = time.perf_counter()
    base = Path(root) if root is not None else ROOT
    target_path = _laws_path(base)
    today = _today_iso()
    try:
        upstream_commit: dict[str, Any] | None = None
        tmp_parent = base / ".runtime" / "tmp"
        tmp_parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="law-sync-", dir=str(tmp_parent)) as work_dir:
            db_file = Path(work_dir) / "laws.db"
            try:
                upstream_commit = _fetch_upstream_commit(timeout=min(timeout, 15.0), transport=transport)
                source_url, downloaded_bytes, db_sha256 = _download_upstream_sqlite(
                    db_file,
                    commit=upstream_commit["commit_sha_full"],
                    timeout=timeout,
                    transport=transport,
                    max_db_bytes=max_db_bytes,
                )
            except LawSyncValidationError:
                raise
            except (ConnectionError, httpx.HTTPError, ValueError) as exc:
                local = inspect_local_laws_status(base, index_readiness=index_readiness)
                return {
                    "status": "unreachable",
                    "synced_at": _now_iso(),
                    "elapsed_seconds": round(time.perf_counter() - started, 3),
                    "upstream_source": UPSTREAM_SOURCE_KEY,
                    "upstream": upstream_commit,
                    "local": local,
                    "message": f"无法取得指定提交的法规快照（{type(exc).__name__}）。本地法规源和索引保持原状。",
                }

            new_china_rows, parse_stats = _parse_china_law_sqlite(db_file, as_of=today)

        # 读取原 laws.jsonl：完整保留非 china-law:* 记录（CCL-DRR / yuki-regulations 等）
        preserved_lines: list[str] = []
        old_china_map: dict[str, tuple[str, str, str]] = {}
        if target_path.is_file():
            with target_path.open("r", encoding="utf-8") as fh:
                for line in fh:
                    raw = line.strip()
                    if not raw:
                        continue
                    try:
                        obj = json.loads(raw)
                    except ValueError:
                        preserved_lines.append(raw)
                        continue
                    if not isinstance(obj, dict):
                        preserved_lines.append(raw)
                        continue
                    rid = str(obj.get("record_id") or "")
                    if rid.startswith("china-law:"):
                        meta = obj.get("law_metadata") if isinstance(obj.get("law_metadata"), dict) else {}
                        lr = obj.get("law_ref") or []
                        first = lr[0] if isinstance(lr, list) and lr and isinstance(lr[0], dict) else {}
                        title = str(first.get("law_title") or meta.get("law_name") or "").strip()
                        eff = str(meta.get("effective_date") or "").strip()
                        old_china_map[rid] = (_record_digest(obj), title, eff)
                    else:
                        preserved_lines.append(raw)

        added = 0
        updated = 0
        changed_laws: dict[str, str] = {}
        new_china_ids: set[str] = set()
        new_china_lines: list[str] = []
        for row in new_china_rows:
            rid = str(row["record_id"])
            new_china_ids.add(rid)
            digest = _record_digest(row)
            meta = row.get("law_metadata") if isinstance(row.get("law_metadata"), dict) else {}
            title = str(row["law_ref"][0].get("law_title") or meta.get("law_name") or "").strip()
            eff = str(meta.get("effective_date") or "").strip()
            if rid not in old_china_map:
                added += 1
                if title:
                    changed_laws.setdefault(title, eff)
            elif old_china_map[rid][0] != digest:
                updated += 1
                if title:
                    changed_laws.setdefault(title, eff)
            new_china_lines.append(json.dumps(row, ensure_ascii=False, separators=(",", ":")))

        removed = len(set(old_china_map.keys()) - new_china_ids)
        if removed:
            raise LawSyncValidationError(
                f"候选快照缺少本地已有的 {removed} 条同源记录，已停止发布。请先核对上游完整性与条目变更。"
            )
        synced_at = _now_iso()

        if added == 0 and updated == 0 and removed == 0 and target_path.is_file():
            state_record = {
                "last_checked_or_synced_at": synced_at,
                "last_result": "up_to_date",
                "upstream_source": UPSTREAM_SOURCE_KEY,
                "upstream_url": source_url,
                "upstream_db_sha256": db_sha256,
                "upstream_commit_sha": (upstream_commit or {}).get("commit_sha", ""),
                "upstream_commit_sha_full": (upstream_commit or {}).get("commit_sha_full", ""),
                "upstream_commit_date": (upstream_commit or {}).get("commit_date", ""),
                "added_articles": 0,
                "updated_articles": 0,
                "removed_articles": 0,
            }
            _write_sync_state(base, state_record)
            local = inspect_local_laws_status(base, index_readiness=index_readiness)
            return {
                "status": "up_to_date",
                "synced_at": synced_at,
                "elapsed_seconds": round(time.perf_counter() - started, 3),
                "upstream_source": UPSTREAM_SOURCE_KEY,
                "source_url": source_url,
                "downloaded_bytes": downloaded_bytes,
                "upstream": upstream_commit,
                "diff": {
                    "added_articles": 0,
                    "updated_articles": 0,
                    "removed_articles": 0,
                    "changed_laws": [],
                },
                "parse_stats": parse_stats,
                "backup_path": "",
                "index_rebuild_triggered": False,
                "local": local,
                "message": "已完成核对：本地同源记录与指定上游提交一致。",
            }

        # 原子写入前备份原 laws.jsonl（不破坏既有历史文件）
        target_path.parent.mkdir(parents=True, exist_ok=True)
        backup_rel = ""
        if target_path.is_file():
            bdir = _backup_dir(base)
            bdir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(_TZ_BJ).strftime("%Y%m%d_%H%M%S_%f")
            bpath = bdir / f"laws_{stamp}.jsonl"
            shutil.copy2(target_path, bpath)
            backup_rel = str(bpath.relative_to(base)).replace("\\", "/")

        tmp_target = target_path.with_name(f".laws.jsonl.sync.{os.getpid()}.tmp")
        try:
            with tmp_target.open("w", encoding="utf-8", newline="\n") as out:
                for line in preserved_lines:
                    out.write(line + "\n")
                for line in new_china_lines:
                    out.write(line + "\n")
            if publish_snapshot is None:
                os.replace(tmp_target, target_path)
                new_index_state = index_readiness
            else:
                new_index_state = publish_snapshot(tmp_target)
        finally:
            if tmp_target.exists():
                try:
                    tmp_target.unlink()
                except OSError:
                    pass

        _invalidate_statute_lookup_cache()

        changed_list = [
            {"law_title": title, "effective_date": eff}
            for title, eff in sorted(changed_laws.items(), key=lambda x: (x[1] or "", x[0]), reverse=True)[:15]
        ]
        state_record = {
            "last_checked_or_synced_at": synced_at,
            "last_result": "updated",
            "upstream_source": UPSTREAM_SOURCE_KEY,
            "upstream_url": source_url,
            "upstream_db_sha256": db_sha256,
            "upstream_commit_sha": (upstream_commit or {}).get("commit_sha", ""),
            "upstream_commit_sha_full": (upstream_commit or {}).get("commit_sha_full", ""),
            "upstream_commit_date": (upstream_commit or {}).get("commit_date", ""),
            "added_articles": added,
            "updated_articles": updated,
            "removed_articles": removed,
            "backup_path": backup_rel,
        }
        _write_sync_state(base, state_record)
        local = inspect_local_laws_status(base, index_readiness=new_index_state)
        return {
            "status": "updated",
            "synced_at": synced_at,
            "elapsed_seconds": round(time.perf_counter() - started, 3),
            "upstream_source": UPSTREAM_SOURCE_KEY,
            "source_url": source_url,
            "downloaded_bytes": downloaded_bytes,
            "upstream": upstream_commit,
            "diff": {
                "added_articles": added,
                "updated_articles": updated,
                "removed_articles": removed,
                "changed_laws": changed_list,
            },
            "parse_stats": parse_stats,
            "backup_path": backup_rel,
            "index_rebuild_triggered": publish_snapshot is not None,
            "local": local,
            "message": (
                f"在线法规同步完成：新增 {added} 条、更新 {updated} 条、移除旧条目 {removed} 条；"
                f"当前库内共 {local['total_records']} 条（现行有效 {local['current_effective_records']} 条，"
                f"最新施行日期 {local['latest_effective_date'] or '待核'}）。"
                + ("索引准备完成后可继续审查。" if publish_snapshot is not None else "")
            ),
        }
    finally:
        _SYNC_LOCK.release()


def render_law_sync_html(payload: dict[str, Any]) -> str:
    """将本地法规状态、在线更新检查或同步结果渲染为安全脱敏的 HTML 面板。"""
    status = str(payload.get("status") or "status")
    local = payload.get("local") if isinstance(payload.get("local"), dict) else payload
    message = str(payload.get("message") or "").strip()
    upstream = payload.get("upstream") if isinstance(payload.get("upstream"), dict) else None
    diff = payload.get("diff") if isinstance(payload.get("diff"), dict) else None
    idx = local.get("index_readiness") if isinstance(local.get("index_readiness"), dict) else {}
    last_sync = local.get("last_sync") if isinstance(local.get("last_sync"), dict) else {}

    status_map = {
        "status": ("本地快照就绪", "is-ready"),
        "checked": ("已完成上游检查", "is-ready"),
        "updated": ("法规源已发布", "is-warn"),
        "up_to_date": ("同源数据已一致", "is-ready"),
        "unreachable": ("上游暂不可达（本地未受损）", "is-warn"),
    }
    badge_label, badge_cls = status_map.get(status, ("状态已更新", "is-ready"))

    parts = [
        '<section class="od-law-sync-card" data-testid="law-sync-card">',
        '<div class="od-panel-head">',
        f'<h3>本地法律法规库现状</h3><span class="od-badge {badge_cls}">{html.escape(badge_label)}</span>',
        "</div>",
    ]
    if message:
        parts.append(f'<p role="status"><strong>{html.escape(message)}</strong></p>')

    idx_text = str(idx.get("message") or idx.get("status") or "待核")
    meta_items = [
        ("法规总条目", f"{int(local.get('total_records') or 0):,} 条"),
        ("覆盖法律/法规", f"{int(local.get('distinct_laws') or 0):,} 部"),
        ("现行有效条目", f"{int(local.get('current_effective_records') or 0):,} 条"),
        ("当日生效可检索", f"{int(local.get('eligible_today_records') or 0):,} 条（截至 {local.get('as_of') or _today_iso()}）"),
        ("最新施行日期", str(local.get("latest_effective_date") or "待核")),
        ("本地索引状态", idx_text),
        ("本地文件时间", str(local.get("updated_at_local") or "未找到")),
        ("上次同步时间", str(last_sync.get("last_checked_or_synced_at") or "尚未执行在线同步")),
    ]
    parts.append('<ul class="od-kv-list">')
    for k, v in meta_items:
        parts.append(f"<li><strong>{html.escape(k)}：</strong>{html.escape(v)}</li>")
    parts.append("</ul>")

    if upstream:
        parts.append(
            '<p class="source-note">'
            f"上游整理库：{html.escape(str(upstream.get('repo') or UPSTREAM_REPO))} · "
            f"最新提交 <code>{html.escape(str(upstream.get('commit_sha') or ''))}</code> · "
            f"时间 {html.escape(str(upstream.get('commit_date') or '未知'))} · "
            f"{html.escape(str(upstream.get('commit_message') or ''))}"
            "</p>"
        )

    if diff and (diff.get("added_articles") or diff.get("updated_articles") or diff.get("removed_articles")):
        parts.append(
            "<p>"
            f"本次变更明细：新增 <strong>{int(diff.get('added_articles') or 0)}</strong> 条，"
            f"更新 <strong>{int(diff.get('updated_articles') or 0)}</strong> 条，"
            f"移除旧条 <strong>{int(diff.get('removed_articles') or 0)}</strong> 条。"
            "</p>"
        )
        changed_laws = diff.get("changed_laws") or []
        if changed_laws:
            li = "".join(
                f"<li>《{html.escape(str(item.get('law_title') or ''))}》（施行日期：{html.escape(str(item.get('effective_date') or '待核'))}）</li>"
                for item in changed_laws[:10]
            )
            parts.append(f"<details open><summary>本次新增／修订涉及的主要法律法规（前 {min(len(changed_laws), 10)} 部）</summary><ul>{li}</ul></details>")

    backup_path = str(payload.get("backup_path") or "").strip()
    if backup_path:
        parts.append(f'<p class="source-note">同步前原库已自动备份至：<code>{html.escape(backup_path)}</code></p>')

    parts.append(
        '<p class="source-note">说明：同步工具仅连接固定白名单上游（thu-lawyer/china-law-mcp），'
        "保留历史版本与非上游来源条文，写入前执行 SQLite 完整性校验与自动备份；"
        "审查时仍严格按当日日期过滤「现行有效」法条。</p>"
        "</section>"
    )
    return "".join(parts)
