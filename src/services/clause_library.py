"""企业标准条款库（主体隔离持久化）与在线红绿修订对比渲染模块。"""
from __future__ import annotations

from datetime import datetime, timezone
import difflib
import hashlib
from html import escape
import json
import os
from pathlib import Path
import re
import threading
from typing import Any
import uuid

from src.runtime import ROOT


MAX_CLAUSES_PER_PRINCIPAL = 100
MAX_CLAUSE_TITLE_LEN = 80
MAX_CLAUSE_CONTENT_LEN = 4000
MAX_TAGS_PER_CLAUSE = 8

VALID_CLAUSE_CATEGORIES: tuple[str, ...] = (
    "保密与数据",
    "违约与赔偿",
    "验收与交付",
    "付款与结算",
    "知识产权",
    "争议解决",
    "解除与终止",
    "通用条款",
)

PRESET_STANDARD_CLAUSES: tuple[dict[str, Any], ...] = (
    {
        "id": "std-liability-cap",
        "title": "赔偿责任上限与间接损失排除",
        "category": "违约与赔偿",
        "tags": ["责任上限", "风控标准"],
        "source_note": "企业标准示范条款",
        "content": (
            "除双方故意或重大过失及侵犯第三方知识产权所致的法定责任外，任一方在本合同项下的累计赔偿责任总额"
            "以本合同已实际支付或约定总价款的【100%】为上限，且任何情况下均不对对方的间接损失、期待利益损失、"
            "商誉损失或数据丢失承担赔偿责任。"
        ),
    },
    {
        "id": "std-acceptance-payment",
        "title": "分期验收与付款异议期标准条款",
        "category": "验收与交付",
        "tags": ["验收期", "付款保护"],
        "source_note": "企业标准示范条款",
        "content": (
            "乙方完成阶段性交付后，甲方应在收到书面验收申请之日起【10】个工作日内完成验收并出具书面验收意见；"
            "逾期未出具书面具体整改意见且未给出合理说明的，经乙方书面催告【5】个工作日后视为该阶段交付通过形式验收，"
            "但不免除乙方对隐蔽瑕疵的法定义务。验收合格后【15】个工作日内甲方按约定支付对应款项。"
        ),
    },
    {
        "id": "std-confidential-data",
        "title": "保密与业务数据合规禁训条款",
        "category": "保密与数据",
        "tags": ["数据安全", "保密"],
        "source_note": "企业标准示范条款",
        "content": (
            "双方对在履行本合同过程中知悉的对方商业秘密、技术资料、定价信息及业务数据均负有严格保密义务。"
            "未经对方事先书面授权，任何一方不得向第三方披露，亦不得将对方提供的合同文本或业务数据用于训练、"
            "微调通用人工智能模型或其他超出本合同履行目的的商业用途。本保密义务在合同终止后【3】年内持续有效。"
        ),
    },
    {
        "id": "std-dispute-forum",
        "title": "友好协商与争议管辖标准条款",
        "category": "争议解决",
        "tags": ["管辖", "争议解决"],
        "source_note": "企业标准示范条款",
        "content": (
            "因本合同引起或与本合同有关的任何争议，双方应首先通过友好协商解决；自一方发出书面协商通知之日起"
            "【30】日内协商不成的，任一方均有权向【合同签订地／原告所在地】有管辖权的人民法院提起诉讼。"
            "争议解决期间，除争议事项外，本合同其余无争议条款应继续履行。"
        ),
    },
)

_TAG_SPLIT_RE = re.compile(r"[,，、\s]+")


def _normalize_principal(principal: Any) -> tuple[str, str]:
    """将 Principal 对象、字典、二元组或字符串规范化为 (kind, id)。"""
    kind = ""
    pid = ""
    if principal is None:
        raise ValueError("principal 不能为空。")
    if hasattr(principal, "kind") and hasattr(principal, "id"):
        kind = str(getattr(principal, "kind") or "").strip()
        pid = str(getattr(principal, "id") or "").strip()
    elif isinstance(principal, dict):
        kind = str(principal.get("kind") or "").strip()
        pid = str(principal.get("id") or "").strip()
    elif isinstance(principal, (tuple, list)) and len(principal) == 2:
        kind = str(principal[0] or "").strip()
        pid = str(principal[1] or "").strip()
    elif isinstance(principal, str):
        raw = principal.strip()
        if ":" in raw:
            left, right = raw.split(":", 1)
            kind, pid = left.strip(), right.strip()
        elif raw:
            kind, pid = "principal", raw
    if not kind or not pid:
        raise ValueError("无效的 principal 身份标识。")
    return kind, pid


def _compute_scope_hash(principal: Any) -> str:
    kind, pid = _normalize_principal(principal)
    return hashlib.sha256(f"{kind}:{pid}".encode("utf-8")).hexdigest()


def _normalize_tags(tags: list[str] | tuple[str, ...] | str | None) -> list[str]:
    if tags is None:
        return []
    if isinstance(tags, str):
        raw_items = _TAG_SPLIT_RE.split(tags)
    elif isinstance(tags, (list, tuple, set)):
        raw_items = [str(t or "") for t in tags]
    else:
        return []
    deduped: list[str] = []
    seen: set[str] = set()
    for item in raw_items:
        clean = item.strip()
        if not clean:
            continue
        low = clean.lower()
        if low in seen:
            continue
        seen.add(low)
        deduped.append(clean[:24])
        if len(deduped) >= MAX_TAGS_PER_CLAUSE:
            break
    return deduped


def _copy_clause(item: dict[str, Any]) -> dict[str, Any]:
    return {
        **item,
        "tags": list(item.get("tags") or []),
    }


class ClauseLibraryStore:
    """按身份隔离存储并管理企业/个人可复用标准条款库。"""

    def __init__(self, storage_dir: Path | str | None = None) -> None:
        base = Path(storage_dir) if storage_dir is not None else (ROOT / ".runtime/clause-library")
        resolved = base.resolve()
        raw_dir = (ROOT / "data/raw").resolve()
        if not resolved.is_relative_to(ROOT) or resolved.is_relative_to(raw_dir):
            raise ValueError("标准条款库存储目录必须位于项目目录内且不能是 data/raw。")
        self.storage_dir = resolved
        self._lock = threading.RLock()

    def _scope_file(self, principal: Any) -> Path:
        scope_hash = _compute_scope_hash(principal)
        target = (self.storage_dir / f"{scope_hash}.json").resolve()
        if not target.is_relative_to(self.storage_dir):
            raise ValueError("条款库文件路径超出允许存储范围。")
        return target

    def _read_unlocked(self, path: Path) -> list[dict[str, Any]]:
        if not path.is_file():
            return []
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("标准条款库文件损坏，无法解析。") from exc
        if isinstance(payload, dict):
            rows = payload.get("clauses") or []
        elif isinstance(payload, list):
            rows = payload
        else:
            rows = []
        return [_copy_clause(r) for r in rows if isinstance(r, dict)]

    def _write_unlocked(self, path: Path, principal: Any, clauses: list[dict[str, Any]]) -> None:
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        kind, pid = _normalize_principal(principal)
        payload = {
            "scope": f"{kind}:{pid}",
            "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "clauses": [_copy_clause(c) for c in clauses],
        }
        tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
        try:
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, path)
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)

    def list_clauses(self, principal: Any, *, query: str = "", category: str = "") -> list[dict[str, Any]]:
        """列出并筛选当前身份的标准条款库条目。"""
        clean_q = str(query or "").strip().lower()
        clean_cat = str(category or "").strip()
        with self._lock:
            rows = self._read_unlocked(self._scope_file(principal))
        filtered: list[dict[str, Any]] = []
        for row in rows:
            if clean_cat and clean_cat != "全部" and str(row.get("category") or "") != clean_cat:
                continue
            if clean_q:
                haystack = " ".join([
                    str(row.get("title") or ""),
                    str(row.get("content") or ""),
                    str(row.get("category") or ""),
                    " ".join(str(t) for t in (row.get("tags") or [])),
                ]).lower()
                if clean_q not in haystack:
                    continue
            filtered.append(row)
        return filtered

    def add_clause(
        self,
        principal: Any,
        title: str,
        content: str,
        *,
        category: str = "通用条款",
        tags: list[str] | str | None = None,
        source_note: str = "",
    ) -> dict[str, Any]:
        """校验并新增一条标准条款。"""
        clean_title = str(title or "").strip()
        if not (1 <= len(clean_title) <= MAX_CLAUSE_TITLE_LEN):
            raise ValueError(f"条款标题长度需在 1 到 {MAX_CLAUSE_TITLE_LEN} 个字符之间。")
        clean_content = str(content or "").strip()
        if not (1 <= len(clean_content) <= MAX_CLAUSE_CONTENT_LEN):
            raise ValueError(f"条款正文长度需在 1 到 {MAX_CLAUSE_CONTENT_LEN} 个字符之间。")
        clean_cat = str(category or "通用条款").strip() or "通用条款"
        if clean_cat not in VALID_CLAUSE_CATEGORIES:
            raise ValueError("条款分类不支持：" + clean_cat)
        clean_tags = _normalize_tags(tags)
        clean_source = str(source_note or "").strip()[:160]

        with self._lock:
            path = self._scope_file(principal)
            clauses = self._read_unlocked(path)
            if len(clauses) >= MAX_CLAUSES_PER_PRINCIPAL:
                raise ValueError(f"单个身份最多保存 {MAX_CLAUSES_PER_PRINCIPAL} 条标准条款。")
            item: dict[str, Any] = {
                "id": f"clause-{uuid.uuid4().hex[:12]}",
                "title": clean_title,
                "category": clean_cat,
                "tags": clean_tags,
                "content": clean_content,
                "source_note": clean_source,
                "is_preset": False,
                "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            clauses.append(item)
            self._write_unlocked(path, principal, clauses)
            return _copy_clause(item)

    def delete_clause(self, principal: Any, clause_id: str) -> bool:
        target = str(clause_id or "").strip()
        if not target:
            return False
        with self._lock:
            path = self._scope_file(principal)
            clauses = self._read_unlocked(path)
            kept = [c for c in clauses if str(c.get("id") or "").strip() != target]
            if len(kept) == len(clauses):
                return False
            self._write_unlocked(path, principal, kept)
            return True

    def add_presets(self, principal: Any) -> list[dict[str, Any]]:
        """幂等导入企业标准示范条款包。"""
        with self._lock:
            path = self._scope_file(principal)
            clauses = self._read_unlocked(path)
            existing_keys = {
                (str(c.get("title") or "").strip(), str(c.get("content") or "").strip())
                for c in clauses
            }
            changed = False
            now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            for preset in PRESET_STANDARD_CLAUSES:
                if len(clauses) >= MAX_CLAUSES_PER_PRINCIPAL:
                    break
                ptitle = str(preset.get("title") or "").strip()
                pcontent = str(preset.get("content") or "").strip()
                if not ptitle or not pcontent or (ptitle, pcontent) in existing_keys:
                    continue
                clauses.append({
                    "id": str(preset.get("id") or f"std-{uuid.uuid4().hex[:10]}"),
                    "title": ptitle,
                    "category": str(preset.get("category") or "通用条款"),
                    "tags": list(preset.get("tags") or []),
                    "content": pcontent,
                    "source_note": str(preset.get("source_note") or "企业标准示范条款"),
                    "is_preset": True,
                    "created_at": now_iso,
                })
                existing_keys.add((ptitle, pcontent))
                changed = True
            if changed:
                self._write_unlocked(path, principal, clauses)
            return [_copy_clause(c) for c in clauses]

    def export_payload(self, principal: Any) -> dict[str, Any]:
        clauses = self.list_clauses(principal)
        return {
            "schema_version": 1,
            "exported_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "clause_count": len(clauses),
            "clauses": [
                {
                    "id": str(c.get("id") or ""),
                    "title": str(c.get("title") or ""),
                    "category": str(c.get("category") or "通用条款"),
                    "tags": list(c.get("tags") or []),
                    "content": str(c.get("content") or ""),
                    "source_note": str(c.get("source_note") or ""),
                }
                for c in clauses
            ],
        }

    def import_payload(self, principal: Any, payload: Any, *, default_source_note: str = "JSON导入") -> dict[str, Any]:
        """导入外部标准条款 JSON（支持数组或 {clauses: [...]}），按 (title, content) 去重。"""
        raw = payload
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError("导入内容不是合法 JSON。") from exc
        if isinstance(raw, dict):
            rows = raw.get("clauses")
        elif isinstance(raw, list):
            rows = raw
        else:
            raise ValueError("导入格式须为条款数组或含 clauses 字段的 JSON 对象。")
        if not isinstance(rows, list):
            raise ValueError("clauses 字段必须为列表。")

        with self._lock:
            path = self._scope_file(principal)
            clauses = self._read_unlocked(path)
            existing_keys = {
                (str(c.get("title") or "").strip(), str(c.get("content") or "").strip())
                for c in clauses
            }
            imported = 0
            skipped = 0
            now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            for row in rows:
                normalized = normalize_clause_import(row, default_source_note=default_source_note)
                title, content = normalized["title"], normalized["content"]
                if (title, content) in existing_keys or len(clauses) >= MAX_CLAUSES_PER_PRINCIPAL:
                    skipped += 1
                    continue
                clauses.append({
                    "id": f"imp-{uuid.uuid4().hex[:10]}",
                    **normalized,
                    "is_preset": False,
                    "created_at": now_iso,
                })
                existing_keys.add((title, content))
                imported += 1
            if imported > 0:
                self._write_unlocked(path, principal, clauses)
            return {
                "imported": imported,
                "skipped": skipped,
                "items": [_copy_clause(c) for c in clauses],
            }


def normalize_clause_import(row: Any, *, default_source_note: str = "") -> dict[str, Any]:
    if not isinstance(row, dict):
        raise ValueError("条款元素必须为对象。")
    title = str(row.get("title") or "").strip()
    content = str(row.get("content") or "").strip()
    if not (1 <= len(title) <= MAX_CLAUSE_TITLE_LEN):
        raise ValueError(f"条款标题长度需在 1 到 {MAX_CLAUSE_TITLE_LEN} 个字符之间。")
    if not (1 <= len(content) <= MAX_CLAUSE_CONTENT_LEN):
        raise ValueError(f"条款正文长度需在 1 到 {MAX_CLAUSE_CONTENT_LEN} 个字符之间。")
    category = str(row.get("category") or "通用条款").strip()
    return {"title": title, "content": content, "tags": _normalize_tags(row.get("tags")),
            "category": category if category in VALID_CLAUSE_CATEGORIES else "通用条款",
            "source_note": str(row.get("source_note") or default_source_note).strip()[:160]}


def render_inline_redline_diff_html(original: str, revised: str) -> tuple[str, int, int]:
    """计算原条款与拟替换文本之间的字符级红删绿增对照 HTML（严格转义）。"""
    orig = str(original or "")
    rev = str(revised or "")
    if not orig.strip():
        ins_len = len(rev)
        snippet = f'<ins class="od-redline-ins">{escape(rev)}</ins>' if rev else '<span class="source-note">（空内容）</span>'
        return snippet, 0, ins_len

    matcher = difflib.SequenceMatcher(None, orig, rev, autojunk=False)
    parts: list[str] = []
    deleted_chars = 0
    inserted_chars = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        old_seg = orig[i1:i2]
        new_seg = rev[j1:j2]
        if tag == "equal":
            parts.append(f'<span class="od-redline-eq">{escape(old_seg)}</span>')
        elif tag == "delete":
            deleted_chars += len(old_seg)
            parts.append(f'<del class="od-redline-del">{escape(old_seg)}</del>')
        elif tag == "insert":
            inserted_chars += len(new_seg)
            parts.append(f'<ins class="od-redline-ins">{escape(new_seg)}</ins>')
        elif tag == "replace":
            deleted_chars += len(old_seg)
            inserted_chars += len(new_seg)
            if old_seg:
                parts.append(f'<del class="od-redline-del">{escape(old_seg)}</del>')
            if new_seg:
                parts.append(f'<ins class="od-redline-ins">{escape(new_seg)}</ins>')
    return "".join(parts), deleted_chars, inserted_chars


def render_rewrites_redline_preview_html(
    result: dict[str, Any] | None,
    *,
    selected_indices: list[int] | set[int] | tuple[int, ...] | None = None,
    overrides: dict[int, str] | dict[str, str] | None = None,
    applications: dict[int, dict[str, str]] | None = None,
) -> str:
    """将审查结果中的改写建议渲染为在线红绿修订预览卡片，支持勾选过滤与行内微调覆盖。"""
    if not isinstance(result, dict):
        return '<div class="od-redline-empty"><p class="source-note">读取审查结果后，可在此查看逐字红删绿增修订对比并在导出前直接微调。</p></div>'
    llm_ma = result.get("llm_multi_agent")
    if not isinstance(llm_ma, dict) or llm_ma.get("status") == "disabled" or llm_ma.get("enabled") is False:
        return '<div class="od-redline-empty"><p class="source-note">当前为离线规则模式，暂无大模型改写条款；若需自定义条款补全，可前往「补全与起草」页使用标准条款库。</p></div>'

    rewrites = [
        rw for rw in (llm_ma.get("rewrites") or [])
        if isinstance(rw, dict)
        and rw.get("guardrail_rejected") is not True
        and str(rw.get("guardrail_status") or "").strip().lower() != "rejected"
    ]
    if not rewrites:
        return '<div class="od-redline-empty"><p class="source-note">本次未生成通过护栏校验的立场改写建议，无须在线红绿对比。</p></div>'

    normalized_overrides: dict[int, str] = {}
    for k, v in (overrides or {}).items():
        if isinstance(k, int) and not isinstance(k, bool):
            idx_k = k
        elif isinstance(k, str) and k.strip().isdigit():
            idx_k = int(k.strip())
        else:
            continue
        text_v = str(v or "").strip()
        if text_v:
            normalized_overrides[idx_k] = text_v

    if selected_indices is None:
        active_set = set(range(len(rewrites)))
    else:
        active_set = {
            int(x) for x in selected_indices
            if isinstance(x, (int, str)) and not isinstance(x, bool) and str(x).strip().isdigit()
        }

    cards: list[str] = []
    edited_count = 0
    for idx, rw in enumerate(rewrites):
        if idx not in active_set:
            continue
        c_idx = rw.get("clause_index")
        clause_prefix = f"条款 {c_idx + 1} · " if isinstance(c_idx, int) and not isinstance(c_idx, bool) else ""
        target_label = str(rw.get("target_label") or f"改写建议 {idx + 1}").strip()
        original_excerpt = str(rw.get("original_excerpt") or "").strip()
        application = (applications or {}).get(idx)
        if application and application.get("before"):
            original_excerpt = application["before"]
        base_proposed = str(rw.get("proposed_clause") or "").strip()
        is_edited = idx in normalized_overrides and normalized_overrides[idx] != base_proposed
        effective_proposed = normalized_overrides.get(idx, base_proposed)
        if is_edited:
            edited_count += 1

        diff_html, del_cnt, ins_cnt = render_inline_redline_diff_html(original_excerpt, effective_proposed)
        mode = application["outcome"] if application else ("新增补充" if not original_excerpt else "原文替换")
        mode_tag = f'<span class="od-redline-tag">{escape(mode)}</span>'
        edited_tag = '<span class="od-redline-tag is-edited">已人工微调</span>' if is_edited else ""
        compromise = str(rw.get("fallback_compromise") or "").strip()
        cards.append(
            '<article class="od-redline-card">'
            '<div class="od-redline-card-head">'
            f'<strong>{idx + 1}. {escape(clause_prefix + target_label)}</strong>'
            f'<div class="od-redline-tags">{mode_tag}{edited_tag}'
            f'<span class="od-redline-stat">删 {del_cnt} 字 / 增 {ins_cnt} 字</span></div>'
            '</div>'
            f'<div class="od-redline-diff-body">{diff_html}</div>'
            + (f'<div class="od-redline-note">退让底线：{escape(compromise)}</div>' if compromise else "")
            + '</article>'
        )

    if not cards:
        return '<div class="od-redline-empty"><p class="source-note">当前未勾选任何改写条目（请在上方勾选需要纳入修订稿的条目）。</p></div>'

    return (
        '<div class="od-redline-preview-wrap">'
        '<div class="od-redline-legend">'
        f'<span>共预览 <strong>{len(cards)}</strong>/{len(rewrites)} 条拟修订条款</span>'
        f'<span>含人工微调 <strong>{edited_count}</strong> 条</span>'
        '<span><del class="od-redline-del">红色删除线</del> 表示拟删去 ／ <ins class="od-redline-ins">绿色下划线</ins> 表示拟新增或改写</span>'
        '</div>'
        + "".join(cards)
        + '</div>'
    )


def render_clause_library_html(items: list[dict[str, Any]]) -> str:
    """将标准条款库列表渲染为安全 HTML 卡片列表。"""
    if not items:
        return '<p class="source-note">当前标准条款库为空，可点击「加载企业标准示范条款」或手动新增条款。</p>'
    cards: list[str] = []
    for idx, item in enumerate(items, 1):
        cid = str(item.get("id") or "")
        title = str(item.get("title") or "未命名条款")
        category = str(item.get("category") or "通用条款")
        content = str(item.get("content") or "")
        tags = [str(t) for t in (item.get("tags") or []) if str(t).strip()]
        source_note = str(item.get("source_note") or "")
        tags_html = "".join(f'<span class="od-clause-tag">{escape(t)}</span>' for t in tags)
        cards.append(
            f'<article class="od-clause-lib-card" data-clause-id="{escape(cid)}">'
            '<div class="od-clause-lib-head">'
            f'<strong>{idx}. {escape(title)}</strong>'
            f'<div class="od-clause-lib-meta"><span class="od-clause-cat">{escape(category)}</span>{tags_html}</div>'
            '</div>'
            f'<p class="od-clause-lib-body">{escape(content)}</p>'
            f'<div class="od-clause-lib-foot"><span>ID：<code>{escape(cid)}</code></span>'
            + (f'<span>来源：{escape(source_note)}</span>' if source_note else "")
            + '</div></article>'
        )
    return f'<div class="od-clause-lib-grid">{"".join(cards)}</div>'
