"""Atomic status publication under transient Windows reader locks; no index I/O."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.runtime import ROOT
from src.services.index_worker import _PUBLISH_RETRY_DELAYS, publish


class W5IndexPublicationTests(unittest.TestCase):
    def setUp(self):
        parent = ROOT / ".runtime/tests"
        parent.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix="w5-status-publish-", dir=parent)
        self.path = Path(self.temp.name) / "status.json"
        self.path.write_text('{"status":"old-valid"}', encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_transient_reader_lock_retries_and_atomically_publishes(self):
        original = Path.replace
        attempts = []

        def temporarily_locked(source, destination):
            attempts.append(source)
            self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["status"], "old-valid")
            if len(attempts) < 3:
                raise PermissionError("fixture transient reader lock")
            return original(source, destination)

        with patch.object(Path, "replace", temporarily_locked), patch("src.services.index_worker.time.sleep") as delay:
            publish(self.path, {"status": "ready", "indexed_count": 3})
        self.assertEqual(len(attempts), 3)
        self.assertEqual(delay.call_count, 2)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), {"status": "ready", "indexed_count": 3})
        self.assertFalse(self.path.with_suffix(".tmp").exists())

    def test_persistent_permission_failure_is_bounded_and_preserves_old_status(self):
        with patch.object(Path, "replace", side_effect=PermissionError("fixture persistent denial")) as replace, \
                patch("src.services.index_worker.time.sleep") as delay:
            with self.assertRaises(PermissionError):
                publish(self.path, {"status": "ready"})
        self.assertEqual(replace.call_count, len(_PUBLISH_RETRY_DELAYS) + 1)
        self.assertEqual(delay.call_count, len(_PUBLISH_RETRY_DELAYS))
        self.assertLessEqual(sum(_PUBLISH_RETRY_DELAYS), 1)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), {"status": "old-valid"})
        self.assertEqual(json.loads(self.path.with_suffix(".tmp").read_text(encoding="utf-8")), {"status": "ready"})

    def test_other_filesystem_errors_are_not_retried_or_swallowed(self):
        with patch.object(Path, "replace", side_effect=OSError("fixture storage failure")) as replace, \
                patch("src.services.index_worker.time.sleep") as delay:
            with self.assertRaises(OSError):
                publish(self.path, {"status": "ready"})
        self.assertEqual(replace.call_count, 1)
        delay.assert_not_called()
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), {"status": "old-valid"})


if __name__ == "__main__":
    unittest.main()
