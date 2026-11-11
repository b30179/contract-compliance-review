"""W26's production-path law retrieval measurement, frozen and fail-closed for W28."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.rag.citation import ARTICLE, BOOK, CITATION, DEFAULT_CITATION_MAP, load_citation_map

EVIDENCE = ROOT / "docs/reports/evidence/W28/retrieval_gate_20261110"
BENCH = "scripts/w12_risk_clause_bench.py"
AS_OF = "2026-11-01"
KS = (1, 3, 5, 10)
PROBE_KEYS = (
    ("中华人民共和国民法典", "第一条"), ("中华人民共和国民法典", "第一百条"),
    ("中华人民共和国保险法", "第十七条"), ("中华人民共和国保险法", "第二十三条"),
    ("中华人民共和国保险法(2015修正)", "第十七条"),
    ("中华人民共和国保险法(2015修正)", "第二十三条"),
)
SEGMENT = re.compile(rf"{BOOK}(?P<suffix>[^；。]*)")
AMBIGUOUS_TITLES = frozenset({
    "法", "条例", "规定", "办法", "解释", "意见", "通知", "细则", "实施办法", "实施细则",
    "最高人民法院关于执行若干问题的解释", "最高人民法院关于适用若干问题的解释",
    "关于执行若干问题的解释", "关于适用若干问题的解释", "行政诉讼法司法解释", "13号令",
})


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def json_file(path):
    return json.loads(path.read_bytes())


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data)
        except BaseException:
            stream.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def text_digest(value):
    return sha256(value.encode("utf-8")).hexdigest()


def name_key(value):
    return unicodedata.normalize("NFKC", value).strip()


def load_aliases(path):
    data = json_file(path)
    mapping = {}
    for entity, variants in data["entities"].items():
        for name in (entity, *variants):
            key = name_key(name)
            if mapping.setdefault(key, entity) != entity:
                raise ValueError(f"法律标题别名冲突：{name}")
    return mapping, {"version": data["version"], "sha256": digest(path)}


def numeral(value):
    if value.isdecimal():
        return int(value)
    digits = dict(zip("零一二三四五六七八九", range(10))) | {"〇": 0, "两": 2}
    digits.update({str(n): n for n in range(10)})
    units = {"十": 10, "百": 100, "千": 1000}
    if all(char in digits for char in value):
        return int("".join(str(digits[char]) for char in value))
    total, section, digit = 0, 0, 0
    for char in value:
        if char in digits:
            digit = digits[char]
        elif char == "万":
            total += (section + digit or 1) * 10000
            section = digit = 0
        else:
            section += (digit or 1) * units[char]
            digit = 0
    return total + section + digit


def article_key(value):
    match = ARTICLE.fullmatch(name_key(value))
    if match is None:
        return name_key(value)
    return (numeral(match[1]), numeral(match[2]) if match[2] else 0)


def legal_key(title, number, aliases):
    title_key = name_key(title)
    return aliases.get(title_key, title_key), article_key(number)


def load_bench():
    from scripts.w12_risk_clause_bench import A_SAMPLES, B_SAMPLES
    return list(A_SAMPLES) + list(B_SAMPLES)


def parse_basis(basis):
    """Port the W26 explicit-title plus article enumeration."""
    expected, unresolved = [], []
    for segment in filter(None, map(str.strip, basis.split("；"))):
        match = SEGMENT.search(segment)
        numbers = list(ARTICLE.finditer(match["suffix"])) if match else []
        if not numbers:
            unresolved.append(segment)
        else:
            expected.extend({"law_title": match["title"], "article_number": number[0]} for number in numbers)
    return expected, unresolved


def bench_gold():
    entries, queries = [], {}
    for sample in load_bench():
        expected, unresolved = parse_basis(sample["basis"])
        ident, query = sample["id"], sample["clause_quote"]
        entries.append({
            "id": ident, "source": {"kind": "w12", "path": BENCH, "sample_id": ident, "url": sample["url"]},
            "query_sha256": text_digest(query), "expected": expected, "unresolved_segments": unresolved,
        })
        queries[ident] = query
    return entries, queries


def jsonl(path):
    with path.open(encoding="utf-8-sig") as stream:
        for line_number, line in enumerate(stream, 1):
            if line.strip():
                yield line_number, json.loads(line)


def case_gold(path, count):
    chosen, titles = [], Counter()
    ambiguous = case_count = citation_cases = 0
    for line_number, record in jsonl(path):
        case_count += 1
        text = record["text"]
        matches = list(CITATION.finditer(text))
        if matches:
            citation_cases += 1
        titles.update(match["title"] for match in matches)
        unambiguous = [match for match in matches if name_key(match["title"]) not in AMBIGUOUS_TITLES]
        ambiguous += len(matches) - len(unambiguous)
        if not unambiguous:
            continue
        match = unambiguous[0]
        start = text.rfind("\n", 0, match.start()) + 1
        end = text.find("\n", match.end())
        end = len(text) if end < 0 else end
        query = text[start:end]
        record_id = record["record_id"]
        ident = "reverse:" + record_id
        row = {
            "id": ident, "source": {
                "kind": "reverse_case", "dataset": record["source"]["dataset"], "record_id": record_id,
                "line": line_number, "start": start, "end": end,
                "citation_start": match.start(), "citation_end": match.end(),
                "record_text_sha256": text_digest(text),
            },
            "query_sha256": text_digest(query),
            "expected": [{"law_title": match["title"], "article_number": match["number"]}],
            "unresolved_segments": [],
        }
        chosen.append((text_digest(record_id), ident, row, query))
    selected = sorted(chosen)[:count]
    if len(selected) != count:
        raise ValueError(f"带可定位引文的案例不足 {count} 篇")
    inventory = {"cases": case_count, "cases_with_citations": citation_cases,
                 "citation_occurrences": sum(titles.values()), "raw_cited_titles": len(titles),
                 "ambiguous_occurrences": ambiguous, "selection_candidates": len(chosen)}
    return [item[2] for item in selected], {item[1]: item[3] for item in selected}, titles, inventory


def load_corpus(laws, aliases, probes):
    """Count raw records separately and retain exact title/article matches by entity."""
    raw_pairs, normalized, probe_texts = set(), defaultdict(set), {}
    probe_keys = {(probe["law_title"], probe["article_number"]) for probe in probes}
    entries = 0
    for _, row in jsonl(laws):
        for ref in row["law_ref"]:
            title, number = ref["law_title"], ref["article_number"]
            raw_pairs.add((title, number))
            normalized[legal_key(title, number, aliases)].add(title)
            if (title, number) in probe_keys:
                query = row["text"]
                probe_texts[(title, number, text_digest(query))] = query
            entries += 1
    if not raw_pairs:
        raise ValueError("法规语料没有可判定法条")
    titles = {title for title, _ in raw_pairs}
    summary = {"law_titles": len(titles), "article_entries": entries,
               "unique_articles": len(raw_pairs), "unique_entity_articles": len(normalized),
               "sha256": digest(laws)}
    return normalized, titles, probe_texts, summary


def materialize_gold(gold, cases_path):
    if gold["version"] != "w28-v1" or gold["as_of"] != AS_OF:
        raise ValueError("gold 版本或审查日期不符")
    entries, queries = bench_gold()
    more, reverse_queries, titles, inventory = case_gold(cases_path, gold["reverse_case_count"])
    if entries + more != gold["samples"] or digest(cases_path) != gold["case_input_sha256"]:
        raise ValueError("gold 与案例正文、段落偏移或 W12 依据不一致")
    return queries | reverse_queries, titles, inventory


def make_gold(laws, cases, aliases):
    entries, _ = bench_gold()
    more, _, _, _ = case_gold(cases, 30)
    selectors = [{"law_title": title, "article_number": number} for title, number in PROBE_KEYS]
    _, _, probe_texts, _ = load_corpus(laws, aliases, selectors)
    last = {(title, number): sha for title, number, sha in probe_texts}
    probes = [{"id": f"self-{index}", **item,
               "query_sha256": last[item["law_title"], item["article_number"]]}
              for index, item in enumerate(selectors, 1)]
    return {"version": "w28-v1", "as_of": AS_OF, "reverse_case_count": 30,
            "case_selection": "sha256(case record_id) ascending; first unambiguous citation per case; full containing line",
            "case_input_sha256": digest(cases), "samples": entries + more, "probes": probes}


def validated_gold(path):
    gold = json_file(path)
    entries, _ = bench_gold()
    samples, probes = gold["samples"], gold["probes"]
    if (gold["version"], gold["as_of"]) != ("w28-v1", AS_OF):
        raise ValueError("gold 版本或审查日期不符")
    if samples[:len(entries)] != entries or len(samples) - len(entries) != gold["reverse_case_count"]:
        raise ValueError("gold 缺少完整 W12 或反向样本")
    if len({row["id"] for row in samples}) != len(samples) or sum(len(row["expected"]) for row in samples) < 30:
        raise ValueError("gold 不足 30 对或样本 ID 重复")
    if [(row["law_title"], row["article_number"]) for row in probes] != list(PROBE_KEYS):
        raise ValueError("自检索探针定义变化")
    return gold


@contextmanager
def read_only_retriever(laws, index_root, as_of):
    from src.rag import index as rag
    directory, spec = rag._snapshot(laws, index_root, as_of)
    manifest = json_file(directory / "manifest.json")
    if (manifest["fingerprint"] != spec["fingerprint"]
            or rag._stored_fingerprint(manifest) != spec["fingerprint"]
            or Path(manifest["index_directory"]).resolve() != directory.resolve()
            or manifest["indexed_count"] != len(spec["record_hashes"])):
        raise ValueError("现有快照清单与本次语料或路径不符")
    if (not (directory / "chroma/chroma.sqlite3").is_file()
            or any(not (directory / "chroma" / name).is_file() for name in manifest["native_index_files"])):
        raise ValueError("现有索引缺少持久化文件")
    scratch = (ROOT / ".runtime/w28").resolve()
    if not scratch.is_relative_to(ROOT):
        raise ValueError("索引副本目录超出仓库")
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch, prefix="retrieve-") as temporary:
        copy_root = Path(temporary)
        copy_dir = copy_root / directory.name
        shutil.copytree(directory / "chroma", copy_dir / "chroma")
        copied = {**manifest, "index_directory": str(copy_dir)}
        atomic_json(copy_dir / "manifest.json", copied)
        rag._validate_snapshot(copy_dir, copied, spec["fingerprint"])
        prepared = rag._runtime_manifest(copied, spec)
        with rag.prepared_snapshot(prepared, laws, copy_root), rag.LawRetriever(laws, copy_root, as_of) as retriever:
            yield retriever, {
                "indexed_count": manifest["indexed_count"], "manifest_as_of": manifest["as_of"],
                "fingerprint": spec["fingerprint"], "build_mode": "reused",
                "built_source_sha256": manifest.get("built_source_sha256", manifest["source_sha256"]),
                "vector_config": rag.VECTOR_CONFIG, "similarity_threshold": rag.SIMILARITY_THRESHOLD,
                "min_bigram_overlap": rag.MIN_BIGRAM_OVERLAP,
            }


def ranked(retriever, query, k):
    rows = retriever.search(query, top_k=k)
    fields = ("record_id", "law_title", "article_number", "similarity", "bigram_overlap_count",
              "candidate_only", "as_of", "source_fingerprint")
    return [{key: row[key] for key in fields} for row in rows]


def find_rank(expected, candidates, aliases):
    key = legal_key(expected["law_title"], expected["article_number"], aliases)
    return next((rank for rank, row in enumerate(candidates, 1)
                 if legal_key(row["law_title"], row["article_number"], aliases) == key), None)


def expectation(expected, corpus_titles, returned, production, aliases):
    rank = find_rank(expected, returned, aliases)
    production_rank = find_rank(expected, production, aliases)
    if not corpus_titles and (rank is not None or production_rank is not None):
        raise ValueError("索引返回的预期法条在语料中找不到")
    return {**expected, "corpus_titles": corpus_titles, "hit_position": rank,
            "production_hit_position": production_rank,
            "status": ("not_in_corpus" if not corpus_titles else "hit" if rank is not None else "miss")}


def summarize(cases):
    rows = [row for case in cases for row in case["expected"]]
    judged = [row for row in rows if row["status"] != "not_in_corpus"]
    total, present = len(rows), len(judged)
    coverage = {
        "expected_articles_total": total, "expected_articles_in_corpus": present,
        "expected_articles_missing": total - present, "coverage_rate": present / total if total else None,
    }
    counts = {k: sum(row["hit_position"] is not None and row["hit_position"] <= k for row in judged) for k in KS}
    production = sum(row["production_hit_position"] is not None for row in judged)
    reciprocal = sum(1 / row["hit_position"] for row in judged if row["hit_position"] is not None)
    recall = {
        "judged_pairs": present, **{f"hit_at_{k}": counts[k] for k in KS},
        **{f"recall_at_{k}": counts[k] / present if present else None for k in KS},
        "mrr": reciprocal / present if present else None, "production_top_k": 3,
        "production_hit_at_3": production, "production_recall_at_3": production / present if present else None,
    }
    return coverage, recall


def self_summary(probes):
    return {"probes": len(probes), "self_hit_at_1": sum(row["rank"] == 1 for row in probes),
            "exact_title_hit_at_1": sum(row["exact_title_rank"] == 1 for row in probes), "details": probes}


def citation_coverage(titles, corpus_titles, aliases, inventory):
    covered = {legal_key(title, "", aliases)[0] for title in corpus_titles}
    missing = {title: count for title, count in titles.items() if legal_key(title, "", aliases)[0] not in covered}
    return {**inventory, "unmatched_raw_titles": len(missing),
            "unmatched_occurrences": sum(missing.values()),
            "matched_occurrences": sum(titles.values()) - sum(missing.values()),
            "most_frequent_unmatched": Counter(missing).most_common(15)}


def run_gate(gold, aliases, laws, index_root, cases_path, *, probe_laws=None):
    queries, titles, inventory = materialize_gold(gold, cases_path)
    normalized, raw_titles, probe_texts, corpus = load_corpus(laws, aliases, gold["probes"])
    probe_sha = corpus["sha256"]
    if probe_laws is not None:
        _, _, probe_texts, probe_source = load_corpus(probe_laws, aliases, gold["probes"])
        probe_sha = probe_source["sha256"]
    rows, probes = [], []
    with read_only_retriever(laws, index_root, gold["as_of"]) as (retriever, index):
        for case in gold["samples"]:
            expected = case["expected"]
            matches = [sorted(normalized.get(legal_key(row["law_title"], row["article_number"], aliases), ()))
                       for row in expected]
            query = queries[case["id"]]
            returned = ranked(retriever, query, 10) if any(matches) else []
            production = ranked(retriever, query, 3) if any(matches) else []
            rows.append({"id": case["id"], "returned": returned, "production_returned": production,
                         "expected": [expectation(row, available, returned, production, aliases)
                                      for row, available in zip(expected, matches)]})
        for probe in gold["probes"]:
            key = (probe["law_title"], probe["article_number"], probe["query_sha256"])
            query = probe_texts[key]
            returned = ranked(retriever, query, 3)
            probes.append({**probe, "rank": find_rank(probe, returned, aliases),
                           "exact_title_rank": find_rank(probe, returned, {}), "returned": returned})
    coverage, recall = summarize(rows)
    return {
        "generated_at": datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
        "as_of": gold["as_of"], "index": index, "corpus": corpus,
        "coverage": coverage, "recall": recall, "self_retrieval": self_summary(probes), "cases": rows,
        "citation_inventory": citation_coverage(titles, raw_titles, aliases, inventory),
        "method": {"retriever": "LawRetriever.search; W26 top-10 ranking and separate production top-3 call",
                   "ranking_ks": list(KS), "case_selection": gold["case_selection"],
                   "case_input_sha256": gold["case_input_sha256"], "probe_corpus_sha256": probe_sha,
                   "index_open": "isolated copy of existing snapshot"},
        "limits": ["覆盖率按期望对计，未入语料只记 not_in_corpus；召回仅对语料内期望。",
                   "案例段落保留引用，属自监督样本。候选法条不等于适用法条。"],
    }


def code_identity():
    paths = ("src/rag/index.py", "src/rag/citation.py", "src/data_loader/preprocess.py", "scripts/w28_retrieval_gate.py")
    return {name: sha256((ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for name in paths}


def rates(result):
    recall = result["recall"]
    probes = result["self_retrieval"]
    return {"coverage": result["coverage"]["coverage_rate"],
            **{f"hit_at_{k}": recall[f"recall_at_{k}"] for k in KS}, "mrr": recall["mrr"],
            "production_hit_at_3": recall["production_recall_at_3"],
            "self_retrieval": probes["self_hit_at_1"] / probes["probes"]}


def compare(result, baseline, identity, baseline_sha):
    if baseline["identity"] != identity:
        raise ValueError("冻结基线与 gold、别名表或审查日期不符")
    old, current = baseline["metrics"], rates(result)
    if old.keys() != current.keys():
        raise ValueError("冻结基线指标不完整")
    comparisons = {key: {"frozen": old[key], "observed": value,
                         "passed": value is not None and 0 <= old[key] <= value <= 1}
                   for key, value in current.items()}
    return {"sha256": baseline_sha, "frozen": baseline, "comparison": comparisons,
            "passed": all(row["passed"] for row in comparisons.values())}


def validate_receipt(result, gold, aliases, identity, code, citation_map):
    if (result["gold_sha256"] != identity["gold_sha256"] or result["alias_table"] != identity["alias_table"]
            or result["as_of"] != identity["as_of"] or result["code_sha256"] != code
            or result.get("citation_map") != citation_map):
        raise ValueError("收据与当前检索代码、gold、别名表、citation_map 或日期不符，须本机复跑")
    from src.rag import index as rag
    index, corpus = result["index"], result["corpus"]
    if (index["vector_config"] != rag.VECTOR_CONFIG or index["similarity_threshold"] != rag.SIMILARITY_THRESHOLD
            or index["min_bigram_overlap"] != rag.MIN_BIGRAM_OVERLAP or index["build_mode"] != "reused"
            or not re.fullmatch(r"[0-9a-f]{64}", index["fingerprint"])
            or not re.fullmatch(r"[0-9a-f]{64}", corpus["sha256"])
            or result["method"]["case_input_sha256"] != gold["case_input_sha256"]):
        raise ValueError("收据检索参数、指纹或案例源不符")
    datetime.fromisoformat(result["generated_at"])
    if (index["indexed_count"] < 1 or corpus["unique_articles"] < 1
            or corpus["article_entries"] < corpus["unique_articles"]):
        raise ValueError("收据索引或语料计数非法")
    if [row["id"] for row in result["cases"]] != [row["id"] for row in gold["samples"]]:
        raise ValueError("收据缺样本或样本顺序变化")
    if [row["id"] for row in result["self_retrieval"]["details"]] != [row["id"] for row in gold["probes"]]:
        raise ValueError("收据缺自检索探针")

    def check_candidates(rows, k):
        if len(rows) > k or any(
            row["candidate_only"] is not True or row["as_of"] != identity["as_of"]
            or row["source_fingerprint"] != index["fingerprint"]
            or not index["similarity_threshold"] <= row["similarity"] <= 1
            or row["bigram_overlap_count"] < index["min_bigram_overlap"] for row in rows
        ):
            raise ValueError("候选收据违反生产检索口径")

    for case, source in zip(result["cases"], gold["samples"]):
        returned, production = case["returned"], case["production_returned"]
        check_candidates(returned, 10)
        check_candidates(production, 3)
        if len(case["expected"]) != len(source["expected"]):
            raise ValueError("收据缺期望法条")
        for observed, expected in zip(case["expected"], source["expected"]):
            titles = observed["corpus_titles"]
            if any(legal_key(title, expected["article_number"], aliases)
                   != legal_key(expected["law_title"], expected["article_number"], aliases) for title in titles):
                raise ValueError("收据覆盖条目并非同一法律实体")
            if observed != expectation(expected, titles, returned, production, aliases):
                raise ValueError("逐条覆盖或排名与收据不一致")
    probes = result["self_retrieval"]["details"]
    for observed, probe in zip(probes, gold["probes"]):
        returned = observed["returned"]
        check_candidates(returned, 3)
        expected = {**probe, "rank": find_rank(probe, returned, aliases),
                    "exact_title_rank": find_rank(probe, returned, {}), "returned": returned}
        if observed != expected:
            raise ValueError("自检索排名与收据不一致")
    if ((result["coverage"], result["recall"]) != summarize(result["cases"])
            or result["self_retrieval"] != self_summary(probes)):
        raise ValueError("收据汇总与逐条明细不一致")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, default=EVIDENCE / "gold.json")
    parser.add_argument("--aliases", type=Path, default=EVIDENCE / "alias_map.json")
    parser.add_argument("--citation-map", type=Path, default=DEFAULT_CITATION_MAP)
    parser.add_argument("--baseline", type=Path, default=EVIDENCE / "baseline.json")
    parser.add_argument("--laws", type=Path, default=ROOT / "data/processed/laws.jsonl")
    parser.add_argument("--cases", type=Path, default=ROOT / "data/processed/cases.jsonl")
    parser.add_argument("--index-root", type=Path, default=ROOT / "data/indexes/laws-chroma")
    parser.add_argument("--probe-laws", type=Path, help="已冻结的原语料，只提供原自检索探针正文")
    parser.add_argument("--out", type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--ci-receipt", type=Path, help="核验入库收据与逐项基线，不访问未入库的本机数据")
    action.add_argument("--make-gold", action="store_true", help="按固定来源生成初始 gold")
    action.add_argument("--freeze-baseline", action="store_true", help="仅首次实跑写入新基线")
    args = parser.parse_args(argv)
    if args.out:
        target = args.out.resolve()
        inputs = (args.gold, args.aliases, args.citation_map, args.baseline, args.laws, args.cases,
                  args.probe_laws, args.ci_receipt)
        if (any(path and target == path.resolve() for path in inputs)
                or target.is_relative_to(args.index_root.resolve())
                or any(target.is_relative_to(ROOT / part) for part in ("data/raw", "data/processed", "data/indexes"))):
            parser.error("--out 不能指向输入、原始数据、语料或索引")
    try:
        aliases, alias_info = load_aliases(args.aliases)
        if args.make_gold:
            if args.gold.exists():
                raise ValueError("gold 已存在，请保留已冻结的语料")
            atomic_json(args.gold, make_gold(args.laws, args.cases, aliases))
            return 0
        gold = validated_gold(args.gold)
        citation_map, citation_info = load_citation_map(args.citation_map)
        if citation_map.as_of != gold["as_of"]:
            raise ValueError("citation_map 与 gold 的 as_of 不符")
        aliases = citation_map.article_aliases(aliases)
        identity = {"gold_sha256": digest(args.gold), "alias_table": alias_info, "as_of": gold["as_of"]}
        code = code_identity()
        if args.freeze_baseline and args.baseline.exists():
            raise ValueError("基线已冻结，拒绝覆盖")
        baseline = None if args.freeze_baseline else json_file(args.baseline)
        if args.probe_laws and (baseline is None or digest(args.probe_laws) != baseline["corpus_sha256"]):
            raise ValueError("自检索探针来源不是冻结的原法规语料")
        if args.ci_receipt:
            result = json_file(args.ci_receipt)
        else:
            result = run_gate(gold, aliases, args.laws, args.index_root, args.cases, probe_laws=args.probe_laws)
            result.update(identity, code_sha256=code, citation_map=citation_info, version=citation_info["version"],
                          sources={"gold": identity["gold_sha256"], "aliases": alias_info["sha256"],
                                   "citation_map": citation_info["sha256"], "laws": result["corpus"]["sha256"],
                                   "cases": gold["case_input_sha256"]})
        validate_receipt(result, gold, aliases, identity, code, citation_info)
        valid_probe_sources = {result["corpus"]["sha256"]}
        if baseline is not None:
            valid_probe_sources.add(baseline["corpus_sha256"])
        if result["method"]["probe_corpus_sha256"] not in valid_probe_sources:
            raise ValueError("自检索探针正文来源与语料或基线不符")
        if args.freeze_baseline:
            baseline = {"version": "w28-v1", "identity": identity, "metrics": rates(result),
                        "indexed_count": result["index"]["indexed_count"], "index_fingerprint": result["index"]["fingerprint"],
                        "corpus_sha256": result["corpus"]["sha256"], "coverage": result["coverage"],
                        "recall": result["recall"],
                        "reason": "W26 查询增加 30 对反向案例并采用显式标题别名，重新冻结 W28 分母。"}
            if any(value is None for value in baseline["metrics"].values()):
                raise ValueError("本次没有可判定召回，不能冻结")
            atomic_json(args.baseline, baseline)
        comparison = compare(result, baseline, identity, digest(args.baseline))
        if args.ci_receipt and result["baseline"] != comparison:
            raise ValueError("收据基线比对与当前冻结基线不符")
        result["baseline"] = comparison
        if args.out:
            atomic_json(args.out, result)
        print(json.dumps({"mode": "archived_receipt" if args.ci_receipt else "live_reused_snapshot",
                          "accepted": comparison["passed"], "coverage": result["coverage"],
                          "recall": result["recall"], "self_retrieval": result["self_retrieval"]["self_hit_at_1"],
                          "regressions": [key for key, row in comparison["comparison"].items() if not row["passed"]]},
                         ensure_ascii=False))
        return 0 if comparison["passed"] else 1
    except Exception as error:
        print(f"retrieval gate input error: {error}", file=sys.stderr)
        if args.out:
            try:
                atomic_json(args.out, {"status": "input_error", "reason": str(error)})
            except OSError as write_error:
                print(f"retrieval receipt write error: {write_error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
