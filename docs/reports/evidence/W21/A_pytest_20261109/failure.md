# W21 A 首跑诊断

首跑 1 failed, 976 passed, 261 subtests passed in 205.48s (0:03:25)。

既有 `tests/test_w3_llm.py::LLMTests::test_http_402_keeps_sanitized_message_without_key_bearer_or_url` 在检查离线夹具的本地账本时失败。失败行是 `E       KeyError: 'provider_error'`。

单跑通过后用同一代码全量复跑，见 [复跑日志](../A_retry_pytest_20261109/pytest.txt)。两次代码差异哈希相同。首跑原始 traceback 留在本机 `.runtime/w21_gate_20261109/A_pytest_20261109/pytest.txt`。
