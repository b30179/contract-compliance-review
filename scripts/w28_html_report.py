"""Render a saved rule review as one offline HTML document."""
from argparse import ArgumentParser
from datetime import date
from html import escape, unescape
import json
import logging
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
from scripts.w28_retrieval_gate import article_key
from src.rag.citation import CITATION, DEFAULT_CITATION_MAP, family_key, load_citation_map, resolve_reference, title_key
from src.ui.ocr_tables import ocr_tables_html

LOGGER = logging.getLogger(__name__)
_CITATION_MAP_ERRORS = (OSError, json.JSONDecodeError, KeyError, ValueError, TypeError, AttributeError)


def safe_load_citation_map(path=None):
    """Load a citation map, falling back to None with warning log when missing or invalid."""
    try:
        # 兼容无参 monkeypatch（如测试夹具），未传 path 时保留无参调用。
        loaded = load_citation_map() if path is None else load_citation_map(path)
        return loaded[0]
    except _CITATION_MAP_ERRORS as error:
        target = DEFAULT_CITATION_MAP if path is None else path
        LOGGER.warning("引用映射不可用，跳过引用重新解析（path=%s, error_type=%s）: %s",
                       target, type(error).__name__, error)
        return None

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
.trace { margin: 0.65rem 0; padding: 10px 14px; background: #f2f6fc; border-radius: 6px; }
.trace dt { font-weight: 600; }
.trace dd { margin: 0 0 0.45rem; overflow-wrap: anywhere; }
.ocr-review summary { cursor: pointer; font-weight: 600; }
.ocr-review .source-note { color: #4c5e76; }
.ocr-review .data-table-wrap { overflow-x: auto; margin-top: 1rem; }
.ocr-review table { width: 100%; border-collapse: collapse; }
.ocr-review caption { text-align: left; font-weight: 600; padding-bottom: 0.4rem; }
.ocr-review td { padding: 8px 12px; border: 1px solid #d6dfec; vertical-align: top; white-space: pre-wrap; }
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


def _not_later(value, as_of):
    try:
        return date.fromisoformat(value) <= date.fromisoformat(as_of)
    except (TypeError, ValueError):
        return False


def _citation_trace(query, candidate, cmap, as_of):
    if cmap is None:
        return "引用映射文件缺失，未重新解析", None, {}
    title = candidate.get("law_title") or candidate.get("law_name") or ""
    number = candidate.get("article_number") or candidate.get("article_no") or ""
    family = family_key(title)
    metadata = candidate.get("law_metadata") or {}
    verified_current = metadata.get("status") == "现行有效" and all(
        _not_later(metadata.get(key), as_of) for key in ("publish_date", "effective_date", "version_date")
    )
    eligible = {family} if verified_current else set()
    for match in CITATION.finditer(query):
        resolved = resolve_reference(match["title"], match["number"], cmap, {family}, eligible)
        kind, evidence = resolved["rule_applied"], resolved["evidence"] or {}
        if not kind or family_key(resolved["canonical_law"] or "") != family:
            continue
        if kind in {"direct", "alias"}:
            # A family-level title match does not verify a historical article.
            if (title_key(match["title"]) != family_key(match["title"])
                    or article_key(match["number"]) != article_key(number)):
                continue
        if kind == "supersession" and not _not_later(evidence.get("effective_date"), as_of):
            continue
        if kind == "version" and not verified_current:
            continue
        labels = {"direct": "直配（同一标题与条号）", "alias": "alias（标题别名）",
                  "supersession": "supersession（继受标题线索，条号另核）",
                  "version": "version（时点版本线索，条号另核）"}
        return labels[kind], match[0], evidence
    return "词法召回（未关联引用规则）", None, {}


def _overlap_window(query, matched):
    terms = {word for word in matched if isinstance(word, str)}
    if terms:
        prior = None
        for index, char in enumerate(query):
            if not char.isalnum():
                continue
            if prior:
                left, previous = prior
                if (pair := previous + char.lower()) in terms:
                    start, end = max(0, left - 36), min(len(query), index + 81)
                    return query[start:end], start, end, pair
            prior = index, char.lower()
    return _excerpt_text(query, 340), None, None, None


def candidate_html(candidate, finding, ordinal, position, cmap, rag):
    title = field(candidate.get("law_title") or candidate.get("law_name"))
    number = field(candidate.get("article_number") or candidate.get("article_no"))
    similarity = field(candidate.get("similarity"))
    quote = snippet(candidate.get("text") or candidate.get("article_text"), 250)
    as_of = candidate.get("as_of") or rag.get("as_of")
    fingerprint = candidate.get("source_fingerprint") or rag.get("source_fingerprint")
    extra = candidate.get("scenario_extra") is True
    query = str((candidate.get("scenario_term") if extra else finding.get("text")) or "")
    label, citation, evidence = _citation_trace(query, candidate, cmap, as_of)
    excerpt, start, end, pair = _overlap_window(query, candidate.get("matched_bigrams") or ())
    absolute = finding.get("start_offset")
    span = (f" · 字符 [{absolute + start}, {absolute + end})"
            if not extra and isinstance(absolute, int) and start is not None else "")
    recall = "场景词补充召回" if extra else f"条款记录 {ordinal} · 原文召回"
    origin = "场景查询词" if extra else "原文查询片段"
    rank = f"列表第 {position} 位 · 原召回位次未记录" if extra else f"第 {position} 位"
    proof = " · ".join(field(value) for value in (
        evidence.get("method"), evidence.get("provision"), evidence.get("effective_date"), evidence.get("url")
    ) if value)
    citation_info = " · ".join(value for value in (field(label), field(citation) if citation else "", proof) if value)
    return (
        f'<li><strong>候选 · {title} {number}</strong>'
        f'<p class="muted">词法相似度 {similarity} · 是否适用需人工确认</p>'
        f'<dl class="trace"><dt>召回来源与位次</dt><dd>{field(recall)} · {field(rank)}</dd>'
        f'<dt>审查时点与索引指纹</dt><dd>{field(as_of)} · {field(fingerprint)}</dd>'
        f'<dt>{origin}{span}</dt><dd>{field(excerpt, "未提供查询内容")}</dd>'
        f'<dt>词法重合</dt><dd>{field(pair)} · 共 {field(candidate.get("bigram_overlap_count"))} 组</dd>'
        f'<dt>引用解析（导出回放）</dt><dd>{citation_info}</dd></dl>'
        f'<blockquote>{quote}</blockquote><small>来源 {source_lines(candidate.get("source") or {})}</small></li>'
    )


def finding_html(finding, ordinal, cmap, rag):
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
        rows.append("<ol>" + "".join(candidate_html(candidate, finding, ordinal, position, cmap, rag)
                                    for position, candidate in enumerate(candidates, 1)) + "</ol>")
    else:
        rows.append("<p>本次未返回候选。仍需结合原文复核。</p>")
    return "\n".join([*rows, "</article>"])


def render_html(payload, citation_map=None, *, allow_default_map=True):
    if not isinstance(payload, dict):
        raise ValueError("输入须为审查 state 或包含 rule_result 的 JSON 对象")
    state = payload.get("rule_result", payload)
    if not isinstance(state, dict) or not isinstance(state.get("compliance_result"), dict):
        raise ValueError("state 缺少 compliance_result")
    result = report_generator({"mode": "rule_based", **state})["report_result"]
    compliance = state["compliance_result"]
    findings = compliance.get("findings") or []
    title = field(state.get("title") or state.get("contract_id"), "规则审查")
    date = field(state.get("review_date"))
    summary = "".join(f"<li>{escape(unescape(line))}</li>" for line in _risk_summary(state))
    sections = [
        f'<header><h1>合同合规审查离线报告</h1><p>{title}</p>'
        f'<p class="muted">审查日期 {date} · {field(result.get("message"))}</p>'
        f'<p class="muted">来源 {source_lines(state.get("source") or {})}</p></header>',
        f'<section><h2>风险摘要</h2><ul>{summary}</ul><p>复核状态 <strong>未复核</strong></p></section>',
    ]
    tables = ocr_tables_html(state)
    warnings = "".join(f"<li>{field(warning)}</li>" for warning in state.get("input_warnings") or ())
    if tables or warnings:
        warning_list = f"<ul>{warnings}</ul>" if warnings else ""
        sections.append(f'<section class="ocr-review"><h2>文档识别提示</h2>{warning_list}{tables}</section>')
    sections.append(
        '<section><h2>检索边界与免责说明</h2>'
        f'<p>{field(LAW_CURRENCY_NOTICE)}</p><p>{field(CANDIDATE_LAW_NOTICE)}</p>'
        '<p>系统提供候选法条依据，是否适用需人工确认。绝对免责命中仅为规则信号，需结合完整合同和事实复核。</p></section>'
    )
    if state.get("errors"):
        sections.append(f'<section><h2>阶段故障</h2><pre>{escape(unescape(failure_markdown(state)))}</pre></section>')
    if findings:
        if citation_map is None and allow_default_map and any(finding.get("candidates") for finding in findings):
            citation_map = safe_load_citation_map()
        sections.extend(finding_html(finding, index, citation_map, compliance.get("rag") or {})
                        for index, finding in enumerate(findings, 1))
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
    parser.add_argument("--citation-map", type=Path, default=DEFAULT_CITATION_MAP)
    parser.add_argument("--out", type=Path, help="new .html file under .runtime/reports")
    args = parser.parse_args(argv)
    root = OUTPUT_ROOT.resolve()
    target = (args.out or root / (args.state.stem + ".html")).resolve()
    try:
        if not root.is_relative_to(ROOT) or not target.is_relative_to(root) or target.suffix.lower() != ".html":
            raise ValueError("输出须为 .runtime/reports 内的新 .html 文件")
        map_error = None
        try:
            citation_map, _ = load_citation_map(args.citation_map)
        except _CITATION_MAP_ERRORS as error:
            map_error = error
            citation_map = None
            LOGGER.warning("CLI 导出引用映射不可用，降级导出未重新解析的离线报告（path=%s, error_type=%s）: %s",
                           args.citation_map, type(error).__name__, error)
        html = render_html(json.loads(args.state.read_bytes()), citation_map, allow_default_map=False)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(html.encode("utf-8"))
        if map_error is not None:
            print(f"offline report error: {map_error}", file=sys.stderr)
            return 2
        print(target.as_posix())
        return 0
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        print(f"offline report error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
