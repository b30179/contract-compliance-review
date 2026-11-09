"""Recount the W19 exemption specification from receipts or the five W13 PDFs."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import re
import sys

RULE_ID = "R-ABSOLUTE-EXEMPTION"
WIDE = re.compile(
    r"(?:不承担|不负责|不予承担|免除|排除|不赔偿|不赔付)[^。；;\n]{0,24}"
    r"(?:任何|全部|一切|所有)?[^。；;\n]{0,12}?(?:责任|损失|赔偿|赔付|债务|义务)"
    r"|任何(?:损失|情形|原因|间接损失)"
    r"|(?:间接损失|可得利益损失)[^。；;\n]{0,8}?(?:不|不予)[^。；;\n]{0,4}?(?:赔|偿)"
)
ANCHOR_IDS = {
    "RS-02", "RS-03", "RS-04", "RS-07", "RS-09",
    "caixin::责任免除", "junlong::责任免除",
}
SOURCES = {
    "caixin": "https://life.hnchasing.com/assets/content/file/20250915/1757919003537074119.pdf",
    "cpic": "https://www.psbc.com/cn/grfw/tzlc/bx/hlwbxxxpl/cpfwgg/202509/P020250904609359268870.pdf",
    "junlong": "https://upload-1302155418.cos.ap-guangzhou.myqcloud.com/pdf/2026/05/23/1779530236458119442_iX.pdf",
    "sunshine": "https://main.citiccardcdn.citicbank.com/tc/baoxian/yangguangrenshou/ikebaoquan01.pdf",
    "tongfang": "https://market.cmbchina.com/ccard/bx/pdf/tongfang/product23_1.pdf",
}
GROUPS = ("anchors", "insurance_controls", "a_excerpts", "other_w13_positives", "w13_bench_controls")
EXEMPT_HEADINGS = ("责任免除", "免责条款", "责任减轻")
BODY_START = re.compile(r"^第[一二三四五六七八九十百]+[章条]")
HEAD_LINE = re.compile(r"^(\d{1,2}\.\d{1,2}|第[一二三四五六七八九十百]+条)\s*(\S.{0,20})")
CLAUSE_END = re.compile(r"[。！？；;：:]")
CONTEXTS = {
    "suspension": r"效力中止|合同中止|中止期间|复效|效力恢复",
    "cooling_off": r"犹豫期",
    "explanation_or_disclosure": r"明确说明|如实告知",
    "goods_returns": r"退换货|退货|换货",
    "accident_notice": r"保险事故通知|事故通知|未及时通知",
}
COMMON_CONTEXTS = set(CONTEXTS) - {"accident_notice"}
NOTICE = re.compile(r"明确说明|特别提示|足以引起.{0,12}注意.{0,5}提示|提示义务|说明义务|作出提示|作了提示")
NOTICE_CONDITIONAL = re.compile(r"未(?:作|予|履行).{0,12}(?:提示|说明)|未向.{0,10}(?:提示|说明)")
DENIAL = re.compile(r"^(?:不承担|不负责|不予承担|不赔偿|不赔付)")
ACTOR_AT_END = re.compile(
    r"(?P<actor>保险公司|保险人|本公司|承保人|我们|我方|甲方|乙方|其)\s*"
    r"(?:(?:对于?|就)[^。；;：:]{1,35}?[，,]?)?\s*$"
)
OBJECT = re.compile(r"保险责任|保险金|赔偿|赔付|给付|损失|责任|债务|义务")

COMBINATIONS = {
    "current": (),
    "wide": (),
    "heading": ("exemption_heading",),
    "common_contexts": ("outside_common_contexts",),
    "notice": ("without_notice_language",),
    "explicit_actor": ("explicit_own_denial",),
    "context_actor": ("outside_common_contexts", "explicit_own_denial"),
    "context_notice_actor": ("outside_common_contexts", "without_notice_language", "explicit_own_denial"),
    "including_accident_notice": ("outside_common_contexts", "without_notice_language",
                                  "explicit_own_denial", "outside_accident_notice"),
    "including_heading": ("outside_common_contexts", "without_notice_language",
                           "explicit_own_denial", "outside_accident_notice", "exemption_heading"),
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def is_exemption(title):
    return any(word in re.sub(r"\s+", "", title) for word in EXEMPT_HEADINGS)


def section_rows(pdf):
    # Same body start, numbered headings, and short-title limits as W13's v5 extraction.
    import pypdfium2 as pdfium

    with pdfium.PdfDocument(str(pdf)) as document:
        lines = [line.strip() for page in document
                 for line in page.get_textpage().get_text_range().splitlines()]
    lines = [line for line in lines if line and "…" not in line and "......" not in line]
    start = next((i for i, line in enumerate(lines) if BODY_START.match(line)), 0)
    title, body = "", []
    for line in lines[start:]:
        heading = HEAD_LINE.match(line)
        if heading and len(line) <= 26:
            if body:
                yield title, "\n".join(body)
            title, body = heading[2], []
        else:
            body.append(line)
    if body:
        yield title, "\n".join(body)


def contexts(text):
    compact = re.sub(r"\s+", "", text)
    return [key for key, pattern in CONTEXTS.items() if re.search(pattern, compact)]


def notice_state(text):
    compact = re.sub(r"\s+", "", text)
    if NOTICE_CONDITIONAL.search(compact):
        return "conditional_nonperformance"
    if NOTICE.search(compact):
        return "duty_or_notice"
    return "absent"


def row_features(row_id, group, text, title, source, evaluate):
    matches = []
    cuts = [0, *(match.end() for match in CLAUSE_END.finditer(text)), len(text)]
    for match in WIDE.finditer(text):
        start, end = match.span()
        left = max(cut for cut in cuts if cut <= start)
        right = min(cut for cut in cuts if cut >= end)
        context = contexts(f"{title}\n{text[left:right]}")
        notice = notice_state(text[left:right])
        actor_match = ACTOR_AT_END.search(text[left:start]) if DENIAL.match(match[0]) else None
        actor = actor_match["actor"] if actor_match else None
        denial_object = OBJECT.search(match[0]) if actor else None
        role = "mention_or_unclear"
        if actor == "其":
            role = "pronoun_denial"
        elif actor and denial_object:
            role = "explicit_own_denial"
        matches.append({
            "span": [start, end],
            "contexts": context,
            "notice": notice,
            "role": role,
            "actor": actor,
            "denied_object": denial_object[0] if denial_object else None,
            "counterparty_terms": sorted(set(re.findall(r"投保人|被保险人|受益人|买受人|消费者", text[left:right]))),
        })

    heading = "exemption" if is_exemption(title) else "other" if title else "unknown"
    return {
        "id": row_id, "group": group, "source": source, "title": title, "heading": heading,
        "text_sha256": sha256(text.encode("utf-8")).hexdigest(), "characters": len(text),
        "whole_row_contexts": contexts(f"{title}\n{text}"), "whole_row_notice": notice_state(text),
        "current": any(hit["rule_id"] == RULE_ID for hit in evaluate(text)), "matches": matches,
    }


def qualifies(row, match, filters):
    checks = {
        "exemption_heading": row["heading"] == "exemption",
        "outside_common_contexts": COMMON_CONTEXTS.isdisjoint(match["contexts"]),
        "outside_accident_notice": "accident_notice" not in match["contexts"],
        "without_notice_language": match["notice"] == "absent",
        "explicit_own_denial": match["role"] == "explicit_own_denial",
    }
    return all(checks[name] for name in filters)


def summarize(rows):
    groups = {group: [row for row in rows if row["group"] == group] for group in GROUPS}
    combinations, dimensions = {}, {}
    for name, filters in COMBINATIONS.items():
        combinations[name] = {}
        for group, subset in groups.items():
            ids = [row["id"] for row in subset if (
                row["current"] if name == "current"
                else any(qualifies(row, match, filters) for match in row["matches"])
            )]
            combinations[name][group] = {"hits": len(ids), "total": len(subset), "ids": ids}
    for group, subset in groups.items():
        dimensions[group] = {
            "heading": dict(Counter(row["heading"] for row in subset)),
            "whole_row_contexts": {key: sum(key in row["whole_row_contexts"] for row in subset)
                                   for key in CONTEXTS},
            "whole_row_notice": dict(Counter(row["whole_row_notice"] for row in subset)),
            "candidate_roles_by_row": dict(Counter(
                role for row in subset for role in {match["role"] for match in row["matches"]}
            )),
            "candidate_roles_no_candidate": sum(not row["matches"] for row in subset),
        }
    return {"dimensions": dimensions, "combinations": combinations}


def rebuild(root, terms_dir):
    sys.path.insert(0, str(root))
    from scripts.w12_risk_clause_bench import A_SAMPLES, B_SAMPLES, CONTRAST
    from src.agents.compliance_checker import evaluate_rules

    def features(row_id, group, text, title="", source=None):
        return row_features(row_id, group, text, title, source, evaluate_rules)

    rows, provenance = [], {}
    for name, url in SOURCES.items():
        pdf = terms_dir / f"{name}.pdf"
        sections = list(section_rows(pdf))
        eligible = any(is_exemption(title) for title, _ in sections)
        provenance[name] = {"url": url, "pdf_sha256": sha256(pdf.read_bytes()).hexdigest(),
                            "sections": len(sections), "included_in_w13": eligible}
        if not eligible:
            continue
        title_counts = Counter(title for title, _ in sections)
        occurrences = Counter()
        for title, text in sections:
            row_id = f"{name}::{title}"
            if title_counts[title] > 1:
                occurrences[title] += 1
                row_id = f"{row_id}#{occurrences[title]}"
            group = "anchors" if row_id in ANCHOR_IDS else (
                "other_w13_positives" if is_exemption(title) else "insurance_controls"
            )
            rows.append(features(row_id, group, text, title, name))

    for row in A_SAMPLES + B_SAMPLES:
        if not row.get("exclude_from_detection"):
            group = "anchors" if row["id"] in ANCHOR_IDS else "other_w13_positives"
            rows.append(features(row["id"], group, row["clause_quote"], source=row["url"]))
    for row in CONTRAST:
        rows.append(features(row["id"], "w13_bench_controls", row["text"]))

    corpus = root / "docs/reports/evidence/W19/recall_corpus_20261109"
    for name in ("samples.json", "controls.json"):
        for row in read_json(corpus / name):
            rows.append(features(row["id"], "a_excerpts", row["text"], source=row["source_url"]))

    assert len({row["id"] for row in rows}) == len(rows), "duplicate section ID"
    assert {row["id"] for row in rows if row["group"] == "anchors"} == ANCHOR_IDS
    assert Counter(row["group"] for row in rows) == dict(zip(GROUPS, (7, 112, 48, 11, 6)))
    return {
        "input_pdfs": provenance,
        "code_sha256": sha256((root / "src/agents/compliance_checker.py").read_bytes()).hexdigest(),
        "combination_filters": {key: list(value) for key, value in COMBINATIONS.items()},
        "rows": rows,
        **summarize(rows),
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--terms-dir", type=Path, help="W13 five original PDFs, outside Git")
    parser.add_argument("--write", type=Path, help="write a new receipt, never replace an existing file")
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    root = next(parent for parent in here.parents if (parent / "src/agents/compliance_checker.py").is_file())
    if args.write:
        if not args.terms_dir:
            parser.error("--write needs --terms-dir")
        result = rebuild(root, args.terms_dir)
        with args.write.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    else:
        result = read_json(here / "checks.json")
        observed = summarize(result["rows"])
        assert all(observed[key] == result[key] for key in observed)
        if args.terms_dir:
            assert rebuild(root, args.terms_dir) == result, "original-source replay differs from receipt"
    for key, subsets in result["combinations"].items():
        print(key, " ".join(f"{name}={item['hits']}/{item['total']}" for name, item in subsets.items()))


if __name__ == "__main__":
    main()