"""Check current documentation claims against scoped, read-only receipts."""

from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.w40_evidence_reference import load_receipt

EVIDENCE = "docs/reports/evidence"
CURRENT = "docs/reports/W46_report.md"
NUMBER = r"(?:[0-9]{1,3}(?:[,，][0-9]{3})+|[0-9]+)(?:\.[0-9]+)?(?:\s*[%％])?"
M = f"({NUMBER})"
NUMBERS = re.compile(r"数字门禁|数字守门|number[-_ ]gate|\bG2\b", re.I)
HISTORY = re.compile(r"历史口径|历史收据|归档|当时|旧版|冻结方向基准|基线实跑|最终回归[（(]W\d+|(?:W\d+\s+)?before\b", re.I)
ACTIVE = re.compile(r"当前|现行|最新|本次实跑|现役")
SOURCE = re.compile(r"(?<![A-Za-z0-9/])(?:docs/reports/evidence/|evidence/)?(W[0-9]+/[^ \t）)\x60|\]；，,:：。]*?\.(?:json|log))")
RETRIEVAL = re.compile(r"\b(hit\s*@\s*3|hit_at_3|MRR)\b", re.I)
SIMPLE = (
    ("human_reviewed", re.compile(r"\bhuman_reviewed\b[\x60 ]*[=:：]\s*"+M, re.I)),
    ("human_reviewed", re.compile(r"人工(?:基准|仲裁|判定)(?:共有|共|行数)?[ \x60=:：]*"+M+r"\s*(?:行|条)")),
    ("recorded_entries", re.compile(r"\b(?:recorded_entries|recorded_model_responses|cache_records)\b[\x60 ]*[=:：]\s*"+M, re.I)),
    ("recorded_entries", re.compile(r"(?:"+M+r"\s*(?:条真实录制|个唯一录制文件)|真实录制(?:条数|记录)?\s*[=:：]?\s*"+M+r"\s*条)")),
    ("e2e.screenshots", re.compile(M+r"\s*(?:张(?:页面|真实)?截图|screenshots?\b)", re.I)),
    ("e2e.seconds", re.compile(r"(?:\btotal_seconds\b|端到端总耗时|端到端耗时|演练总耗时)[\x60 ]*[=:：]?\s*"+M)),
)


def read_sources(repo):
    current, archived, issues = {}, {}, []
    blobs = {}

    def read(name):
        path = repo / name
        if name not in blobs:
            if not path.is_file():
                blobs[name] = {}
            else:
                try:
                    value = load_receipt(path, root=repo)
                    blobs[name] = value if isinstance(value, dict) else {}
                except (OSError, ValueError, KeyError, TypeError, AssertionError) as error:
                    issues.append({"source_receipt": name, "reason": type(error).__name__})
                    blobs[name] = {}
        return blobs[name]

    def add(target, name, values):
        for metric, value in values.items():
            if type(value) in (int, float):
                target[metric] = {"value": value, "source_receipt": name}

    def pytest_values(gate):
        return {
            f"pytest.{suite}.{metric}": row.get(metric)
            for suite in ("combined", "bare")
            if isinstance(row := gate.get(suite), dict)
            for metric in ("passed", "subtests")
        }

    checks = [
        f"{EVIDENCE}/W45/checks.json",
        f"{EVIDENCE}/W45/task3/checks.json",
        f"{EVIDENCE}/W45/task3_human_62698f3/checks.json",
        f"{EVIDENCE}/W46/verification.json",
    ]
    for name in checks:
        gates = read(name).get("gates", {})
        values = pytest_values(gates.get("G1", {}))
        values.update({f"numbers.{k}": gates.get("G2", {}).get(k)
                       for k in ("total", "matches", "mismatches", "withdrawn")})
        values.update(recorded_entries=gates.get("G6", {}).get("recorded_entries"),
                      human_reviewed=gates.get("G7", {}).get("human_reviewed"))
        add(current, name, values)
        add(archived.setdefault(name, {}), name, values)

    for name, summary in (
        (f"{EVIDENCE}/W40/checks.json", ("gates", "G1", "summary")),
        (f"{EVIDENCE}/W42/checks.json", ("gates", "G1", "observed", "after")),
        (f"{EVIDENCE}/W40/before/pytest-r3/command.json", ("pytest_summary",)),
    ):
        item = read(name)
        for key in summary:
            item = item.get(key) if isinstance(item, dict) else None
        if isinstance(item, str):
            matches = re.search(r"(\d+) passed,\s*(\d+) subtests", item)
            if matches:
                add(archived.setdefault(name, {}), name,
                    {"pytest.combined.passed": int(matches[1]), "pytest.combined.subtests": int(matches[2])})

    name = f"{EVIDENCE}/W37/direction_human_eval.json"
    human = read(name)
    add(archived.setdefault(name, {}), name, {"recorded_entries": human.get("recorded_model_responses"),
                                             "human_reviewed": human.get("human_reviewed")})
    w44 = read(f"{EVIDENCE}/W44/checks.json").get("e2e_selected", {}).get("directory")
    if isinstance(w44, str) and re.fullmatch(r"e2e_[A-Za-z0-9-]+", w44):
        name = f"{EVIDENCE}/W44/{w44}/checks.json"
        row = read(name)
        if row.get("completed") is True and row.get("exit_code") == 0:
            add(current, name, {"e2e.screenshots": len(row["shots"]) if isinstance(row.get("shots"), list) else None,
                                "e2e.seconds": row.get("total_seconds")})
    name = f"{EVIDENCE}/W40/ui/e2e_20261117T190935-c3106a31/checks.json"
    row = read(name)
    add(archived.setdefault(name, {}), name,
        {"e2e.screenshots": len(row["shots"]) if isinstance(row.get("shots"), list) else None,
         "e2e.seconds": row.get("total_seconds")})

    name = f"{EVIDENCE}/W40/corpus_alignment.json"
    for mode, datasets in read(name).get("retrieval_comparisons", {}).items():
        for dataset, rows in datasets.items():
            for snapshot in ("default", "r5"):
                for denominator, row in (
                    ("coverage", rows.get(snapshot, {}).get("recall", {})),
                    ("common", rows.get(f"common_denominator_{snapshot}", {})),
                ):
                    key = f"retrieval.{mode}.{dataset}.{snapshot}.{denominator}"
                    add(current, name, {f"{key}.{field}": row.get(field) for field in ("hit_at_3", "mrr", "judged_pairs")})
    name = f"{EVIDENCE}/W42/boundaries.json"
    protection = read(name)
    return current, archived, issues, {
        "source_receipt": name if protection else None,
        "tracked": len(protection["tracked_protected_after"]) if "tracked_protected_after" in protection else None,
        "local": len(protection["local_artifacts"]) if "local_artifacts" in protection else None,
        "members": protection.get("original_member_count"),
    }


def number_value(raw):
    clean = raw.strip().replace(",", "").replace("，", "").replace("％", "%")
    if clean.endswith("%"):
        return Decimal(clean[:-1].strip()).scaleb(-2)
    return Decimal(clean)


def same_value(raw, authority, metric):
    value, expected = number_value(raw), Decimal(str(authority))
    if value == expected:
        return True
    if metric.endswith(".mrr") and ("." in raw or "%" in raw or "％" in raw):
        # Permit a displayed MRR at its stated decimal or percentage precision.
        return value == expected.quantize(Decimal(1).scaleb(value.as_tuple().exponent), rounding=ROUND_HALF_UP)
    return False


def is_archive(name, text, heading=""):
    if name.startswith(("docs/plans/", f"{EVIDENCE}/")):
        return True
    if re.fullmatch(r"docs/reports/W[^/]+_report\.md", name) and name != CURRENT:
        return True
    if HISTORY.search(text) or HISTORY.search(heading):
        return True
    if ACTIVE.search(text):
        return False
    return any(ref[1].startswith(("W37/", "W40/", "W42/")) for ref in SOURCE.finditer(text))


def source_reference(text, key, archived):
    for capture in SOURCE.finditer(text):
        source = EVIDENCE + "/" + capture[1]
        if key in archived.get(source, {}):
            return archived[source][key]
    return None


def retrieval_table(line, header):
    cells = [part.strip() for part in line.strip().strip("|").split("|")]
    if not cells or not re.fullmatch(r"(lexical|prior_law|prior)/(gold|independent)", cells[0]):
        return []
    mode, dataset = cells[0].split("/")
    denominator = "common" if any("共同在库" in value for value in header) else "coverage"
    results = []
    for index, value in enumerate(header):
        hit = re.match(r"(default|r5)\s+hit@3\s*/\s*MRR", value, re.I)
        if not hit or index >= len(cells):
            continue
        key = f"retrieval.{mode}.{dataset}.{hit[1].lower()}.{denominator}"
        pair = re.fullmatch(M+r"\s*/\s*"+M, cells[index])
        if pair is None:
            results.append((key + ".hit_at_3", None))
        else:
            results.extend([(key + ".hit_at_3", pair[1]), (key + ".mrr", pair[2])])
    return results


def claims(text):
    kind = "bare" if re.search(r"裸\s*(?:pytest|跑)|\bbare\b", text, re.I) and "组合" not in text else "combined"
    result = [(f"pytest.{kind}.passed", match[1]) for match in re.finditer(M+r"\s+passed\b", text, re.I)]
    result += [(f"pytest.{kind}.subtests", match[1]) for match in re.finditer(M+r"\s+subtests?\b", text, re.I)]
    for label, count, subtests in re.findall(r"(组合|裸跑|裸\s*pytest)\s*"+M+r"\s*/\s*"+M+r"\s*/\s*0\b", text, re.I):
        suite = "combined" if label == "组合" else "bare"
        result.extend([(f"pytest.{suite}.passed", count), (f"pytest.{suite}.subtests", subtests)])
    if NUMBERS.search(text):
        fields = ("total", "matches", "mismatches", "withdrawn")
        aggregate = re.search(r"(?<![/\d])"+r"\s*/\s*".join([M]*4)+r"(?![/\d])", text)
        if aggregate:
            result += [(f"numbers.{key}", value) for key, value in zip(fields, aggregate.groups())]
        else:
            first = re.search(r"(?:数字门禁|数字守门)(?:实跑|合计)?\s*"+M+r"\s*项", text)
            for field, pattern in zip(fields, (r"总计|合计|total", r"(?<!mis)matches|(?<!不)匹配", r"mismatches|不匹配", r"withdrawn|撤回")):
                value = re.search(r"(?<![A-Za-z])(?:"+pattern+r")[\x60 ]*[=:：]\s*"+M, text, re.I)
                if not value:
                    value = re.search(M+r"\s*(?:项\s*)?(?:"+pattern+r")(?![A-Za-z])", text, re.I)
                if value:
                    result.append((f"numbers.{field}", value[1]))
                elif field == "total" and first:
                    result.append(("numbers.total", first[1]))
    for key, pattern in SIMPLE:
        for match in pattern.finditer(text):
            result.append((key, next(group for group in match.groups() if group is not None)))
    if RETRIEVAL.search(text) and not text.lstrip().startswith("|"):
        dims = [re.search(p, text, re.I) for p in (
            r"\b(prior_law|lexical|prior)\b", r"\b(gold|independent)\b|独立集", r"\b(default|r5)\b",
        )]
        if all(dims):
            dataset = "independent" if dims[1][0] == "独立集" else dims[1][0].lower()
            scope = f"retrieval.{dims[0][0].lower()}.{dataset}.{dims[2][0].lower()}"
            scope += ".common" if "同分母" in text else ".coverage"
            for label, raw in re.findall(r"(hit\s*@\s*3|hit_at_3|MRR)[：:=\x60 ]+"+M,text,re.I):
                result.append((scope+(".mrr" if label.lower()=="mrr" else ".hit_at_3"),raw))
    return list(dict.fromkeys(result))


def scan(repo, documents=None):
    current, archived, issues, protection = read_sources(repo)
    if documents is None:
        documents = [repo/"README.md", *(repo/"docs/reports").glob("W*_report.md"),
                     *(repo/"docs/appendix").rglob("*.md")]
        documents = [path for path in documents if path.is_file()]
    documents = sorted({path.resolve() for path in documents})
    rows, missing = [], []
    fingerprints = {}
    for path in documents:
        name = path.relative_to(repo).as_posix()
        raw_doc = path.read_bytes()
        fingerprints[name] = sha256(raw_doc).hexdigest()
        found = set()
        fenced = False
        heading = ""
        header = []
        for line_number, line in enumerate(raw_doc.decode("utf-8-sig").splitlines(), 1):
            text = line.strip()
            if text.startswith(("\x60\x60\x60", "~~~")):
                fenced = not fenced
                continue
            if fenced or not text:
                continue
            if text.startswith("#"):
                heading = text
                header = []
            if text.startswith("|") and "hit@3" in text.lower() and "mrr" in text.lower():
                header = [part.strip() for part in text.strip("|").split("|")]
                continue
            candidates = retrieval_table(text, header) if text.startswith("|") else []
            pieces = [text] if candidates or text.startswith("|") else re.split(r"[。；;]", text)
            for piece in pieces:
                values = candidates or claims(piece)
                if not values and (NUMBERS.search(piece) or RETRIEVAL.search(piece)
                                   or re.search(r"\b(?:human_reviewed|recorded_entries|subtests)\b", piece, re.I)):
                    values = [(None, None)]
                for key, raw in values:
                    archive = is_archive(name, piece, heading)
                    ref = source_reference(piece, key, archived) if archive else current.get(key)
                    if raw is None:
                        status, reason = "unparsed", "缺少可辨认的数字或检索口径"
                    elif archive:
                        status, reason = "archive-exempt", "历史批次或档案"
                    elif ref is None or (key.endswith(".hit_at_3") and raw.strip().endswith(("%", "％"))):
                        status, reason = "unparsed", "缺少同口径权威值"
                    elif same_value(raw, ref["value"], key):
                        status, reason = "match", ""
                    else:
                        status, reason = "mismatch", "现役数值与同口径收据不同"
                    if status in {"match", "mismatch"}:
                        found.add(key)
                    rows.append({
                        "document": name, "line": line_number, "metric": key, "document_value": raw,
                        "authority_value": ref["value"] if ref else None, "source_receipt": ref["source_receipt"] if ref else None,
                        "status": status, "reason": reason,
                    })
        if not is_archive(name, ""):
            for metric, ref in sorted(current.items()):
                if not metric.endswith(".judged_pairs") and metric not in found:
                    missing.append({"document": name, "metric": metric, "authority_value": ref["value"],
                                    "source_receipt": ref["source_receipt"]})
    assert all(sha256((repo/name).read_bytes()).hexdigest()==fingerprint for name,fingerprint in fingerprints.items())
    counts = Counter(row["status"] for row in rows)
    return {
        "files_scanned": len(documents), "numbers_found": sum(row["document_value"] is not None for row in rows),
        "checked": len(rows), "match": counts["match"], "mismatch": counts["mismatch"],
        "archive_exempt": counts["archive-exempt"], "unparsed": counts["unparsed"],
        "documents": fingerprints, "comparisons": rows, "missing_reference": missing, "source_issues": issues,
        "authority": current, "protection_receipt": protection,
    }


def markdown(result):
    lines = ["# W46 文档与收据一致性", "",
             f"扫描 {result['files_scanned']} 份文档，提取 {result['numbers_found']} 个数字。共 {result['checked']} 个检查项。",
             f"匹配 {result['match']}，不匹配 {result['mismatch']}，档案豁免 {result['archive_exempt']}，未解析 {result['unparsed']}。",
             "", "## 现役差异", "",
             "| 文件和行 | 指标 | 文档值 | 收据值 | 来源 |",
             "| --- | --- | --- | --- | --- |"]
    for row in result["comparisons"]:
        if row["status"]=="mismatch":
            lines.append(f"| {row['document']}:{row['line']} | {row['metric']} | {row['document_value']} | {row['authority_value']} | {row['source_receipt']} |")
    if not result["mismatch"]:
        lines += ["", "本次未发现可比的现役数字差异。"]
    lines += ["", "## 缺少引用与未解析项", "",
              f"现役文档缺少的指标引用共 {len(result['missing_reference'])} 项。逐条清单、档案豁免和未解析原因见 [JSON 收据](doc_consistency.json)。", ""]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=ROOT)
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--json", action="store_true", help="Print the JSON receipt on stdout.")
    parser.add_argument("--strict", action="store_true", help="Exit 1 when current claims mismatch.")
    parser.add_argument("--doc", type=Path, action="append", help="Scan this document instead of the default list. Repeat as needed.")
    args = parser.parse_args(argv)
    repo = args.repo.resolve()
    out = (args.out_dir or repo/EVIDENCE/"W46").resolve()
    selected = [repo/path for path in args.doc] if args.doc else None
    result = scan(repo, selected)
    paths = (out/"doc_consistency.json", out/"doc_consistency.md")
    if any(path.resolve() in {repo/name for name in result["documents"]} for path in paths):
        parser.error("an output would replace a scanned document")
    payload = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+"\n"
    artifacts = dict(zip(paths, (payload.encode("utf-8"), markdown(result).encode("utf-8"))))
    if any(path.exists() and path.read_bytes() != data for path, data in artifacts.items()):
        parser.error("choose a new output directory for changed results")
    out.mkdir(parents=True, exist_ok=True)
    for path, data in artifacts.items():
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(data)
    print(payload if args.json else f"检查 {result['checked']} 项，不匹配 {result['mismatch']} 项。")
    return int(args.strict and bool(result["mismatch"]))


if __name__ == "__main__":
    raise SystemExit(main())
