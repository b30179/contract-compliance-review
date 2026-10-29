"""Real cold miniature index and mounted HTTP boundaries; no paid requests."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import time
import unittest

from src.runtime import ROOT, configure_runtime
configure_runtime()

from fastapi.testclient import TestClient
from src.api.app import create_app
from src.rag.index import eligible_law
from src.services.review import ReviewService, _today


class AppIntegrationTests(unittest.TestCase):
    def test_cold_real_index_review_and_fresh_service_read(self):
        parent = ROOT / ".runtime/tests"
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="w3-app-", dir=parent) as folder:
            root = Path(folder)
            laws = root / "data/processed/laws.jsonl"
            laws.parent.mkdir(parents=True)
            selected = []
            with (ROOT / "data/processed/laws.jsonl").open(encoding="utf-8") as stream:
                for line in stream:
                    record = json.loads(line)
                    if eligible_law(record, _today())[0]:
                        selected.append(line)
                    if len(selected) == 3:
                        break
            self.assertEqual(len(selected), 3)
            laws.write_text("".join(selected), encoding="utf-8")
            service = ReviewService(root=root)
            self.assertEqual(service.readiness()["status"], "preparing")
            with TestClient(create_app(service, with_ui=False)) as client:
                deadline = time.monotonic() + 120
                while client.get("/api/health").json()["status"] == "preparing" and time.monotonic() < deadline:
                    time.sleep(0.05)
                state = client.get("/api/health").json()
                self.assertEqual(state["status"], "ready", state)
                self.assertEqual(state["indexed_count"], 3)
                path = ROOT / "data/raw/chinese_contracts/beijing-market-contracts/texts/t20221017_2837494.txt"
                response = client.post("/api/review", files={"file": (path.name, path.read_bytes())}, data={"mode": "rule_based"})
                self.assertEqual(response.status_code, 200, response.text)
                result = response.json()
                self.assertEqual(result["status"], "success")
                self.assertGreater(len(result["rule_result"]["clauses"]), 0)
                self.assertEqual(result["llm_result"]["attempted_calls"], 0)
                identifier = result["review_id"]
                self.assertEqual(client.get("/api/review/" + identifier).json(), result)
                self.assertEqual(client.get("/api/review/" + identifier + "/report").content.decode("utf-8"), result["report_markdown"])
                self.assertEqual(ReviewService(root=root).get(identifier), result)

    def test_chunked_multipart_request_over_limit_is_413(self):
        app = create_app(with_ui=False, prepare=False)
        boundary = "w3-boundary"
        prefix = ('--' + boundary + '\r\nContent-Disposition: form-data; name="file"; filename="large.txt"\r\nContent-Type: text/plain\r\n\r\n').encode()
        def chunks():
            yield prefix
            for _ in range(7):
                yield b"x" * 1024 * 1024
            yield ('\r\n--' + boundary + '--\r\n').encode()
        with TestClient(app) as client:
            response = client.post("/api/review", content=chunks(), headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
            self.assertEqual(response.status_code, 413, response.text)


if __name__ == "__main__":
    unittest.main()
