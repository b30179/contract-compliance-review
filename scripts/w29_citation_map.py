"""Build the W29 citation map and reconcile title-level coverage ledgers."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.w28_retrieval_gate import AS_OF, atomic_json, digest, json_file, jsonl
from src.rag.citation import (
    CITATION, DEFAULT_CITATION_MAP, VERSION, CitationMap, family_key, noise_reason,
    resolve_reference, title_key,
)
from src.rag.index import eligible_law

YUKI = Path("D:/Yuki")
BOOK_TITLES = re.compile(r"《([^《》]{2,60})》")
FLK_BATCHES = ("flk_20261110", "flk_laws_20261110")
GZK_FILE = "gzk_20261110/gzk_bm.jsonl"
INPUTS = {
    "alias_input": ("projects/w29/w29_alias_table_20261111_v3.json", None),
    "supersession_input": ("projects/w29/w29_supersession_candidates_20261111_v3.json", None),
    "legal_basis_input": ("projects/w29/w29_legal_basis_additions_20261111.json", None),
    "version_input": ("tmp/w28_currency_fixable.json", "_w28_currency_fixable.py"),
    "upstream_gap": ("tmp/w28_gap_report.json", "_w28_coverage_check.py"),
    "upstream_legal_delta": ("tmp/w29_legal_delta.json", "_w29_legal_delta.py"),
    "upstream_title_scope": ("tmp/w28_coverage_eligible.json", "_w28_coverage_eligible.py"),
}
PREDECESSOR = {
    "城市规划法": ("城乡规划法第七十条列明前法废止，属于两部法规", "https://www.mee.gov.cn/ywgz/fgbz/fl/201906/t20190605_705768.shtml"),
    "婚姻登记管理条例": ("婚姻登记条例第二十二条列明前条例废止，属于两部法规", "https://xzfg.moj.gov.cn/front/law/detail?LawID=1758"),
    "机电产品国际招标投标实施办法": ("商务部令2014年第1号第一百一十八条列明2004年原办法废止",
                                       "https://www.mofcom.gov.cn/zcfb/blgg/art/2014/art_3964ca9a083f4a75952869f1f59d068c.html"),
    "关于中华人民共和国行政诉讼法若干问题的解释": (
        "缺少执行或适用字样，无法区分两部不同的司法解释",
        "https://www.court.gov.cn/zixun/xiangqing/80542.html",
    ),
}
LEGAL_BASIS = {
    "民法典": ("2021-01-01", "第一千二百六十条", "https://www.court.gov.cn/zixun/xiangqing/233181.html"),
    "学位法": ("2025-01-01", "第四十五条", "https://www.moe.gov.cn/jyb_sjzl/sjzl_zcfg/zcfg_jyfl/202404/t20240426_1127804.html"),
    "生态环境法典": ("2026-08-15", "第一千二百四十二条", "https://www.forestry.gov.cn/lyj/1/zchz/20260313/663158.html"),
    "治安管理处罚法": ("2006-03-01", "原第一百一十九条", "https://www.audit.gov.cn/n7/n34/n58/c109658/content.html"),
}
LEGAL_BASIS.update({
    "最高人民法院关于适用中华人民共和国行政诉讼法的解释": (
        "2018-02-08", "第一百六十三条",
        "https://flk.npc.gov.cn/law-search/download/pc?bbbs=2c90e5ba65c68cf70167f29d0e604ec4&format=docx"),
    "国有土地上房屋征收与补偿条例": (
        "2011-01-21", "第三十五条",
        "https://flk.npc.gov.cn/law-search/download/pc?bbbs=ff8080816f3cbb3c016f40fa642a0f58&format=docx"),
})
ADDED_BASIS_KEYS = frozenset({
    "最高人民法院关于适用中华人民共和国行政诉讼法的解释", "国有土地上房屋征收与补偿条例",
})


def validate_basis_additions(payload):
    """Admit only the two explicitly supplied public repeal provisions."""
    rows = payload["legal_basis_additions"]
    if payload["as_of"] != AS_OF or set(rows) != ADDED_BASIS_KEYS:
        raise ValueError("废止依据补充的时点或两个许可键不符")
    for key, value in rows.items():
        if (key != family_key(key) or tuple(value) != LEGAL_BASIS[key]
                or not dated(value[0]) or not value[1] or not value[2].startswith("https://")):
            raise ValueError("废止依据的日期、条款或 URL 与许可值不符：" + key)


def source(path, generator=None):
    path = Path(path).resolve()
    label = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.as_posix()
    return {"path": label, "sha256": digest(path), **({"generator": generator} if generator else {})}


def title_counters(cases):
    book, explicit = Counter(), Counter()
    for _, row in jsonl(cases):
        text = row["text"]
        book.update(family_key(name) for name in BOOK_TITLES.findall(text))
        explicit.update(family_key(match["title"]) for match in CITATION.finditer(text))
    return book, explicit


def processed_catalog(laws):
    present, eligible = set(), set()
    count = 0
    for _, row in jsonl(laws):
        count += 1
        names = {ref["law_title"] for ref in row["law_ref"]}
        if row.get("law_metadata", {}).get("law_name"):
            names.add(row["law_metadata"]["law_name"])
        present.update(names)
        if eligible_law(row, AS_OF)[0]:
            eligible.update(names)
    return present, eligible, count


def dated(value):
    try:
        return date.fromisoformat(value).isoformat() == value and value <= AS_OF
    except (ValueError, TypeError):
        return False


def raw_catalog(root):
    present, eligible, versions, inputs = set(), set(), defaultdict(list), {}
    for batch in FLK_BATCHES:
        manifest_path = root / batch / "manifest.json"
        manifest = json_file(manifest_path)
        inputs[batch] = source(manifest_path, "Yuki FLK 采集器")
        for row in manifest["titles"]:
            title = row["title"]
            present.add(title)
            versions[family_key(title)].append({
                "title": title, "batch": batch, **{key: row[key] for key in ("bbbs", "gbrq", "sxrq", "sxx")},
            })
            if row["sxx"] == 3 and dated(row["gbrq"]) and dated(row["sxrq"]):
                eligible.add(title)
    gzk = root / GZK_FILE
    inputs["gzk"] = source(gzk, "D:/Yuki/scripts/_w28_gzk_collector.py")
    for _, row in jsonl(gzk):
        title = row["law_title"]
        present.add(title)
        if row["status"] == "现行有效" and all(dated(row.get(key)) for key in ("publish_date", "effective_date", "version_date")):
            eligible.add(title)
    return present, eligible, versions, inputs


def build_rules(inputs, books, formal, formal_eligible, available, raw_eligible, versions):
    rules = {"alias": [], "supersession": [], "version": []}
    aliases = inputs["alias_input"]
    rejected = [{**row, "kind": "alias", "source": "alias_input"} for row in aliases["rejected"]]
    raw_eligible_keys = {family_key(title) for title in raw_eligible}
    formal_keys = {family_key(title) for title in formal}
    formal_eligible_keys = {family_key(title) for title in formal_eligible}
    available_keys = {title_key(title) for title in available}
    for index, row in enumerate(aliases["aliases"]):
        alias, canonical = row["alias"], row["canonical"]
        key, target = title_key(alias), family_key(canonical)
        proof = {"source": "alias_input", "row": index, "method": row["rule"], "generated_by": row["from"]}
        rule = {"citation": alias, "canonical": canonical, "evidence": proof,
                "observed_refs": books[family_key(alias)], "source_reported_refs": row["references"],
                "refs_recovered": books[family_key(alias)] if target in formal_eligible_keys else 0,
                "potential_refs": books[family_key(alias)] if target in raw_eligible_keys | formal_eligible_keys else 0}
        reason = None
        if key in PREDECESSOR:
            reason, proof["url"] = PREDECESSOR[key]
        elif noise_reason(alias) or noise_reason(canonical):
            reason = "非条文文书"
        elif key in available_keys or key == title_key(canonical):
            reason = "引用标题已是独立文书或已可直接定位"
        elif title_key(canonical) not in available_keys:
            reason = "采集清单和正式语料均无目标全称"
        if reason:
            rejected.append({**rule, "kind": "alias", "rejected_reason": reason, "refs_recovered": 0})
        else:
            rules["alias"].append(rule)
    for index, row in enumerate(inputs["supersession_input"]["rows"]):
        old, new = row["old_keyword"], row["new_law"]
        effective, provision, url = LEGAL_BASIS[family_key(new)]
        proof = {"source": "supersession_input", "row": index, "effective_date": effective,
                 "url": url, "provision": provision, "reason": "新法施行时废止前法。仅供标题线索，条号须另核。"}
        observed = books[family_key(old)]
        target_eligible = family_key(new) in formal_eligible_keys
        recovered = observed if family_key(old) not in formal_eligible_keys and target_eligible else 0
        rule = {"citation": old, "canonical": new, "observed_refs": observed, "refs_recovered": recovered,
                "source_reported_refs": row["matched_refs"], "target_eligible_at_build": target_eligible,
                "evidence": proof}
        if not observed or not target_eligible or not dated(effective) or noise_reason(old):
            reasons = [reason for condition, reason in (
                (not observed, "没有精确标题引用"),
                (not target_eligible, "新法不在选定 eligible 语料"),
                (not dated(effective), "公开施行日期晚于 as_of"),
                (noise_reason(old), "非条文文书"),
            ) if condition]
            rejected.append({**rule, "kind": "supersession", "rejected_reason": "；".join(reasons)})
        else:
            rules["supersession"].append(rule)
    for index, row in enumerate(inputs["version_input"]["rows"]):
        canonical = row["baseline_names"][0]
        key = family_key(canonical)
        candidates = sorted(versions[key], key=lambda item: (item["gbrq"] or "", item["sxrq"] or "", item["bbbs"]),
                            reverse=True)
        current = next((item for item in candidates
                        if item["sxx"] == 3 and dated(item["gbrq"]) and dated(item["sxrq"])), None)
        rule = {"citation": row["norm_title"], "canonical": canonical,
                "observed_refs": books[key], "refs_recovered": 0,
                "potential_refs": books[key] if current and key not in formal_eligible_keys else 0,
                "evidence": {"source": "version_input", "row": index, "in_selected_corpus": key in formal_keys,
                             "eligible_in_selected_corpus": key in formal_eligible_keys, "candidates": candidates,
                             "raw_current_candidate": current, "status_policy": "仅 sxx=3，公布及施行日均不晚于 as_of"}}
        if not any(family_key(item["citation"]) == key for item in rules["version"]):
            rules["version"].append(rule)
    return rules, rejected


def coverage(books, present_names, eligible_names, cmap):
    present = {family_key(title) for title in present_names}
    eligible = {family_key(title) for title in eligible_names}
    gaps = {kind: Counter() for kind in ("noise", "version", "supersession", "truly_missing")}
    aliases = Counter()
    for key, count in books.items():
        if key in eligible:
            continue
        result = resolve_reference(key, None, cmap, present, eligible)
        if result["rule_applied"] == "alias" and result["unresolved"] is None:
            aliases[key] += count
            continue
        reason = result["unresolved"]
        gaps[reason if reason in gaps else "truly_missing"][key] += count
    total = sum(books.values())
    present_count = sum(books[key] for key in present)
    eligible_count = sum(books[key] for key in eligible)

    def counts(counter):
        return {"references": counter.total(), "titles": len(counter),
                "top_20": [{"title": title, "references": count} for title, count in
                           sorted(counter.items(), key=lambda pair: (-pair[1], pair[0]))[:20]]}

    assert eligible_count + aliases.total() + sum(group.total() for group in gaps.values()) == total
    return {"total_references": total, "distinct_reference_titles": len(books),
            "corpus_titles_present": len(present), "corpus_titles_eligible": len(eligible),
            "refs_covered_present": present_count, "refs_covered_eligible": eligible_count,
            "coverage_by_presence": present_count / total, "coverage_by_eligibility": eligible_count / total,
            "alias_recovery": counts(aliases), "gaps_after_alias": {kind: counts(group) for kind, group in gaps.items()}}


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_CITATION_MAP.parent)
    parser.add_argument("--inputs", type=Path, default=YUKI)
    parser.add_argument("--laws", type=Path, default=ROOT / "data/processed/laws.jsonl",
                        help="只读选定语料；可指向隔离候选，不覆盖正式语料")
    parser.add_argument("--raw-root", type=Path, default=ROOT / "data/raw/regulations",
                        help="已固定的原料检查点")
    args = parser.parse_args(argv)
    laws, cases = args.laws.resolve(), ROOT / "data/processed/cases.jsonl"
    inputs = {key: json_file(args.inputs / path) for key, (path, _) in INPUTS.items()}
    validate_basis_additions(inputs["legal_basis_input"])
    sources = {key: source(args.inputs / path, (args.inputs / "scripts" / script).as_posix() if script else None)
               for key, (path, script) in INPUTS.items()}
    formal, eligible, count = processed_catalog(laws)
    raw, raw_eligible, versions, raw_sources = raw_catalog(args.raw_root)
    books, explicit = title_counters(cases)
    sources.update({"laws": source(laws), "cases": source(cases), "generator": source(__file__), **raw_sources})
    corpus_scope = {"kind": "formal" if laws == (ROOT / "data/processed/laws.jsonl").resolve() else "candidate_only",
                    "laws": sources["laws"], "activated": False}
    meta = {"version": VERSION, "as_of": AS_OF, "input_revision": "20261111-v3", "corpus_scope": corpus_scope,
            "generated_at": datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"), "sources": sources}
    rules, rejected = build_rules(inputs, books, formal, eligible, formal | raw, raw_eligible, versions)
    payload = {**meta, "rules": rules, "rejected": rejected}
    cmap = CitationMap(payload)
    report = {**meta, **coverage(books, formal, eligible, cmap), "selected_corpus_records": count,
              "formal_records": count if corpus_scope["kind"] == "formal" else None,
              "formal_plus_raw_preview": coverage(books, formal | raw, eligible | raw_eligible, cmap),
              "explicit_title_article": coverage(explicit, formal, eligible, cmap),
              "upstream_scope": inputs["upstream_title_scope"],
              "method": {"titles": BOOK_TITLES.pattern, "explicit": CITATION.pattern,
                         "gap_order": ["direct_eligible", "alias_recovery", "noise", "supersession", "version", "truly_missing"],
                         "limits": ["书名号全量口径包括非法规文书。显式条号口径另计。",
                                    "原料预览仅依据来源元数据，条文验证与实际入索引见任务 B。",
                                    "继受法只提供标题线索，条号不跨法折算。"]}}
    args.out_dir.mkdir(parents=True, exist_ok=False)
    atomic_json(args.out_dir / "citation_map.json", payload)
    atomic_json(args.out_dir / "coverage_report.json", report)


if __name__ == "__main__":
    main()
