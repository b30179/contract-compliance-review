"""Resolve explicit citations separately from lexical law retrieval."""
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CITATION_MAP = ROOT / "docs/reports/evidence/W29/citation_map_20261110/citation_map.json"
VERSION = "w29-20261110-v1"
NUMBER = r"[〇零一二三四五六七八九十百千万两0-9０-９]+"
ARTICLE = re.compile(rf"第({NUMBER})条(?:之({NUMBER}))?")
BOOK = r"《(?P<title>(?:[^《》\r\n]|《[^《》\r\n]+》){1,160})》"
CITATION = re.compile(rf"{BOOK}[^\S\r\n]*(?P<number>{ARTICLE.pattern})")
_VERSION_SUFFIX = re.compile(r"\(\s*\d{4}\s*年?\s*(?:修正|修订|修改|修订稿)?\s*\)$")
_NOISE_LABELS = frozenset({
    "处罚决定", "会议纪要", "征收决定", "撤销决定", "协议", "合同", "通知", "决定",
    "判决书", "裁定书", "复议决定", "最高人民法院公报", "公报", "证据", "申请书", "证明",
})
_NOISE_END = re.compile(r"(?:处罚决定书|复议决定书|裁定书|判决书|会议纪要|征收决定|"
                        r"撤销决定|使用证|权属证|许可证|营业执照|补偿协议|合同书|申请书)$")


def title_key(title):
    """Normalize typography without dropping identity-bearing words or version labels."""
    key = unicodedata.normalize("NFKC", title)
    return re.sub(r"[《》〈〉<>\s]", "", key).removeprefix("中华人民共和国")


def family_key(title):
    """Title-level availability only. Never substitute an article across versions."""
    return _VERSION_SUFFIX.sub("", title_key(title))


def noise_reason(title):
    key = title_key(title)
    if key in _NOISE_LABELS or _NOISE_END.search(key):
        return "非条文文书或泛称"
    return None


class CitationMap:
    def __init__(self, payload):
        if payload["version"] != VERSION or set(payload["rules"]) != {"alias", "supersession", "version"}:
            raise ValueError("citation_map 版本或规则结构不符")
        self.as_of = date.fromisoformat(payload["as_of"]).isoformat()
        if not payload["sources"] or not payload["generated_at"]:
            raise ValueError("citation_map 缺少生成来源")
        self.rules = {}
        for kind, rows in payload["rules"].items():
            table = {}
            for row in rows:
                key = family_key(row["citation"]) if kind == "version" else title_key(row["citation"])
                if (not key or key in table or noise_reason(row["citation"]) or noise_reason(row["canonical"])
                        or not row["canonical"] or not isinstance(row["refs_recovered"], int)
                        or row["refs_recovered"] < 0 or not row["evidence"]):
                    raise ValueError(f"citation_map {kind} 规则缺来源、含噪声或重复：{row['citation']}")
                if kind == "supersession":
                    proof = row["evidence"]
                    if (row["observed_refs"] <= 0 or not proof["url"].startswith("https://")
                            or not proof["provision"] or date.fromisoformat(proof["effective_date"]).isoformat() > self.as_of):
                        raise ValueError(f"citation_map 继受法条件不齐：{row['citation']}")
                table[key] = row
            self.rules[kind] = table

    def article_aliases(self, legacy):
        """Layer verified same-document rules over the frozen W28 identity table."""
        effective = dict(legacy)
        for row in self.rules["alias"].values():
            alias, canonical = (unicodedata.normalize("NFKC", row[key]).strip() for key in ("citation", "canonical"))
            target = legacy.get(canonical, canonical)
            if effective.setdefault(alias, target) != target:
                raise ValueError(f"citation_map 与 W28 法律实体冲突：{alias}")
        return effective


def load_citation_map(path=DEFAULT_CITATION_MAP):
    raw = Path(path).read_bytes()
    payload = json.loads(raw)
    return CitationMap(payload), {"version": payload["version"], "as_of": payload["as_of"],
                                  "sha256": sha256(raw).hexdigest()}


def resolve_reference(title, number, citation_map, present_titles, eligible_titles):
    """Resolve a reference using actual title sets normalized with family_key.

    A successor is a title-level suggestion. The old article number is kept for
    tracing the input and must never count as an article in the successor.
    """
    key = title_key(title)
    family = family_key(title)
    result = {"canonical_law": None, "article_number": number, "rule_applied": None,
              "evidence": None, "unresolved": None}
    reason = noise_reason(title)
    if reason:
        return {**result, "evidence": {"reason": reason}, "unresolved": "noise"}
    successor = citation_map.rules["supersession"].get(key)
    if successor and family not in eligible_titles and family_key(successor["canonical"]) in eligible_titles:
        return {**result, "canonical_law": successor["canonical"], "rule_applied": "supersession",
                "evidence": successor["evidence"], "unresolved": "supersession"}
    alias = citation_map.rules["alias"].get(key)
    if alias and family not in present_titles:
        target = family_key(alias["canonical"])
        return {**result, "canonical_law": alias["canonical"], "rule_applied": "alias",
                "evidence": alias["evidence"],
                "unresolved": None if target in eligible_titles else "alias"}
    version = citation_map.rules["version"].get(family)
    if version and (family not in eligible_titles or family != key):
        return {**result, "canonical_law": version["canonical"], "rule_applied": "version",
                "evidence": version["evidence"], "unresolved": "version"}
    if family in present_titles:
        return {**result, "canonical_law": title, "rule_applied": "direct",
                "unresolved": None if family in eligible_titles else "version"}
    return {**result, "unresolved": "truly_missing"}


def parse_citation(text, citation_map, *, present_titles, eligible_titles):
    """Resolve the first explicit title and article in a single citation text."""
    match = CITATION.search(text)
    if match:
        return resolve_reference(match["title"], match["number"], citation_map, present_titles, eligible_titles)
    return {"canonical_law": None, "article_number": None, "rule_applied": None,
            "evidence": {"reason": "缺少明确的书名号标题与条号"}, "unresolved": "truly_missing"}
