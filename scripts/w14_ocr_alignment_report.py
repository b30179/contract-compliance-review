"""Recompute text alignment on the frozen visual-transcription reference pages."""
from __future__ import annotations

import argparse
from array import array
import ast
from collections import Counter
import json
from pathlib import Path
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
METRICS = ROOT / "docs/reports/evidence/W12/W12_F_realscan_20261105/cer_metrics.json"
HYPOTHESES = Path("D:/Yuki/logs/w12_scan/hypotheses_29.json")
REFERENCES = Path("D:/Yuki/scripts/_w12_realscan_cer.py")
BUCKETS = ("digits", "punctuation_symbols", "chinese", "latin_other")
VARIANT_PAIRS = {frozenset(pair) for pair in ("里裡", "为爲", "为為", "万萬", "台臺", "后後", "条條", "号號", "与與")}


def reference_items(path: Path) -> dict:
    """Extract literal reference strings from AST; never execute the local script."""
    if not path.is_file():
        return {}
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    constants = {}
    pages = None
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and isinstance(node.value, ast.Constant):
                constants[target.id] = node.value.value
            if isinstance(target, ast.Name) and target.id == "PAGES":
                pages = node.value
    if not isinstance(pages, ast.List):
        return {}
    result = {}
    for entry in pages.elts:
        if not isinstance(entry, ast.Dict):
            raise ValueError("参考清单不是字面量字典。")
        item = {key.value: constants[value.id] if isinstance(value, ast.Name) else ast.literal_eval(value)
                for key, value in zip(entry.keys, entry.values)}
        result[item["page"]] = {"reference": item["reference"], "cut_marker": item.get("cut_marker")}
    return result


def align(reference: str, hypothesis: str) -> tuple[int, list[tuple]]:
    """Levenshtein; ties prefer substitution, then deletion, then insertion."""
    rows = [array("I", range(len(hypothesis) + 1))]
    for i, left in enumerate(reference, 1):
        row = array("I", [i])
        previous = rows[-1]
        for j, right in enumerate(hypothesis, 1):
            row.append(min(previous[j] + 1, row[-1] + 1, previous[j - 1] + (left != right)))
        rows.append(row)
    i, j = len(reference), len(hypothesis)
    edits = []
    while i or j:
        if i and j and reference[i - 1] == hypothesis[j - 1] and rows[i][j] == rows[i - 1][j - 1]:
            i, j = i - 1, j - 1
        elif i and j and rows[i][j] == rows[i - 1][j - 1] + 1:
            edits.append((i - 1, j - 1, "substitution", reference[i - 1], hypothesis[j - 1]))
            i, j = i - 1, j - 1
        elif i and rows[i][j] == rows[i - 1][j] + 1:
            edits.append((i - 1, j, "deletion", reference[i - 1], ""))
            i -= 1
        else:
            edits.append((i, j - 1, "insertion", "", hypothesis[j - 1]))
            j -= 1
    return rows[-1][-1], list(reversed(edits))


def bucket(left, right):
    chars = left + right
    if any(char.isdigit() for char in chars):
        return "digits"
    if any(unicodedata.category(char)[0] in "PS" for char in chars):
        return "punctuation_symbols"
    if any("\u3400" <= char <= "\u9fff" or "\uf900" <= char <= "\ufaff" for char in chars):
        return "chinese"
    return "latin_other"


def _separator(text, index, character):
    return (0 <= index < len(text) and text[index] == character and 0 < index < len(text) - 1
            and text[index - 1].isdigit() and text[index + 1].isdigit())


def _thousands(text, index):
    return (0 <= index < len(text) and text[index] == ","
            and re.search(r"(?<!\d)\d{1,3}$", text[:index]) is not None
            and re.match(r"\d{3}(?:\D|$)", text[index + 1:]) is not None)


def align_pair(reference, hypothesis):
    reference = re.sub(r"\s+", "", reference)
    hypothesis = re.sub(r"\s+", "", hypothesis)
    count, edits = align(reference, hypothesis)
    alnum = lambda value: re.sub(r"[^\u4e00-\u9fff0-9A-Za-z]", "", value)
    a, b = alnum(reference), alnum(hypothesis)
    alnum_count, _ = align(a, b)
    types = Counter(dict.fromkeys(BUCKETS, 0))
    operations = Counter()
    decimal = thousands = variants = 0
    for i, j, operation, left, right in edits:
        types[bucket(left, right)] += 1
        operations[operation] += 1
        decimal += int(_separator(reference, i, ".") or _separator(hypothesis, j, "."))
        if left == "," or right == ",":
            thousands += int(_thousands(reference, i) or _thousands(hypothesis, j))
        variants += int(bool(left and right) and (
            frozenset((left, right)) in VARIANT_PAIRS or
            unicodedata.normalize("NFKC", left) == unicodedata.normalize("NFKC", right)))
    return {"reference_chars": len(reference), "hypothesis_chars": len(hypothesis),
            "char_diff_count": count, "alnum_char_diff_count": alnum_count,
            "cer": round(100 * count / len(reference), 4) if reference else None,
            "alnum_cer": round(100 * alnum_count / len(a), 4) if a else None,
            "difference_types": dict(types), "operations": dict(operations),
            "decimal_point_edits": decimal, "thousands_separator_candidates": thousands,
            "variant_form_candidates": variants, "handwriting_edits": None,
            "numeric_geometric_shift": None}


def load_alignment(metrics_path=METRICS, hypotheses_path=HYPOTHESES, references_path=REFERENCES):
    archived = json.loads(metrics_path.read_text(encoding="utf-8"))
    hypotheses = json.loads(hypotheses_path.read_text(encoding="utf-8")) if hypotheses_path.is_file() else []
    by_page = {row["page"]: row for row in hypotheses}
    references = reference_items(references_path)
    result = []
    for source in archived["pages"]:
        page = source["page"]
        row = {"page": page, "source": re.sub(r"_p\d+\.png$", ".pdf", page),
               "page_number": int(re.search(r"_p(\d+)\.png$", page)[1]),
               "archived_cer": source["cer"], "archived_alnum_cer": source["alnum_cer"],
               "needs_manual_check": True, "human_checked": False}
        reference, original = references.get(page), by_page.get(page)
        if reference is None or original is None:
            row.update(status="UNAVAILABLE", reason="缺少本机 OCR 全文或视觉转写字面量，未重新计算。",
                       cer=None, alnum_cer=None, char_diff_count=None, difference_types=None)
        else:
            hypothesis = original["text"]
            marker = reference["cut_marker"]
            cut = hypothesis.find(marker) if marker else -1
            if cut >= 0:
                hypothesis = hypothesis[:cut]
            row.update(align_pair(reference["reference"], hypothesis))
            matches = (row["cer"] == source["cer"] and row["alnum_cer"] == source["alnum_cer"]
                       and row["reference_chars"] == source["reference_chars"]
                       and row["hypothesis_chars"] == source["hypothesis_chars"])
            row.update(status="MATCH" if matches else "MISMATCH", _reference=reference["reference"],
                       _hypothesis=hypothesis, _raw_hypothesis=original["text"],
                       _edits=align(re.sub(r"\s+", "", reference["reference"]), re.sub(r"\s+", "", hypothesis))[1])
        result.append(row)
    return archived, hypotheses, result


def public_row(row):
    return {key: value for key, value in row.items() if not key.startswith("_")}


def summarize(rows):
    computed = [row for row in rows if row["status"] in {"MATCH", "MISMATCH"}]
    buckets = Counter(dict.fromkeys(BUCKETS, 0))
    for row in computed:
        buckets.update(row["difference_types"])
    return {"reference_pages": len(rows), "computed_pages": len(computed),
            "matched_archive_pages": sum(row["status"] == "MATCH" for row in rows),
            "manual_checked_pages": 0, "char_diff_count": sum(row["char_diff_count"] for row in computed),
            "difference_types": dict(buckets),
            "decimal_point_edits": sum(row["decimal_point_edits"] for row in computed),
            "thousands_separator_candidates": sum(row["thousands_separator_candidates"] for row in computed),
            "variant_form_candidates": sum(row["variant_form_candidates"] for row in computed),
            "handwriting_edits": None, "numeric_geometric_shift": None,
            "macro_cer": round(sum(row["cer"] for row in computed) / len(computed), 4) if computed else None,
            "macro_alnum_cer": round(sum(row["alnum_cer"] for row in computed) / len(computed), 4) if computed else None}


def render_report(rows):
    summary = summarize(rows)
    lines = ["# W14 OCR 对齐报告", "", "口径：参考文本是视觉模型转写，不是人工金标准；人工标注页数目前为 0。",
             "沿用 W12 对印刷体正文的裁剪规则；手写签名、手写日期、印章和空白填写栏不计入参考。整页文字不写入本报告。", "",
             "| 页文件 | CER % | alnum CER % | 编辑数 | 数字 | 标点/符号 | 中文 | 其他 | 归档核对 |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    for row in rows:
        types = row.get("difference_types") or {}
        values = [row["page"], row.get("cer"), row.get("alnum_cer"), row.get("char_diff_count"),
                  *(types.get(key) for key in BUCKETS), row["status"]]
        lines.append("| " + " | ".join("—" if value is None else str(value) for value in values) + " |")
    lines += ["", "汇总（各类别互斥，总和等于最短编辑次数）：", "", "```json",
              json.dumps(summary, ensure_ascii=False, indent=2), "```", "",
              "原始 CER 仅去空白，alnum CER 仅保留中英文数字；均为 Levenshtein 距离除参考字符数，单位为百分数。",
              "分桶按一个确定的最短编辑对齐，同成本依次优先替换、删除、插入；跨类别替换优先数字、再标点符号、再中文。",
              "小数点按数字间的点差异计；千分位仅计匹配三位分组的逗号候选。繁体/异体仅计明确字对或 NFKC 兼容字形候选，并非完整字形鉴别。",
              "字符对齐不能确认图像中的数字几何错位，numeric_geometric_shift 为 null。参考排除了手写区域，handwriting_edits 为 null，未将未评估写为 0。",
              "本报告只描述公开披露合同扫描件上的 OCR 文本差异；其差异分桶不代替人工核对。", ""]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metrics", type=Path, default=METRICS)
    parser.add_argument("--hypotheses", type=Path, default=HYPOTHESES)
    parser.add_argument("--references", type=Path, default=REFERENCES)
    parser.add_argument("--output", type=Path, default=ROOT / "docs/reports/W14_OCR对齐报告_20261107.md")
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("输出已存在，请换新标签。")
    _, _, rows = load_alignment(args.metrics, args.hypotheses, args.references)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(render_report(rows))
    summary = summarize(rows)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["matched_archive_pages"] == summary["reference_pages"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
