"""Replay a bounded W23 specification search without registering product rules."""
from argparse import ArgumentParser
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT))
from scripts.w22_rule_gate import RULE_SOURCE, evaluate_rules, load_corpus, load_json, normalized_excerpt

RULE_ID = "R-ABSOLUTE-EXEMPTION"
AXES = {
    "heading": ("any", "exemption_or_unknown", "exemption"),
    "context": ("any", "guarded"),
    "actor": ("any", "identified"),
    "notice": ("any", "skip_notice_only"),
    "direction": ("any", "exclude_reversed", "own_denial"),
}
GROUPS = ("positive", "w22_controls", "new_controls")
MEDICAL_TERMS = ("遗传性疾病", "先天性畸形", "染色体异常")
EXEMPTION_REFERENCE = re.compile(r"责任免除|免责条款")
SPECIAL_EXEMPTION = re.compile(r"特别约定(?:的)?(?:免责|责任免除)")
EXEMPTION_HEADING = re.compile(r"责任免除|约定免责事由|特别约定")
DEFINITION = re.compile(r"^[\u3400-\u9fff、]{1,35}[：:](?:是|系)?指")
OTHER_CONTEXT = re.compile(r"效力中止|合同中止|中止期间|复效|犹豫期|如实告知|事故通知|退换货|退货")
NOTICE = re.compile(r"明确说明|提示.{0,8}说明|等条款内容")
REVERSED = re.compile(r"不受[^。；]{0,80}限制|(?:条款|约定)不(?:产生|发生)(?:法律)?效力")
OWN_DENIAL = re.compile(
    r"(?P<actor>保险公司|(?<!被)保险人|承保人|本公司|我们|我方|甲方|乙方|其)"
    r"(?:依照(?:保险)?合同约定)?(?:拒绝承担|不承担|不负责|不应)"
    r"(?:保险责任|赔付|赔偿|给付[^。；]{0,8}责任)"
)


def compact(text):
    return re.sub(r"\s+", "", text)


def inputs():
    scoped, old = load_corpus()
    samples = load_json(HERE / "samples.json")
    new = load_json(HERE / "controls.json")
    target = [row for row in scoped if row["id"] in {"RS-06", "RS-10"}]
    original_fields = ("id", "text", "label", "source_url")
    if [[row[key] for key in original_fields] for row in samples] != [
        [row[key] for key in original_fields] for row in target
    ]:
        raise ValueError("RS-06 或 RS-10 原片段变化")
    if len(old) != 23 or len(new) < 8 or any(row["label"] != "negative" for row in new):
        raise ValueError("对照数量或标签不符")
    combined = samples + old + new
    if len({row["id"] for row in combined}) != len(combined) or len({
        normalized_excerpt(row["text"]) for row in combined
    }) != len(combined):
        raise ValueError("样本编号或片段重复")
    existing_urls = {row["source_url"] for row in old if row["source_url"]}
    existing_hashes = {row["source"].get("response_sha256") for row in old}
    urls = {row["source_url"] for row in new}
    hashes = {row["source"]["response_sha256"] for row in new}
    if (len(urls) != len(new) or len(hashes) != len(new) or not all(urls)
            or urls & existing_urls or hashes & existing_hashes):
        raise ValueError("新增对照需采用不同公开出处")
    return scoped, dict(zip(GROUPS, (samples, old, new)))


def features(row, linked_source):
    text = compact(row["text"])
    linked = row.get("public_context", {}) if linked_source else {}
    title = ""
    if linked_source:
        title = compact(linked.get("heading") or row.get("source", {}).get("locator") or "")
    heading = "unknown"
    if title:
        heading = "exemption" if EXEMPTION_HEADING.search(title) else "other"
    cues = []
    if sum(term in text for term in MEDICAL_TERMS) >= 2:
        cues.append("condition_list")
    if SPECIAL_EXEMPTION.search(text):
        cues.append("special_exemption")
    if EXEMPTION_REFERENCE.search(text):
        cues.append("exemption_reference")
    denials = [text, *(compact(item["text"]) for item in linked.get("linked_quotes", ()))]
    actor = next((match["actor"] for clause in denials if (match := OWN_DENIAL.search(clause))), None)
    reversed_direction = bool(REVERSED.search(text))
    return {
        "heading": heading,
        "cues": cues,
        "context_block": bool(DEFINITION.search(text) or OTHER_CONTEXT.search(text)
                              or title.startswith(("释义", "定义"))),
        "actor": actor,
        "notice_only": bool(NOTICE.search(text) and not actor),
        "direction": "reversed" if reversed_direction else "own_denial" if actor else "unresolved",
    }


def selected(row, config):
    return (
        bool(row["cues"])
        and (config["heading"] == "any" or row["heading"] == "exemption"
             or (config["heading"] == "exemption_or_unknown" and row["heading"] == "unknown"))
        and (config["context"] == "any" or not row["context_block"])
        and (config["actor"] == "any" or row["actor"] is not None)
        and (config["notice"] == "any" or not row["notice_only"])
        and (config["direction"] == "any"
             or (config["direction"] == "exclude_reversed" and row["direction"] != "reversed")
             or row["direction"] == "own_denial")
    )


def score(groups, observed, config=None):
    counts = {}
    for group, rows in groups.items():
        hits = []
        for row in rows:
            item = observed[row["id"]]
            current = item["current_rules"]
            baseline_hit = RULE_ID in current if group == "positive" else bool(current)
            if baseline_hit or (config is not None and selected(item["features"], config)):
                hits.append(row["id"])
        counts[group] = {"hits": len(hits), "total": len(rows), "ids": hits}
    counts["false_positives"] = counts["w22_controls"]["hits"] + counts["new_controls"]["hits"]
    return counts


def sweep(groups, current, linked_source):
    observed = {
        row["id"]: {
            "current_rules": current[row["id"]],
            "features": features(row, linked_source),
        }
        for rows in groups.values() for row in rows
    }
    combinations = {}
    for values in product(*AXES.values()):
        config = dict(zip(AXES, values))
        combinations["/".join(values)] = score(groups, observed, config)
    best_recall = max(entry["positive"]["hits"] for entry in combinations.values())
    fewest_fp = min(entry["false_positives"] for entry in combinations.values()
                    if entry["positive"]["hits"] == best_recall)
    zero_fp = [entry["positive"]["hits"] for entry in combinations.values()
               if entry["false_positives"] == 0]
    return {
        "baseline": score(groups, observed),
        "features": {key: item["features"] for key, item in observed.items()},
        "combinations": combinations,
        "best_recall": {
            "hits": best_recall, "false_positives": fewest_fp,
            "combinations": [key for key, entry in combinations.items()
                             if entry["positive"]["hits"] == best_recall
                             and entry["false_positives"] == fewest_fp],
        },
        "best_recall_at_zero_fp": max(zero_fp) if zero_fp else None,
    }


def recount():
    scoped, groups = inputs()
    current = {row["id"]: [hit["rule_id"] for hit in evaluate_rules(row["text"])]
               for row in scoped + groups["w22_controls"] + groups["new_controls"]}
    original = {row["id"]: current[row["id"]] for row in scoped if row["scope"] == "in_scope"}
    return {
        "rule_source_sha256": sha256(RULE_SOURCE.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        "axis_order": list(AXES), "axes": AXES,
        "current_in_scope": original,
        "current_absolute_anchors": [key for key, rule_ids in original.items() if RULE_ID in rule_ids],
        "raw": sweep(groups, current, linked_source=False),
        "linked_public_context": sweep(groups, current, linked_source=True),
    }


def output_lines(metrics):
    yield f"rule_source_sha256={metrics['rule_source_sha256']}"
    yield "axis_order=" + "/".join(metrics["axis_order"])
    yield "current_absolute_anchors=" + ",".join(metrics["current_absolute_anchors"])
    for mode in ("raw", "linked_public_context"):
        values = metrics[mode]
        yield f"[{mode}] combinations={len(values['combinations'])}"
        for name, entry in [("current", values["baseline"]), *values["combinations"].items()]:
            figures = " ".join(f"{group}={entry[group]['hits']}/{entry[group]['total']}" for group in GROUPS)
            ids = entry["w22_controls"]["ids"] + entry["new_controls"]["ids"]
            yield f"{name} {figures} false_positives={entry['false_positives']} fp_ids={','.join(ids) or '-'}"
        best = values["best_recall"]
        yield f"best_recall={best['hits']} false_positives={best['false_positives']} ties={len(best['combinations'])}"
        yield f"best_recall_at_zero_fp={values['best_recall_at_zero_fp']}"


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="create the two evidence files exclusively")
    args = parser.parse_args()
    result = recount()
    rendered = "\n".join(output_lines(result)) + "\n"
    serial = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    for name, contents in (("metrics.json", serial), ("recount.txt", rendered)):
        path = HERE / name
        if args.write:
            with path.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(contents)
        elif path.read_text(encoding="utf-8") != contents:
            raise ValueError(f"{name} differs from current replay")
    print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
