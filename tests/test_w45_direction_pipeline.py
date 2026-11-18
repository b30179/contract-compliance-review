"""Check the explicit parties channel and the real local cache binding."""

from dataclasses import replace
import json

import pytest

from src.services.direction import (
    DirectionAnnotator,
    DirectionCache,
    DirectionConfig,
    DirectionError,
    Pair,
    cache_key,
    canonical,
    digest,
    request_body,
)


CLAUSE = "我们承担给付保险金的责任。"
PREFIX = "“我们”指财信吉祥人寿保险股份有限公司。\n"
CANDIDATE = {
    "record_id": "w45-binding-fixture",
    "law_title": "测试法",
    "article_number": "第一条",
    "text": "这是缓存协议的测试候选。",
    "candidate_only": True,
}
MODEL = "w45-synthetic-cache-fixture"


def _review(prefix=PREFIX, **fields):
    clause = {"text": CLAUSE, "start_offset": len(prefix), "end_offset": len(prefix) + len(CLAUSE)}
    return {"rule_result": {
        "text": prefix + CLAUSE,
        "clauses": [clause],
        "compliance_result": {"findings": [
            {**clause, "clause_index": 0, "candidates": [CANDIDATE]},
        ]},
        **fields,
    }}


def _pair(mapped=None, prefix=PREFIX):
    pair = Pair(0, CLAUSE, len(prefix), len(prefix) + len(CLAUSE), CANDIDATE)
    return pair if mapped is None else replace(pair, parties=mapped)


def _response():
    label = {"record_id": CANDIDATE["record_id"], "obligor": "保险人", "direction": "中性",
             "condition": "不确定", "evidence": CLAUSE}
    return {"model": MODEL, "choices": [
        {"finish_reason": "stop", "message": {"content": json.dumps(label, ensure_ascii=False)}},
    ]}


def _import(cache, pair, config):
    return cache.import_response(
        pair, config, _response(), origin="synthetic_test_fixture",
        request_sha256=digest(canonical(request_body(pair, config))),
    )


def test_explicit_parties_take_precedence_and_report_payload_source(tmp_path):
    parties = {"我们": "保险人", "您": "投保人"}
    config = DirectionConfig(model=MODEL, cache_root=tmp_path)
    annotator = DirectionAnnotator(config, testing=True)
    _import(annotator.cache, _pair(parties), config)

    payload = _review(parties=parties, parties_source="document")
    before = canonical(payload)
    result = annotator.annotate(payload)
    provenance = result["provenance"][0]
    assert provenance["status"] == "cached"
    assert provenance["parties_source"] == "payload"
    assert provenance["parties_keys"] == sorted(parties)
    assert result["items"][0]["obligor"] == "保险人"
    assert provenance["is_real_model_response"] is False
    assert canonical(payload) == before


def test_missing_explicit_parties_use_document_definitions(tmp_path):
    config = DirectionConfig(model=MODEL, cache_root=tmp_path)
    annotator = DirectionAnnotator(config, testing=True)
    _import(annotator.cache, _pair({"我们": "保险公司"}), config)
    provenance = annotator.annotate(_review())["provenance"][0]
    assert provenance["status"] == "cached"
    assert provenance["parties_source"] == "document"
    assert provenance["parties_keys"] == ["我们"]


def test_empty_explicit_parties_are_equivalent_to_omission(tmp_path):
    annotator = DirectionAnnotator(DirectionConfig(cache_root=tmp_path))
    assert canonical(annotator.annotate(_review(parties={}))) == canonical(annotator.annotate(_review()))


def test_no_available_definitions_are_reported_as_none(tmp_path):
    annotator = DirectionAnnotator(DirectionConfig(cache_root=tmp_path))
    result = annotator.annotate(_review(prefix="", parties="非字典输入"))
    provenance = result["provenance"][0]
    assert provenance["parties_source"] == "none"
    assert provenance["parties_keys"] == []
    assert provenance["fallback_count"] == 1


def test_request_body_adds_parties_only_when_nonempty():
    config = DirectionConfig()
    default = request_body(_pair(), config)
    assert canonical(default) == canonical(request_body(_pair({}), config))
    assert "parties" not in json.loads(default["messages"][1]["content"])
    parties = {"我们": "保险公司"}
    populated = json.loads(request_body(_pair(parties), config)["messages"][1]["content"])
    assert populated["parties"] == parties
    assert populated["clause"] == {"text": CLAUSE}


def test_cache_reimports_the_same_binding_and_rejects_changed_parties(tmp_path):
    config = DirectionConfig(model=MODEL, cache_root=tmp_path)
    cache = DirectionCache(tmp_path)
    pair = _pair({"我们": "保险人", "您": "投保人"})
    first = _import(cache, pair, config)
    original_bytes = first.read_bytes()
    original_annotation = cache.read(pair, config, testing=True)

    reordered = replace(pair, parties={"您": "投保人", "我们": "保险人"})
    assert _import(cache, reordered, config) == first
    assert cache.read(reordered, config, testing=True) == original_annotation
    assert first.read_bytes() == original_bytes

    changed = replace(pair, parties={"我们": "保险公司", "您": "投保人"})
    assert cache_key(changed, config) == cache_key(pair, config)
    with pytest.raises(DirectionError, match="cache_binding_mismatch"):
        cache.read(changed, config, testing=True)
