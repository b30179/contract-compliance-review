"""对外谈判沟通函与分级修改说明（P0红线必改/P1可协商让步/P2建议补充）生成与导出模块。"""
from __future__ import annotations

from html import escape
from io import BytesIO
import re
import time
from typing import Any

from docx import Document
import httpx

from src.services.llm_engine import LLMJsonClient, LLMRuntimeConfig, redact_secret, run_coro_safely


NEGOTIATION_LETTER_DISCLAIMER = (
    "本对外谈判沟通函与分级修改清单由大模型基于本次合同审查与改写结果整理，仅供参考草拟；"
    "正式发出前请法务及业务负责人结合商业目标确认具体让步边界。"
)

TONE_LABELS: dict[str, str] = {
    "balanced": "专业平和（推荐）",
    "firm": "坚定底线",
    "collaborative": "合作共赢",
}

_STANCE_DESC: dict[str, str] = {
    "neutral": "中立审校（平衡双方权利义务与核心风险边界）",
    "party_a": "我方为甲方（坚持交付验收、违约追偿与我方管辖底线）",
    "party_b": "我方为乙方（坚持付款确定性、责任上限保护与合理救济期）",
}

MAX_FACTS_ITEMS = 8
_OVERREACH_RE = re.compile(r"必然违法|肯定无效|必定败诉|肯定败诉|100[%％](?:违法|有效|无效|胜诉|败诉)|绝对违法|绝对无效|构成犯罪")
_SOFTENED_REPLACEMENT = "存在较高潜在合规与履约失衡风险（建议双方协商调整）"

NEGOTIATION_SYSTEM_PROMPT = """你是资深企业商事法务谈判顾问（Commercial Contract Negotiation Counsel）。
请只返回一个合法 JSON 对象，不要输出 Markdown 代码块或任何额外解释文字。

你会收到合同审查的客观事实底稿（合同名称、场景、我方立场、指定沟通语气、对手方称呼、高风险命中规则、已拟定的改写条款及退让底线 fallback_compromise、以及待补充缺失条款清单）。
请直接起草一封结构清晰、可直接发送给合同对方（邮件或函件）的中文《对外谈判沟通函与分级修改说明》。

严格约束：
1. 必须按三级优先级清晰分类：
   - p0_must_change：红线必改项（重大风险/核心利益底线，必须书面调整后方可签约）；
   - p1_negotiable：可协商平衡项（明确我方优先改稿方案与内部可接受的互惠调整余地，但对对方函件话术保持开放协商）；
   - p2_additions：建议补充完善项（缺失必备条款的补全建议）。
2. 所有依据必须锚定输入 facts_payload，不得编造不存在的违约金比例、法律文号或合同金额。
3. 严禁输出“必然违法”“肯定无效”“100%败诉”等绝对化或攻击性言辞，体现专业商务谈判素养。

输出 JSON 结构：
{
  "subject": "邮件主题（如：关于《XXX合同》初审修订意见与签约沟通）",
  "salutation": "称呼（如：尊敬的XXX法务及商务团队：）",
  "opening": "开场白（简述双方合作意愿与本次修订总体思路）",
  "p0_must_change": [
    {
      "title": "条款与事项标题",
      "original_excerpt": "涉及原文焦点摘录",
      "requested_change": "我方明确修改诉求及建议替换条款",
      "commercial_reason": "向对方解释的公平性/合规依据"
    }
  ],
  "p1_negotiable": [
    {
      "title": "可协商事项标题",
      "preferred_change": "我方优选修订方案",
      "fallback_option": "可协商平衡方向/互惠条件（参考底线）",
      "negotiation_note": "对外沟通说辞要点"
    }
  ],
  "p2_additions": [
    {
      "title": "建议补充条款名称",
      "summary": "补全理由与主要内容建议"
    }
  ],
  "closing": "结尾落款与下一步推进邀请"
}"""


def _soften(value: Any) -> tuple[str, int]:
    text = str(value or "").strip()
    if not text:
        return "", 0
    return _OVERREACH_RE.subn(_SOFTENED_REPLACEMENT, text)


def build_negotiation_facts(
    review_payload: dict[str, Any],
    *,
    selected_rewrite_indices: list[int] | None = None,
    drafted_clauses: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """从当前审查快照确定性提取可用于对外谈判函的事实底稿。"""
    rule_result = review_payload.get("rule_result") or {}
    comp_res = rule_result.get("compliance_result") or {}
    findings = [f for f in (comp_res.get("findings") or []) if isinstance(f, dict)]
    rule_signals: list[dict[str, Any]] = []
    for f in findings:
        if f.get("risk_level") not in {"高", "中"}:
            continue
        rule_ids = [str(r.get("rule_id") or "") for r in (f.get("matched_rules") or []) if isinstance(r, dict) and r.get("rule_id")]
        rule_signals.append({
            "clause_index": f.get("clause_index"),
            "risk_level": f.get("risk_level"),
            "clause_type": f.get("clause_type") or "一般条款",
            "rule_ids": rule_ids,
            "excerpt": str(f.get("text") or "")[:180],
        })
        if len(rule_signals) >= MAX_FACTS_ITEMS:
            break

    llm_ma = review_payload.get("llm_multi_agent") or {}
    raw_rewrites = [
        rw for rw in (llm_ma.get("rewrites") or [])
        if isinstance(rw, dict)
        and rw.get("guardrail_rejected") is not True
        and str(rw.get("guardrail_status") or "").lower() != "rejected"
    ]
    if selected_rewrite_indices is not None:
        picked_set = {int(i) for i in selected_rewrite_indices if isinstance(i, int) or str(i).isdigit()}
        chosen_rewrites = [rw for idx, rw in enumerate(raw_rewrites) if idx in picked_set]
    else:
        chosen_rewrites = raw_rewrites

    rewrites_summary = [
        {
            "clause_index": rw.get("clause_index"),
            "target_label": str(rw.get("target_label") or "条款修订"),
            "original_excerpt": str(rw.get("original_excerpt") or "")[:180],
            "proposed_clause": str(rw.get("proposed_clause") or "")[:400],
            "fallback_compromise": str(rw.get("fallback_compromise") or "")[:240],
        }
        for rw in chosen_rewrites[:MAX_FACTS_ITEMS]
    ]

    semantic_findings = [
        {
            "clause_index": sf.get("clause_index"),
            "risk_level": sf.get("risk_level"),
            "risk_title": str(sf.get("risk_title") or ""),
            "evidence": str(sf.get("evidence") or "")[:160],
            "negotiation_note": str(sf.get("negotiation_note") or "")[:200],
        }
        for sf in (llm_ma.get("semantic_findings") or [])[:MAX_FACTS_ITEMS]
        if isinstance(sf, dict) and not sf.get("guardrail_rejected")
    ]

    comp_audit = review_payload.get("completeness_result") or {}
    missing_labels = [
        str(item.get("label") or "").strip()
        for item in (comp_audit.get("items") or [])
        if isinstance(item, dict) and item.get("status") == "missing" and item.get("label")
    ]
    clean_drafts = [
        {
            "dimension": str(d.get("dimension") or ""),
            "title": str(d.get("title") or ""),
            "clause_text": str(d.get("clause_text") or "")[:320],
        }
        for d in (drafted_clauses or [])[:6]
        if isinstance(d, dict) and str(d.get("clause_text") or "").strip()
    ]

    return {
        "filename": str(review_payload.get("filename") or "待审合同"),
        "scenario": str(review_payload.get("scenario") or comp_audit.get("scenario") or "通用商事合同"),
        "parties": ((review_payload.get("stance_result") or {}).get("parties")) or {},
        "rule_signals": rule_signals,
        "semantic_findings": semantic_findings,
        "selected_rewrites": rewrites_summary,
        "missing_labels": missing_labels[:8],
        "drafted_clauses": clean_drafts,
    }


def _compose_full_email(data: dict[str, Any]) -> str:
    lines: list[str] = [
        f"主题：{data.get('subject') or ''}",
        "",
        str(data.get("salutation") or ""),
        "",
        str(data.get("opening") or ""),
        "",
    ]
    if data.get("p0_must_change"):
        lines.append("【一、核心红线必改项（P0）】")
        for idx, item in enumerate(data["p0_must_change"], 1):
            lines.append(f"{idx}. {item.get('title', '')}")
            if item.get("original_excerpt"):
                lines.append(f"   - 涉及原文：{item['original_excerpt']}")
            lines.append(f"   - 修改建议：{item.get('requested_change', '')}")
            if item.get("commercial_reason"):
                lines.append(f"   - 说明依据：{item['commercial_reason']}")
        lines.append("")
    if data.get("p1_negotiable"):
        lines.append("【二、可协商平衡项（P1）】")
        for idx, item in enumerate(data["p1_negotiable"], 1):
            lines.append(f"{idx}. {item.get('title', '')}")
            lines.append(f"   - 建议方案：{item.get('preferred_change', '')}")
            if item.get("fallback_option"):
                lines.append(f"   - 协商空间：{item['fallback_option']}")
            if item.get("negotiation_note"):
                lines.append(f"   - 沟通说明：{item['negotiation_note']}")
        lines.append("")
    if data.get("p2_additions"):
        lines.append("【三、建议补充完善项（P2）】")
        for idx, item in enumerate(data["p2_additions"], 1):
            lines.append(f"{idx}. {item.get('title', '')}：{item.get('summary', '')}")
        lines.append("")
    lines.append(str(data.get("closing") or ""))
    return "\n".join(lines).strip()


def _normalize_letter(raw_payload: Any) -> tuple[dict[str, Any], int]:
    payload = raw_payload if isinstance(raw_payload, dict) else {}
    softened = 0

    subject, c1 = _soften(payload.get("subject") or "关于合同条款修订建议的沟通函")
    salutation, c2 = _soften(payload.get("salutation") or "尊敬的贵司商务与法务团队：")
    opening, c3 = _soften(payload.get("opening") or "")
    closing, c4 = _soften(payload.get("closing") or "期待与贵方进一步沟通确认上述修改后尽快推进签署。")
    softened += c1 + c2 + c3 + c4

    p0: list[dict[str, str]] = []
    for row in (payload.get("p0_must_change") or [])[:6]:
        if not isinstance(row, dict):
            continue
        t, s1 = _soften(row.get("title") or "")
        ex, s2 = _soften(row.get("original_excerpt") or "")
        req, s3 = _soften(row.get("requested_change") or "")
        rsn, s4 = _soften(row.get("commercial_reason") or "")
        softened += s1 + s2 + s3 + s4
        if t or req:
            p0.append({"title": t, "original_excerpt": ex, "requested_change": req, "commercial_reason": rsn})

    p1: list[dict[str, str]] = []
    for row in (payload.get("p1_negotiable") or [])[:6]:
        if not isinstance(row, dict):
            continue
        t, s1 = _soften(row.get("title") or "")
        pref, s2 = _soften(row.get("preferred_change") or "")
        fb, s3 = _soften(row.get("fallback_option") or "")
        note, s4 = _soften(row.get("negotiation_note") or "")
        softened += s1 + s2 + s3 + s4
        if t or pref:
            p1.append({"title": t, "preferred_change": pref, "fallback_option": fb, "negotiation_note": note})

    p2: list[dict[str, str]] = []
    for row in (payload.get("p2_additions") or [])[:6]:
        if not isinstance(row, dict):
            continue
        t, s1 = _soften(row.get("title") or "")
        sm, s2 = _soften(row.get("summary") or "")
        softened += s1 + s2
        if t or sm:
            p2.append({"title": t, "summary": sm})

    normalized = {
        "subject": subject,
        "salutation": salutation,
        "opening": opening,
        "p0_must_change": p0,
        "p1_negotiable": p1,
        "p2_additions": p2,
        "closing": closing,
    }
    normalized["full_email_text"] = _compose_full_email(normalized)
    return normalized, softened


def generate_negotiation_letter(
    review_payload: dict[str, Any],
    *,
    stance: str = "neutral",
    tone: str = "balanced",
    counterparty_name: str = "",
    selected_rewrite_indices: list[int] | None = None,
    drafted_clauses: list[dict[str, Any]] | None = None,
    config: LLMRuntimeConfig | None = None,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """基于审查事实与选定改写按需生成对外谈判沟通函与分级修改清单。"""
    clean_stance = stance if stance in _STANCE_DESC else "neutral"
    clean_tone = tone if tone in TONE_LABELS else "balanced"
    clean_counterparty = str(counterparty_name or "").strip()[:80]
    facts = build_negotiation_facts(
        review_payload,
        selected_rewrite_indices=selected_rewrite_indices,
        drafted_clauses=drafted_clauses,
    )

    cfg = config or LLMRuntimeConfig.from_environment()
    if not cfg.enabled or not cfg.api_key:
        return {
            "enabled": False,
            "status": "disabled",
            "stance": clean_stance,
            "tone": clean_tone,
            "provider": cfg.provider,
            "model": cfg.model,
            "facts": facts,
            "message": "当前未开启云端大模型或缺少可用密钥，无法生成大模型对外谈判沟通函。",
            "subject": "",
            "salutation": "",
            "opening": "",
            "p0_must_change": [],
            "p1_negotiable": [],
            "p2_additions": [],
            "closing": "",
            "full_email_text": "",
            "softened_overreaches_count": 0,
        }

    prompt_payload = {
        "stance": clean_stance,
        "stance_description": _STANCE_DESC[clean_stance],
        "tone": clean_tone,
        "tone_description": TONE_LABELS[clean_tone],
        "counterparty_name": clean_counterparty or "对方团队",
        "facts_payload": facts,
    }
    started = time.perf_counter()
    try:
        client = LLMJsonClient(cfg, transport=transport)
        raw = run_coro_safely(client.chat_json(NEGOTIATION_SYSTEM_PROMPT, prompt_payload))
    except Exception as exc:
        return {
            "enabled": True,
            "status": "error",
            "stance": clean_stance,
            "tone": clean_tone,
            "provider": cfg.provider,
            "model": cfg.model,
            "elapsed_seconds": round(time.perf_counter() - started, 3),
            "facts": facts,
            "message": redact_secret(str(exc), cfg.api_key) or "谈判沟通函生成失败，请稍后重试。",
            "subject": "",
            "salutation": "",
            "opening": "",
            "p0_must_change": [],
            "p1_negotiable": [],
            "p2_additions": [],
            "closing": "",
            "full_email_text": "",
            "softened_overreaches_count": 0,
        }

    elapsed = round(time.perf_counter() - started, 3)
    parsed = raw.get("data") if isinstance(raw, dict) else {}
    normalized, softened = _normalize_letter(parsed)
    usage = raw.get("usage") if isinstance(raw, dict) and isinstance(raw.get("usage"), dict) else {}
    return {
        "enabled": True,
        "status": "success",
        "stance": clean_stance,
        "tone": clean_tone,
        "tone_label": TONE_LABELS[clean_tone],
        "counterparty_name": clean_counterparty,
        "provider": cfg.provider,
        "model": str((raw or {}).get("model") or cfg.model),
        "elapsed_seconds": elapsed,
        "usage": {
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
        },
        "facts": facts,
        **normalized,
        "softened_overreaches_count": softened,
        "disclaimer": NEGOTIATION_LETTER_DISCLAIMER,
    }


def render_negotiation_letter_html(letter: dict[str, Any] | None) -> str:
    """将对外谈判沟通函渲染为安全 HTML。"""
    if not isinstance(letter, dict) or not str(letter.get("status") or "").strip():
        return '<div class="od-neg-empty">选择沟通立场与语气并点击「生成对外谈判沟通函」，将自动归类红线必改项、可协商项与建议补充项。</div>'

    status = str(letter.get("status") or "")
    if status in {"disabled", "error"}:
        cls = "is-error" if status == "error" else "is-disabled"
        return (
            f'<section class="od-neg-panel {cls}">'
            '<h3>大模型对外谈判沟通函</h3>'
            f'<p>{escape(str(letter.get("message") or "未生成谈判沟通函。"))}</p>'
            '</section>'
        )

    usage = letter.get("usage") or {}
    tokens = usage.get("total_tokens")
    token_txt = f" | Token：{int(tokens)}" if isinstance(tokens, int) else ""

    def _section_cards(items: list[dict[str, Any]], kind: str, heading: str) -> str:
        if not items:
            return ""
        cards: list[str] = []
        for idx, row in enumerate(items, 1):
            if kind == "p0":
                body = (
                    (f'<p class="od-qa-tip"><strong>涉及原文：</strong>{escape(str(row.get("original_excerpt") or ""))}</p>' if row.get("original_excerpt") else "")
                    + f'<p><strong>我方诉求：</strong>{escape(str(row.get("requested_change") or ""))}</p>'
                    + (f'<p class="od-qa-tip">说明依据：{escape(str(row.get("commercial_reason") or ""))}</p>' if row.get("commercial_reason") else "")
                )
            elif kind == "p1":
                body = (
                    f'<p><strong>优选方案：</strong>{escape(str(row.get("preferred_change") or ""))}</p>'
                    + (f'<p><strong>协商与让步空间：</strong>{escape(str(row.get("fallback_option") or ""))}</p>' if row.get("fallback_option") else "")
                    + (f'<p class="od-qa-tip">话术要点：{escape(str(row.get("negotiation_note") or ""))}</p>' if row.get("negotiation_note") else "")
                )
            else:
                body = f'<p>{escape(str(row.get("summary") or ""))}</p>'
            cards.append(
                f'<article class="od-neg-card is-{kind}">'
                f'<strong>{idx}. {escape(str(row.get("title") or ""))}</strong>'
                f'{body}'
                '</article>'
            )
        return f'<div class="od-brief-sec"><h4>{escape(heading)}</h4><div class="od-neg-grid">{"".join(cards)}</div></div>'

    p0_html = _section_cards(letter.get("p0_must_change") or [], "p0", "P0 · 核心红线必改项")
    p1_html = _section_cards(letter.get("p1_negotiable") or [], "p1", "P1 · 可协商平衡项（附协商余地）")
    p2_html = _section_cards(letter.get("p2_additions") or [], "p2", "P2 · 建议补充完善项")

    return (
        '<section class="od-neg-panel">'
        '<header class="od-conflict-head">'
        '<div><h3>大模型对外谈判沟通函与分级修改清单</h3>'
        f'<div class="od-qa-meta">语气：{escape(str(letter.get("tone_label") or letter.get("tone") or "balanced"))} | '
        f'模型：{escape(str(letter.get("provider") or ""))} / {escape(str(letter.get("model") or ""))} | '
        f'耗时：{letter.get("elapsed_seconds", "—")} s{escape(token_txt)}</div></div>'
        '<span class="od-qa-guard">已通过越权词句柔化与事实锚定</span>'
        '</header>'
        f'<div class="od-conflict-summary"><strong>邮件主题：</strong>{escape(str(letter.get("subject") or ""))}</div>'
        f'<div class="od-neg-letter-intro"><p>{escape(str(letter.get("salutation") or ""))}</p>'
        f'<p>{escape(str(letter.get("opening") or ""))}</p></div>'
        f'{p0_html}{p1_html}{p2_html}'
        f'<p class="od-neg-closing">{escape(str(letter.get("closing") or ""))}</p>'
        f'<p class="od-qa-disclaimer">{escape(str(letter.get("disclaimer") or NEGOTIATION_LETTER_DISCLAIMER))}</p>'
        '</section>'
    )


def render_negotiation_letter_markdown(letter: dict[str, Any]) -> str:
    """将对外谈判沟通函导出为标准 Markdown。"""
    lines = [
        "# 对外谈判沟通函与分级修改说明",
        "",
        f"- **邮件主题**：{letter.get('subject') or ''}",
        f"- **语气口径**：{letter.get('tone_label') or letter.get('tone') or ''}",
        f"- **模型来源**：{letter.get('provider') or ''} / {letter.get('model') or ''}",
        "",
        "## 正文邮件草稿（可直接复制发送）",
        "",
        "```text",
        str(letter.get("full_email_text") or ""),
        "```",
        "",
        f"> {letter.get('disclaimer') or NEGOTIATION_LETTER_DISCLAIMER}",
    ]
    return "\n".join(lines).strip() + "\n"


def build_negotiation_letter_docx(letter: dict[str, Any]) -> bytes:
    """将对外谈判沟通函导出为 Word (.docx) 字节流。"""
    doc = Document()
    doc.add_heading("对外谈判沟通函与分级修改说明", level=1)
    doc.add_paragraph(f"邮件主题：{letter.get('subject') or ''}")
    doc.add_paragraph(f"沟通语气：{letter.get('tone_label') or letter.get('tone') or ''} | 模型：{letter.get('provider') or ''} / {letter.get('model') or ''}")

    doc.add_paragraph(str(letter.get("salutation") or ""))
    doc.add_paragraph(str(letter.get("opening") or ""))

    if letter.get("p0_must_change"):
        doc.add_heading("一、核心红线必改项（P0）", level=2)
        for item in letter["p0_must_change"]:
            p = doc.add_paragraph(style="List Bullet")
            p.add_run(f"{item.get('title', '')}：").bold = True
            p.add_run(f"修改诉求：{item.get('requested_change', '')}（依据：{item.get('commercial_reason', '')}）")

    if letter.get("p1_negotiable"):
        doc.add_heading("二、可协商平衡项（P1）", level=2)
        for item in letter["p1_negotiable"]:
            p = doc.add_paragraph(style="List Bullet")
            p.add_run(f"{item.get('title', '')}：").bold = True
            p.add_run(f"优选方案：{item.get('preferred_change', '')}；协商余地：{item.get('fallback_option', '')}")

    if letter.get("p2_additions"):
        doc.add_heading("三、建议补充完善项（P2）", level=2)
        for item in letter["p2_additions"]:
            p = doc.add_paragraph(style="List Bullet")
            p.add_run(f"{item.get('title', '')}：").bold = True
            p.add_run(str(item.get("summary") or ""))

    doc.add_paragraph(str(letter.get("closing") or ""))
    doc.add_paragraph(str(letter.get("disclaimer") or NEGOTIATION_LETTER_DISCLAIMER))
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
