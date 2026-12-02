"""带原生 Word 批注（OOXML comments）的 .docx 审查稿导出。"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from io import BytesIO
import re
from typing import Any
from xml.etree import ElementTree as ET
import zipfile

from docx import Document


_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
_CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
_XML_NS = "http://www.w3.org/XML/1998/namespace"
_COMMENTS_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments"
_COMMENTS_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"
_INVALID_XML_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

ET.register_namespace("w", _W_NS)
ET.register_namespace("r", "http://schemas.openxmlformats.org/officeDocument/2006/relationships")


def _clean_xml_text(value: Any) -> str:
    return _INVALID_XML_CHARS.sub("", str(value or ""))


def _compact(value: str) -> str:
    return re.sub(r"\s+", "", value or "")


def _w(tag: str) -> str:
    return f"{{{_W_NS}}}{tag}"


def _fallback_docx_bytes(result: dict[str, Any]) -> bytes:
    """当原文件为 TXT/PDF 或不可读取时，从提取正文重建标准 .docx 容器。"""
    doc = Document()
    filename = str(result.get("filename") or "合同审查稿")
    doc.add_heading(filename, level=1)
    rule = result.get("rule_result") or {}
    text = str(rule.get("text") or "").strip()
    if text:
        for line in text.splitlines():
            if line.strip():
                doc.add_paragraph(line)
    else:
        clauses = (rule.get("extraction_result") or {}).get("clauses") or []
        if clauses:
            for clause in clauses:
                snippet = str(clause.get("text") or "").strip()
                if snippet:
                    doc.add_paragraph(snippet)
        else:
            doc.add_paragraph("（无可用合同正文，请结合原始审查报告与证据核对。）")
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


_CRITIC_KIND_LABELS = {
    "overreach_claim": "越权断言拦截",
    "missing_or_invalid_evidence": "溯源要素缺失",
    "rule_llm_divergence": "规则与模型分歧",
    "missing_human_fallback_notice": "缺少人工复核提醒",
}


def _extract_critic_flag(flag: Any, clause_text_by_idx: dict[int, str]) -> dict[str, str]:
    """将质检分歧项（dict 或 str）规范化为统一展示字典。"""
    if isinstance(flag, dict):
        raw_kind = str(flag.get("kind") or "").strip()
        kind_label = _CRITIC_KIND_LABELS.get(raw_kind, raw_kind)
        title = str(
            flag.get("title")
            or flag.get("dimension")
            or flag.get("label")
            or flag.get("category")
            or flag.get("rule_id")
            or flag.get("type")
            or kind_label
            or "质检分歧"
        ).strip()
        detail = str(
            flag.get("detail")
            or flag.get("reason")
            or flag.get("message")
            or flag.get("issue")
            or flag.get("description")
            or flag.get("summary")
            or title
        ).strip()
        suggestion = str(
            flag.get("suggestion")
            or flag.get("advice")
            or flag.get("recommendation")
            or ""
        ).strip()
        severity = str(flag.get("severity") or flag.get("risk_level") or "").strip()
        target_text = str(
            flag.get("text")
            or flag.get("excerpt")
            or flag.get("clause_text")
            or ""
        ).strip()
        if not target_text and isinstance(flag.get("clause_index"), int):
            target_text = clause_text_by_idx.get(flag["clause_index"], "")
        return {
            "title": title,
            "detail": detail,
            "suggestion": suggestion,
            "severity": severity,
            "target_text": target_text,
        }
    text = str(flag or "").strip()
    return {
        "title": text or "质检分歧",
        "detail": text or "质检节点提示存在复核分歧。",
        "suggestion": "",
        "severity": "",
        "target_text": "",
    }


def _filter_rewrites(
    rewrites: list[dict[str, Any]],
    selected_rewrite_indices: list[int] | set[int] | tuple[int, ...] | None,
) -> tuple[list[dict[str, Any]], tuple[int, int] | None]:
    """按用户勾选的改写索引列表筛选条款改写建议；None 表示全量纳入。"""
    total = len(rewrites)
    if selected_rewrite_indices is None:
        return rewrites, None
    picked: list[dict[str, Any]] = []
    seen: set[int] = set()
    for raw_idx in selected_rewrite_indices:
        if isinstance(raw_idx, int) and not isinstance(raw_idx, bool) and 0 <= raw_idx < total and raw_idx not in seen:
            seen.add(raw_idx)
            picked.append(rewrites[raw_idx])
    return picked, (len(picked), total)


def _normalize_rewrite_overrides(
    rewrite_overrides: dict[int, str] | dict[str, str] | None,
) -> dict[int, str]:
    """规范化用户行内微调的改写映射（非负整数索引 -> 替换正文）。"""
    normalized: dict[int, str] = {}
    if not isinstance(rewrite_overrides, dict):
        return normalized
    for key, val in rewrite_overrides.items():
        if isinstance(key, int) and not isinstance(key, bool) and key >= 0:
            idx = key
        elif isinstance(key, str) and key.strip().isdigit():
            idx = int(key.strip())
        else:
            continue
        clean_val = _clean_xml_text(str(val or "")).strip()
        if clean_val:
            normalized[idx] = clean_val
    return normalized


def _extract_llm_multi_agent_payload(
    result: dict[str, Any],
    *,
    selected_rewrite_indices: list[int] | set[int] | tuple[int, ...] | None = None,
    rewrite_overrides: dict[int, str] | dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """提取已通过规则/RAG 护栏校验的大模型多 Agent 语义风险与立场改写列表（支持用户行内微调覆盖）。"""
    llm_ma = result.get("llm_multi_agent")
    if not isinstance(llm_ma, dict) or not llm_ma:
        return [], []
    status = str(llm_ma.get("status") or "").strip().lower()
    if status == "disabled" or llm_ma.get("enabled") is False:
        return [], []

    def _passed_guardrail(item: Any) -> bool:
        if not isinstance(item, dict):
            return False
        if item.get("guardrail_rejected") is True:
            return False
        if str(item.get("guardrail_status") or "").strip().lower() == "rejected":
            return False
        return True

    overrides = _normalize_rewrite_overrides(rewrite_overrides)
    semantic_findings = [item for item in (llm_ma.get("semantic_findings") or []) if _passed_guardrail(item)]
    rewrites: list[dict[str, Any]] = []
    for raw_item in llm_ma.get("rewrites") or []:
        if not _passed_guardrail(raw_item):
            continue
        idx = len(rewrites)
        item_copy = dict(raw_item)
        item_copy["_rewrite_index"] = idx
        if idx in overrides:
            base_text = str(item_copy.get("proposed_clause") or "").strip()
            item_copy["proposed_clause"] = overrides[idx]
            if overrides[idx] != base_text:
                item_copy["_user_edited"] = True
        rewrites.append(item_copy)
    selected_rewrites, _ = _filter_rewrites(rewrites, selected_rewrite_indices)
    return semantic_findings, selected_rewrites


def _collect_comments(
    result: dict[str, Any],
    finding_reviews: list[dict[str, Any]] | None = None,
    *,
    selected_rewrite_indices: list[int] | set[int] | tuple[int, ...] | None = None,
    rewrite_overrides: dict[int, str] | dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """整理总览批注与条款级风险/立场/自定义红线/质检/人工复核批注列表。"""
    displayed = result.get("display_rule_result") or result.get("rule_result") or {}
    compliance = displayed.get("compliance_result") or {}
    findings = compliance.get("findings") or []
    rule = result.get("rule_result") or {}
    completeness = result.get("completeness_result") or {}
    stance_res = result.get("stance_result") or {}
    custom_res = result.get("custom_rules_result") or {}
    custom_matches = [m for m in (custom_res.get("matches") or []) if isinstance(m, dict)]
    critic_res = result.get("critic_result") or {}
    raw_flags = [f for f in (critic_res.get("flags") or []) if f is not None]

    clause_text_by_idx: dict[int, str] = {}
    for pos, finding in enumerate(findings):
        if isinstance(finding, dict):
            idx = finding.get("clause_index")
            c_idx = idx if isinstance(idx, int) else pos
            clause_text_by_idx[c_idx] = str(finding.get("text") or "")
    for pos, clause in enumerate((rule.get("extraction_result") or {}).get("clauses") or []):
        if isinstance(clause, dict):
            clause_text_by_idx.setdefault(pos, str(clause.get("text") or ""))

    critic_flags = [_extract_critic_flag(f, clause_text_by_idx) for f in raw_flags]
    all_semantic, all_rewrites = _extract_llm_multi_agent_payload(
        result,
        rewrite_overrides=rewrite_overrides,
    )
    llm_semantic_findings = all_semantic
    llm_rewrites, rw_selection = _filter_rewrites(all_rewrites, selected_rewrite_indices)

    tip_by_clause: dict[int, dict[str, Any]] = {}
    for row in stance_res.get("focused_findings") or []:
        idx = row.get("clause_index")
        if isinstance(idx, int):
            tip_by_clause[idx] = row

    human_by_clause: dict[int, dict[str, Any]] = {}
    for item in finding_reviews or []:
        idx = item.get("clause_index")
        note = str(item.get("note") or "").strip()
        if isinstance(idx, int) and note:
            human_by_clause[idx] = item

    comments: list[dict[str, Any]] = []
    overview_lines = [
        f"【合规审查总览】文件：{result.get('filename') or '未命名'}",
        f"识别场景：{rule.get('scenario') or '通用'} ｜ 审查立场：{stance_res.get('stance_label') or '中立审查'}",
        f"规则风险分值：{compliance.get('risk_score') if compliance.get('risk_score') is not None else '未判定'}（命中规则不等于违法认定，请人工复核）",
    ]
    missing_labels = completeness.get("missing_labels") or []
    if missing_labels:
        overview_lines.append("必备条款疑似缺失：" + "、".join(str(x) for x in missing_labels))
    asymmetry = stance_res.get("asymmetry_alerts") or []
    if asymmetry:
        overview_lines.append("对等性提示：" + "；".join(str(a.get("title") or "") for a in asymmetry))
    if custom_matches:
        custom_brief = "；".join(
            f"{m.get('name') or m.get('rule_id') or '自定义规则'}({m.get('matched_keyword') or '-'})"
            for m in custom_matches
        )
        overview_lines.append(f"自定义红线命中（{len(custom_matches)} 项）：{custom_brief}")
    if critic_flags:
        critic_brief = "；".join(item["title"] for item in critic_flags)
        overview_lines.append(f"质检分歧提示（{len(critic_flags)} 项）：{critic_brief}")
    if llm_semantic_findings or all_rewrites:
        if rw_selection is not None:
            picked_n, total_n = rw_selection
            rw_note = f"立场改写建议：已按人工勾选纳入 {picked_n}/{total_n} 项"
        else:
            rw_note = f"立场改写建议 {len(llm_rewrites)} 项"
        overview_lines.append(
            f"大模型多Agent补充（已过护栏）：语义风险 {len(llm_semantic_findings)} 项，{rw_note}"
        )

    comments.append({
        "target_text": "",
        "author": "多Agent审查总览",
        "text": "\n".join(overview_lines),
    })

    for pos, finding in enumerate(findings):
        if not isinstance(finding, dict):
            continue
        c_idx = finding.get("clause_index")
        clause_id = c_idx if isinstance(c_idx, int) else pos
        matched = finding.get("matched_rules") or []
        human = human_by_clause.get(clause_id)
        if not matched and not human:
            continue
        lines = [f"【条款 {clause_id + 1} · 风险等级：{finding.get('risk_level', '未判定')}】"]
        if matched:
            rule_ids = "、".join(str(m.get("rule_id") or "") for m in matched if m.get("rule_id"))
            lines.append(f"命中规则：{rule_ids}")
        if finding.get("opinion"):
            lines.append(f"合规复核线索：{finding['opinion']}")
        stance_tip = tip_by_clause.get(clause_id)
        if stance_tip and stance_tip.get("negotiation_tip"):
            lines.append(f"立场建议（{stance_res.get('stance_label', '中立')}）：{stance_tip['negotiation_tip']}")
        if human:
            lines.append(f"人工复核意见：{human['note']}")
        comments.append({
            "target_text": str(finding.get("text") or ""),
            "author": "合规与立场专家",
            "text": "\n".join(lines),
        })

    for match in custom_matches:
        c_lines = [
            f"【自定义红线 · 风险等级：{match.get('risk_level') or '中'}】{match.get('name') or '自定义规则'}"
        ]
        if match.get("matched_keyword"):
            c_lines.append(f"命中关键词：{match['matched_keyword']}")
        if match.get("excerpt"):
            c_lines.append(f"原文片段：{match['excerpt']}")
        if match.get("advice"):
            c_lines.append(f"修改建议：{match['advice']}")
        comments.append({
            "target_text": str(match.get("excerpt") or match.get("matched_keyword") or ""),
            "author": "自定义红线规则",
            "text": "\n".join(c_lines),
        })

    for flag_item in critic_flags:
        f_lines = [f"【质检分歧 · {flag_item['title']}】"]
        if flag_item["severity"]:
            f_lines[0] = f"【质检分歧（{flag_item['severity']}）· {flag_item['title']}】"
        if flag_item["detail"]:
            f_lines.append(f"分歧说明：{flag_item['detail']}")
        if flag_item["suggestion"]:
            f_lines.append(f"复核建议：{flag_item['suggestion']}")
        comments.append({
            "target_text": flag_item["target_text"],
            "author": "质检复核专家",
            "text": "\n".join(f_lines),
        })

    for item in llm_semantic_findings:
        c_idx = item.get("clause_index")
        clause_prefix = f" · 条款 {c_idx + 1}" if isinstance(c_idx, int) and not isinstance(c_idx, bool) else ""
        risk_title = str(item.get("risk_title") or "语义风险提示").strip()
        risk_level = str(item.get("risk_level") or "中").strip()
        category = str(item.get("category") or "").strip()
        evidence = str(item.get("evidence") or "").strip()
        analysis = str(item.get("analysis") or "").strip()
        law_ids = "、".join(str(x) for x in (item.get("law_record_ids") or []) if x not in (None, ""))
        neg_note = str(item.get("negotiation_note") or "").strip()

        s_lines = [f"【语义风险{clause_prefix} · 等级：{risk_level}】{risk_title}"]
        if category:
            s_lines.append(f"风险类别：{category}")
        if evidence:
            s_lines.append(f"原文依据：{evidence}")
        if analysis:
            s_lines.append(f"风险分析：{analysis}")
        if law_ids:
            s_lines.append(f"核验法条：{law_ids}")
        if neg_note:
            s_lines.append(f"谈判建议：{neg_note}")

        target = evidence
        if not target and isinstance(c_idx, int) and not isinstance(c_idx, bool):
            target = clause_text_by_idx.get(c_idx, "")
        comments.append({
            "target_text": target,
            "author": "语义风险Agent（已过RAG护栏）",
            "text": "\n".join(s_lines),
        })

    for rw in llm_rewrites:
        c_idx = rw.get("clause_index")
        clause_prefix = f" · 条款 {c_idx + 1}" if isinstance(c_idx, int) and not isinstance(c_idx, bool) else ""
        target_label = str(rw.get("target_label") or "立场改写建议").strip()
        excerpt = str(rw.get("original_excerpt") or "").strip()
        proposed = str(rw.get("proposed_clause") or "").strip()
        rationale = str(rw.get("rationale") or "").strip()
        compromise = str(rw.get("fallback_compromise") or "").strip()

        r_lines = [f"【立场改写{clause_prefix}】{target_label}"]
        if excerpt:
            r_lines.append(f"原条款摘录：{excerpt}")
        r_lines.append(f"【建议改写条款】{proposed or '（待补充具体改写文本）'}")
        if rationale:
            r_lines.append(f"改写理由：{rationale}")
        r_lines.append(f"【退让底线】{compromise or '暂未提供，请结合商业底线人工确认。'}")

        comments.append({
            "rewrite": rw,
            "author": "立场改写Agent（已过原文护栏）",
            "text": "\n".join(r_lines),
        })

    return comments


def _match_paragraph(paragraphs: list[ET.Element], para_texts: list[str], target_text: str) -> int:
    if not paragraphs:
        return 0
    needle = _compact(target_text)
    if not needle:
        return 0
    short = needle[:48]
    for idx, ptext in enumerate(para_texts):
        if needle in ptext or (len(short) >= 8 and short in ptext):
            return idx
    probe = needle[:16]
    if len(probe) >= 6:
        for idx, ptext in enumerate(para_texts):
            if probe in ptext:
                return idx
    return 0


def _ensure_comments_content_type(ct_xml: bytes) -> bytes:
    root = ET.fromstring(ct_xml)
    if root.tag.startswith("{"):
        ns = root.tag[1:].split("}", 1)[0]
        ET.register_namespace("", ns)
    for elem in root:
        if elem.tag.endswith("Override") and elem.attrib.get("PartName") == "/word/comments.xml":
            return ET.tostring(root, encoding="utf-8", xml_declaration=True)
    override_tag = f"{{{_CT_NS}}}Override" if root.tag.startswith("{") else "Override"
    elem = ET.Element(override_tag, {
        "PartName": "/word/comments.xml",
        "ContentType": _COMMENTS_CONTENT_TYPE,
    })
    root.append(elem)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _ensure_comments_relationship(rels_xml: bytes | None) -> bytes:
    if rels_xml is None:
        root = ET.Element(f"{{{_R_REL_NS}}}Relationships")
        ET.register_namespace("", _R_REL_NS)
    else:
        root = ET.fromstring(rels_xml)
        if root.tag.startswith("{"):
            ET.register_namespace("", root.tag[1:].split("}", 1)[0])
    existing_ids = set()
    for elem in root:
        if elem.attrib.get("Type") == _COMMENTS_REL_TYPE:
            return ET.tostring(root, encoding="utf-8", xml_declaration=True)
        if "Id" in elem.attrib:
            existing_ids.add(elem.attrib["Id"])
    idx = 1
    while f"rIdComments{idx}" in existing_ids:
        idx += 1
    rel_tag = f"{{{_R_REL_NS}}}Relationship" if root.tag.startswith("{") else "Relationship"
    root.append(ET.Element(rel_tag, {
        "Id": f"rIdComments{idx}",
        "Type": _COMMENTS_REL_TYPE,
        "Target": "comments.xml",
    }))
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _collect_revision_rows(
    result: dict[str, Any],
    finding_reviews: list[dict[str, Any]] | None = None,
    *,
    selected_rewrite_indices: list[int] | set[int] | tuple[int, ...] | None = None,
    rewrite_overrides: dict[int, str] | dict[str, str] | None = None,
) -> list[tuple[str, str, str]]:
    """整理谈判修改建议对照表的数据行（条款/维度、风险与立场说明、建议改写与人工复核意见）。"""
    displayed = result.get("display_rule_result") or result.get("rule_result") or {}
    compliance = displayed.get("compliance_result") or {}
    findings = compliance.get("findings") or []
    rule = result.get("rule_result") or {}
    completeness = result.get("completeness_result") or {}
    stance_res = result.get("stance_result") or {}
    custom_res = result.get("custom_rules_result") or {}
    custom_matches = [m for m in (custom_res.get("matches") or []) if isinstance(m, dict)]
    critic_res = result.get("critic_result") or {}
    raw_flags = [f for f in (critic_res.get("flags") or []) if f is not None]

    clause_text_by_idx: dict[int, str] = {}
    for pos, finding in enumerate(findings):
        if isinstance(finding, dict):
            idx = finding.get("clause_index")
            c_idx = idx if isinstance(idx, int) else pos
            clause_text_by_idx[c_idx] = str(finding.get("text") or "")
    for pos, clause in enumerate((rule.get("extraction_result") or {}).get("clauses") or []):
        if isinstance(clause, dict):
            clause_text_by_idx.setdefault(pos, str(clause.get("text") or ""))

    tip_by_clause: dict[int, dict[str, Any]] = {}
    for row in stance_res.get("focused_findings") or []:
        if isinstance(row, dict) and isinstance(row.get("clause_index"), int):
            tip_by_clause[row["clause_index"]] = row

    human_by_clause: dict[int, dict[str, Any]] = {}
    for item in finding_reviews or []:
        if not isinstance(item, dict):
            continue
        idx = item.get("clause_index")
        note = str(item.get("note") or "").strip()
        if isinstance(idx, int) and note:
            human_by_clause[idx] = item

    rows: list[tuple[str, str, str]] = []
    handled_clauses: set[int] = set()

    # 1. 命中红线条款 + 人工复核意见
    for pos, finding in enumerate(findings):
        if not isinstance(finding, dict):
            continue
        c_idx = finding.get("clause_index")
        clause_id = c_idx if isinstance(c_idx, int) else pos
        matched = finding.get("matched_rules") or []
        human = human_by_clause.get(clause_id)
        if not matched and not human:
            continue
        handled_clauses.add(clause_id)

        snippet = re.sub(r"\s+", " ", str(finding.get("text") or "")).strip()
        if len(snippet) > 80:
            snippet = snippet[:80] + "…"
        col1_lines = [f"条款 {clause_id + 1}（{finding.get('risk_level', '未判定')}风险）"]
        if snippet:
            col1_lines.append(f"原文：{snippet}")

        col2_lines: list[str] = []
        if matched:
            rule_ids = "、".join(str(m.get("rule_id") or "") for m in matched if isinstance(m, dict) and m.get("rule_id"))
            if rule_ids:
                col2_lines.append(f"命中规则：{rule_ids}")
        if finding.get("opinion"):
            col2_lines.append(f"合规线索：{finding['opinion']}")
        stance_tip = tip_by_clause.get(clause_id)
        if stance_tip and stance_tip.get("negotiation_tip"):
            col2_lines.append(f"立场建议（{stance_res.get('stance_label', '中立')}）：{stance_tip['negotiation_tip']}")
        if not col2_lines:
            col2_lines.append("存在人工复核标注，请核对条款风险与立场影响。")

        col3_lines: list[str] = []
        if human:
            col3_lines.append(f"人工复核意见：{human['note']}")
        if stance_tip and stance_tip.get("negotiation_tip"):
            col3_lines.append(f"谈判改写方向：{stance_tip['negotiation_tip']}")
        if not col3_lines:
            col3_lines.append("建议结合交易地位与业务需求修改条款表述并人工复核。")

        rows.append(("\n".join(col1_lines), "\n".join(col2_lines), "\n".join(col3_lines)))

    for clause_id in sorted(human_by_clause):
        if clause_id in handled_clauses:
            continue
        human = human_by_clause[clause_id]
        snippet = re.sub(r"\s+", " ", clause_text_by_idx.get(clause_id, "")).strip()
        if len(snippet) > 80:
            snippet = snippet[:80] + "…"
        col1 = f"条款 {clause_id + 1}（人工复核）" + (f"\n原文：{snippet}" if snippet else "")
        rows.append((col1, "人工复核标注条款", f"人工复核意见：{human['note']}"))

    # 2. 自定义红线命中
    for match in custom_matches:
        col1 = f"自定义红线：{match.get('name') or match.get('rule_id') or '未命名规则'}（{match.get('risk_level') or '中'}风险）"
        col2_lines = [f"命中关键词：{match.get('matched_keyword') or '-'}"]
        if match.get("excerpt"):
            col2_lines.append(f"原文片段：{match['excerpt']}")
        col3 = str(match.get("advice") or "建议对照内部红线清单修改对应条款并人工复核。")
        rows.append((col1, "\n".join(col2_lines), col3))

    # 3. 缺失必备条款
    missing_items = [
        item for item in (completeness.get("items") or [])
        if isinstance(item, dict) and item.get("status") == "missing"
    ]
    if missing_items:
        for item in missing_items:
            label = str(item.get("label") or item.get("key") or "必备条款")
            risk_hint = str(item.get("risk_hint") or "当前场景必备条款疑似缺失，可能引起权责或履约争议。")
            suggestion = str(item.get("suggestion") or "建议补充完整条款并与业务、法务团队确认。")
            rows.append((f"缺失必备条款：{label}", risk_hint, suggestion))
    else:
        for label in completeness.get("missing_labels") or []:
            rows.append((
                f"缺失必备条款：{label}",
                "当前场景必备条款疑似缺失，可能引起权责或履约争议。",
                "建议补充完善对应条款并由法务与业务团队复核。",
            ))

    # 4. 质检分歧项
    for raw_flag in raw_flags:
        flag_item = _extract_critic_flag(raw_flag, clause_text_by_idx)
        sev = f"（{flag_item['severity']}）" if flag_item["severity"] else ""
        col1 = f"质检分歧{sev}：{flag_item['title']}"
        col2 = flag_item["detail"]
        col3 = flag_item["suggestion"] or "建议人工重点核对专家分歧点并确认最终结论。"
        rows.append((col1, col2, col3))

    # 5. 大模型多 Agent 语义风险与立场改写建议（已过护栏）
    llm_semantic_findings, llm_rewrites = _extract_llm_multi_agent_payload(
        result,
        selected_rewrite_indices=selected_rewrite_indices,
        rewrite_overrides=rewrite_overrides,
    )
    for item in llm_semantic_findings:
        c_idx = item.get("clause_index")
        clause_part = f" · 条款 {c_idx + 1}" if isinstance(c_idx, int) and not isinstance(c_idx, bool) else ""
        risk_title = str(item.get("risk_title") or "语义风险").strip()
        risk_level = str(item.get("risk_level") or "中").strip()
        category = str(item.get("category") or "").strip()
        cat_part = f" [{category}]" if category else ""
        col1 = f"语义风险{clause_part}（{risk_level}风险）：{risk_title}{cat_part}"

        col2_lines: list[str] = []
        evidence = str(item.get("evidence") or "").strip()
        analysis = str(item.get("analysis") or "").strip()
        law_ids = "、".join(str(x) for x in (item.get("law_record_ids") or []) if x not in (None, ""))
        if evidence:
            col2_lines.append(f"原文依据：{evidence}")
        if analysis:
            col2_lines.append(f"深审分析：{analysis}")
        if law_ids:
            col2_lines.append(f"核验法条：{law_ids}")
        if not col2_lines:
            col2_lines.append(risk_title)

        neg_note = str(item.get("negotiation_note") or "").strip()
        col3 = f"谈判建议：{neg_note}" if neg_note else "建议结合语义风险分析进行人工复核并调整条款表述。"
        rows.append((col1, "\n".join(col2_lines), col3))

    for rw in llm_rewrites:
        c_idx = rw.get("clause_index")
        clause_part = f" · 条款 {c_idx + 1}" if isinstance(c_idx, int) and not isinstance(c_idx, bool) else ""
        target_label = str(rw.get("target_label") or "立场改写条款").strip()
        edited_tag = "（含人工行内微调）" if rw.get("_user_edited") else ""
        col1 = f"立场改写{clause_part}：{target_label}{edited_tag}"

        col2_lines = []
        excerpt = str(rw.get("original_excerpt") or "").strip()
        rationale = str(rw.get("rationale") or "").strip()
        if excerpt:
            col2_lines.append(f"原条款摘录：{excerpt}")
        if rationale:
            col2_lines.append(f"改写理由：{rationale}")
        if not col2_lines:
            col2_lines.append("基于我方立场建议优化条款表述。")

        proposed = str(rw.get("proposed_clause") or "").strip()
        compromise = str(rw.get("fallback_compromise") or "").strip()
        col3_lines = [
            f"建议改写条款：{proposed or '（待补充具体改写文本）'}",
            f"退让底线：{compromise or '暂未提供，建议由法务与业务结合商业底线人工确认。'}",
        ]
        rows.append((col1, "\n".join(col2_lines), "\n".join(col3_lines)))

    if not rows:
        rows.append((
            "审查结论",
            "本合同未检出红线或待补全项，仍需人工复核。",
            "建议结合具体交易背景、商业条件与主体资质做最终人工确认。",
        ))
    return rows


def _make_table_cell(
    text: str,
    width_dxa: int,
    *,
    is_header: bool = False,
) -> ET.Element:
    """构建标准 OOXML <w:tc> 单元格元素。"""
    tc = ET.Element(_w("tc"))
    tc_pr = ET.SubElement(tc, _w("tcPr"))
    ET.SubElement(tc_pr, _w("tcW"), {_w("w"): str(width_dxa), _w("type"): "dxa"})
    if is_header:
        ET.SubElement(tc_pr, _w("shd"), {
            _w("val"): "clear",
            _w("color"): "auto",
            _w("fill"): "EEF2F7",
        })
    lines = _clean_xml_text(text).splitlines() or [""]
    for line in lines:
        p = ET.SubElement(tc, _w("p"))
        p_pr = ET.SubElement(p, _w("pPr"))
        ET.SubElement(p_pr, _w("spacing"), {_w("before"): "40", _w("after"): "40"})
        r = ET.SubElement(p, _w("r"))
        if is_header:
            r_pr = ET.SubElement(r, _w("rPr"))
            ET.SubElement(r_pr, _w("b"))
        t = ET.SubElement(r, _w("t"), {f"{{{_XML_NS}}}space": "preserve"})
        t.text = line
    return tc


def _build_revision_appendix_elements(
    rows: list[tuple[str, str, str]],
    *,
    title: str = "谈判修改建议对照表",
    headers: tuple[str, str, str] = ("条款/维度", "风险与立场说明", "建议改写与人工复核意见"),
) -> list[ET.Element]:
    """生成分页符、标题以及规范 OOXML <w:tbl> 元素列表。"""
    # 分页符段落
    page_break_p = ET.Element(_w("p"))
    pb_run = ET.SubElement(page_break_p, _w("r"))
    ET.SubElement(pb_run, _w("br"), {_w("type"): "page"})

    # 标题段落
    title_p = ET.Element(_w("p"))
    title_p_pr = ET.SubElement(title_p, _w("pPr"))
    ET.SubElement(title_p_pr, _w("spacing"), {_w("before"): "120", _w("after"): "120"})
    title_r = ET.SubElement(title_p, _w("r"))
    title_r_pr = ET.SubElement(title_r, _w("rPr"))
    ET.SubElement(title_r_pr, _w("b"))
    ET.SubElement(title_r_pr, _w("sz"), {_w("val"): "28"})
    title_t = ET.SubElement(title_r, _w("t"))
    title_t.text = title

    # 表格与边框、列宽定义
    col_widths = (2200, 3400, 3400)
    tbl = ET.Element(_w("tbl"))
    tbl_pr = ET.SubElement(tbl, _w("tblPr"))
    ET.SubElement(tbl_pr, _w("tblW"), {_w("w"): str(sum(col_widths)), _w("type"): "dxa"})
    borders = ET.SubElement(tbl_pr, _w("tblBorders"))
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        ET.SubElement(borders, _w(edge), {
            _w("val"): "single",
            _w("sz"): "4",
            _w("space"): "0",
            _w("color"): "BFBFBF",
        })
    ET.SubElement(tbl_pr, _w("tblLayout"), {_w("type"): "fixed"})

    tbl_grid = ET.SubElement(tbl, _w("tblGrid"))
    for width in col_widths:
        ET.SubElement(tbl_grid, _w("gridCol"), {_w("w"): str(width)})

    header_tr = ET.SubElement(tbl, _w("tr"))
    for header_text, width in zip(headers, col_widths):
        header_tr.append(_make_table_cell(header_text, width, is_header=True))

    for row in rows:
        tr = ET.SubElement(tbl, _w("tr"))
        for cell_text, width in zip(row, col_widths):
            tr.append(_make_table_cell(cell_text, width, is_header=False))

    return [page_break_p, title_p, tbl]


def _append_before_sect_pr(body: ET.Element, elements: list[ET.Element]) -> None:
    """将元素插入 <w:body> 末尾（若存在 <w:sectPr> 则插在其之前）。"""
    sect_pr_idx: int | None = None
    for idx, child in enumerate(list(body)):
        if child.tag == _w("sectPr"):
            sect_pr_idx = idx
    if sect_pr_idx is None:
        for elem in elements:
            body.append(elem)
    else:
        for offset, elem in enumerate(elements):
            body.insert(sect_pr_idx + offset, elem)


def _inject_comments_into_docx(
    docx_bytes: bytes,
    comments: list[dict[str, Any]],
    *,
    result: dict[str, Any],
    appendix_rows: list[tuple[str, str, str]] | None = None,
) -> bytes:
    """将批注与可选谈判对照表安全注入合法 .docx ZIP 包并补全 OOXML 声明与关系。"""
    src_buf = BytesIO(docx_bytes)
    with zipfile.ZipFile(src_buf, "r") as zin:
        entries = {name: zin.read(name) for name in zin.namelist()}

    doc_root = ET.fromstring(entries["word/document.xml"])
    body = doc_root.find(_w("body"))
    if body is None:
        return docx_bytes
    paragraphs = body.findall(_w("p"))
    if not paragraphs:
        p = ET.Element(_w("p"))
        _append_before_sect_pr(body, [p])
        paragraphs = [p]
    para_texts = [
        _compact("".join(t.text or "" for t in p.iter(_w("t"))))
        for p in paragraphs
    ]
    # 在批注标记改变 Word 段落结构前，沿用预览与二稿的定位结果。
    rewrites = [spec["rewrite"] for spec in comments if "rewrite" in spec]
    placements = {row["_rewrite_index"]: (paragraph, outcome)
                  for row, paragraph, outcome, _ in _rewrite_plan(result, body, rewrites)} if rewrites else {}
    pending_rewrites = []

    existing_ids: list[int] = []
    comments_root: ET.Element
    if "word/comments.xml" in entries:
        comments_root = ET.fromstring(entries["word/comments.xml"])
        for elem in comments_root.findall(_w("comment")):
            raw_id = elem.attrib.get(_w("id")) or elem.attrib.get("id")
            if raw_id and str(raw_id).isdigit():
                existing_ids.append(int(raw_id))
    else:
        comments_root = ET.Element(_w("comments"))

    next_id = (max(existing_ids) + 1) if existing_ids else 0
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    for spec in comments:
        cid = str(next_id)
        next_id += 1
        comment_text = spec["text"]
        if "rewrite" in spec:
            rewrite = spec["rewrite"]
            target_p, outcome = placements[rewrite["_rewrite_index"]]
            if target_p is None:
                label = rewrite.get("target_label") or "立场改写建议"
                target_p = ET.Element(_w("p"))
                _replace_paragraph_text(target_p, f"{label}（{outcome}）")
                pending_rewrites.append(target_p)
                comment_text = f"{comment_text}\n定位结果：{outcome}，请人工核对。"
        else:
            target_p = paragraphs[_match_paragraph(paragraphs, para_texts, spec["target_text"])]

        # Insert commentRangeStart right after w:pPr (if present) or at index 0
        insert_pos = 1 if (len(target_p) > 0 and target_p[0].tag == _w("pPr")) else 0
        range_start = ET.Element(_w("commentRangeStart"), {_w("id"): cid})
        target_p.insert(insert_pos, range_start)
        target_p.append(ET.Element(_w("commentRangeEnd"), {_w("id"): cid}))
        ref_run = ET.Element(_w("r"))
        ref_run.append(ET.Element(_w("commentReference"), {_w("id"): cid}))
        target_p.append(ref_run)

        c_elem = ET.SubElement(
            comments_root,
            _w("comment"),
            {
                _w("id"): cid,
                _w("author"): _clean_xml_text(spec["author"]),
                _w("date"): now_iso,
                _w("initials"): "CR",
            },
        )
        for line in _clean_xml_text(comment_text).splitlines() or [""]:
            cp = ET.SubElement(c_elem, _w("p"))
            cr = ET.SubElement(cp, _w("r"))
            ct = ET.SubElement(cr, _w("t"), {f"{{{_XML_NS}}}space": "preserve"})
            ct.text = line

    if pending_rewrites:
        heading = ET.Element(_w("p"))
        _replace_paragraph_text(heading, "待人工核对的改写建议")
        _append_before_sect_pr(body, [heading, *pending_rewrites])

    if appendix_rows is not None:
        appendix_elements = _build_revision_appendix_elements(appendix_rows)
        _append_before_sect_pr(body, appendix_elements)

    entries["word/document.xml"] = ET.tostring(doc_root, encoding="utf-8", xml_declaration=True)
    entries["word/comments.xml"] = ET.tostring(comments_root, encoding="utf-8", xml_declaration=True)
    if "[Content_Types].xml" in entries:
        entries["[Content_Types].xml"] = _ensure_comments_content_type(entries["[Content_Types].xml"])
    rels_key = "word/_rels/document.xml.rels"
    entries[rels_key] = _ensure_comments_relationship(entries.get(rels_key))

    out_buf = BytesIO()
    with zipfile.ZipFile(out_buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, content in entries.items():
            zout.writestr(name, content)
    return out_buf.getvalue()


def _paragraph_text(paragraph: ET.Element) -> str:
    return "".join(t.text or "" for t in paragraph.iter(_w("t")))


def _plain_body_paragraph(paragraph: ET.Element, body: ET.Element) -> bool:
    return paragraph in body and all(
        child.tag == _w("pPr") or (
            child.tag == _w("r") and all(part.tag in {_w("rPr"), _w("t")} for part in child)
        ) for child in paragraph
    )


def _rewrite_plan(result, body, selected_rewrites):
    """以完整条款匹配唯一、可安全替换的正文段落。"""
    rule = result.get("rule_result") or {}
    clauses = rule.get("clauses") or (rule.get("extraction_result") or {}).get("clauses") or []
    by_text: dict[str, list[ET.Element]] = {}
    for paragraph in body.iter(_w("p")):
        by_text.setdefault(_compact(_paragraph_text(paragraph)), []).append(paragraph)

    plan = []
    for rewrite in selected_rewrites:
        index = rewrite.get("clause_index")
        excerpt = str(rewrite.get("original_excerpt") or "").strip()
        clause = clauses[index] if type(index) is int and 0 <= index < len(clauses) else None
        before = str(clause.get("text") or "").strip() if isinstance(clause, dict) else ""
        matches = by_text.get(_compact(before), []) if before else []
        paragraph = None
        if not str(rewrite.get("proposed_clause") or "").strip():
            outcome = "未应用 · 建议正文为空"
        elif index is None and not excerpt:
            outcome = "新增补充"
        elif len(matches) > 1:
            outcome = "未应用 · 完整段落重复"
        elif not matches or (excerpt and _compact(excerpt) not in _compact(before)):
            outcome = "未应用 · 无法确认完整段落"
        elif not _plain_body_paragraph(matches[0], body):
            outcome = "未应用 · 段落位于表格或含复杂 Word 结构"
        else:
            paragraph = matches[0]
            outcome = "替换正文"
        plan.append((rewrite, paragraph, outcome, before or excerpt))
    counts = Counter(paragraph for _, paragraph, _, _ in plan if paragraph is not None)
    return [
        (rewrite, None, "未应用 · 同一段落存在多条勾选建议", before)
        if counts[paragraph] > 1 else (rewrite, paragraph, outcome, before)
        for rewrite, paragraph, outcome, before in plan
    ]


def _revised_base_bytes(result, source_docx_bytes):
    if source_docx_bytes is not None:
        try:
            with zipfile.ZipFile(BytesIO(source_docx_bytes)) as source:
                if "word/document.xml" in source.namelist():
                    return source_docx_bytes
        except zipfile.BadZipFile:
            pass
    return _fallback_docx_bytes(result)


def preview_docx_rewrites(result, *, source_docx_bytes=None, selected_rewrite_indices=None, rewrite_overrides=None):
    _, rewrites = _extract_llm_multi_agent_payload(
        result, selected_rewrite_indices=selected_rewrite_indices, rewrite_overrides=rewrite_overrides,
    )
    if not rewrites:
        return {}
    with zipfile.ZipFile(BytesIO(_revised_base_bytes(result, source_docx_bytes))) as source:
        body = ET.fromstring(source.read("word/document.xml")).find(_w("body"))
    if body is None:
        return {row["_rewrite_index"]: {"outcome": "未应用 · 无可定位正文", "before": ""} for row in rewrites}
    return {row["_rewrite_index"]: {"outcome": outcome, "before": before}
            for row, _, outcome, before in _rewrite_plan(result, body, rewrites)}


def _replace_paragraph_text(p_elem: ET.Element, new_text: str) -> None:
    """保留段落属性 pPr 与首段字体样式 rPr，替换段落内文本。"""
    from copy import deepcopy

    p_pr = p_elem.find(_w("pPr"))
    first_r = p_elem.find(_w("r"))
    first_r_pr = deepcopy(first_r.find(_w("rPr"))) if first_r is not None and first_r.find(_w("rPr")) is not None else None
    for child in list(p_elem):
        if child is not p_pr:
            p_elem.remove(child)

    lines = _clean_xml_text(new_text).splitlines() or [""]
    r_elem = ET.SubElement(p_elem, _w("r"))
    if first_r_pr is not None:
        r_elem.append(first_r_pr)
    for line_idx, line in enumerate(lines):
        if line_idx > 0:
            ET.SubElement(r_elem, _w("br"))
        t_elem = ET.SubElement(r_elem, _w("t"), {f"{{{_XML_NS}}}space": "preserve"})
        t_elem.text = line


def _build_supplement_paragraphs(target_label: str, proposed_clause: str) -> list[ET.Element]:
    """构建新增补充条款的小标题与正文段落。"""
    head_p = ET.Element(_w("p"))
    head_pr = ET.SubElement(head_p, _w("pPr"))
    ET.SubElement(head_pr, _w("spacing"), {_w("before"): "120", _w("after"): "40"})
    head_r = ET.SubElement(head_p, _w("r"))
    head_r_pr = ET.SubElement(head_r, _w("rPr"))
    ET.SubElement(head_r_pr, _w("b"))
    head_t = ET.SubElement(head_r, _w("t"), {f"{{{_XML_NS}}}space": "preserve"})
    head_t.text = f"【补充条款】{_clean_xml_text(target_label or '待补充条款')}"

    body_p = ET.Element(_w("p"))
    _replace_paragraph_text(body_p, proposed_clause)
    return [head_p, body_p]


def build_annotated_docx(
    result: dict[str, Any],
    *,
    source_docx_bytes: bytes | None = None,
    finding_reviews: list[dict[str, Any]] | None = None,
    include_revision_appendix: bool = True,
    selected_rewrite_indices: list[int] | set[int] | tuple[int, ...] | None = None,
    rewrite_overrides: dict[int, str] | dict[str, str] | None = None,
) -> bytes:
    """为审查结果构建带原生 Word 批注（Comments）及可选谈判修改对照表的 .docx 字节流。"""
    base_bytes = _revised_base_bytes(result, source_docx_bytes)
    comments = _collect_comments(
        result,
        finding_reviews=finding_reviews,
        selected_rewrite_indices=selected_rewrite_indices,
        rewrite_overrides=rewrite_overrides,
    )
    appendix_rows = (
        _collect_revision_rows(
            result,
            finding_reviews=finding_reviews,
            selected_rewrite_indices=selected_rewrite_indices,
            rewrite_overrides=rewrite_overrides,
        )
        if include_revision_appendix
        else None
    )
    return _inject_comments_into_docx(base_bytes, comments, result=result, appendix_rows=appendix_rows)


def build_revised_docx(
    result: dict[str, Any],
    *,
    source_docx_bytes: bytes | None = None,
    selected_rewrite_indices: list[int] | set[int] | tuple[int, ...] | None = None,
    include_revision_appendix: bool = True,
    rewrite_overrides: dict[int, str] | dict[str, str] | None = None,
) -> bytes:
    """按勾选的大模型立场改写直接替换合同对应段落（或文末追加补充条款）并生成修订二稿 .docx。"""
    base_bytes = _revised_base_bytes(result, source_docx_bytes)
    with zipfile.ZipFile(BytesIO(base_bytes), "r") as zin:
        entries = {name: zin.read(name) for name in zin.namelist()}

    doc_root = ET.fromstring(entries["word/document.xml"])
    body = doc_root.find(_w("body"))
    if body is None:
        return base_bytes

    _, selected_rewrites = _extract_llm_multi_agent_payload(
        result,
        selected_rewrite_indices=selected_rewrite_indices,
        rewrite_overrides=rewrite_overrides,
    )

    applied_rows: list[tuple[str, str, str]] = []
    supplement_elements: list[ET.Element] = []

    for rw, paragraph, outcome, before in _rewrite_plan(result, body, selected_rewrites):
        proposed = str(rw.get("proposed_clause") or "").strip()
        c_idx = rw.get("clause_index")
        target_label = str(rw.get("target_label") or "立场改写条款").strip()
        compromise = str(rw.get("fallback_compromise") or "").strip()
        if paragraph is not None:
            _replace_paragraph_text(paragraph, proposed)
        elif outcome == "新增补充":
            supplement_elements.extend(_build_supplement_paragraphs(target_label, proposed))
        prefix = f"条款 {c_idx + 1} · " if type(c_idx) is int else ""
        edited_mark = " · 含人工行内微调" if rw.get("_user_edited") else ""
        action_label = f"{prefix}{target_label}\n（{outcome}{edited_mark}）"
        after_col = f"待人工确认：{proposed or '—'}" if outcome.startswith("未应用") else f"已写入正文：{proposed}"
        if compromise:
            after_col += f"\n退让底线：{compromise}"
        applied_rows.append((action_label, before or "—", after_col))

    if supplement_elements:
        _append_before_sect_pr(body, supplement_elements)

    if include_revision_appendix:
        if not applied_rows:
            applied_rows.append((
                "未应用正文修订",
                "未勾选改写建议或所选条目缺少可替换条款正文。",
                "已完整保留原合同正文，未作自动改写。",
            ))
        appendix_elements = _build_revision_appendix_elements(
            applied_rows,
            title="已应用修订对照表",
            headers=("修订条款与方式", "原条款摘录", "建议正文与退让底线"),
        )
        _append_before_sect_pr(body, appendix_elements)

    entries["word/document.xml"] = ET.tostring(doc_root, encoding="utf-8", xml_declaration=True)
    out_buf = BytesIO()
    with zipfile.ZipFile(out_buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, content in entries.items():
            zout.writestr(name, content)
    return out_buf.getvalue()


_DOCX_BLANK_SLOT_RE = re.compile(r"_{2,}|＿{2,}|□{2,}|（\s*）|\(\s*\)")


def build_completed_docx(
    result: dict[str, Any],
    *,
    source_docx_bytes: bytes | None = None,
    selected_rewrite_indices: list[int] | set[int] | tuple[int, ...] | None = None,
    blank_fills: dict[str, str] | None = None,
    drafted_clauses: list[dict[str, Any]] | None = None,
    rewrite_overrides: dict[int, str] | dict[str, str] | None = None,
) -> bytes:
    """基于修订二稿进一步应用空白占位填补与大模型起草缺失条款，输出完整签约版 .docx。"""
    revised_bytes = build_revised_docx(
        result,
        source_docx_bytes=source_docx_bytes,
        selected_rewrite_indices=selected_rewrite_indices,
        include_revision_appendix=True,
        rewrite_overrides=rewrite_overrides,
    )
    fills = {
        str(k).strip(): _clean_xml_text(str(v or "").strip())
        for k, v in (blank_fills or {}).items()
        if str(k).strip() and str(v or "").strip()
    }
    drafts = [d for d in (drafted_clauses or []) if isinstance(d, dict) and str(d.get("clause_text") or "").strip()]
    if not fills and not drafts:
        return revised_bytes

    with zipfile.ZipFile(BytesIO(revised_bytes), "r") as zin:
        entries = {name: zin.read(name) for name in zin.namelist()}

    doc_root = ET.fromstring(entries["word/document.xml"])
    body = doc_root.find(_w("body"))
    if body is None:
        return revised_bytes

    with zipfile.ZipFile(BytesIO(_revised_base_bytes(result, source_docx_bytes))) as source:
        original_body = ET.fromstring(source.read("word/document.xml")).find(_w("body"))
    paragraphs = body.findall(_w("p"))
    extra_rows: list[tuple[str, str, str]] = []

    # 1. 填补正文中的空白占位符
    for key_label, val in fills.items():
        clean_key = _compact(key_label)
        matches = [p for p in original_body.iter(_w("p")) if clean_key in _compact(_paragraph_text(p))
                   and _DOCX_BLANK_SLOT_RE.search(_paragraph_text(p))] if original_body is not None else []
        if len(matches) == 1 and _plain_body_paragraph(matches[0], original_body):
            raw = _paragraph_text(matches[0])
            position = original_body.findall(_w("p")).index(matches[0])
            target = paragraphs[position]
            if len(_DOCX_BLANK_SLOT_RE.findall(raw)) == 1 and _paragraph_text(target) == raw:
                revised = _DOCX_BLANK_SLOT_RE.sub(lambda _: val, raw, count=1)
                _replace_paragraph_text(target, revised)
                extra_rows.append((f"空白项填补 · {key_label}", raw, revised))
                continue
        extra_rows.append((f"未应用填补 · {key_label}", "无法确认唯一且未被修订的空白占位符", f"待人工确认：{val}"))

    # 2. 追加缺失条款起草补全段落（插在末尾对照表/sectPr 之前）
    draft_elements: list[ET.Element] = []
    for d in drafts:
        title = str(d.get("title") or d.get("dimension") or "补全条款").strip()
        clause_text = _clean_xml_text(str(d.get("clause_text") or "").strip())
        draft_elements.extend(_build_supplement_paragraphs(f"补全条款 · {title}", clause_text))
        extra_rows.append((f"缺失条款起草 · {title}", "原合同未见对应必备约定", clause_text))

    if draft_elements:
        # 插在已应用修订对照表标题段落之前（若存在），否则 sectPr 之前
        children = list(body)
        insert_pos = len(children)
        for idx, ch in enumerate(children):
            txt = "".join(t.text or "" for t in ch.iter(_w("t")))
            if "已应用修订对照表" in txt or ch.tag == _w("sectPr"):
                insert_pos = idx
                break
        for offset, el in enumerate(draft_elements):
            body.insert(insert_pos + offset, el)

    if extra_rows:
        appendix_elements = _build_revision_appendix_elements(
            extra_rows,
            title="空白填补与缺失条款补全清单",
            headers=("补全项与处理结果", "原合同状态/占位", "填补建议或正文"),
        )
        _append_before_sect_pr(body, appendix_elements)

    entries["word/document.xml"] = ET.tostring(doc_root, encoding="utf-8", xml_declaration=True)
    out_buf = BytesIO()
    with zipfile.ZipFile(out_buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, content in entries.items():
            zout.writestr(name, content)
    return out_buf.getvalue()
