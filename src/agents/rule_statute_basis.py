"""Read rule-associated statute clues without evaluating rules or retrieval."""
from __future__ import annotations

from copy import deepcopy
from datetime import date
import json
from pathlib import Path


MAP_PATH = Path(__file__).resolve().parents[2] / "docs/reports/evidence/W36/rule_basis_map.json"
_STATUTE_FIELDS = (
    "law_title", "article_number", "law_ref_raw", "article_head",
    "in_corpus", "corpus_key", "basis_kind", "note",
)


def _statute(value) -> dict | None:
    if not isinstance(value, dict) or any(key not in value for key in _STATUTE_FIELDS):
        return None
    for key in ("law_title", "article_number", "law_ref_raw", "article_head", "basis_kind", "note"):
        if not isinstance(value[key], str) or not value[key].strip():
            return None
    if type(value["in_corpus"]) is not bool:
        return None
    key = value["corpus_key"]
    if value["in_corpus"]:
        if (not isinstance(key, list) or len(key) != 2 or not isinstance(key[0], str) or not key[0]
                or not isinstance(key[1], list) or len(key[1]) != 2
                or any(type(number) is not int for number in key[1])
                or key[1][0] < 1 or key[1][1] < 0):
            return None
    elif key is not None:
        return None
    return {field: deepcopy(value[field]) for field in _STATUTE_FIELDS}


def _load_map() -> dict:
    try:
        value = json.loads(MAP_PATH.read_text(encoding="utf-8"))
        if (not isinstance(value, dict) or type(value.get("version")) is not int or value["version"] != 1
                or not isinstance(value.get("as_of"), str) or not isinstance(value.get("entries"), list)):
            return {}
        date.fromisoformat(value["as_of"])
    except (OSError, ValueError, UnicodeError):
        return {}
    entries = {}
    for entry in value["entries"]:
        if (not isinstance(entry, dict) or not isinstance(entry.get("rule_id"), str)
                or not isinstance(entry.get("statutes"), list)):
            continue
        rule_id = entry["rule_id"]
        statutes = [item for raw in entry["statutes"] if (item := _statute(raw)) is not None]
        if rule_id and statutes and rule_id not in entries:
            entries[rule_id] = {"rule_id": rule_id, "statutes": statutes}
    return {"version": value["version"], "as_of": value["as_of"], "entries": entries}


def _rule_ids(values) -> list[str]:
    if isinstance(values, str):
        values = [values]
    if not isinstance(values, (list, tuple, set, frozenset)):
        return []
    return list(dict.fromkeys(value for value in values if isinstance(value, str) and value))


def _entries(mapping: dict, rule_ids) -> list[dict]:
    known = mapping.get("entries", {})
    return [deepcopy(known[rule_id]) for rule_id in _rule_ids(rule_ids) if rule_id in known]


def statute_basis_for_rules(rule_ids) -> list[dict]:
    """Return rule_id/statutes groups, in requested rule order, without duplicates."""
    return _entries(_load_map(), rule_ids)


def attach_statute_basis(finding: dict) -> dict:
    """Return the field value, never finding itself; keep an existing field verbatim."""
    if not isinstance(finding, dict):
        return {}
    if "statute_basis" in finding:
        return finding["statute_basis"]
    matched = finding.get("matched_rules")
    records = matched if isinstance(matched, list) else []
    rule_ids = [row.get("rule_id") or row.get("id") for row in records if isinstance(row, dict)]
    if not _rule_ids(rule_ids):
        return {}
    mapping = _load_map()
    entries = _entries(mapping, rule_ids)
    if not entries:
        return {}
    return {"version": mapping["version"], "as_of": mapping["as_of"], "entries": entries}
