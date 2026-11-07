"""Public-source collector boundaries using local fixtures, without network."""
import json
from pathlib import Path
import tempfile
import unittest

from scripts import w12_contract_collector as collector


class CollectorExtensionTests(unittest.TestCase):
    def test_source_candidates_are_independent_copies_with_both_categories(self):
        rows = collector.public_candidates()
        self.assertEqual({row["category"] for row in rows}, {"insurance_terms", "government_procurement"})
        self.assertTrue(all(row["url"].startswith("https://") and row["method"] for row in rows))
        rows[0]["sha256"] = "fixture-only"
        self.assertNotIn("sha256", collector.public_candidates()[0])

    def test_existing_evidence_directory_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            marker = path / "original.json"
            marker.write_text("{}", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                collector.new_evidence_directory(path)
            self.assertEqual(marker.read_text(encoding="utf-8"), "{}")

    def test_seed_state_is_reused_without_mutating_original(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            seed, output = root / "seed.json", root / "new/state.json"
            seed.write_text(json.dumps({"known": {"old-digest": {"kind": "text"}}, "runs": []}), encoding="utf-8")
            before = seed.read_bytes()
            state = collector.load_state(seed)
            state["known"]["new-digest"] = {"kind": "text"}
            collector.save_state(state, output)
            self.assertEqual(seed.read_bytes(), before)
            self.assertEqual(set(collector.load_state(output)["known"]), {"old-digest", "new-digest"})

    def test_blank_pdf_is_not_an_image_scan(self):
        import fitz
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "blank.pdf"
            document = fitz.open()
            document.new_page()
            document.save(path)
            document.close()
            self.assertEqual(collector.pdf_profile(path), (1, 0))
            self.assertFalse(collector.has_image_pages(path))

    def test_actual_image_layer_and_text_layer_are_distinguished(self):
        import fitz
        from PIL import Image
        import io
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            pixels = io.BytesIO()
            Image.new("RGB", (30, 30), "white").save(pixels, format="PNG")
            document = fitz.open()
            page = document.new_page()
            page.insert_image(page.rect, stream=pixels.getvalue())
            image_path = root / "image.pdf"
            document.save(image_path)
            document.close()
            self.assertTrue(collector.has_image_pages(image_path))
            self.assertEqual(collector.pdf_profile(image_path), (1, 0))
            document = fitz.open()
            page = document.new_page()
            page.insert_textbox(page.rect, "synthetic fixture text " * 30)
            text_path = root / "text.pdf"
            document.save(text_path)
            document.close()
            self.assertGreaterEqual(collector.pdf_profile(text_path)[1], 50)
            self.assertFalse(collector.has_image_pages(text_path))


if __name__ == "__main__":
    unittest.main()
