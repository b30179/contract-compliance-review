"""本地权威法规条文即时快查器（纯只读 `laws.jsonl`，零修改索引与 `src/rag/**`）。"""

from __future__ import annotations

import html
import json
from pathlib import Path
import re
import threading
from typing import Any
from urllib.parse import urlsplit

from src.runtime import ROOT


_CACHE_LOCK = threading.RLock()
_INDEX_CACHE: dict[tuple[str, int], list[dict[str, str]]] = {}


def _resolve_laws_path(root: str | Path | None = None) -> Path | None:
    candidates: list[Path] = []
    if root is not None:
        candidates.append(Path(root) / "data" / "processed" / "laws.jsonl")
    candidates.append(ROOT / "data" / "processed" / "laws.jsonl")
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def _load_statutes(path: Path) -> list[dict[str, str]]:
    try:
        mtime_ns = path.stat().st_mtime_ns
    except OSError:
        return []
    key = (str(path.resolve()), int(mtime_ns))
    with _CACHE_LOCK:
        cached = _INDEX_CACHE.get(key)
        if cached is not None:
            return cached

    records: list[dict[str, str]] = []
    try:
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
                law_refs = obj.get("law_ref") or []
                first_ref = law_refs[0] if isinstance(law_refs, list) and law_refs and isinstance(law_refs[0], dict) else {}
                raw_fields = obj.get("raw_fields") if isinstance(obj.get("raw_fields"), dict) else {}
                metadata = obj.get("law_metadata") if isinstance(obj.get("law_metadata"), dict) else {}
                source = obj.get("source") if isinstance(obj.get("source"), dict) else {}
                law_title = str(
                    first_ref.get("law_title")
                    or raw_fields.get("law_title")
                    or obj.get("title")
                    or "未标注法规"
                ).strip()
                article_no = str(
                    first_ref.get("article_number")
                    or raw_fields.get("article_number")
                    or ""
                ).strip()
                body = str(
                    obj.get("text")
                    or raw_fields.get("article_content")
                    or ""
                ).strip()
                if not body:
                    continue
                records.append(
                    {
                        "record_id": str(obj.get("record_id") or ""),
                        "law_title": law_title,
                        "article_number": article_no,
                        "citation": f"《{law_title}》{article_no}".strip(),
                        "text": body,
                        "source_dataset": str(source.get("dataset") or ""),
                        "source_url": str(source.get("upstream_url") or ""),
                        "version_date": str(metadata.get("version_date") or ""),
                        "effective_date": str(metadata.get("effective_date") or ""),
                        "snapshot_status": str(metadata.get("status") or first_ref.get("status") or ""),
                        "snapshot_date": str(obj.get("snapshot_date") or ""),
                        "law_id": str(metadata.get("law_id") or first_ref.get("law_id") or ""),
                    }
                )
    except OSError:
        return []

    with _CACHE_LOCK:
        if len(_INDEX_CACHE) > 4:
            _INDEX_CACHE.clear()
        _INDEX_CACHE[key] = records
    return records


def _highlight_statute(text: str, terms: list[str]) -> str:
    if not terms:
        return html.escape(text)
    pattern = re.compile("|".join(re.escape(term) for term in sorted(set(terms), key=len, reverse=True)),
                         flags=re.IGNORECASE)
    chunks, start = [], 0
    for match in pattern.finditer(text):
        chunks.append(html.escape(text[start:match.start()]))
        chunks.append('<mark class="od-search-mark">' + html.escape(match.group()) + "</mark>")
        start = match.end()
    return "".join(chunks) + html.escape(text[start:])


def search_local_statutes(
    query: str,
    *,
    root: str | Path | None = None,
    law_filter: str = "",
    limit: int = 20,
) -> dict[str, Any]:
    """按空格分词 AND 匹配与可选法规名称筛选，只读检索本地法规快照。"""
    q = str(query or "").strip()
    lf = str(law_filter or "").strip()
    path = _resolve_laws_path(root)
    if path is None:
        return {
            "query": q,
            "law_filter": lf,
            "total_scanned": 0,
            "total_hits": 0,
            "items": [],
            "message": "未找到本地 laws.jsonl 法规库文件。",
        }

    records = _load_statutes(path)
    terms = [part.strip() for part in re.split(r"[\s,，]+", q) if part.strip()]
    if not terms and not lf:
        return {
            "query": "",
            "law_filter": "",
            "total_scanned": len(records),
            "total_hits": 0,
            "items": [],
        }

    lf_lower = lf.lower()
    terms_lower = [t.lower() for t in terms]
    def _status_priority(rec: dict[str, str]) -> int:
        status_val = str(rec.get("snapshot_status") or "").strip()
        if status_val in {"现行有效", "有效"}:
            return 0
        if not status_val:
            return 1
        if status_val in {"已被修改", "历史版本", "已修改"}:
            return 2
        if status_val in {"已废止", "失效"}:
            return 3
        return 2

    all_hits: list[dict[str, Any]] = []
    cap = max(1, min(100, int(limit or 20)))

    for rec in records:
        if lf_lower and lf_lower not in rec["law_title"].lower():
            continue
        haystack = f"{rec['law_title']} {rec['article_number']} {rec['text']}".lower()
        if all(t in haystack for t in terms_lower):
            all_hits.append(rec)

    all_hits.sort(key=_status_priority)
    hits: list[dict[str, Any]] = [
        {
            **rec,
            "snippet_html": _highlight_statute(rec["text"], terms),
        }
        for rec in all_hits[:cap]
    ]

    return {
        "query": q,
        "law_filter": lf,
        "total_scanned": len(records),
        "total_hits": len(all_hits),
        "items": hits,
    }


def render_statute_lookup_html(payload: dict[str, Any]) -> str:
    """将法规条文检索结果渲染为含标准引用复制按钮的卡片列表。"""
    q = str(payload.get("query") or "").strip()
    lf = str(payload.get("law_filter") or "").strip()
    items = payload.get("items") or []
    scanned = int(payload.get("total_scanned") or 0)
    if not q and not lf:
        return (
            '<div class="od-statute-results" data-testid="report-statute-results">'
            f'<div class="od-action-empty">本地已载入 {scanned} 条只读法规条目；请输入关键词（如“违约金”“格式条款”“不可抗力”）即时检索。</div>'
            "</div>"
        )
    if not items:
        return (
            '<div class="od-statute-results" data-testid="report-statute-results">'
            f'<div class="od-action-empty">在 {scanned} 条本地法规中未匹配到“{html.escape(q or lf)}”。</div>'
            "</div>"
        )

    cards = []
    for row in items:
        cit = str(row.get("citation") or "")
        body = str(row.get("text") or "")
        snap_status = str(row.get("snapshot_status") or "").strip()
        if snap_status and snap_status not in {"现行有效", "有效"}:
            copy_text = f"[快照状态：{snap_status}，请核对现行法] {cit}：{body}"
        else:
            copy_text = f"{cit}：{body}"
        source_url = row.get("source_url") or ""
        try:
            url = urlsplit(source_url)
            valid_url = url.scheme in ("https", "http") and bool(url.netloc)
        except ValueError:
            valid_url = False
        source = html.escape(row.get("source_dataset") or "来源待核")
        if valid_url:
            source = f'<a href="{html.escape(source_url, quote=True)}" rel="noopener" target="_blank">{source}</a>'
        meta = {
            "条目": row.get("record_id"), "版本号": row.get("law_id"), "版本日期": row.get("version_date"),
            "施行日期": row.get("effective_date"), "快照日期": row.get("snapshot_date"),
            "快照状态": row.get("snapshot_status"),
        }
        labels = " · ".join(f"{label} {html.escape(value or '待核')}" for label, value in meta.items())
        cards.append(
            '<article class="od-statute-card">'
            '<div class="od-cp-head">'
            f'<strong>{html.escape(cit)}</strong>'
            f'<button type="button" class="od-statute-cite-btn" data-citation="{html.escape(copy_text)}" '
            'onclick="navigator.clipboard?.writeText(this.dataset.citation);this.textContent=\'已复制引用\';">'
            "复制规范引用</button>"
            "</div>"
            f'<p class="source-note">来源 {source} · {labels} · 当前时效待核</p>'
            f'<div class="od-statute-body">{row.get("snippet_html") or html.escape(body)}</div>'
            "</article>"
        )
    return (
        '<div class="od-statute-results" data-testid="report-statute-results">'
        f'<div class="od-panel-head"><h3>本地法规快查</h3><span>共匹配 {int(payload.get("total_hits") or len(items))} 条 · 展示 {len(items)} 条</span></div>'
        f'<div class="od-statute-list">{"".join(cards)}</div>'
        "</div>"
    )
