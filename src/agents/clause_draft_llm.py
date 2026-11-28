"""合同空白项识别、缺失必备条款大模型一键起草与安全 HTML 渲染模块。"""
from __future__ import annotations

from html import escape
import re
import time
from typing import Any

import httpx

from src.services.llm_engine import LLMJsonClient, LLMRuntimeConfig, redact_secret, run_coro_safely


CLAUSE_DRAFT_DISCLAIMER = (
    "大模型起草的缺失补全条款仅作签约参考草稿，未改变原规则分数或法规索引；定稿写入前请人工核对具体金额、期限与业务口径。"
)

MAX_DRAFT_CONTEXT_CHARS = 12000
_OVERREACH_RE = re.compile(r"必然违法|肯定无效|必定败诉|肯定败诉|100[%％](?:违法|有效|无效|胜诉|败诉)|绝对违法|绝对无效|构成犯罪")
_SOFTENED_REPLACEMENT = "存在较高履约与合规风险（待人工核对）"

_BLANK_PATTERNS = re.compile(r"_{2,}|＿{2,}|□{2,}|（\s{2,}）|\(\s{2,}\)|\u3000{3,}")
_LINE_LABEL_RE = re.compile(r"([\u4e00-\u9fffA-Za-z0-9（）()]{2,20})[：:]\s*([^\n。；;]*?(?:_{2,}|＿{2,}|□{2,}|（\s*）|\(\s*\)|元|日|年\s*月\s*日)[^\n。；;]*)")

_STANCE_LABELS = {
    "neutral": "中立平衡（兼顾双方合理保护与可签约落地性）",
    "party_a": "我方为甲方（重点补全验收标准、违约追偿与我方管辖权）",
    "party_b": "我方为乙方（重点补全付款节点保护、责任上限与合理救济期）",
}

CLAUSE_DRAFT_SYSTEM_PROMPT = """你是资深商事合同起草顾问（Contract Completion & Clause Drafting Agent）。
请只返回一个合法 JSON 对象，不要输出 Markdown 代码块或任何额外解释文字。

你会收到：合同场景、签约双方名称、待补全的缺失必备条款类别、我方谈判立场及现有合同摘录。
请为每个待补全的缺失维度起草可直接粘贴放入合同正文的中文标准条款。

严格约束：
1. 若涉及具体金额、天数、城市名称或仲裁机构等原文未给定的商业参数，必须使用 `【待双方确认：具体...】` 明确标出，严禁凭空编造数字或地址。
2. 起草条款须符合我国现行《民法典》及相关商事实践，表达严谨规范、可操作性强，禁止输出“必然违法”“肯定无效”“100%胜诉”等绝对化词句。
3. drafted_clauses 每项必须对应用户请求的缺失维度或本场景高频重要缺口。

输出 JSON 结构：
{
  "summary": "补全建议总体思路（1-2句话）",
  "drafted_clauses": [
    {
      "dimension": "缺失条款类别名称（如：交付与验收标准/期限）",
      "title": "建议章节条款标题（如：第 X 条 交付验收与异议期）",
      "clause_text": "可直接放入合同正文的标准条款全文",
      "rationale": "为何建议补充该条款及防堵漏洞说明",
      "negotiation_note": "与对方沟通新增该条款的建议理由"
    }
  ]
}"""


def extract_blank_slots(text: str) -> list[dict[str, str]]:
    """从合同正文中扫描待填补的空白占位行/槽位（如 ____元、（ ）等）。"""
    if not isinstance(text, str) or not text.strip():
        return []
    slots: list[dict[str, str]] = []
    seen_excerpts: set[str] = set()

    for line in text.splitlines():
        clean_line = line.strip()
        if not clean_line:
            continue
        matched_line_label = False
        for m in _LINE_LABEL_RE.finditer(clean_line):
            label = m.group(1).strip()
            snippet = m.group(0).strip()
            if _BLANK_PATTERNS.search(snippet) and snippet not in seen_excerpts:
                seen_excerpts.add(snippet)
                matched_line_label = True
                slots.append({
                    "slot_id": f"blank-{len(slots) + 1}",
                    "label": label,
                    "placeholder": snippet,
                    "line_excerpt": clean_line[:120],
                })
        if not matched_line_label and _BLANK_PATTERNS.search(clean_line):
            ph = _BLANK_PATTERNS.search(clean_line).group(0)
            key = clean_line[:60]
            if key not in seen_excerpts:
                seen_excerpts.add(key)
                slots.append({
                    "slot_id": f"blank-{len(slots) + 1}",
                    "label": f"待填项 {len(slots) + 1}",
                    "placeholder": ph,
                    "line_excerpt": clean_line[:120],
                })
        if len(slots) >= 15:
            break
    return slots


def _soften_text(value: Any) -> tuple[str, int]:
    text = str(value or "").strip()
    if not text:
        return "", 0
    return _OVERREACH_RE.subn(_SOFTENED_REPLACEMENT, text)


def _normalize_drafted_clauses(raw_payload: Any) -> tuple[dict[str, Any], int]:
    payload = raw_payload if isinstance(raw_payload, dict) else {}
    softened = 0
    summary, c_s = _soften_text(payload.get("summary") or "")
    softened += c_s

    clauses: list[dict[str, str]] = []
    for row in payload.get("drafted_clauses") or []:
        if not isinstance(row, dict):
            continue
        clause_text, c1 = _soften_text(row.get("clause_text") or "")
        if not clause_text:
            continue
        dim, c2 = _soften_text(row.get("dimension") or "补充必备条款")
        title, c3 = _soften_text(row.get("title") or dim)
        rationale, c4 = _soften_text(row.get("rationale") or "")
        neg_note, c5 = _soften_text(row.get("negotiation_note") or "")
        softened += c1 + c2 + c3 + c4 + c5
        clauses.append({
            "dimension": dim,
            "title": title,
            "clause_text": clause_text,
            "rationale": rationale,
            "negotiation_note": neg_note,
        })
    return {"summary": summary, "drafted_clauses": clauses[:8]}, softened


def draft_missing_clauses(
    review_payload: dict[str, Any],
    *,
    target_labels: list[str] | None = None,
    stance: str = "neutral",
    config: LLMRuntimeConfig | None = None,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """针对合同缺失必备条款按需调用大模型起草标准化可签约补全条款。"""
    clean_stance = stance if stance in _STANCE_LABELS else "neutral"
    rule_result = review_payload.get("rule_result") or {}
    source_text = str(rule_result.get("text") or "").strip()
    comp = review_payload.get("completeness_result") or {}
    missing_items = [
        item for item in (comp.get("items") or [])
        if isinstance(item, dict) and item.get("status") == "missing"
    ]
    available_missing = [str(item.get("label") or "").strip() for item in missing_items if item.get("label")]
    requested = [str(x).strip() for x in (target_labels or []) if str(x).strip()]
    targets = requested or available_missing or ["违约责任与赔偿上限", "争议解决与管辖约定"]

    blanks = extract_blank_slots(source_text)
    cfg = config or LLMRuntimeConfig.from_environment()
    if not cfg.enabled or not cfg.api_key:
        return {
            "enabled": False,
            "status": "disabled",
            "stance": clean_stance,
            "provider": cfg.provider,
            "model": cfg.model,
            "targets": targets,
            "blank_slots": blanks,
            "message": "当前未开启云端大模型或缺少可用密钥，无法执行一键起草缺失条款。",
            "summary": "",
            "drafted_clauses": [],
            "softened_overreaches_count": 0,
        }

    parties = ((review_payload.get("stance_result") or {}).get("parties")) or {}
    prompt_payload = {
        "filename": review_payload.get("filename") or "当前合同",
        "scenario": review_payload.get("scenario") or comp.get("scenario") or "通用商事合同",
        "stance": clean_stance,
        "stance_instruction": _STANCE_LABELS[clean_stance],
        "parties": parties,
        "target_missing_dimensions": targets,
        "missing_details": missing_items,
        "blank_slots_found": blanks,
        "contract_excerpt": source_text[:MAX_DRAFT_CONTEXT_CHARS],
    }
    started = time.perf_counter()
    try:
        client = LLMJsonClient(cfg, transport=transport)
        raw = run_coro_safely(client.chat_json(CLAUSE_DRAFT_SYSTEM_PROMPT, prompt_payload))
    except Exception as exc:
        return {
            "enabled": True,
            "status": "error",
            "stance": clean_stance,
            "provider": cfg.provider,
            "model": cfg.model,
            "elapsed_seconds": round(time.perf_counter() - started, 3),
            "targets": targets,
            "blank_slots": blanks,
            "message": redact_secret(str(exc), cfg.api_key) or "缺失条款起草失败，请稍后重试。",
            "summary": "",
            "drafted_clauses": [],
            "softened_overreaches_count": 0,
        }

    elapsed = round(time.perf_counter() - started, 3)
    parsed = raw.get("data") if isinstance(raw, dict) else {}
    normalized, softened = _normalize_drafted_clauses(parsed)
    usage = raw.get("usage") if isinstance(raw, dict) and isinstance(raw.get("usage"), dict) else {}
    return {
        "enabled": True,
        "status": "success",
        "stance": clean_stance,
        "stance_label": _STANCE_LABELS[clean_stance],
        "provider": cfg.provider,
        "model": str((raw or {}).get("model") or cfg.model),
        "elapsed_seconds": elapsed,
        "targets": targets,
        "blank_slots": blanks,
        "usage": {
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
        },
        **normalized,
        "softened_overreaches_count": softened,
        "disclaimer": CLAUSE_DRAFT_DISCLAIMER,
    }


def render_clause_draft_html(result: dict[str, Any] | None) -> str:
    """将起草的缺失补全条款渲染为安全 HTML。"""
    if not isinstance(result, dict) or not str(result.get("status") or "").strip():
        return '<div class="od-draft-empty">点击上方「一键起草缺失条款（大模型）」，将为所选缺失维度生成可直接合并写入定稿的合规条款草案。</div>'
    status = str(result.get("status") or "")
    if status in {"disabled", "error"}:
        cls = "is-error" if status == "error" else "is-disabled"
        return (
            f'<section class="od-draft-panel {cls}">'
            '<h3>大模型缺失条款一键起草</h3>'
            f'<p>{escape(str(result.get("message") or "未启动起草。"))}</p>'
            '</section>'
        )

    clauses = result.get("drafted_clauses") or []
    usage = result.get("usage") or {}
    tokens = usage.get("total_tokens")
    token_txt = f" | Token：{int(tokens)}" if isinstance(tokens, int) else ""

    cards_html = ""
    if clauses:
        cards = []
        for idx, c in enumerate(clauses, 1):
            cards.append(
                '<article class="od-draft-card">'
                '<div class="od-draft-card-head">'
                f'<strong>{idx}. {escape(str(c.get("title") or ""))}</strong>'
                f'<span class="od-qa-badge">{escape(str(c.get("dimension") or ""))}</span>'
                '</div>'
                f'<pre class="od-qa-proposed">{escape(str(c.get("clause_text") or ""))}</pre>'
                + (f'<p class="od-qa-tip">补全依据：{escape(str(c.get("rationale") or ""))}</p>' if c.get("rationale") else "")
                + (f'<p class="od-qa-tip">沟通话术：{escape(str(c.get("negotiation_note") or ""))}</p>' if c.get("negotiation_note") else "")
                + '</article>'
            )
        cards_html = '<div class="od-draft-list">' + "".join(cards) + "</div>"
    else:
        cards_html = '<p class="od-draft-empty">本次未生成新的补全条款。</p>'

    return (
        '<section class="od-draft-panel">'
        '<header class="od-draft-head">'
        '<div><h3>大模型缺失必备条款补全草案</h3>'
        f'<div class="od-qa-meta">模型：{escape(str(result.get("provider") or ""))} / {escape(str(result.get("model") or ""))} | '
        f'共起草 {len(clauses)} 条 | 耗时：{result.get("elapsed_seconds", "—")} s{escape(token_txt)}</div></div>'
        '<span class="od-qa-guard">已通过越权柔化与占位符提示护栏</span>'
        '</header>'
        + (f'<div class="od-conflict-summary"><strong>补全思路：</strong>{escape(str(result.get("summary") or ""))}</div>' if result.get("summary") else "")
        + f'{cards_html}'
        f'<p class="od-qa-disclaimer">{escape(str(result.get("disclaimer") or CLAUSE_DRAFT_DISCLAIMER))}</p>'
        '</section>'
    )
