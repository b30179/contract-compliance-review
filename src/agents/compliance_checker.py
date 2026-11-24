"""Explainable review signals plus genuine local Chroma candidate retrieval.

Rules produce review priorities, not calibrated probabilities or legal verdicts.
The CCL 0–4 upstream annotation scale is never read by this implementation.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
import os
import re
from unicodedata import normalize

from src.rag.index import DEFAULT_INDEX, DEFAULT_LAWS, LawRetriever

from .clause_extractor import ARTICLE
from .state import AgentState, ComplianceUpdate


_DAILY_NUMBER = r"\d+(?:[.．]\d+)?"
_DAILY_DIGITS = str.maketrans("零〇一二两三四五六七八九点", "001223456789.")
_DAILY_HAN_RATE = r"(?:[一二两三四五六七八九]?十[一二三四五六七八九]?|[零〇一二两三四五六七八九])(?:点[零〇一二三四五六七八九]+)?"
# Keep the rate near its daily marker. Allow a soft line wrap in the amount
# phrase, but never consume a sentence terminator in that phrase.
_DAILY_RATE_GAP = r"(?:[^\r\n。；;！？!?]|\r?\n(?=[^\S\r\n]*(?:总?(?:金额|价款)|\d|千分之))){0,30}?"


RULES = [
    {"rule_id": "R-OLD-CONTRACT-LAW", "weight": 50, "risk_level": "中",
     "description": "合同中出现旧《合同法》名称；需核对合同年代及审查适用依据。",
     "opinion": "核对合同签订和履行时间，人工确认是否应调整引用；单凭名称不判断合同无效。",
     "pattern": r"(?<!劳动)《?(?:中华人民共和国)?合同法(?!律)》?"},
    {"rule_id": "R-ABSOLUTE-EXEMPTION", "weight": 80, "risk_level": "高",
     "description": "出现不承担任何/一切责任等绝对免责措辞，需核对责任种类和条款性质。",
     "opinion": "人工核查免责范围、过错程度及是否为格式条款；不自动宣告违法或无效。",
     "pattern": r"(?:不承担|不负责|不予承担|不赔偿|不赔付)[^。！？!?；;：:\r\n]{0,36}?"
                r"(?:保险责任|责任|损失|赔偿|赔付|债务|义务)"},
    {"rule_id": "R-UNILATERAL-DISCRETION", "weight": 50, "risk_level": "中",
     "description": "单方最终解释或随时任意解除/变更权，需核对双方权利及法定条件。",
     "opinion": "建议明确权利边界、触发条件、通知程序及相对方救济，交人工确认。",
     "pattern": r"(?:最终解释权(?:归|由|属于).{0,20}(?:甲方|乙方|一方|本公司)|"
                r"(?:甲方|乙方|一方|本公司).{0,20}(?:享有|保留).{0,8}最终解释权|"
                r"(?:甲方|乙方|一方|本公司).{0,10}(?:可|有权).{0,8}(?:随时|任意).{0,8}(?:解除|变更|终止)|"
                r"最终解释权(?:归|由|属于)(?!双方|各方)[^\u3002；;\n]{0,12}所有)"},
    {"rule_id": "R-DAILY-PENALTY", "weight": 50, "risk_level": "中",
     "description": "每日违约金明示比例高于0.1%触发人工关注；此为工程阈值，并非法定上限。",
     "opinion": "结合实际损失、计费基数、履行情况与累计上限人工复核，不能单靠该比例认定过高。",
     "pattern": (r"(?:每日|每天|按日|日违约金|每逾期[一1１][日天])"
                 rf"{_DAILY_RATE_GAP}(?:(?<![\d.．])(?P<rate>{_DAILY_NUMBER})\s*(?P<unit>%|％|‰|‱)"
                 rf"|千分之[^\S\r\n]*(?P<thousandth>{_DAILY_NUMBER}|{_DAILY_HAN_RATE})"
                 r"(?![\d.．零〇一二两三四五六七八九十百千万亿点]))")},
    {"rule_id": "R-TEMPLATE-BLANK", "weight": 20, "risk_level": "低",
     "description": "明确字段后保留模板横线/方框，需填写核对；不虚构交易数据。",
     "opinion": "由合同双方核对并填写真实字段；公开模板本身的空白不表示已发生交易风险。",
     "pattern": r"(?:金额|价款|费用|合同期限|签订日期|履行期限|交付日期|付款期限)[^\n。；;]{0,16}(?:_{2,}|＿{2,}|□{2,})|"
                r"第[一二三四五六七八九十百]+条[^\u3002；;\n]{0,24}[:：][ \u3000]*[。；;]"},
]
RISK_SCALE = {
    "name": "rule_priority_max_v1", "range": [0, 100],
    "formula": "max(matched_rules.weight); null when no rule matches",
    "weights": {"高": 80, "中": 50, "低": 20},
    "meaning": "规则复核优先级；不是概率、准确率、司法结论或CCL上游0–4标签。",
}


# W20 any/benefit/explicit_or_pronoun/any: heading category and notice
# language are not gates. Context is local, plus a recognizable section title.
_EXEMPTION_CLAUSES = re.compile(r"[^。！？!?；;：:]+")
_EXEMPTION_HEADING = re.compile(
    r"(?:(?:第[一二三四五六七八九十百0-9]+条|\d{1,2}\.\d{1,2})\s*)?"
    r"[\u3400-\u9fff]{1,26}[：:]?"
)
_EXEMPTION_CONTEXT = re.compile(
    r"效力中止|合同中止|中止期间|复效|效力恢复|犹豫期|明确说明|如实告知|"
    r"退换货|退货|换货|保险事故通知|事故通知|未及时通知|"
    r"(?:本项|该项|这一项)(?:保险金|保险责任|保障|给付)"
)
_EXEMPTION_ACTOR = re.compile(
    r"(?P<actor>保险公司|(?<!被)保险人|本公司|承保人|我们|我方|甲方|乙方|其)\s*"
    r"(?:(?:对于?|就)[^。！？!?；;：:]{1,35}?[，,]?)?\s*\Z"
)
_INSURER = re.compile(r"保险公司|(?<!被)保险人|承保人|本公司")
_INSURER_ANTECEDENT = re.compile(r"(?:^|[，,]|由)(?:保险公司|保险人|承保人|本公司)")
_OTHER_INSURANCE_ROLE = re.compile(r"被保险人|投保人|受益人")
_INSURANCE_DENIAL = re.compile(
    r"(?:也|亦|均)?(?:(?:不承担|不予承担|拒绝承担)(?:保险责任|赔偿责任|赔付责任|"
    r"(?:给付|支付)[^，,。；：:]{0,24}?保险金(?:的责任)?)"
    r"|(?:不负责|不予|拒绝|不)(?:赔偿|赔付|给付(?:各项)?保险金))(?=[：:]$)"
)
_EXEMPTION_DIRECTION = re.compile(
    r"不受[^。；]{0,80}限制|(?:免责|责任免除)[^。；]{0,30}不(?:产生|发生)(?:法律)?效力"
)
_EXEMPTION_NOTICE = re.compile(r"提示说明义务|提示义务|说明义务|特别提示|履行[^。；]{0,12}提示")
_NON_EXEMPTION_ITEM = re.compile(
    r"[:：](?:是|系)?指|是指|定义为|编码|分类章|另(?:有|行)约定|特别约定如下|补充约定|补充协议"
)


def _own_insurance_denial(main: str) -> bool:
    for denial in _INSURANCE_DENIAL.finditer(main):
        subject = _EXEMPTION_ACTOR.search(main, 0, denial.start())
        if not subject or _is_negated(main, denial.start()):
            continue
        actor = subject["actor"]
        if actor in {"保险公司", "保险人", "承保人"}:
            return True
        prefix = main[:subject.start()]
        if actor in {"本公司", "我们", "我方"} and ("保险" in denial[0] or _INSURER.search(prefix)):
            return True
        if actor in {"甲方", "乙方"} and re.search(rf"{actor}(?:为|即|[（(])(?:保险人|保险公司|承保人)", prefix):
            return True
        if actor == "其":
            antecedents = list(_INSURER_ANTECEDENT.finditer(prefix))
            if antecedents and not _OTHER_INSURANCE_ROLE.search(prefix, antecedents[-1].end()):
                return True
    return False


def _linked_exemption_spans(text: str, offset: int, parts):
    article = ARTICLE.match(text)
    if article is None or ARTICLE.search(text, article.end()):
        return
    title = text[article.end():].partition("\n")[0].strip()
    if _EXEMPTION_HEADING.fullmatch(title) and _EXEMPTION_CONTEXT.search(title):
        return
    for part in parts:
        if not part["is_list_item"]:
            continue
        main = part["parent_main_clause"]
        main_start, main_end = main["start_offset"] - offset, main["end_offset"] - offset
        item_start, item_end = part["start_offset"] - offset, part["end_offset"] - offset
        if not article.end() <= main_start < main_end <= item_start < item_end <= len(text):
            continue
        if text[main_start:main_end] != main["text"] or text[item_start:item_end] != part["text"]:
            continue
        main_text = re.sub(r"\s+", "", main["text"])
        item_text = re.sub(r"\s+", "", part["text"])
        if any(guard.search(value) for guard in (_EXEMPTION_CONTEXT, _EXEMPTION_DIRECTION, _EXEMPTION_NOTICE)
               for value in (main_text, item_text)):
            continue
        if (item_text.endswith(("：", ":")) or _NON_EXEMPTION_ITEM.search(item_text)
                or not _own_insurance_denial(main_text)):
            continue
        yield {"main_clause": main, "exemption_clause": {
            key: part[key] for key in ("text", "start_offset", "end_offset")
        }}


def _absolute_exemption_matches(text: str, pattern: re.Pattern[str], offset: int = 0, parts=()):
    first_line, sep, _ = text.partition("\n")
    heading = re.sub(r"\s+", "", first_line)
    if sep and _EXEMPTION_HEADING.fullmatch(heading) and _EXEMPTION_CONTEXT.search(heading):
        return
    for clause in _EXEMPTION_CLAUSES.finditer(text):
        start, end = clause.span()
        for match in pattern.finditer(text, start, end):
            if (_EXEMPTION_ACTOR.search(text, start, match.start())
                    and not _EXEMPTION_CONTEXT.search(re.sub(r"\s+", "", clause[0]))):
                yield match, None
    if parts:
        for context in _linked_exemption_spans(text, offset, parts):
            yield None, context


def _is_negated(text: str, position: int) -> bool:
    # Conservative local phrase guard, not a claim of general Chinese negation understanding.
    prefix = re.split(r"[。；;！？!?\n]", text[:position])[-1][-16:]
    return bool(re.search(r"(?:不得|不能|不可|禁止|不予|无权).{0,10}$", prefix))


def _daily_percent(match: re.Match[str]) -> float:
    thousandth = match["thousandth"]
    if thousandth is None:
        number = float(normalize("NFKC", match["rate"]))
        return number / {"%": 1, "％": 1, "‰": 10, "‱": 100}[match["unit"]]

    number = normalize("NFKC", thousandth).translate(_DAILY_DIGITS)
    whole, point, fraction = number.partition(".")
    if "十" in whole:
        tens, _, ones = whole.partition("十")
        whole = str(int(tens or "1") * 10 + int(ones or "0"))
    return float(whole + point + fraction) / 10


_DAILY_SENTENCE_BREAK = re.compile(
    r"[。；;！？!?]|(?:\r?\n[ \t]*){2,}|\r?\n(?=[ \t]*(?:第[一二三四五六七八九十百0-9]+条|[（(]?[一二三四五六七八九十0-9]+[）)、.]))"
)


def _daily_penalty_sentence(text: str, start: int, end: int) -> str:
    """提取每日违约金命中所在句；允许句内单次 PDF 排版软换行，但保留标点、空行与条号边界。"""
    sentence_start = 0
    for sep in _DAILY_SENTENCE_BREAK.finditer(text, 0, start):
        sentence_start = sep.end()
    after = _DAILY_SENTENCE_BREAK.search(text, end)
    sentence_end = after.start() if after else len(text)
    return text[sentence_start:sentence_end]


def evaluate_rules(text: str, start_offset: int = 0, *, article_parts=()) -> list[dict]:
    """Return exact original evidence spans and public fixed weights."""
    matches = []
    for rule in RULES:
        pattern = re.compile(rule["pattern"])
        candidates = (_absolute_exemption_matches(text, pattern, start_offset, article_parts)
                      if rule["rule_id"] == "R-ABSOLUTE-EXEMPTION"
                      else ((match, None) for match in pattern.finditer(text)))
        for match, context in candidates:
            if match is not None and _is_negated(text, match.start()):
                continue
            if rule["rule_id"] == "R-UNILATERAL-DISCRETION" and re.search(
                    r"(?:不得|不能|不可|禁止|不予|无权).{0,10}(?:享有|保留|随时|任意)", match.group()):
                continue
            if rule["rule_id"] == "R-DAILY-PENALTY":
                sentence = _daily_penalty_sentence(text, match.start(), match.end())
                if "违约金" not in re.sub(r"\s+", "", sentence):
                    continue
                daily_percent = _daily_percent(match)
                if daily_percent <= 0.1:
                    continue
            evidence = {
                key: rule[key] for key in ("rule_id", "weight", "risk_level", "description", "opinion")
            }
            if context is None:
                evidence.update({"matched_text": match.group(),
                                 "start_offset": start_offset + match.start(),
                                 "end_offset": start_offset + match.end()})
            else:
                item = context["exemption_clause"]
                evidence.update({"matched_text": item["text"], "start_offset": item["start_offset"],
                                 "end_offset": item["end_offset"], "context_evidence": context})
            if rule["rule_id"] == "R-DAILY-PENALTY":
                evidence.update({"daily_percent": daily_percent, "review_threshold_percent": 0.1,
                                 "threshold_is_legal_limit": False})
            matches.append(evidence)
    return matches


def _empty_result(status: str, message: str) -> dict:
    return {
        "status": status, "findings": [], "risk_score": None,
        "risk_score_scale": RISK_SCALE, "law_ref": [], "total_clauses": 0,
        "risk_distribution": {level: 0 for level in ("高", "中", "低", "未判定")},
        "summary": message, "rag": {"queried_clause_count": 0, "candidate_count": 0},
        "message": message,
    }


def _scenario_focus(state: AgentState, retriever: LawRetriever,
                    findings: list[dict]) -> tuple[dict, dict]:
    """Resolve the scenario policy and collect extra candidate law references.

    Scenario focus only appends information: the base candidate list, the law
    reference list, the risk score and the risk distribution are never rewritten
    here. Extra candidates carry ``candidate_only=True`` plus a scenario marker
    so the service layer can keep them apart from the base candidates.
    """
    policy = state.get("scenario_policy") or {}
    label = str(state.get("scenario") or "")
    focus: dict = {
        "label": label,
        "method": str(state.get("scenario_method") or ""),
        "confidence": state.get("scenario_confidence", 0.0),
        "focus_rule_ids": list(policy.get("focus_rule_ids", [])),
        "matched_focus_rule_ids": [],
        "extra_retrieval_terms": [],
        "extra_candidate_count": 0,
        "extra_candidate_unique_count": 0,
        "extra_pool_count": 0,
        "basis": str(policy.get("basis") or ""),
        "retrieval_errors": [],
        "meaning": "场景只追加检索范围与规则侧重；基础候选、法条清单、风险分与风险分布不变。",
    }
    if not label or not policy.get("retrieval_terms"):
        return focus, {}
    matched: list[str] = []
    for finding in findings:
        for rule in finding.get("matched_rules", []):
            rule_id = str(rule.get("rule_id", ""))
            if rule_id and rule_id in focus["focus_rule_ids"] and rule_id not in matched:
                matched.append(rule_id)
    focus["matched_focus_rule_ids"] = matched
    terms = [str(term).strip() for term in policy.get("retrieval_terms", []) if str(term).strip()]
    keywords = [str(word).strip() for word in policy.get("clause_keywords", []) if str(word).strip()]
    pool: dict[str, dict] = {}
    used: list[str] = []
    for term in terms:
        try:
            hits = retriever.search(term, top_k=2)
        except Exception as error:
            reason = str(error)
            for key, secret in os.environ.items():
                if secret and any(part in key.upper() for part in ("PASSWORD", "API_KEY", "JWT_SECRET", "TOKEN")):
                    reason = reason.replace(secret, "[REDACTED]")
            reason = re.sub(r"([a-zA-Z][a-zA-Z0-9+.-]*://)[^\s/@]+(?::[^\s/@]*)?@", r"\1[REDACTED]@", reason)
            focus["retrieval_errors"].append({"term": term, "error_type": type(error).__name__,
                                               "reason": reason[:300]})
            hits = []
        if hits:
            used.append(term)
        for hit in hits:
            record_id = str(hit.get("record_id", ""))
            if not record_id or record_id in pool:
                continue
            item = dict(hit)
            item["scenario_term"] = term
            pool[record_id] = item
    focus["extra_retrieval_terms"] = used
    focus["extra_pool_count"] = len(pool)
    if focus["retrieval_errors"]:
        focus["warning"] = "规则检索失败，已跳过失败查询的场景补充候选；基础规则命中与风险分不变。"
    if not pool:
        return focus, {}
    extras: dict[int, list[dict]] = {}
    for finding in findings:
        clause_text = str(finding.get("text", ""))
        if keywords and not any(word in clause_text for word in keywords):
            continue
        existing = {str(item.get("record_id", "")) for item in finding.get("candidates", [])}
        added: list[dict] = []
        for record_id, item in pool.items():
            if record_id in existing:
                continue
            extra = dict(item)
            extra["candidate_only"] = True
            extra["scenario_extra"] = True
            extra["scenario_label"] = label
            added.append(extra)
        if added:
            extras[int(finding.get("clause_index", -1))] = added
    focus["extra_candidate_count"] = sum(len(items) for items in extras.values())
    focus["extra_candidate_unique_count"] = len({str(item.get("record_id", ""))
                                                 for items in extras.values() for item in items})
    return focus, extras


def compliance_checker(state: AgentState) -> ComplianceUpdate:
    """Consume only current extraction; exceptions are handled by Supervisor."""
    if state.get("mode", "offline_stub") == "offline_stub":
        return {
            "compliance_result": {
                "status": "stub", "findings": [], "risk_score": None, "law_ref": [],
                "message": "待 W2 实现合规校验；本次未评估风险或检索法条。",
            },
            "events": ["compliance_checker"],
        }
    extraction_status = state.get("extraction_result", {}).get("status")
    if extraction_status not in ("success", "empty"):
        return {"compliance_result": _empty_result("skipped", "条款抽取未成功，合规校验已跳过，不能认定无风险。"),
                "events": ["compliance_checker"]}
    clauses = state.get("clauses", [])
    if not clauses:
        return {"compliance_result": _empty_result("empty", "本次未抽到条款，未完成风险评估。"),
                "events": ["compliance_checker"]}
    review_date = state.get("review_date") or datetime.now(
        timezone(timedelta(hours=8))).date().isoformat()
    top_k = state.get("top_k", 3)
    findings, law_refs, all_weights = [], {}, []
    distribution: Counter = Counter({level: 0 for level in ("高", "中", "低", "未判定")})
    with LawRetriever(Path(state.get("laws_path") or DEFAULT_LAWS),
                      Path(state.get("rag_index_path") or DEFAULT_INDEX), review_date) as retriever:
        for index, clause in enumerate(clauses):
            text, start, end = clause["text"], clause["start_offset"], clause["end_offset"]
            if state.get("text", "")[start:end] != text:
                raise ValueError("条款原文偏移不匹配：clause_index=" + str(index))
            matched_rules = evaluate_rules(text, start, article_parts=clause.get("article_parts") or ())
            candidates = retriever.search(text, top_k=top_k)
            strongest = max(matched_rules, key=lambda item: item["weight"], default=None)
            risk_level = strongest["risk_level"] if strongest else "未判定"
            distribution[risk_level] += 1
            all_weights.extend(item["weight"] for item in matched_rules)
            for candidate in candidates:
                law_refs[candidate["record_id"]] = candidate
            opinion = ("；".join(dict.fromkeys(item["opinion"] for item in matched_rules))
                       if matched_rules else "本次规则未检出风险信号；规则覆盖有限，待人工复核。")
            opinion += (" 检索结果仅为候选依据，未确认适用。" if candidates
                        else " 未检索到满足相似度及词法重合阈值的候选法条。")
            findings.append({
                "clause_index": index, "clause_type": clause.get("clause_type", "其他"),
                "text": text, "start_offset": start, "end_offset": end,
                "risk_level": risk_level, "matched_rules": matched_rules,
                "candidates": candidates, "opinion": opinion,
            })
            linked = [hit["context_evidence"] for hit in matched_rules if "context_evidence" in hit]
            if linked:
                findings[-1]["context_evidence"] = linked
        scenario_focus, scenario_extras = _scenario_focus(state, retriever, findings)
        manifest = retriever.manifest
        rag = {"indexed_count": manifest["indexed_count"], "as_of": review_date,
               "top_k": top_k, "queried_clause_count": len(clauses),
               "candidate_count": sum(len(item["candidates"]) for item in findings),
               "unique_candidate_count": len(law_refs),
               "source_sha256": manifest["source_sha256"],
               "source_fingerprint": manifest["fingerprint"],
               "index_directory": manifest["index_directory"],
               "vector_config": manifest["vector_config"],
               "filter_policy": manifest["filter_policy"],
               "storage_policy": manifest["storage_policy"],
               "similarity_threshold": manifest["similarity_threshold"],
               "min_bigram_overlap": manifest["min_bigram_overlap"],
               "validity_scope": manifest["validity_scope"]}
        # Scenario extras are appended after the retrieval counters are frozen,
        # so the base candidate count and the law reference list stay identical.
        for finding in findings:
            added = scenario_extras.get(int(finding.get("clause_index", -1)))
            if added:
                finding["candidates"] = list(finding.get("candidates", [])) + added
    summary = (f"检查 {len(clauses)} 条抽取条款；高 {distribution['高']} / 中 {distribution['中']} / "
               f"低 {distribution['低']} / 未判定 {distribution['未判定']}。"
               "当前为规则实现，未接LLM；未检出不等于无风险，候选法条不等于已确认适用。")
    warnings = [scenario_focus["warning"]] if scenario_focus.get("warning") else []
    if warnings:
        summary += " " + " ".join(warnings)
    return {
        "compliance_result": {
            "status": "success", "findings": findings,
            "risk_score": max(all_weights) if all_weights else None,
            "risk_score_scale": RISK_SCALE, "law_ref": list(law_refs.values()),
            "summary": summary, "total_clauses": len(clauses),
            "risk_distribution": dict(distribution), "rag": rag, "message": summary,
            "scenario_focus": scenario_focus,
            "warnings": warnings,
        },
        "events": ["compliance_checker"],
    }
