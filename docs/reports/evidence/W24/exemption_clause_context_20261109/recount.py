"""Reproduce W24's unchanged short-text gate and contract-local measurements."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
import sys
from types import ModuleType

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT))
from scripts import w22_rule_gate as gate
from src.agents.clause_extractor import clause_extractor
from src.agents.compliance_checker import evaluate_rules

BASELINE = "fb15c24dec024b9e3e283e55a659dc3a9c3e306d"
RULE = "R-ABSOLUTE-EXEMPTION"


def baseline_module(name):
    source = f"{BASELINE}:src/agents/{name}.py"
    data = subprocess.check_output(["git", "show", source], cwd=ROOT)
    result = ModuleType(f"src.agents._w24_baseline_{name}")
    result.__package__ = "src.agents"
    exec(compile(data, source, "exec"), result.__dict__)
    return result


def fingerprint(text):
    return sha256(text.encode("utf-8")).hexdigest()


def inputs():
    groups = gate.load_json(HERE / "controls.json")
    paths = {}
    for group, row in groups["frozen_sources"].items():
        path = ROOT / row["path"]
        if sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != row["sha256_lf"]:
            raise ValueError(f"{group} frozen source changed")
        paths[group] = path
    return groups, paths


def historical_controls(receipt_path, terms):
    archived = gate.load_json(receipt_path)
    read_sections = runpy.run_path(str(receipt_path.with_name("replay.py")))["section_rows"]
    recovered = {}
    for stem, record in archived["input_pdfs"].items():
        pdf = terms / f"{stem}.pdf"
        if sha256(pdf.read_bytes()).hexdigest() != record["pdf_sha256"]:
            raise ValueError(f"historic original SHA differs: {stem}")
        if record["included_in_w13"]:
            for title, text in read_sections(pdf):
                recovered[stem, title, fingerprint(text)] = text
    rows = [{"id": row["id"], "text": recovered[row["source"], row["title"], row["text_sha256"]]}
            for row in archived["rows"] if row["group"] == "insurance_controls"]
    return rows, {name: row["pdf_sha256"] for name, row in archived["input_pdfs"].items()}


def records(text, extractor, evaluator, *, context=False):
    clauses = extractor({"mode": "rule_based", "text": text})["clauses"]
    return [
        hit for clause in clauses
        for hit in evaluator(clause["text"], clause["start_offset"],
                             **({"article_parts": clause.get("article_parts", ())} if context else {}))
    ]


def measure(rows, old_extractor, old_evaluator):
    cases = []
    for row in rows:
        text = row["text"]
        raw = evaluate_rules(text)
        before = records(text, old_extractor, old_evaluator)
        after = records(text, clause_extractor, evaluate_rules, context=True)
        linked = [hit["context_evidence"] for hit in after if "context_evidence" in hit]
        case = {"id": row["id"], "text_sha256": fingerprint(text),
                "raw_absolute": any(hit["rule_id"] == RULE for hit in raw),
                "baseline_product_absolute": any(hit["rule_id"] == RULE for hit in before),
                "product_absolute": any(hit["rule_id"] == RULE for hit in after),
                "product_rules": list(dict.fromkeys(hit["rule_id"] for hit in after)),
                "linked": len(linked)}
        if "main_clause" in row:
            pair = {"main_clause": row["main_clause"], "exemption_clause": row["subclause"]}
            if row["text_sha256"] != case["text_sha256"] or any(
                text[span["start_offset"]:span["end_offset"]] != span["text"] for span in pair.values()
            ):
                raise ValueError(f"contract window or evidence offset changed: {row['id']}")
            case["label"] = row["label"]
            case["standalone_item_absolute"] = any(
                hit["rule_id"] == RULE for hit in evaluate_rules(row["subclause"]["text"]))
            case["linked_exact"] = pair in linked
        cases.append(case)
    return {"total": len(cases),
            "hits": {field: [row["id"] for row in cases if row[field]]
                     for field in ("raw_absolute", "baseline_product_absolute", "product_absolute", "linked")},
            "cases": cases}


def recount(terms):
    manifest, paths = inputs()
    scoped, old_controls = gate.load_corpus()
    new_controls = gate.load_json(paths["w23"])
    historical, hashes = historical_controls(paths["w19"], terms)
    independent = gate.load_json(HERE / "samples.json")
    positives = [row for row in independent if row["label"] == "positive"]
    negatives = [row for row in independent if row["label"] == "negative"]
    if len(positives) < 2 or len(independent) < 6 or [row["id"] for row in negatives] != manifest["independent_controls"]:
        raise ValueError("independent sample or control count differs")
    if len({row["source"]["response_sha256"] for row in independent}) != len(independent):
        raise ValueError("independent source fingerprints repeat")

    old_extractor = baseline_module("clause_extractor").clause_extractor
    old_evaluator = baseline_module("compliance_checker").evaluate_rules
    gate_result = gate.run_gate()
    observed = {
        name: measure(rows, old_extractor, old_evaluator)
        for name, rows in (
            ("frozen_positives", [row for row in scoped if row["id"] in {"RS-06", "RS-10"}]),
            ("w22_controls", old_controls), ("w23_controls", new_controls),
            ("historical_w19_controls", historical), ("independent_positives", positives),
            ("independent_controls", negatives),
        )
    }
    assert {name: observed[f"{name}_controls"]["total"] for name in ("w22", "w23")} == {
        name: manifest["frozen_sources"][name]["count"] for name in ("w22", "w23")
    }
    assert observed["historical_w19_controls"]["total"] == manifest["frozen_sources"]["w19"]["count"]
    return {
        "baseline_head": BASELINE, "gate": gate_result,
        "strict_exit_code": int(not gate_result["accepted"]),
        "ci_existing_receipt_exit_code": gate.ci_receipt_status(
            gate_result, gate.load_ci_receipt(gate.CORPUS / "checks.json"))[0],
        "ci_fresh_receipt_exit_code": gate.ci_receipt_status(gate_result, gate_result)[0],
        "historical_pdf_hashes": hashes, "groups": observed,
    }


def lines(result):
    gate_result = result["gate"]
    recall = gate_result["in_scope_recall"]
    yield f"rule_source_sha256={gate_result['rule_source_sha256']}"
    yield f"strict_exit={result['strict_exit_code']} ci_existing={result['ci_existing_receipt_exit_code']} ci_fresh={result['ci_fresh_receipt_exit_code']}"
    yield f"in_scope={recall['hits']}/{recall['samples']} misses={recall['misses']} false_positives={gate_result['counts']['FP']}"
    yield "open_gaps=" + ",".join(gate_result["open_gaps"])
    yield f"out_of_scope_ledger={len(gate_result['out_of_scope_misses'])}"
    for name, group in result["groups"].items():
        yield "[" + name + "] " + " ".join(f"{key}={len(ids)}/{group['total']}" for key, ids in group["hits"].items())
        for key, ids in group["hits"].items():
            yield f"  {key}: {','.join(ids) or '-'}"
        if name.startswith("independent"):
            for row in group["cases"]:
                yield f"  {row['id']} {row['label']} standalone={row['standalone_item_absolute']} linked_exact={row['linked_exact']}"


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--terms-dir", type=Path, default=Path("D:/Yuki/logs/policyterms"))
    parser.add_argument("--write", action="store_true", help="write new receipts exclusively")
    args = parser.parse_args()
    result = recount(args.terms_dir)
    replay = "\n".join(lines(result)) + "\n"
    receipt = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    for name, content in (("checks.json", receipt), ("recount.txt", replay)):
        path = HERE / name
        if args.write:
            with path.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(content)
        elif path.read_text(encoding="utf-8") != content:
            raise ValueError(f"{name} differs from replay")
    print(replay, end="")


if __name__ == "__main__":
    main()
