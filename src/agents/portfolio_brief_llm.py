"""审查统计页：管理层多合同组合风控简报大模型生成与 HTML/DOCX 导出模块。"""
from __future__ import annotations

from collections import Counter
from html import escape
from io import BytesIO
import re
import time
from typing import Any

from docx import Document
import httpx

from src.services.llm_engine import LLMJsonClient, LLMRuntimeConfig, redact_secret, run_coro_safely


PORTFOLIO_BRIEF_DISCLAIMER = (
    "管理层风控简报基于当前身份已入库并经规则/完备性核验的真实审查统计生成；统计指标来源于数据库原值，模型仅做归纳建议。"
)

BRIEF_HTML_CSP = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'"
_OVERREACH_RE = re.compile(r"必然违法|肯定无效|必定败诉|肯定败诉|100[%％](?:违法|有效|无效|胜诉|败诉)|绝对违法|绝对无效|构成犯罪")
_SOFTENED_REPLACEMENT = "存在较高潜在合规风险（待法务复核）"

PORTFOLIO_BRIEF_SYSTEM_PROMPT = """你是企业法务合规总监与商业风险治理顾问（Portfolio Risk Governance Analyst）。
请只返回一个合法 JSON 对象，不要输出 Markdown 代码块或任何额外解释文字。

你会收到当前账户真实已审查合同组合的统计事实（合同总份数、审查总次数、高风险合同数、合同场景/类型分布、高频命中规则 Top5、高频疑似缺失必备条款 Top5）。
请为管理层或业务负责人输出一份简明、客观、可落地的多合同组合治理简报。

严格约束：
1. 你引用的任何数字必须严格来自输入 verified_facts 字段，严禁臆造、夸大或改写不存在的百分比或合同数量。
2. 禁止输出“必然违法”“肯定无效”“100%败诉”等绝对化词句。
3. 给出针对高频问题的可落地公司合同模板修改方向。

输出 JSON 结构：
{
  "executive_summary": "管理层一句话到三句话组合风控总评（严格贴合事实数据）",
  "top_systemic_risks": [
    {
      "title": "高频系统性风险标题",
      "evidence_summary": "基于输入统计的真实频次与分布事实",
      "impact": "对公司业务与签约履约的主要影响"
    }
  ],
  "template_upgrade_recommendations": [
    {
      "target_scenario": "适用合同场景（如 销售/采购/通用）",
      "action": "建议统一升级的标准合同模板条款方向",
      "priority": "P0|P1|P2"
    }
  ],
  "governance_priorities": ["可执行治理建议1", "可执行治理建议2", "可执行治理建议3"]
}"""


def summarize_portfolio_facts(analytics_payload: dict[str, Any], reviews: list[dict[str, Any]]) -> dict[str, Any]:
    """从授权审查记录中确定性汇总统计硬事实，作为大模型简报唯一数字事实底稿。"""
    summary = analytics_payload.get("summary") or {}
    charts = analytics_payload.get("charts") or []
    rule_hits = Counter()
    missing_items = Counter()
    recent_titles: list[str] = []

    latest_by_contract: dict[str, dict[str, Any]] = {}
    for row in reviews or []:
        if not isinstance(row, dict) or row.get("status") != "success":
            continue
        cid = str(row.get("db_contract_id") or row.get("review_id") or "")
        if cid:
            latest_by_contract[cid] = row

    for row in latest_by_contract.values():
        fname = str(row.get("filename") or "").strip()
        if fname and len(recent_titles) < 10:
            recent_titles.append(fname)
        comp = ((row.get("rule_result") or {}).get("compliance_result") or {})
        for f in comp.get("findings") or []:
            if not isinstance(f, dict):
                continue
            for mr in f.get("matched_rules") or []:
                rid = str((mr or {}).get("rule_id") or "").strip()
                if rid:
                    rule_hits[rid] += 1
        comp_res = row.get("completeness_result") or {}
        for item in comp_res.get("items") or []:
            if isinstance(item, dict) and item.get("status") == "missing" and item.get("label"):
                missing_items[str(item["label"])] += 1

    scenario_dist = []
    for ch in charts:
        if isinstance(ch, dict) and ch.get("id") == "contract_types":
            scenario_dist = [
                {"category": str(s.get("label") or ""), "count": int(s.get("value") or 0)}
                for s in (ch.get("series") or [])
                if isinstance(s, dict)
            ]
            break

    return {
        "as_of": summary.get("as_of") or "",
        "reviewed_contracts": int(summary.get("reviewed_contracts") or len(latest_by_contract)),
        "review_count": int(summary.get("review_count") or len(reviews or [])),
        "high_risk_contracts": int(summary.get("high_risk_contracts") or 0),
        "unknown_risk_contracts": int(summary.get("unknown_risk_contracts") or 0),
        "scenario_distribution": scenario_dist,
        "top_triggered_rules": [{"rule_id": k, "hit_contracts_or_clauses": v} for k, v in rule_hits.most_common(5)],
        "top_missing_clauses": [{"clause_label": k, "missing_count": v} for k, v in missing_items.most_common(5)],
        "sample_contract_filenames": recent_titles,
    }


def _soften(value: Any) -> tuple[str, int]:
    text = str(value or "").strip()
    if not text:
        return "", 0
    return _OVERREACH_RE.subn(_SOFTENED_REPLACEMENT, text)


def _normalize_brief(raw_payload: Any) -> tuple[dict[str, Any], int]:
    payload = raw_payload if isinstance(raw_payload, dict) else {}
    softened = 0
    exec_sum, c0 = _soften(payload.get("executive_summary") or "")
    softened += c0

    risks: list[dict[str, str]] = []
    for row in (payload.get("top_systemic_risks") or [])[:5]:
        if not isinstance(row, dict):
            continue
        t, c1 = _soften(row.get("title") or "")
        ev, c2 = _soften(row.get("evidence_summary") or "")
        imp, c3 = _soften(row.get("impact") or "")
        softened += c1 + c2 + c3
        if t:
            risks.append({"title": t, "evidence_summary": ev, "impact": imp})

    upgrades: list[dict[str, str]] = []
    for row in (payload.get("template_upgrade_recommendations") or [])[:5]:
        if not isinstance(row, dict):
            continue
        sc, c1 = _soften(row.get("target_scenario") or "通用")
        act, c2 = _soften(row.get("action") or "")
        softened += c1 + c2
        prio = str(row.get("priority") or "P1").strip().upper()
        if prio not in {"P0", "P1", "P2"}:
            prio = "P1"
        if act:
            upgrades.append({"target_scenario": sc, "action": act, "priority": prio})

    priorities: list[str] = []
    for item in (payload.get("governance_priorities") or [])[:5]:
        clean, c = _soften(item)
        softened += c
        if clean:
            priorities.append(clean)

    return {
        "executive_summary": exec_sum,
        "top_systemic_risks": risks,
        "template_upgrade_recommendations": upgrades,
        "governance_priorities": priorities,
    }, softened


def generate_portfolio_brief(
    analytics_payload: dict[str, Any],
    reviews: list[dict[str, Any]],
    *,
    config: LLMRuntimeConfig | None = None,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """基于当前身份真实审查统计按需生成大模型管理层风控简报。"""
    facts = summarize_portfolio_facts(analytics_payload, reviews)
    if facts["reviewed_contracts"] <= 0:
        return {
            "enabled": False,
            "status": "empty",
            "verified_facts": facts,
            "message": "当前账户尚无已入库合同审查记录，请先上传审查合同后再生成管理层简报。",
            "executive_summary": "",
            "top_systemic_risks": [],
            "template_upgrade_recommendations": [],
            "governance_priorities": [],
            "softened_overreaches_count": 0,
        }

    cfg = config or LLMRuntimeConfig.from_environment()
    if not cfg.enabled or not cfg.api_key:
        return {
            "enabled": False,
            "status": "disabled",
            "provider": cfg.provider,
            "model": cfg.model,
            "verified_facts": facts,
            "message": "当前未开启云端大模型或缺少可用密钥，请启用后再生成大模型组合简报。",
            "executive_summary": "",
            "top_systemic_risks": [],
            "template_upgrade_recommendations": [],
            "governance_priorities": [],
            "softened_overreaches_count": 0,
        }

    started = time.perf_counter()
    try:
        client = LLMJsonClient(cfg, transport=transport)
        raw = run_coro_safely(client.chat_json(PORTFOLIO_BRIEF_SYSTEM_PROMPT, {"verified_facts": facts}))
    except Exception as exc:
        return {
            "enabled": True,
            "status": "error",
            "provider": cfg.provider,
            "model": cfg.model,
            "elapsed_seconds": round(time.perf_counter() - started, 3),
            "verified_facts": facts,
            "message": redact_secret(str(exc), cfg.api_key) or "管理层组合简报生成失败，请稍后重试。",
            "executive_summary": "",
            "top_systemic_risks": [],
            "template_upgrade_recommendations": [],
            "governance_priorities": [],
            "softened_overreaches_count": 0,
        }

    elapsed = round(time.perf_counter() - started, 3)
    parsed = raw.get("data") if isinstance(raw, dict) else {}
    normalized, softened = _normalize_brief(parsed)
    usage = raw.get("usage") if isinstance(raw, dict) and isinstance(raw.get("usage"), dict) else {}
    return {
        "enabled": True,
        "status": "success",
        "provider": cfg.provider,
        "model": str((raw or {}).get("model") or cfg.model),
        "elapsed_seconds": elapsed,
        "usage": {
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
        },
        "verified_facts": facts,
        **normalized,
        "softened_overreaches_count": softened,
        "disclaimer": PORTFOLIO_BRIEF_DISCLAIMER,
    }


def render_portfolio_brief_html(brief: dict[str, Any] | None, *, standalone: bool = False) -> str:
    """渲染管理层组合风控简报（支持内嵌面板和独立离线 HTML 下载）。"""
    if not isinstance(brief, dict):
        return ""
    status = str(brief.get("status") or "")
    facts = brief.get("verified_facts") or {}
    if status in {"disabled", "empty", "error"}:
        cls = "is-error" if status == "error" else "is-disabled"
        inner = (
            f'<section class="od-brief-panel {cls}">'
            '<h3>大模型管理层多合同风控简报</h3>'
            f'<p>{escape(str(brief.get("message") or "未生成组合简报。"))}</p>'
            '</section>'
        )
    else:
        usage = brief.get("usage") or {}
        tokens = usage.get("total_tokens")
        token_txt = f" | Token：{int(tokens)}" if isinstance(tokens, int) else ""

        facts_bar = (
            '<div class="od-brief-facts">'
            f'<div><span>已审合同数</span><strong>{int(facts.get("reviewed_contracts") or 0)}</strong></div>'
            f'<div><span>成功审查次</span><strong>{int(facts.get("review_count") or 0)}</strong></div>'
            f'<div><span>高风险合同</span><strong>{int(facts.get("high_risk_contracts") or 0)}</strong></div>'
            f'<div><span>待判定合同</span><strong>{int(facts.get("unknown_risk_contracts") or 0)}</strong></div>'
            '</div>'
        )

        risks_html = ""
        if brief.get("top_systemic_risks"):
            cards = "".join(
                '<article class="od-brief-card is-risk">'
                f'<strong>{escape(str(r.get("title") or ""))}</strong>'
                f'<p>事实依据：{escape(str(r.get("evidence_summary") or ""))}</p>'
                f'<p>业务影响：{escape(str(r.get("impact") or ""))}</p>'
                '</article>'
                for r in brief["top_systemic_risks"]
            )
            risks_html = f'<div class="od-brief-sec"><h4>高频系统性风险聚焦</h4><div class="od-brief-grid">{cards}</div></div>'

        up_html = ""
        if brief.get("template_upgrade_recommendations"):
            cards = "".join(
                '<article class="od-brief-card">'
                f'<div class="od-draft-card-head"><strong>{escape(str(u.get("target_scenario") or "通用"))}</strong>'
                f'<span class="od-qa-badge">{escape(str(u.get("priority") or "P1"))}</span></div>'
                f'<p>{escape(str(u.get("action") or ""))}</p>'
                '</article>'
                for u in brief["template_upgrade_recommendations"]
            )
            up_html = f'<div class="od-brief-sec"><h4>公司标准合同模板修订建议</h4><div class="od-brief-grid">{cards}</div></div>'

        gov_html = ""
        if brief.get("governance_priorities"):
            lis = "".join(f"<li>{escape(str(p))}</li>" for p in brief["governance_priorities"])
            gov_html = f'<div class="od-brief-sec"><h4>近期治理优先行动</h4><ol class="od-qa-list">{lis}</ol></div>'

        inner = (
            '<section class="od-brief-panel">'
            '<header class="od-conflict-head">'
            '<div><h3>大模型管理层多合同风控简报</h3>'
            f'<div class="od-qa-meta">统计截至：{escape(str(facts.get("as_of") or "—"))} | '
            f'模型：{escape(str(brief.get("provider") or ""))} / {escape(str(brief.get("model") or ""))} | '
            f'耗时：{brief.get("elapsed_seconds", "—")} s{escape(token_txt)}</div></div>'
            '<span class="od-qa-guard">已锚定真实入库统计口径</span>'
            '</header>'
            f'{facts_bar}'
            f'<div class="od-conflict-summary"><strong>管理层总评：</strong>{escape(str(brief.get("executive_summary") or ""))}</div>'
            f'{risks_html}{up_html}{gov_html}'
            f'<p class="od-qa-disclaimer">{escape(str(brief.get("disclaimer") or PORTFOLIO_BRIEF_DISCLAIMER))}</p>'
            '</section>'
        )

    if not standalone:
        return inner

    return (
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
        "<title>管理层多合同合规风控简报</title>"
        "<style>"
        "body{font-family:'Microsoft YaHei',sans-serif;max-width:960px;margin:28px auto;padding:0 20px;color:#111827;background:#f8fafc;}"
        ".od-brief-panel{background:#fff;border:1px solid #e2e8f0;border-left:4px solid #1d4ed8;border-radius:10px;padding:20px;display:grid;gap:14px;}"
        ".od-conflict-head{display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap;}"
        ".od-qa-guard{background:#dcfce7;color:#166534;padding:3px 10px;border-radius:999px;font-size:12px;font-weight:700;}"
        ".od-brief-facts{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;}"
        ".od-brief-facts>div{background:#f1f5f9;padding:10px;border-radius:8px;text-align:center;}"
        ".od-brief-facts span{display:block;font-size:12px;color:#475569;margin-bottom:4px;}"
        ".od-brief-facts strong{font-size:20px;color:#0f172a;}"
        ".od-conflict-summary{background:#f8fafc;border:1px solid #e2e8f0;padding:12px;border-radius:8px;line-height:1.6;}"
        ".od-brief-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:10px;}"
        ".od-brief-card{border:1px solid #e2e8f0;border-radius:8px;padding:10px 12px;background:#fff;}"
        ".od-brief-card.is-risk{border-left:4px solid #b91c1c;}"
        ".od-qa-meta,.od-qa-disclaimer{font-size:12.5px;color:#475569;}"
        "</style></head><body>"
        + inner
        + "</body></html>"
    )


def build_portfolio_brief_docx(brief: dict[str, Any]) -> bytes:
    """将管理层多合同风控简报导出为 Word (.docx) 字节流。"""
    doc = Document()
    doc.add_heading("多合同组合合规风险治理简报", level=1)
    facts = brief.get("verified_facts") or {}
    doc.add_paragraph(
        f"统计截止：{facts.get('as_of') or '—'} | 模型：{brief.get('provider') or ''} / {brief.get('model') or ''}"
    )

    tbl = doc.add_table(rows=2, cols=4)
    tbl.style = "Table Grid"
    headers = ["已审合同数", "成功审查次数", "高风险合同", "待判定合同"]
    vals = [
        str(facts.get("reviewed_contracts", 0)),
        str(facts.get("review_count", 0)),
        str(facts.get("high_risk_contracts", 0)),
        str(facts.get("unknown_risk_contracts", 0)),
    ]
    for idx, h in enumerate(headers):
        tbl.rows[0].cells[idx].text = h
        tbl.rows[1].cells[idx].text = vals[idx]

    doc.add_heading("一、管理层总评", level=2)
    doc.add_paragraph(str(brief.get("executive_summary") or brief.get("message") or ""))

    if brief.get("top_systemic_risks"):
        doc.add_heading("二、高频系统性风险聚焦", level=2)
        for r in brief["top_systemic_risks"]:
            p = doc.add_paragraph(style="List Bullet")
            p.add_run(f"{r.get('title', '')}：").bold = True
            p.add_run(f"事实依据：{r.get('evidence_summary', '')}；业务影响：{r.get('impact', '')}")

    if brief.get("template_upgrade_recommendations"):
        doc.add_heading("三、标准合同模板升级建议", level=2)
        for u in brief["template_upgrade_recommendations"]:
            p = doc.add_paragraph(style="List Bullet")
            p.add_run(f"[{u.get('priority', 'P1')}] {u.get('target_scenario', '通用')}：").bold = True
            p.add_run(str(u.get("action") or ""))

    if brief.get("governance_priorities"):
        doc.add_heading("四、近期治理优先行动", level=2)
        for g in brief["governance_priorities"]:
            doc.add_paragraph(str(g), style="List Number")

    doc.add_paragraph(str(brief.get("disclaimer") or PORTFOLIO_BRIEF_DISCLAIMER))
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
