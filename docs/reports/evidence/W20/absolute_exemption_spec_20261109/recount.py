"""Offline W20 exemption grid and recall baseline. No product rule changes."""
from __future__ import annotations

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import runpy
import sys

ROOT = next(parent for parent in Path(__file__).resolve().parents if (parent / "src/agents/compliance_checker.py").is_file())
W19 = ROOT / "docs/reports/evidence/W19"
FROZEN = W19 / "exemption_spec_20261109"
OUTPUT = ROOT / "docs/reports/evidence/W20/absolute_exemption_spec_20261109"
GROUPS = ("anchors", "insurance_controls", "a_excerpts", "other_w13_positives", "w13_bench_controls")
DENOMINATORS = dict(zip(GROUPS, (7, 112, 48, 11, 6)))
RULES = ("R-DAILY-PENALTY", "R-OLD-CONTRACT-LAW")
COMMON = frozenset({"suspension", "cooling_off", "explanation_or_disclosure", "goods_returns"})
ACCIDENT = COMMON | {"accident_notice"}
BOUNDARIES = {
    "unrestricted": frozenset(),
    "common": COMMON,
    "accident": ACCIDENT,
    "benefit": ACCIDENT | {"limited_benefit"},
    "termination": ACCIDENT | {"termination_workflow"},
    "both": ACCIDENT | {"limited_benefit", "termination_workflow"},
}
HEADINGS = {
    "any": {"exemption", "unknown", "other"},
    "exemption": {"exemption"},
    "exemption_or_unknown": {"exemption", "unknown"},
}
ACTORS = {
    "any": {"explicit_own_denial", "pronoun_denial", "mention_or_unclear"},
    "explicit": {"explicit_own_denial"},
    "explicit_or_pronoun": {"explicit_own_denial", "pronoun_denial"},
}
NOTICE = {"any": {"absent", "duty_or_notice", "conditional_nonperformance"},
          "absent": {"absent"}}
BENEFIT = re.compile(r"(?:本项|该项|这一项)(?:保险金|保险责任|保障|给付)")
END_TIMING = re.compile(r"合同解除前|本合同即被解除|解除(?:本)?合同(?:生效|前后|时)")
END_NOTICE = re.compile(r"解除(?:本)?合同的?(?:通知|申请)(?:书)?|(?:通知|申请)(?:书)?解除(?:本)?合同")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(data):
    return sha256(data).hexdigest()


def save(path, data):
    with path.open("xb") as stream:
        stream.write((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def corpus_rows():
    corpus = W19 / "recall_corpus_20261109"
    return load(corpus / "samples.json") + load(corpus / "controls.json")


def enriched_rows(terms_dir):
    sys.path.insert(0, str(ROOT))
    from scripts.w12_risk_clause_bench import A_SAMPLES, B_SAMPLES, CONTRAST
    from src.agents.compliance_checker import evaluate_rules

    prior = load(FROZEN / "checks.json")
    old = runpy.run_path(str(FROZEN / "replay.py"))
    short_text = {row["id"]: row["clause_quote"] for row in A_SAMPLES + B_SAMPLES}
    short_text.update({row["id"]: row["text"] for row in CONTRAST + corpus_rows()})
    sections = {}
    for stem, metadata in prior["input_pdfs"].items():
        pdf = terms_dir / f"{stem}.pdf"
        if digest(pdf.read_bytes()) != metadata["pdf_sha256"]:
            raise ValueError(f"W19 PDF hash differs for {stem}")
        if metadata["included_in_w13"]:
            sections.update({(stem, title, digest(text.encode("utf-8"))): text
                             for title, text in old["section_rows"](pdf)})
    rows = []
    for original in prior["rows"]:
        ident = original["id"]
        if ident in short_text:
            text = short_text[ident]
        else:
            text = sections[(original["source"], original["title"], original["text_sha256"])]
        rebuilt = old["row_features"](ident, original["group"], text, original["title"],
                                      original["source"], evaluate_rules)
        if rebuilt != original:
            raise ValueError(f"W19 source feature differs for {ident}")
        edges = [0, *(item.end() for item in old["CLAUSE_END"].finditer(text)), len(text)]
        for hit in rebuilt["matches"]:
            start, end = hit["span"]
            left_index = max(i for i, pos in enumerate(edges) if pos <= start)
            right = min(pos for pos in edges if pos >= end)
            local = re.sub(r"\s+", "", text[edges[left_index]:right])
            context = re.sub(r"\s+", "", text[edges[max(left_index - 1, 0)]:right])
            flags = []
            if BENEFIT.search(local):
                flags.append("limited_benefit")
            if END_TIMING.search(local) and END_NOTICE.search(context):
                flags.append("termination_workflow")
            hit["added_contexts"] = flags
        rows.append(rebuilt)
    return rows


def selection(row, config):
    heading, context, actor, notice = config
    if row["heading"] not in HEADINGS[heading]:
        return False
    return any(
        hit["role"] in ACTORS[actor]
        and hit["notice"] in NOTICE[notice]
        and BOUNDARIES[context].isdisjoint(hit["contexts"] + hit["added_contexts"])
        for hit in row["matches"]
    )


def score(rows, config=None):
    ids = {group: [] for group in GROUPS}
    for row in rows:
        matched = row["current"] if config is None else selection(row, config)
        if matched:
            ids[row["group"]].append(row["id"])
    return {group: {"hits": len(ids[group]), "total": DENOMINATORS[group], "ids": ids[group]}
            for group in GROUPS}


def evaluate_grid(rows):
    if Counter(row["group"] for row in rows) != DENOMINATORS:
        raise ValueError("W19 group totals differ")
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError("duplicate W19 row ID")
    combinations = {"current": {"config": None, "groups": score(rows)}}
    for config in product(HEADINGS, BOUNDARIES, ACTORS, NOTICE):
        label = "/".join(config)
        combinations[label] = {"config": list(config), "groups": score(rows, config)}
    pairs = {}
    for label, result in combinations.items():
        groups = result["groups"]
        point = (groups["anchors"]["hits"], groups["insurance_controls"]["hits"])
        pairs.setdefault(point, []).append(label)
    frontier = [
        {"anchors": positive, "insurance_fp": fp, "combinations": pairs[(positive, fp)]}
        for positive, fp in sorted(pairs, key=lambda point: (point[1], -point[0]))
        if not any(a >= positive and b <= fp and (a, b) != (positive, fp) for a, b in pairs)
    ]
    return {"denominators": DENOMINATORS, "grid_size": len(combinations) - 1,
            "combinations": combinations, "pareto_frontier": frontier}


def recall_baseline():
    sys.path.insert(0, str(ROOT))
    from src.agents.compliance_checker import evaluate_rules

    rows = []
    for item in corpus_rows():
        hits = [entry["rule_id"] for entry in evaluate_rules(item["text"])]
        found = item["rule_id"] in hits
        outcome = ("TP" if found else "FN") if item["label"] == "positive" else ("FP" if found else "TN")
        row = {"id": item["id"], "rule_id": item["rule_id"], "label": item["label"], "outcome": outcome,
               "all_rule_hits": hits, "source_url": item["source_url"],
               "excerpt_sha256": digest(item["text"].encode("utf-8"))}
        if outcome == "FN":
            row["missed_excerpt"] = item["text"][:80]
        rows.append(row)
    return {
        "code_sha256": digest((ROOT / "src/agents/compliance_checker.py").read_bytes()),
        "counts": {rule: dict(Counter(row["outcome"] for row in rows if row["rule_id"] == rule)) for rule in RULES},
        "rows": rows,
    }


def lines(metrics):
    for name, entry in metrics["combinations"].items():
        groups = entry["groups"]
        yield name + " " + " ".join(f"{group}={groups[group]['hits']}/{groups[group]['total']}" for group in GROUPS)
    for row in metrics["pareto_frontier"]:
        yield f"pareto anchors={row['anchors']}/7 insurance_fp={row['insurance_fp']}/112 ties={len(row['combinations'])}"
    for rule, counts in metrics["recall_baseline"]["counts"].items():
        yield rule + " " + " ".join(f"{key}={counts.get(key,0)}" for key in ("TP","FN","FP","TN"))


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--terms-dir", type=Path, help="local W19 PDFs for optional original-source replay")
    parser.add_argument("--write", type=Path, help="new or empty evidence directory, requires original PDFs")
    args = parser.parse_args(argv)
    if args.write:
        if args.terms_dir is None:
            parser.error("--write requires --terms-dir")
        rows = enriched_rows(args.terms_dir)
        metrics = {**evaluate_grid(rows), "recall_baseline": recall_baseline()}
        path = args.write
        path.mkdir(parents=True, exist_ok=True)
        for name, value in (
            ("samples.json", [row for row in rows if row["group"] in {"anchors", "other_w13_positives"}]),
            ("controls.json", [row for row in rows if row["group"] not in {"anchors", "other_w13_positives"}]),
            ("metrics.json", metrics),
        ):
            save(path / name, value)
    else:
        rows = load(OUTPUT / "samples.json") + load(OUTPUT / "controls.json")
        # Original W19 ordering is restored for list-valued hit receipts.
        order = {row["id"]: i for i, row in enumerate(load(FROZEN / "checks.json")["rows"])}
        rows.sort(key=lambda row: order[row["id"]])
        metrics = {**evaluate_grid(rows), "recall_baseline": recall_baseline()}
        if metrics != load(OUTPUT / "metrics.json"):
            raise ValueError("saved metrics differ from replay")
        if args.terms_dir and rows != enriched_rows(args.terms_dir):
            raise ValueError("saved features differ from original-source replay")
    print("\n".join(lines(metrics)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
