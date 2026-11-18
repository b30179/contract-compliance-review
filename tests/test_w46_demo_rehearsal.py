import pytest

from scripts.w46_demo_rehearsal import SCENES, assert_offline, local_url


def test_eight_ordered_scenes_and_guarded_loopback_origin():
    assert [item[0] for item in SCENES] == [
        "upload", "layers", "trace", "agents", "direction", "ocr", "library", "evidence",
    ]
    assert sum(item[2] for item in SCENES) == 20
    origin = "http://127.0.0.1:7410"
    assert local_url(origin + "/api/health", origin)
    assert local_url("file:///C:/temp/report.html", origin)
    assert not local_url("http://127.0.0.1:3306", origin)
    assert not local_url("https://public.example/report", origin)
    assert not local_url("wss://public.example/queue", origin)


def test_offline_receipt_requires_actual_false_and_zero_external_requests():
    assert_offline({"navigator_online": False, "external_requests": 0})
    with pytest.raises(ValueError):
        assert_offline({"navigator_online": True, "external_requests": 0})
    with pytest.raises(ValueError):
        assert_offline({"navigator_online": False, "external_requests": 1})
