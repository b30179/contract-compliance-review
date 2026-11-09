"""Recount W21 A against the frozen W19/W20 inputs; never export full text."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
from types import ModuleType

ROOT = Path(__file__).resolve().parents[5]
EVIDENCE = ROOT / "docs/reports/evidence"
W19 = EVIDENCE / "W19/exemption_spec_20261109"
W20 = EVIDENCE / "W20/absolute_exemption_spec_20261109"
CODE = "src/agents/compliance_checker.py"
BASE = "8e0dc93b1b6f5a39a10877cf1db74187d876057a"
CONFIG = "any/benefit/explicit_or_pronoun/any"
RULE_ID = "R-ABSOLUTE-EXEMPTION"
COUNTS = {"anchors": 7, "insurance_controls": 112, "a_excerpts": 48,
          "other_w13_positives": 11, "w13_bench_controls": 6}


def load(path):
    return json.loads(path.read_bytes())


def evaluate_at(ref):
    if ref is None:
        from src.agents.compliance_checker import evaluate_rules

        source = (ROOT / CODE).read_bytes()
        return evaluate_rules, {"git_ref": "worktree", "sha256": sha256(source).hexdigest()}
    commit = subprocess.check_output(["git", "rev-parse", ref], cwd=ROOT).decode().strip()
    source = subprocess.check_output(["git", "show", f"{commit}:{CODE}"], cwd=ROOT)
    module = ModuleType("src.agents._w21_recount")
    exec(compile(source, f"{commit}:{CODE}", "exec"), module.__dict__)
    return module.evaluate_rules, {"git_ref": commit, "sha256": sha256(source).hexdigest()}


def inputs(terms_dir):
    from scripts.w12_risk_clause_bench import A_SAMPLES, B_SAMPLES, CONTRAST

    old = runpy.run_path(str(W19 / "replay.py"))
    prior = load(W19 / "checks.json")
    sections = {}
    for stem, entry in prior["input_pdfs"].items():
        path = terms_dir / f"{stem}.pdf"
        assert sha256(path.read_bytes()).hexdigest() == entry["pdf_sha256"], stem
        if entry["included_in_w13"]:
            sections.update({(stem, title, sha256(text.encode()).hexdigest()): text
                             for title, text in old["section_rows"](path)})
    excerpts = {row["id"]: row["clause_quote"] for row in A_SAMPLES + B_SAMPLES}
    excerpts.update({row["id"]: row["text"] for row in CONTRAST})
    archive_contrast = load(EVIDENCE / "W12/risk_clauses_20261106/risk_clause_bench_v2.json")["contrast"]
    assert [(row["id"], row["text"]) for row in CONTRAST] == [
        (row["id"], row["text"]) for row in archive_contrast
    ], "bench controls differ from original archive"
    corpus = W19.parent / "recall_corpus_20261109"
    excerpts.update({row["id"]: row["text"]
                     for name in ("samples.json", "controls.json") for row in load(corpus / name)})
    assert Counter(row["group"] for row in prior["rows"]) == COUNTS
    for row in prior["rows"]:
        if row["id"] in excerpts:
            text = excerpts[row["id"]]
            source = row["source"]
        else:
            text = sections[row["source"], row["title"], row["text_sha256"]]
            source = prior["input_pdfs"][row["source"]]["url"]
        assert sha256(text.encode()).hexdigest() == row["text_sha256"], row["id"]
        # Product sees title and body together. Keep the archived body intact
        # and put its archived title on the first line, as a section header.
        prefix = row["title"] + "\n" if row["title"] else ""
        yield row, source, prefix + text, len(prefix)


def matching_spans(hits):
    return [[hit["start_offset"], hit["end_offset"]] for hit in hits if hit["rule_id"] == RULE_ID]


def summarize(before, after, terms_dir, ocr):
    rows = []
    false_positives = []
    other_differences = []
    for row, source, text, prefix_length in inputs(terms_dir):
        old = before(text)
        new = after(text)
        if [hit for hit in old if hit["rule_id"] != RULE_ID] != [hit for hit in new if hit["rule_id"] != RULE_ID]:
            other_differences.append(row["id"])
        previous, current = matching_spans(old), matching_spans(new)
        rows.append({"id": row["id"], "group": row["group"], "body_sha256": row["text_sha256"],
                     "input_sha256": sha256(text.encode()).hexdigest(),
                     "title_prefix_length": prefix_length, "before_spans": previous, "after_spans": current})
        if row["group"] == "insurance_controls" and current:
            for start, end in current:
                left = max(text.rfind(mark, 0, start) for mark in "。；;！？!?") + 1
                right = min((m.end() for m in re.finditer(r"[。；;！？!?]", text) if m.start() >= end),
                            default=len(text))
                quote = text[left:right].strip()
                assert len(quote) <= 200, f"quote exceeds limit: {row['id']}"
                false_positives.append({"id": row["id"], "source_url": source, "quote": quote,
                                        "span": [start, end], "matched_text": text[start:end]})
    pages = []
    raw_ocr = ocr.read_bytes()
    for row in json.loads(raw_ocr):
        text = row.get("text") or ""
        old, new = before(text), after(text)
        pages.append({"page": row["page"], "characters": len(text), "text_sha256": sha256(text.encode()).hexdigest(),
                      "before_all_rules": len(old), "after_all_rules": len(new),
                      "before_exemption": len(matching_spans(old)), "after_exemption": len(matching_spans(new))})
    assert len(pages) == len({row["page"] for row in pages}) == 29
    assert all(row["characters"] > 0 for row in pages)
    assert sum(row["characters"] for row in pages) == 16031
    groups = {}
    expected = load(W20 / "metrics.json")["combinations"][CONFIG]["groups"]
    for group, size in COUNTS.items():
        subset = [row for row in rows if row["group"] == group]
        groups[group] = {
            "total": size,
            "before_ids": [row["id"] for row in subset if row["before_spans"]],
            "after_ids": [row["id"] for row in subset if row["after_spans"]],
            "w20_spec_ids": expected[group]["ids"],
        }
    ocr_counts = {key: sum(page[key] for page in pages)
                  for key in ("before_all_rules", "after_all_rules", "before_exemption", "after_exemption")}
    result = {
        "config": CONFIG, "groups": groups, "rows": rows,
        "recognition_controls": {"same_sample_ids_as_w13_bench_controls": True, "counted_once": True},
        "insurance_false_positives": false_positives,
        "ocr": {"input_sha256": sha256(raw_ocr).hexdigest(), "total_pages": len(pages),
                "total_characters": sum(row["characters"] for row in pages), **ocr_counts, "pages": pages},
        "other_rule_differences": other_differences,
    }
    result["accepted"] = (
        all(g["after_ids"] == g["w20_spec_ids"] for g in groups.values())
        and not other_differences
        and all(p["after_all_rules"] <= p["before_all_rules"] for p in pages)
    )
    return result


def lines(result):
    for key, group in result["groups"].items():
        before, after = len(group["before_ids"]), len(group["after_ids"])
        yield f"{key} before={before}/{group['total']} after={after}/{group['total']}"
    yield "recognition_controls and w13_bench_controls refer to the same CT-01..CT-06 (one denominator)"
    for row in result["rows"]:
        yield (f"{row['group']} {row['id']} before={len(row['before_spans'])}"
               f" after={len(row['after_spans'])} body_sha256={row['body_sha256']}")
    for row in result["insurance_false_positives"]:
        yield "insurance_false_positive " + row["id"] + " " + json.dumps(row["quote"], ensure_ascii=False)
    for row in result["ocr"]["pages"]:
        yield (f"ocr {row['page']} before_all={row['before_all_rules']} after_all={row['after_all_rules']}"
               f" before_exemption={row['before_exemption']} after_exemption={row['after_exemption']}")
    ocr = result["ocr"]
    yield (f"ocr {ocr['total_pages']} pages, {ocr['total_characters']} characters;"
           f" all rules {ocr['before_all_rules']} -> {ocr['after_all_rules']};"
           f" exemption {ocr['before_exemption']} -> {ocr['after_exemption']}")
    yield "other_rule_differences=" + repr(result["other_rule_differences"])
    yield "accepted=" + str(result["accepted"])


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--terms-dir", type=Path, default=Path("D:/Yuki/logs/policyterms"))
    parser.add_argument("--ocr", type=Path, default=Path("D:/Yuki/logs/w12_scan/hypotheses_29.json"))
    parser.add_argument("--after-ref", help="optional W21 A commit instead of the working tree")
    parser.add_argument("--out-dir", type=Path, help="new or empty directory")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    before, baseline = evaluate_at(BASE)
    after, candidate = evaluate_at(args.after_ref)
    result = {"before_code": baseline, "after_code": candidate, **summarize(before, after, args.terms_dir, args.ocr)}
    output = "\n".join(lines(result)) + "\n"
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        with (args.out_dir / "metrics.json").open("xb") as stream:
            stream.write((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        with (args.out_dir / "recount.txt").open("xb") as stream:
            stream.write(output.encode("utf-8"))
    print(output, end="")
    return 0 if result["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
