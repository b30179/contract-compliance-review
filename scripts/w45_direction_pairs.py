"""Build W45 pairs by adding verified PDF party context to the frozen W32 rows."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import chdir
from copy import deepcopy
from hashlib import sha256
import importlib.metadata
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.w42_protection import digest, tree
from src.services.parties import _DEFINITION, _TERMS, _role, extract_parties

FROZEN = ROOT / "docs/reports/evidence/W32"
PAIRED_INPUTS = FROZEN / "retrieved_pairs/paired_inputs.json"
SAMPLES = FROZEN / "direction_20261113_r3/samples.json"
OUTPUT = ROOT / "docs/reports/evidence/W45"
PDF_NAMES = ("caixin.pdf", "cpic.pdf", "junlong.pdf", "sunshine.pdf", "tongfang.pdf")
PARTY_FRAME = "v5_compact_lines"


def _load_source_tools():
    # Importing the old helper also imports retrieval dependencies. Their
    # settings may otherwise inspect the working directory's .env.
    with tempfile.TemporaryDirectory(prefix="w45-source-loader-") as clean, chdir(clean):
        from scripts import w32_prepare_direction

        return w32_prepare_direction, w32_prepare_direction.load_legacy()


def _frames(pdf_path, is_toc):
    import pypdfium2 as pdfium

    raw = []
    with pdfium.PdfDocument(str(pdf_path)) as pdf:
        pages = len(pdf)
        for page in pdf:
            textpage = page.get_textpage()
            try:
                raw.extend(line.replace("\r", "").rstrip() for line in textpage.get_text_range().splitlines())
            finally:
                textpage.close()
                page.close()
    valid = [line.strip() for line in raw if line.strip() and not is_toc(line)]
    return pages, {"v5_stripped_lines_lf": "\n".join(valid), PARTY_FRAME: "".join(valid)}


def _definition_spans(frame, parties):
    # Use the same scan window and recognizers as extract_parties. A witness
    # must support the actual normalized value returned for its alias.
    window = frame[:2000] if extract_parties(frame[:2000]) else frame
    spans = []
    for match in _DEFINITION.finditer(window):
        role = _role(match["def"])
        names = sorted({term for term in _TERMS.findall(match["term"]) if term in parties and parties[term] == role})
        if names:
            start, end = match.span()
            spans.append({
                "aliases": names, "role": role, "definition": match["def"],
                "start": start, "end": end, "quote": frame[start:end],
            })
    if set(parties) != {alias for span in spans for alias in span["aliases"]}:
        raise ValueError("an extracted alias has no literal frame witness")
    return spans


def _frame_pins(samples):
    pins = {}
    for row in samples:
        source = row["source"]
        if "text_frame_sha256" not in source:
            continue
        pdf = Path(source["file"]).resolve()
        key = (pdf, source["text_frame"])
        expected = source["text_frame_sha256"]
        if pins.setdefault(key, expected) != expected:
            raise ValueError(f"conflicting registered frame hashes for {pdf.name}/{key[1]}")
    return pins


def _document_contexts(pdf_dir, pins, is_toc):
    documents = {}
    texts = {}
    checked = set()
    for name in PDF_NAMES:
        path = (pdf_dir / name).resolve()
        if not path.is_file():
            raise FileNotFoundError(path)
        pages, frames = _frames(path, is_toc)
        frame_proof = {}
        for kind, frame in frames.items():
            observed = sha256(frame.encode("utf-8")).hexdigest()
            key = (path, kind)
            expected = pins.get(key)
            if expected is not None:
                checked.add(key)
                if expected != observed:
                    raise ValueError(f"{name}/{kind}: registered {expected}, observed {observed}")
            elif name != "sunshine.pdf":
                raise ValueError(f"missing W32 frame pin for {name}/{kind}")
            mapping = dict(sorted(extract_parties(frame).items()))
            frame_proof[kind] = {
                "sha256": observed, "registered_sha256": expected,
                "pin_status": "matched" if expected is not None else "unregistered",
                "characters": len(frame), "parties": mapping, "definition_spans": _definition_spans(frame, mapping),
            }
        documents[path] = {
            "source": path.as_posix(), "pdf_sha256": digest(path), "pages": pages,
            "mapping_frame": PARTY_FRAME, "parties": frame_proof[PARTY_FRAME]["parties"],
            "frames": frame_proof,
        }
        texts[path] = frames
    if checked != set(pins):
        raise ValueError("the five permitted PDFs did not cover all registered frames")
    return documents, texts


def _add_parties(rows, documents, texts):
    enriched = deepcopy(rows)
    hits = Counter()
    source_groups = Counter()
    mapped_pairs = 0
    total_pairs = 0
    pdf_spans_verified = 0
    unmapped = []
    for row in enriched:
        source = row["source"]
        source_path = Path(source["file"])
        document = documents.get(source_path.resolve()) if source_path.suffix.lower() == ".pdf" else None
        state = row["review"]["rule_result"]
        if {"parties", "parties_source"} & set(state):
            raise ValueError(f"the frozen row already has parties fields: {row['id']}")
        if source_path.suffix.lower() == ".pdf" and document is None:
            raise ValueError(f"PDF outside the five source files: {row['id']}")
        mapping = {}
        if document is not None:
            frame_key = source["text_frame"]
            frame_proof = document["frames"][frame_key]
            frame = texts[source_path.resolve()][frame_key]
            start, end = source["start"], source["end"]
            if (source["sha256"] != document["pdf_sha256"] or source["text_frame_sha256"] != frame_proof["sha256"]
                    or not 0 <= start <= end <= len(frame) or frame[start:end] != state["text"]):
                raise ValueError(f"the registered PDF span no longer binds to {row['id']}")
            pdf_spans_verified += 1
            mapping = document["parties"]
        state["parties"] = dict(mapping)
        state["parties_source"] = "document" if mapping else "none"
        pair_count = sum(
            len({candidate["record_id"] for candidate in finding.get("candidates") or []})
            for finding in state["compliance_result"]["findings"]
        )
        source_groups[source_path.name] += 1
        total_pairs += pair_count
        if mapping:
            hits[source_path.name] += 1
            mapped_pairs += pair_count
        else:
            unmapped.append(row["id"])
    return enriched, {
        "sample_count": len(rows), "pair_count": total_pairs, "mapped_samples": sum(hits.values()),
        "mapped_pairs": mapped_pairs, "hit_rate": sum(hits.values()) / len(rows),
        "source_sample_counts": dict(sorted(source_groups.items())),
        "source_mapped_samples": dict(sorted(hits.items())),
        "unmapped_sample_ids": unmapped, "pdf_source_spans_verified": pdf_spans_verified,
    }


def _encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def build():
    w32, legacy = _load_source_tools()
    if not w32.PDFS.is_dir():
        raise FileNotFoundError(w32.PDFS)
    frozen_bytes = PAIRED_INPUTS.read_bytes()
    samples_bytes = SAMPLES.read_bytes()
    rows = json.loads(frozen_bytes)
    samples = json.loads(samples_bytes)
    if len(rows) != 192 or len({row["id"] for row in rows}) != 192 or {r["id"] for r in rows} != {r["id"] for r in samples}:
        raise ValueError("the frozen 192-sample frame has changed")
    documents, texts = _document_contexts(w32.PDFS, _frame_pins(samples), legacy.is_toc)
    enriched, counts = _add_parties(rows, documents, texts)
    if counts["pair_count"] != 561:
        raise ValueError("the frozen candidate-pair denominator has changed")
    encoded_pairs = _encoded(enriched)
    original_only = json.loads(encoded_pairs)
    for row in original_only:
        state = row["review"]["rule_result"]
        state.pop("parties")
        state.pop("parties_source")
    if original_only != rows:
        raise ValueError("the generated rows modified a frozen value")
    if PAIRED_INPUTS.read_bytes() != frozen_bytes or SAMPLES.read_bytes() != samples_bytes:
        raise ValueError("a frozen input changed during generation")

    receipt = {
        "format": "w45-paired-inputs-v2",
        "mapping_policy": "single deterministic per-PDF mapping from v5_compact_lines; both W32 frames verified where pinned",
        "coordinates": "zero-based half-open character span in the recorded frame",
        "frozen_input": {"path": PAIRED_INPUTS.relative_to(ROOT).as_posix(), "sha256": sha256(frozen_bytes).hexdigest()},
        "frozen_samples": {"path": SAMPLES.relative_to(ROOT).as_posix(), "sha256": sha256(samples_bytes).hexdigest()},
        "pdf_source_directory": w32.PDFS.as_posix(),
        "frozen_extractor_sha256": digest(Path(w32.__file__)),
        "legacy_toc_module_sha256": digest(w32.SCRIPT),
        "pypdfium2_version": importlib.metadata.version("pypdfium2"),
        "party_extractor_sha256": digest(ROOT / "src/services/parties.py"),
        "documents": {path.name: row for path, row in documents.items()},
        "documents_without_definitions": [path.name for path, row in documents.items() if not row["parties"]],
        **counts,
        "added_paths": ["review.rule_result.parties", "review.rule_result.parties_source"],
        "all_original_row_values_equal": True,
        "retrieval_rerun": False,
        "old_tree_sha256": {
            p.relative_to(ROOT).as_posix(): tree(p)["sha256"] for p in (FROZEN, FROZEN / "cache_replay")
        },
        "output": {"path": "docs/reports/evidence/W45/paired_inputs_v2.json", "sha256": sha256(encoded_pairs).hexdigest()},
        "new_files": [
            "scripts/w45_direction_pairs.py",
            "docs/reports/evidence/W45/paired_inputs_v2.json",
            "docs/reports/evidence/W45/pairs_receipt.json",
        ],
        "round_file_manifest": "docs/reports/evidence/W45/checks.json",
    }
    return encoded_pairs, _encoded(receipt), receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="rebuild in memory and compare the two saved files")
    args = parser.parse_args(argv)
    pairs, receipt_bytes, receipt = build()
    artifacts = (
        (OUTPUT / "paired_inputs_v2.json", pairs),
        (OUTPUT / "pairs_receipt.json", receipt_bytes),
    )
    if args.verify:
        for path, data in artifacts:
            if path.read_bytes() != data:
                raise ValueError(f"re-built bytes differ from {path.name}")
    else:
        if any(path.exists() for path, _ in artifacts):
            raise FileExistsError("W45 artifacts already exist; run with --verify")
        OUTPUT.mkdir(parents=True, exist_ok=True)
        for path, data in artifacts:
            with path.open("xb") as stream:
                stream.write(data)
    print(json.dumps({
        "reproduced": args.verify, "sample_count": receipt["sample_count"], "pair_count": receipt["pair_count"],
        "mapped_samples": receipt["mapped_samples"], "mapped_pairs": receipt["mapped_pairs"],
        "sha256": receipt["output"]["sha256"], "pdf_spans_verified": receipt["pdf_source_spans_verified"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
