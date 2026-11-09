"""Run both product revisions on the 24 frozen daily-penalty cases."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[5]
EVIDENCE = ROOT / "docs/reports/evidence"
BASE = "2fcfde395c4bcf60ccae2e748cbe97cfb6e2069e"
RULE_ID = "R-DAILY-PENALTY"


def result(evaluate, text, label):
    hits = evaluate(text)
    rates = [{k: hit[k] for k in ("daily_percent", "start_offset", "end_offset", "matched_text")}
             for hit in hits if hit["rule_id"] == RULE_ID]
    other = [hit for hit in hits if hit["rule_id"] != RULE_ID]
    outcome = ("TP" if rates else "FN") if label == "positive" else ("FP" if rates else "TN")
    return {"outcome": outcome, "matches": rates}, other


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--after-ref", help="optional W21 B commit instead of the working tree")
    parser.add_argument("--out-dir", type=Path, help="new or empty directory")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    source = runpy.run_path(str(EVIDENCE / "W21/exemption_rule_20261109/recount.py"))
    evaluate_at = source["evaluate_at"]
    before, baseline = evaluate_at(BASE)
    after, candidate = evaluate_at(args.after_ref)
    corpus = EVIDENCE / "W19/recall_corpus_20261109"
    rows = []
    other_differences = []
    for name in ("samples.json", "controls.json"):
        for row in json.loads((corpus / name).read_bytes()):
            if row["rule_id"] != RULE_ID:
                continue
            text = row["text"]
            old, other_before = result(before, text, row["label"])
            new, other_after = result(after, text, row["label"])
            for hit in old["matches"] + new["matches"]:
                assert text[hit["start_offset"]:hit["end_offset"]] == hit["matched_text"], row["id"]
            if other_before != other_after:
                other_differences.append(row["id"])
            rows.append({"id": row["id"], "label": row["label"], "source_url": row["source_url"],
                         "excerpt_sha256": sha256(text.encode()).hexdigest(), "before": old, "after": new})
    assert len(rows) == len({row["id"] for row in rows}) == 24
    counts = {}
    for side in ("before", "after"):
        counter = Counter(row[side]["outcome"] for row in rows)
        counts[side] = {outcome: counter[outcome] for outcome in ("TP", "FN", "FP", "TN")}
    accepted = (counts["before"] == {"TP": 4, "FN": 4, "FP": 0, "TN": 16}
                and counts["after"] == {"TP": 8, "FN": 0, "FP": 0, "TN": 16}
                and not other_differences)
    data = {"rule": RULE_ID, "before_code": baseline, "after_code": candidate, "counts": counts,
            "other_rule_differences": other_differences, "rows": rows, "accepted": accepted}
    lines = [f"{key} " + " ".join(f"{name}={value}" for name, value in group.items())
             for key, group in counts.items()]
    for row in rows:
        rates = [hit["daily_percent"] for hit in row["after"]["matches"]]
        lines.append(f"{row['id']} {row['before']['outcome']} -> {row['after']['outcome']} percent={rates}")
    lines += [f"other_rule_differences={other_differences}", f"accepted={accepted}"]
    output = "\n".join(lines) + "\n"
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        with (args.out_dir / "metrics.json").open("xb") as stream:
            stream.write((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        with (args.out_dir / "recount.txt").open("xb") as stream:
            stream.write(output.encode("utf-8"))
    print(output, end="")
    return 0 if accepted else 1


if __name__ == "__main__":
    raise SystemExit(main())
