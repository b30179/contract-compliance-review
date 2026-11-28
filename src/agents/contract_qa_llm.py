"""报告页交互式条款/合同法务追问助手（按需调用 + 原文引用锚定护栏）。"""
from __future__ import annotations

from html import escape
import re
import time
from typing import Any

import httpx

from src.services.llm_engine import LLMJsonClient, LLMRuntimeConfig, redact_secret, run_coro_safely


CONTRACT_QA_DISCLAIMER = (
    "交互式条款追问已通过原文连续子串锚定与越权柔化护栏，引用均核对自当前合同正文；仅作辅助参考，不构成正式法律意见。"
)

MAX_QA_QUESTION_CHARS = 1000
MAX_QA_CONTEXT_CHARS = 14000
_OVERREACH_RE = re.compile(r"必然违法|肯定无效|必定败诉|肯定败诉|100[%％](?:违法|有效|无效|胜诉|败诉)|绝对违法|绝对无效|构成犯罪|绝对有效")
_SOFTENED_REPLACEMENT = "存在较高法律风险（待人工/法务复核）"

QUICK_QA_PRESETS: tuple[dict[str, str], ...] = (
    {
        "id": "fallback_limit",
        "label": "不肯删如何加兜底限制",
        "question": "如果对方坚持不删除本合同中的高风险或单方倾斜条款，我方应如何增加最小化的兜底限制条件与责任上限？",
    },
    {
        "id": "gentle_vs_firm",
        "label": "生成温和/强硬两版改写",
        "question": "针对本合同中最核心的违约责任或赔偿条款，请分别提供一版温和折中表述和一版强硬保护表述，并说明谈判适用场景。",
    },
    {
        "id": "missing_protection",
        "label": "排查保密/知产/管辖遗漏",
        "question": "请结合本合同正文，核查在保密义务、知识产权归属、验收标准及争议解决管辖方面是否存在遗漏或对我方不利的隐患。",
    },
)

_STANCE_DESCRIPTIONS = {
    "neutral": "中立审校（平衡评估双方风险与商业合理性）",
    "party_a": "我方为甲方（重点保护付款主动权、交付验收把控与违约追偿）",
    "party_b": "我方为乙方（重点控制无限连带责任、回款周期与单方扣款/解除风险）",
}

CONTRACT_QA_SYSTEM_PROMPT = """你是资深商事合同审查与谈判顾问（Interactive Grounded Legal Q&A Agent）。
请只返回一个合法 JSON 对象，不要输出 Markdown 代码块或任何额外解释文字。

你会收到：当前合同正文与条款列表、前置规则/红线命中、候选法条、用户关注的特定条款（如有）、谈判立场以及历史问答摘要。
请直接、务实、可落地地回答用户问题，给出商业谈判替代话术或最小可接受修改文本。

严格约束：
1. cited_clauses 中的每一条 clause_excerpt，必须是合同正文中真实出现的连续原文片段，严禁捏造、改写原句伪装原文。
2. 若用户问及合同未写明的内容（如无保密条款、无验收期限），应在 direct_answer 中明确说明“合同原文未见相关约定”，不要强行编造原文引用。
3. 严禁输出“必然违法”“肯定无效”“必定败诉”“100%”“绝对违法”“构成犯罪”等绝对化定性词。
4. suggested_clauses 中的 proposed_text 应可直接复制替换或追加到合同中，保持严谨中文合同用语。

输出 JSON 结构：
{
  "direct_answer": "针对用户问题的直接、清晰结论与实操建议",
  "cited_clauses": [
    {
      "clause_label": "例如：第 3 条 违约责任",
      "clause_excerpt": "合同原文真实连续片段",
      "relevance": "该原文与问题的关联说明"
    }
  ],
  "suggested_clauses": [
    {
      "style": "温和折中版|强硬保护版|最小兜底版",
      "target": "建议修改或补充的位置",
      "proposed_text": "可直接放入合同的替代或补充条款全文",
      "negotiation_tip": "与对方沟通该版本的谈判理由"
    }
  ],
  "follow_up_questions": ["可继续追问的问题1", "可继续追问的问题2"],
  "caveats": ["适用提醒或需核实事实1"]
}"""


def _compact(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or ""))


def _soften_text(value: Any) -> tuple[str, int]:
    text = str(value or "").strip()
    if not text:
        return "", 0
    replaced, count = _OVERREACH_RE.subn(_SOFTENED_REPLACEMENT, text)
    return replaced, count


def _excerpt_grounded(excerpt: str, source_text: str) -> bool:
    needle = _compact(excerpt)
    if not needle:
        return False
    haystack = _compact(source_text)
    if not haystack:
        return False
    return needle in haystack


def verify_contract_qa_output(raw_payload: Any, source_text: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """对追问回复执行合同原文连续子串锚定校验与越权断言柔化。"""
    payload = raw_payload if isinstance(raw_payload, dict) else {}
    total_raw_citations = 0
    verified_citations = 0
    rejected_citations = 0
    softened = 0

    direct_answer, c_ans = _soften_text(payload.get("direct_answer") or "")
    softened += c_ans

    cited: list[dict[str, str]] = []
    for row in payload.get("cited_clauses") or []:
        if not isinstance(row, dict):
            continue
        excerpt = str(row.get("clause_excerpt") or "").strip()
        if not excerpt:
            continue
        total_raw_citations += 1
        if not _excerpt_grounded(excerpt, source_text):
            rejected_citations += 1
            continue
        label, c1 = _soften_text(row.get("clause_label") or "合同原文")
        relevance, c2 = _soften_text(row.get("relevance") or "")
        softened += c1 + c2
        verified_citations += 1
        cited.append({
            "clause_label": label or "合同原文",
            "clause_excerpt": excerpt,
            "relevance": relevance,
        })

    suggested: list[dict[str, str]] = []
    for row in payload.get("suggested_clauses") or []:
        if not isinstance(row, dict):
            continue
        proposed, c1 = _soften_text(row.get("proposed_text") or "")
        if not proposed:
            continue
        style, c2 = _soften_text(row.get("style") or "建议改写版")
        target, c3 = _soften_text(row.get("target") or "对应条款")
        tip, c4 = _soften_text(row.get("negotiation_tip") or "")
        softened += c1 + c2 + c3 + c4
        suggested.append({
            "style": style,
            "target": target,
            "proposed_text": proposed,
            "negotiation_tip": tip,
        })

    follow_ups: list[str] = []
    for item in (payload.get("follow_up_questions") or [])[:4]:
        clean, c = _soften_text(item)
        softened += c
        if clean:
            follow_ups.append(clean)

    caveats: list[str] = []
    for item in (payload.get("caveats") or [])[:4]:
        clean, c = _soften_text(item)
        softened += c
        if clean:
            caveats.append(clean)

    pass_rate = round(verified_citations / total_raw_citations, 4) if total_raw_citations > 0 else 1.0
    audit = {
        "total_raw_citations": total_raw_citations,
        "verified_citations": verified_citations,
        "rejected_citations": rejected_citations,
        "softened_overreaches_count": softened,
        "grounding_pass_rate": pass_rate,
    }
    return {
        "direct_answer": direct_answer,
        "cited_clauses": cited[:8],
        "suggested_clauses": suggested[:6],
        "follow_up_questions": follow_ups,
        "caveats": caveats,
    }, audit


def _build_qa_context(
    review_payload: dict[str, Any],
    question: str,
    *,
    clause_index: int | None,
    stance: str,
    history: list[dict[str, Any]] | None,
) -> tuple[str, dict[str, Any]]:
    rule_result = review_payload.get("rule_result") or {}
    source_text = str(rule_result.get("text") or "").strip()
    clauses = list(rule_result.get("clauses") or [])
    findings = list((rule_result.get("compliance_result") or {}).get("findings") or [])
    custom_matches = list((review_payload.get("custom_rules_result") or {}).get("matches") or [])

    target_clause = None
    if isinstance(clause_index, int) and not isinstance(clause_index, bool) and 0 <= clause_index < len(clauses):
        c = clauses[clause_index]
        target_clause = {
            "clause_number": clause_index + 1,
            "category": c.get("category"),
            "text": str(c.get("text") or "")[:1200],
        }

    findings_brief = [
        {
            "clause_number": (f.get("clause_index") + 1) if isinstance(f.get("clause_index"), int) else None,
            "risk_level": f.get("risk_level"),
            "rules": [r.get("rule_id") for r in (f.get("matched_rules") or [])],
            "laws": [
                str(law.get("title") or law.get("law_name") or "")
                for law in (f.get("law_references") or [])[:2]
                if isinstance(law, dict)
            ],
            "excerpt": str(f.get("text") or "")[:240],
        }
        for f in findings[:12]
        if isinstance(f, dict)
    ]

    compact_history = []
    for turn in (history or [])[-4:]:
        if isinstance(turn, dict) and turn.get("question"):
            compact_history.append({
                "question": str(turn.get("question") or "")[:300],
                "answer_summary": str(turn.get("direct_answer") or "")[:400],
            })

    clipped_text = source_text[:MAX_QA_CONTEXT_CHARS]
    if len(source_text) > MAX_QA_CONTEXT_CHARS:
        clipped_text += "\n...（后文已按预算截断）"

    prompt_payload = {
        "contract_filename": review_payload.get("filename") or "当前合同",
        "scenario": review_payload.get("scenario") or "未指定",
        "stance": stance,
        "stance_instruction": _STANCE_DESCRIPTIONS.get(stance, _STANCE_DESCRIPTIONS["neutral"]),
        "target_clause": target_clause,
        "rule_findings": findings_brief,
        "custom_rule_hits": [
            {"name": m.get("name"), "excerpt": m.get("excerpt"), "advice": m.get("advice")}
            for m in custom_matches[:6]
            if isinstance(m, dict)
        ],
        "recent_qa_history": compact_history,
        "user_question": question,
        "contract_text": clipped_text,
    }
    return source_text, prompt_payload


def ask_contract_question(
    review_payload: dict[str, Any],
    question: str,
    *,
    clause_index: int | None = None,
    stance: str = "neutral",
    history: list[dict[str, Any]] | None = None,
    config: LLMRuntimeConfig | None = None,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """针对当前审查合同按需执行交互式大模型法务追问。"""
    clean_q = str(question or "").strip()
    if not clean_q:
        raise ValueError("请输入要追问的合同问题。")
    if len(clean_q) > MAX_QA_QUESTION_CHARS:
        raise ValueError(f"单次追问请控制在 {MAX_QA_QUESTION_CHARS} 字以内。")

    clean_stance = stance if stance in _STANCE_DESCRIPTIONS else "neutral"
    cfg = config or LLMRuntimeConfig.from_environment()
    if not cfg.enabled or not cfg.api_key:
        return {
            "enabled": False,
            "status": "disabled",
            "question": clean_q,
            "stance": clean_stance,
            "clause_index": clause_index,
            "provider": cfg.provider,
            "model": cfg.model,
            "message": "当前未开启云端大模型或未检测到可用密钥，请启用后使用条款交互追问助手。",
            "direct_answer": "",
            "cited_clauses": [],
            "suggested_clauses": [],
            "follow_up_questions": [],
            "caveats": [],
            "guardrail_audit": {
                "total_raw_citations": 0,
                "verified_citations": 0,
                "rejected_citations": 0,
                "softened_overreaches_count": 0,
                "grounding_pass_rate": 1.0,
            },
        }

    source_text, prompt_payload = _build_qa_context(
        review_payload,
        clean_q,
        clause_index=clause_index,
        stance=clean_stance,
        history=history,
    )
    started = time.perf_counter()
    try:
        client = LLMJsonClient(cfg, transport=transport)
        raw = run_coro_safely(client.chat_json(CONTRACT_QA_SYSTEM_PROMPT, prompt_payload))
    except Exception as exc:
        elapsed = round(time.perf_counter() - started, 3)
        return {
            "enabled": True,
            "status": "error",
            "question": clean_q,
            "stance": clean_stance,
            "clause_index": clause_index,
            "provider": cfg.provider,
            "model": cfg.model,
            "elapsed_seconds": elapsed,
            "message": redact_secret(str(exc), cfg.api_key) or "大模型追问服务暂不可用，请稍后重试。",
            "direct_answer": "",
            "cited_clauses": [],
            "suggested_clauses": [],
            "follow_up_questions": [],
            "caveats": [],
            "guardrail_audit": {
                "total_raw_citations": 0,
                "verified_citations": 0,
                "rejected_citations": 0,
                "softened_overreaches_count": 0,
                "grounding_pass_rate": 1.0,
            },
        }

    elapsed = round(time.perf_counter() - started, 3)
    parsed = raw.get("data") if isinstance(raw, dict) else {}
    verified, audit = verify_contract_qa_output(parsed, source_text)
    usage = raw.get("usage") if isinstance(raw, dict) and isinstance(raw.get("usage"), dict) else {}
    return {
        "enabled": True,
        "status": "success",
        "question": clean_q,
        "stance": clean_stance,
        "stance_label": _STANCE_DESCRIPTIONS[clean_stance],
        "clause_index": clause_index,
        "provider": cfg.provider,
        "model": str((raw or {}).get("model") or cfg.model),
        "elapsed_seconds": elapsed,
        "usage": {
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
        },
        **verified,
        "guardrail_audit": audit,
        "disclaimer": CONTRACT_QA_DISCLAIMER,
    }


def render_contract_qa_html(turns: list[dict[str, Any]] | None, *, notice_msg: str = "") -> str:
    """将多轮追问对话记录渲染为安全 HTML 面板。"""
    items = [t for t in (turns or []) if isinstance(t, dict)]
    if not items:
        hint = escape(notice_msg or "针对当前合同的某个条款、谈判让步空间或疑难遗漏，直接输入问题即可开始智能追问。")
        return (
            '<div class="od-qa-thread is-empty">'
            f'<p class="od-qa-empty-hint">{hint}</p>'
            "</div>"
        )

    blocks: list[str] = []
    if notice_msg:
        blocks.append(f'<div class="od-qa-banner">{escape(notice_msg)}</div>')

    for idx, turn in enumerate(items, 1):
        status = str(turn.get("status") or "")
        q_html = escape(str(turn.get("question") or ""))
        if status == "disabled":
            blocks.append(
                f'<article class="od-qa-turn is-disabled"><div class="od-qa-q"><strong>追问 {idx}：</strong>{q_html}</div>'
                f'<p class="od-qa-msg">{escape(str(turn.get("message") or "未开启云端大模型。"))}</p></article>'
            )
            continue
        if status == "error":
            blocks.append(
                f'<article class="od-qa-turn is-error"><div class="od-qa-q"><strong>追问 {idx}：</strong>{q_html}</div>'
                f'<p class="od-qa-msg">追问失败（已安全降级）：{escape(str(turn.get("message") or "请稍后重试"))}</p></article>'
            )
            continue

        audit = turn.get("guardrail_audit") or {}
        usage = turn.get("usage") or {}
        tokens = usage.get("total_tokens")
        token_txt = f" | Token：{int(tokens)}" if isinstance(tokens, int) else ""
        pass_rate = float(audit.get("grounding_pass_rate", 1.0)) * 100.0
        rejected = int(audit.get("rejected_citations") or 0)
        softened = int(audit.get("softened_overreaches_count") or 0)
        c_idx = turn.get("clause_index")
        scope_label = f"聚焦第 {c_idx + 1} 条" if isinstance(c_idx, int) and not isinstance(c_idx, bool) else "整份合同"

        cites_html = ""
        if turn.get("cited_clauses"):
            cite_cards = []
            for cite in turn["cited_clauses"]:
                cite_cards.append(
                    '<blockquote class="od-qa-quote">'
                    f'<div class="od-qa-quote-head">{escape(str(cite.get("clause_label") or "合同原文"))}</div>'
                    f'<p>「{escape(str(cite.get("clause_excerpt") or ""))}」</p>'
                    + (
                        f'<div class="od-qa-quote-rel">{escape(str(cite.get("relevance") or ""))}</div>'
                        if cite.get("relevance")
                        else ""
                    )
                    + "</blockquote>"
                )
            cites_html = '<div class="od-qa-sec"><h5>合同原文依据</h5>' + "".join(cite_cards) + "</div>"

        variants_html = ""
        if turn.get("suggested_clauses"):
            var_cards = []
            for sug in turn["suggested_clauses"]:
                var_cards.append(
                    '<div class="od-qa-variant">'
                    f'<div class="od-qa-variant-head"><span class="od-qa-badge">{escape(str(sug.get("style") or "建议改写"))}</span>'
                    f'<span>{escape(str(sug.get("target") or ""))}</span></div>'
                    f'<pre class="od-qa-proposed">{escape(str(sug.get("proposed_text") or ""))}</pre>'
                    + (
                        f'<p class="od-qa-tip">沟通要点：{escape(str(sug.get("negotiation_tip") or ""))}</p>'
                        if sug.get("negotiation_tip")
                        else ""
                    )
                    + "</div>"
                )
            variants_html = '<div class="od-qa-sec"><h5>可直接采纳的替代 / 补充条款建议</h5>' + "".join(var_cards) + "</div>"

        follow_html = ""
        if turn.get("follow_up_questions"):
            chips = "".join(f"<li>{escape(str(f))}</li>" for f in turn["follow_up_questions"])
            follow_html = f'<div class="od-qa-sec"><h5>延伸追问参考</h5><ul class="od-qa-list">{chips}</ul></div>'

        caveat_html = ""
        if turn.get("caveats"):
            lis = "".join(f"<li>{escape(str(c))}</li>" for c in turn["caveats"])
            caveat_html = f'<div class="od-qa-sec"><h5>注意事项</h5><ul class="od-qa-list">{lis}</ul></div>'

        blocks.append(
            '<article class="od-qa-turn">'
            '<header class="od-qa-turn-head">'
            f'<div><span class="od-qa-num">追问 {idx}</span> · <span>{escape(scope_label)}</span></div>'
            '<span class="od-qa-guard">已通过原文锚定护栏</span>'
            '</header>'
            f'<div class="od-qa-q">{q_html}</div>'
            f'<div class="od-qa-meta">模型：{escape(str(turn.get("provider") or ""))} / {escape(str(turn.get("model") or ""))} | 耗时：{turn.get("elapsed_seconds", "—")} s{escape(token_txt)} | 原文核验：{pass_rate:.1f}%（拦截 {rejected} 条，柔化 {softened} 处）</div>'
            f'<div class="od-qa-ans">{escape(str(turn.get("direct_answer") or ""))}</div>'
            f'{cites_html}{variants_html}{follow_html}{caveat_html}'
            f'<p class="od-qa-disclaimer">{escape(CONTRACT_QA_DISCLAIMER)}</p>'
            '</article>'
        )

    return '<div class="od-qa-thread">' + "".join(blocks) + "</div>"
