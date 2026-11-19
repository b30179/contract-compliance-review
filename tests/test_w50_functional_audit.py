import os
from pathlib import Path

import pytest

from scripts.w50_functional_audit import classify_direction, clean_owned, fresh_config, growth, scope_codes, strict_loopback


def test_checks_exact_table_growth():
    before = {"contracts": 0, "reviews": 1, "review_findings": 2}
    after = {"contracts": 0, "reviews": 2, "review_findings": 4}
    assert growth(before, after, {"contracts": 0, "reviews": 1, "review_findings": 2})["reviews"] == 1
    with pytest.raises(AssertionError, match="SQL row delta"):
        growth(before, after, {"contracts": 1, "reviews": 1})


def test_direction_counts_real_bound_cache_only():
    result = classify_direction({
        "items": [{}, {}, {}],
        "provenance": [{"status": "cached", "is_real_model_response": True},
                       {"status": "cached", "is_real_model_response": False},
                       {"status": "fallback", "reason": "cache_binding_mismatch"}],
        "provider_response_calls": 0,
        "external_requests": 0,
    })
    assert result == {"candidate_pairs": 3, "matched_pairs": 1, "fallback_reasons": {"cache_binding_mismatch": 1},
                      "provider_response_calls": 0, "external_requests": 0}


def test_browser_allows_only_the_owned_origin_or_local_file():
    owned = "http://127.0.0.1:12456"
    assert strict_loopback(owned + "/ui/01-dashboard/", owned)
    assert strict_loopback("file:///D:/scratch/report.html", owned)
    for target in ("http://127.0.0.1:3306/", "http://127.0.0.1:12457/", "https://example.invalid/"):
        assert not strict_loopback(target, owned)


def test_fresh_config_uses_local_ports_and_rejects_primary():
    config = fresh_config(12456, 12457, "temporary-fixture", "fixture-value")
    assert config["CONTRACT_REVIEW_DB_NAME"] == "contract_review"
    assert config["CONTRACT_REVIEW_DB_HOST"] == "127.0.0.1"
    assert config["CONTRACT_REVIEW_DB_PORT"] == "12456"
    assert config["CONTRACT_REVIEW_LLM_ENABLED"] == config["CONTRACT_REVIEW_SMTP_ENABLED"] == "0"
    for pair in ((3306, 12457), (12456, 3306), (12456, 12456)):
        with pytest.raises(AssertionError, match="non-primary"):
            fresh_config(*pair, "temporary-fixture", "fixture-value")


def test_owner_access_and_peer_denials_are_separate():
    actual = {"owner": 200, "other_review": 404, "other_report": 404, "other_contract": 404}
    assert scope_codes(actual) == actual
    with pytest.raises(AssertionError, match="isolation HTTP statuses"):
        scope_codes({**actual, "other_report": 200})
    with pytest.raises(AssertionError, match="isolation HTTP statuses"):
        scope_codes({**actual, "owner": 404})


@pytest.mark.skipif(os.name != "nt", reason="W50 owned instance runs on Windows")
def test_cleanup_does_not_remove_a_sibling(tmp_path: Path):
    owned = tmp_path / "w50-audit-test"
    other = tmp_path / "other-directory"
    owned.mkdir()
    other.mkdir()
    (owned / "temporary.txt").write_text("temporary", encoding="utf-8")
    with pytest.raises(AssertionError, match="outside"):
        clean_owned(other, tmp_path)
    assert clean_owned(owned, tmp_path)
    assert not owned.exists()
    assert other.exists()
