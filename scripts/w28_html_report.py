"""Render a saved rule review as one offline HTML document."""
from argparse import ArgumentParser
from html import escape, unescape
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_ROOT = ROOT / ".runtime/reports"
sys.path.insert(0, str(ROOT))

from src.agents.report_generator import (
    CANDIDATE_LAW_NOTICE, LAW_CURRENCY_NOTICE, _excerpt_text, _risk_summary,
    failure_markdown, report_generator,
)
from src.agents.rule_basis import basis_text, context_evidence_lines, finding_basis

CSP = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
STYLE = """
:root { color-scheme: light; color: #142443; background: #f2f5f9; font: 16px/1.65 system-ui, sans-serif; }
body { margin: 0; }
main { max-width: 960px; margin: auto; padding: 32px 24px 64px; }
header, section, article { background: #fff; padding: 24px; border: 1px solid #d6dfec; border-radius: 10px; margin-bottom: 16px; }
header { border-top: 5px solid #1e3a8a; }
h1, h2, h3 { margin-top: 0; line-height: 1.35; }
h1 { color: #1e3a8a; }
h2 { font-size: 1.3rem; }
p { margin: 0.6rem 0; }
li + li { margin-top: 0.5rem; }
blockquote, pre { margin: 1rem 0; padding: 12px 16px; border-left: 3px solid #9fb5d7; background: #f6f8fc;
  white-space: pre-wrap; overflow-wrap: anywhere; }
small, .muted { color: #4c5e76; }
.badge { display: inline-block; padding: 0 8px; border-radius: 5px; border: 1px solid currentColor; font-weight: 600; }
.high { color: #a51616; } .medium { color: #9a3109; } .low { color: #0f6059; }
ol, ul { padding-left: 1.55rem; }
footer { color: #4c5e76; }
@media print { :root { background: white; } main { padding: 0; } article { break-inside: avoid; } }
"""


def field(value, default="未记录"):
    return escape(str(default if value is None or value == "" else value))


def snippet(value, limit):
    return field(_excerpt_text(str(value or ""), limit), "未提供原文片段")


def source_lines(source):
    return " · ".join(field(source[key]) for key in ("dataset", "upstream_url", "original_url", "path", "license")
                      if source.get(key)) or "未记录"


def candidate_html(candidate):
    title = field(candidate.get("law_title") or candidate.get("law_name"))
    number = field(candidate.get("article_number") or candidate.get("article_no"))
    similarity = field(candidate.get("similarity"))
    quote = snippet(candidate.get("text") or candidate.get("article_text"), 250)
    return (
        f'<li><strong>候选 · {title} {number}</strong>'
        f'<p class="muted">词法相似度 {similarity} · 是否适用需人工确认</p>'
        f'<blockquote>{quote}</blockquote><small>来源 {source_lines(candidate.get("source") or {})}</small></li>'
    )


def finding_html(finding, ordinal):
    basis = finding_basis(finding)
    level = finding.get("risk_level", "未判定")
    css = {"高": "high", "中": "medium", "低": "low"}.get(level, "")
    rows = [
        f'<article><h2>{ordinal}. {field(finding.get("clause_type"), "其他")}</h2>',
        f'<span class="badge {css}">{field(level)} · 规则信号</span>',
        f'<p class="muted">原文字符偏移 [{field(finding.get("start_offset"))}, '
        f'{field(finding.get("end_offset"))})</p>',
        f'<blockquote>{snippet(finding.get("text"), 400)}</blockquote>',
        f'<p><strong>审查意见</strong> {field(finding.get("opinion"), "待人工复核")}</p>',
        f'<p><strong>判定依据</strong> {field(basis_text(basis))}</p>',
    ]
    for rule in finding.get("matched_rules") or ():
        rows.append(f'<p>命中 {field(rule.get("rule_id"))} · {field(rule.get("matched_text"))}</p>')
    rows.extend(f'<p>{field(line)}</p>' for line in context_evidence_lines(finding))
    rows.append("<h3>候选法条</h3>")
    candidates = finding.get("candidates") or []
    if candidates:
        rows.append("<ol>" + "".join(candidate_html(candidate) for candidate in candidates) + "</ol>")
    else:
        rows.append("<p>本次未返回候选。仍需结合原文复核。</p>")
    return "\n".join([*rows, "</article>"])


def render_html(payload):
    if not isinstance(payload, dict):
        raise ValueError("输入须为审查 state 或包含 rule_result 的 JSON 对象")
    state = payload.get("rule_result", payload)
    if not isinstance(state, dict) or not isinstance(state.get("compliance_result"), dict):
        raise ValueError("state 缺少 compliance_result")
    result = report_generator({"mode": "rule_based", **state})["report_result"]
    findings = state["compliance_result"].get("findings") or []
    title = field(state.get("title") or state.get("contract_id"), "规则审查")
    date = field(state.get("review_date"))
    summary = "".join(f"<li>{escape(unescape(line))}</li>" for line in _risk_summary(state))
    sections = [
        f'<header><h1>合同合规审查离线报告</h1><p>{title}</p>'
        f'<p class="muted">审查日期 {date} · {field(result.get("message"))}</p>'
        f'<p class="muted">来源 {source_lines(state.get("source") or {})}</p></header>',
        f'<section><h2>风险摘要</h2><ul>{summary}</ul><p>复核状态 <strong>未复核</strong></p></section>',
        '<section><h2>检索边界与免责说明</h2>'
        f'<p>{field(LAW_CURRENCY_NOTICE)}</p><p>{field(CANDIDATE_LAW_NOTICE)}</p>'
        '<p>系统提供候选法条依据，是否适用需人工确认。绝对免责命中仅为规则信号，需结合完整合同和事实复核。</p></section>',
    ]
    if state.get("errors"):
        sections.append(f'<section><h2>阶段故障</h2><pre>{escape(unescape(failure_markdown(state)))}</pre></section>')
    if findings:
        sections.extend(finding_html(finding, index) for index, finding in enumerate(findings, 1))
    else:
        sections.append("<section><h2>条款级结果</h2><p>本次没有可展示的条款审查记录。</p></section>")
    return "\n".join([
        '<!doctype html>', '<html lang="zh-CN"><head><meta charset="utf-8">',
        f'<meta http-equiv="Content-Security-Policy" content="{escape(CSP, quote=True)}">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<title>合同合规审查离线报告</title>', f'<style>{STYLE}</style></head><body><main>',
        *sections, '<footer>单文件离线导出</footer></main></body></html>', '',
    ])


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("--out", type=Path, help="new .html file under .runtime/reports")
    args = parser.parse_args(argv)
    root = OUTPUT_ROOT.resolve()
    target = (args.out or root / (args.state.stem + ".html")).resolve()
    try:
        if not root.is_relative_to(ROOT) or not target.is_relative_to(root) or target.suffix.lower() != ".html":
            raise ValueError("输出须为 .runtime/reports 内的新 .html 文件")
        html = render_html(json.loads(args.state.read_bytes()))
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(html.encode("utf-8"))
        print(target.as_posix())
        return 0
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        print(f"offline report error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
