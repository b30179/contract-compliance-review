"""全库条款级全文检索与合同自定义标签/备注管理（主体隔离）。

提供两大能力：
1. `search_clauses_across_reviews`: 按关键词与可选风险等级跨合同检索审查条款并生成高亮摘要与报告/原文直达链接；
2. `ContractTagStore`: 按主体保存合同自定义业务标签与备注，支持统计计数、按标签筛选与 HTML 渲染。
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import html
import json
import os
from pathlib import Path
import re
import threading
from typing import Any

from src.runtime import ROOT
from src.services.counterparty_profile import _findings_of, _iter_rule_hits
from src.services.playbooks import _compute_scope_hash


MAX_TAGS_PER_CONTRACT = 10
MAX_TAG_LEN = 24
MAX_NOTE_LEN = 300


def _iter_clauses_for_search(review: dict[str, Any]) -> list[dict[str, Any]]:
    """按 findings -> clauses -> text 段落的优先级抽取可供全文检索的条款单元。"""
    findings = _findings_of(review)
    if findings:
        rows: list[dict[str, Any]] = []
        for idx, f in enumerate(findings, 1):
            text = str(f.get("text") or "").strip()
            if not text:
                continue
            rules = [hit["rule_id"] for hit in _iter_rule_hits(f) if hit.get("rule_id")]
            rows.append(
                {
                    "clause_index": int(f.get("clause_index") or idx),
                    "clause_type": str(f.get("clause_type") or "条款"),
                    "risk_level": str(f.get("risk_level") or "未判定"),
                    "matched_rules": rules,
                    "text": text,
                }
            )
        if rows:
            return rows

    rule = review.get("rule_result") if isinstance(review.get("rule_result"), dict) else {}
    clauses = review.get("clauses") or rule.get("clauses") or []
    if clauses:
        rows = []
        for idx, cl in enumerate(clauses, 1):
            if isinstance(cl, dict):
                text = str(cl.get("text") or cl.get("body") or "").strip()
                ctype = str(cl.get("clause_type") or cl.get("title") or "条款")
                cidx = int(cl.get("clause_index") or cl.get("index") or idx)
            else:
                text = str(cl or "").strip()
                ctype = "条款"
                cidx = idx
            if text:
                rows.append(
                    {
                        "clause_index": cidx,
                        "clause_type": ctype,
                        "risk_level": "未判定",
                        "matched_rules": [],
                        "text": text,
                    }
                )
        if rows:
            return rows

    raw_text = str(review.get("contract_text") or rule.get("text") or "").strip()
    if not raw_text:
        return []
    out: list[dict[str, Any]] = []
    for idx, para in enumerate([p.strip() for p in raw_text.splitlines() if p.strip()], 1):
        out.append(
            {
                "clause_index": idx,
                "clause_type": "正文段落",
                "risk_level": "未判定",
                "matched_rules": [],
                "text": para,
            }
        )
    return out


def _highlight_snippet(text: str, query: str, *, radius: int = 90) -> str:
    """在安全转义后截取并高亮包含关键词的条款片段。"""
    q = str(query or "").strip()
    if not q:
        snippet = text[: radius * 2] + ("..." if len(text) > radius * 2 else "")
        return html.escape(snippet)
    pattern = re.compile(re.escape(q), re.IGNORECASE)
    match = pattern.search(text)
    if match:
        start = max(0, match.start() - radius)
        end = min(len(text), match.end() + radius)
        snippet = ("..." if start > 0 else "") + text[start:end] + ("..." if end < len(text) else "")
    else:
        snippet = text[: radius * 2]
    escaped = html.escape(snippet)
    escaped_q = re.escape(html.escape(q))
    return re.sub(
        escaped_q,
        lambda m: f'<mark class="od-search-mark">{m.group(0)}</mark>',
        escaped,
        flags=re.IGNORECASE,
    )


def search_clauses_across_reviews(
    reviews: list[dict[str, Any]] | None,
    query: str,
    *,
    risk_level: str = "",
    limit: int = 50,
) -> dict[str, Any]:
    """跨当前主体可访问的全部合同审查条款执行关键词全文检索。"""
    q = str(query or "").strip()
    risk_filter = str(risk_level or "").strip()
    if not q and not risk_filter:
        return {
            "query": "",
            "risk_level": "",
            "total_hits": 0,
            "matched_contracts": 0,
            "items": [],
        }

    ordered = sorted(
        list(reviews or []),
        key=lambda r: str(r.get("created_at_utc") or r.get("created_at") or ""),
        reverse=True,
    )
    items: list[dict[str, Any]] = []
    matched_contract_keys: set[str] = set()
    q_lower = q.lower()

    for rev in ordered:
        rid = str(rev.get("review_id") or rev.get("id") or "").strip()
        if not rid:
            continue
        cid = str(rev.get("db_contract_id") or rev.get("contract_id") or rid).strip()
        fname = str(rev.get("filename") or rev.get("contract_title") or rid).strip()
        for cl in _iter_clauses_for_search(rev):
            if risk_filter and cl["risk_level"] != risk_filter:
                continue
            if q and q_lower not in cl["text"].lower():
                continue
            matched_contract_keys.add(cid)
            items.append(
                {
                    "review_id": rid,
                    "contract_id": cid,
                    "filename": fname,
                    "clause_index": cl["clause_index"],
                    "clause_type": cl["clause_type"],
                    "risk_level": cl["risk_level"],
                    "matched_rules": cl["matched_rules"],
                    "text": cl["text"],
                    "snippet_html": _highlight_snippet(cl["text"], q),
                    "review_url": f"/ui/03-review/?review_id={rid}",
                    "report_url": f"/ui/05-report/?review_id={rid}&tab=finding-review",
                }
            )
            if len(items) >= max(1, int(limit)):
                break
        if len(items) >= max(1, int(limit)):
            break

    return {
        "query": q,
        "risk_level": risk_filter,
        "total_hits": len(items),
        "matched_contracts": len(matched_contract_keys),
        "items": items,
    }


def render_clause_search_html(payload: dict[str, Any]) -> str:
    """将全库条款检索结果渲染为高亮汇总列表。"""
    q = str(payload.get("query") or "").strip()
    risk = str(payload.get("risk_level") or "").strip()
    items = payload.get("items") or []
    if not q and not risk:
        return '<div class="od-action-empty">请输入关键词（如“违约金”“管辖”“保密”“不可抗力”）或选择风险等级执行跨合同条款检索。</div>'
    if not items:
        return (
            '<div class="od-action-empty" data-testid="library-clause-empty">'
            f'未检索到匹配“{html.escape(q or risk)}”的条款。</div>'
        )
    trs = []
    for row in items:
        lvl = str(row.get("risk_level") or "未判定")
        badge_cls = (
            "od-action-badge-danger"
            if lvl == "高"
            else ("od-action-badge-warn" if lvl == "中" else "od-action-badge-info")
        )
        rules_str = "、".join(str(r) for r in (row.get("matched_rules") or [])) or "—"
        trs.append(
            "<tr>"
            f'<td><strong>{html.escape(str(row.get("filename") or ""))}</strong>'
            f'<div class="od-action-meta">条款 {int(row.get("clause_index") or 0)} · {html.escape(str(row.get("clause_type") or ""))}</div></td>'
            f'<td><span class="od-action-badge {badge_cls}">{html.escape(lvl)}</span>'
            f'<div class="od-action-meta">{html.escape(rules_str)}</div></td>'
            f'<td class="od-clause-snippet">{row.get("snippet_html") or ""}</td>'
            '<td class="od-compact-links">'
            f'<a class="od-action-link" href="{html.escape(str(row.get("report_url") or "/ui/05-report/"))}">定位报告</a> '
            f'<a class="od-inline-link" href="{html.escape(str(row.get("review_url") or "/ui/03-review/"))}">看原文</a>'
            "</td></tr>"
        )
    return (
        '<div class="od-clause-search-box" data-testid="library-clause-results">'
        f'<div class="od-panel-head"><h3>全库条款检索结果</h3><span>命中 <strong>{int(payload.get("total_hits") or len(items))}</strong> 条条款，涉及 <strong>{int(payload.get("matched_contracts") or 0)}</strong> 份合同</span></div>'
        '<div class="od-table-wrap"><table class="od-table">'
        "<thead><tr><th>所属合同 / 条款</th><th>风险 / 规则</th><th>命中摘要</th><th>直达</th></tr></thead>"
        f'<tbody>{"".join(trs)}</tbody>'
        "</table></div></div>"
    )


class ContractTagStore:
    """按主体（principal）隔离存储合同自定义标签与备注。"""

    def __init__(self, root: str | Path | None = None) -> None:
        base = Path(root) if root is not None else ROOT
        self.base_dir = base / ".runtime" / "contract_tags"
        self._lock = threading.RLock()

    def _path(self, principal: Any) -> Path:
        return self.base_dir / f"{_compute_scope_hash(principal)}.json"

    def _read(self, principal: Any, *, strict: bool = False) -> dict[str, dict[str, Any]]:
        path = self._path(principal)
        if not path.is_file():
            return {}
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            if strict:
                raise ValueError("当前标签记录无法读取。") from None
            return {}
        if strict and (not isinstance(raw, dict) or any(not isinstance(meta, dict) for meta in raw.values())):
            raise ValueError("当前标签记录格式无效。")
        return raw if isinstance(raw, dict) else {}

    def _write(self, principal: Any, data: dict[str, dict[str, Any]]) -> None:
        path = self._path(principal)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)

    @staticmethod
    def sanitize_tags(tags: list[str] | str | None) -> list[str]:
        raw_list: list[str]
        if isinstance(tags, str):
            raw_list = re.split(r"[,，;；\s]+", tags)
        elif isinstance(tags, (list, tuple)):
            raw_list = [str(item or "") for item in tags]
        else:
            raw_list = []
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in raw_list:
            val = item.strip()[:MAX_TAG_LEN]
            if not val or val in seen:
                continue
            seen.add(val)
            cleaned.append(val)
            if len(cleaned) >= MAX_TAGS_PER_CONTRACT:
                break
        return cleaned

    def get_all(self, principal: Any, *, strict: bool = False) -> dict[str, dict[str, Any]]:
        with self._lock:
            return dict(self._read(principal, strict=strict))

    def set_tags(
        self,
        principal: Any,
        contract_id: str,
        tags: list[str] | str | None,
        *,
        note: str = "",
    ) -> dict[str, Any]:
        cid = str(contract_id or "").strip()
        if not cid:
            raise ValueError("contract_id 不能为空。")
        cleaned_tags = self.sanitize_tags(tags)
        cleaned_note = str(note or "").strip()[:MAX_NOTE_LEN]
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            data = self._read(principal)
            if not cleaned_tags and not cleaned_note:
                data.pop(cid, None)
                entry = {"contract_id": cid, "tags": [], "note": "", "updated_at_utc": now_iso}
            else:
                entry = {
                    "contract_id": cid,
                    "tags": cleaned_tags,
                    "note": cleaned_note,
                    "updated_at_utc": now_iso,
                }
                data[cid] = entry
            self._write(principal, data)
            return entry

    def list_tag_counts(self, principal: Any) -> list[dict[str, Any]]:
        with self._lock:
            data = self._read(principal)
        counter: Counter[str] = Counter()
        for row in data.values():
            for tag in row.get("tags") or []:
                counter[str(tag)] += 1
        return [{"tag": t, "count": c} for t, c in counter.most_common()]


def render_contract_tags_html(
    contracts: list[dict[str, Any]] | None,
    tag_map: dict[str, dict[str, Any]] | None,
    *,
    active_tag: str = "",
) -> str:
    """渲染合同标签汇总与筛选列表。"""
    tmap = tag_map or {}
    filter_tag = str(active_tag or "").strip()
    counter: Counter[str] = Counter()
    for row in tmap.values():
        for tag in row.get("tags") or []:
            counter[str(tag)] += 1

    pills = "".join(
        f'<span class="od-tag-chip">{html.escape(tag)} ({cnt})</span>'
        for tag, cnt in counter.most_common()
    ) or '<span class="od-action-meta">暂未设置自定义标签</span>'

    rows_html: list[str] = []
    for c in contracts or []:
        cid = str(c.get("id") or c.get("contract_id") or "").strip()
        if not cid:
            continue
        meta = tmap.get(cid) or {}
        tags = list(meta.get("tags") or [])
        note = str(meta.get("note") or "")
        if filter_tag and filter_tag not in tags:
            continue
        if not tags and not note and not filter_tag:
            continue
        title = str(c.get("title") or c.get("filename") or cid).strip()
        rid = str(c.get("latest_review_id") or "").strip()
        chips = " ".join(f'<span class="od-tag-chip">{html.escape(t)}</span>' for t in tags) or "—"
        link = (
            f'<a class="od-action-link" href="/ui/05-report/?review_id={html.escape(rid)}">打开报告</a>'
            if rid
            else "—"
        )
        rows_html.append(
            "<tr>"
            f"<td><strong>{html.escape(title)}</strong></td>"
            f"<td>{chips}</td>"
            f"<td>{html.escape(note or '—')}</td>"
            f"<td>{link}</td>"
            "</tr>"
        )

    body = (
        '<div class="od-table-wrap"><table class="od-table">'
        "<thead><tr><th>合同名称</th><th>业务标签</th><th>备注说明</th><th>操作</th></tr></thead>"
        f'<tbody>{"".join(rows_html)}</tbody></table></div>'
        if rows_html
        else '<div class="od-action-empty">当前筛选条件下暂无已打标合同；可在上方选择合同后保存标签与备注。</div>'
    )
    return (
        '<div class="od-tags-box" data-testid="library-tags-panel">'
        f'<div class="od-panel-head"><h3>合同标签分布</h3><span>{f"当前筛选：{html.escape(filter_tag)}" if filter_tag else "全部已打标合同"}</span></div>'
        f'<div class="od-action-pills" style="margin-bottom:10px">{pills}</div>'
        f"{body}</div>"
    )
