"""W13-C 脱敏工具的单元测试：正则命中 + PDF 刷黑块 + 清单不含敏感原文。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.w13_desensitize import find_sensitive, redact_pdf, redact_image  # noqa: E402

ID_CARD = "110101199003078515"
PHONE = "13812345678"
EMAIL = "clerk.buyer@example.com"
CARD = "6222021234567890123"


def build_pdf(lines):
    """手工拼一个带文字层的最小 PDF（无第三方依赖）。"""
    content = "BT /F1 12 Tf 72 700 Td 16 TL\n"
    for line in lines:
        content += "(%s) Tj T*\n" % line
    content += "ET"
    bodies = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        "<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content),
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, body in enumerate(bodies, start=1):
        offsets.append(len(out))
        out += ("%d 0 obj\n%s\nendobj\n" % (index, body)).encode("latin-1")
    xref = len(out)
    out += ("xref\n0 %d\n" % (len(bodies) + 1)).encode("ascii")
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += ("%010d 00000 n \n" % offset).encode("ascii")
    out += ("trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
            % (len(bodies) + 1, xref)).encode("ascii")
    return bytes(out)


class SensitivePatternTest(unittest.TestCase):
    def test_ascii_pii_is_found(self):
        text = "ID %s phone %s mail %s card %s" % (ID_CARD, PHONE, EMAIL, CARD)
        kinds = {kind for _, _, kind in find_sensitive(text)}
        self.assertIn("id_card", kinds)
        self.assertIn("phone", kinds)
        self.assertIn("email", kinds)
        self.assertIn("bank_card", kinds)

    def test_chinese_labels_are_found(self):
        text = "投保人：张三\n保单号：ABC12345678\n地址：广东省深圳市福田区某路 12 号\n"
        kinds = {kind for _, _, kind in find_sensitive(text)}
        self.assertIn("person_name", kinds)
        self.assertIn("policy_no", kinds)
        self.assertIn("address", kinds)

    def test_plain_contract_text_is_not_flagged(self):
        text = "本保险合同由投保人与保险人订立，保险人按约定承担赔偿责任，"
        text += "保险期间为一年，等待期三十日，保险金额以保单载明为准。"
        self.assertEqual(find_sensitive(text), [])

    def test_spans_do_not_overlap(self):
        text = "投保人：张三，联系电话 13812345678，证件号 110101199003078515"
        spans = find_sensitive(text)
        for index in range(1, len(spans)):
            self.assertLessEqual(spans[index - 1][1], spans[index][0])


class RedactPdfTest(unittest.TestCase):
    def test_pdf_redaction_writes_pages_and_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "policy.pdf"
            source.write_bytes(build_pdf([
                "Insured: John Doe",
                "ID %s" % ID_CARD,
                "phone %s" % PHONE,
                "mail %s" % EMAIL,
            ]))
            out_dir = root / "out"
            manifest = redact_pdf(source, out_dir, dpi=100)
            self.assertEqual(manifest["hit_total"], 3)
            self.assertIn("id_card", manifest["kinds"])
            self.assertIn("phone", manifest["kinds"])
            self.assertIn("email", manifest["kinds"])
            self.assertTrue((out_dir / "policy_p001.png").exists())
            self.assertEqual(manifest["pages"][0]["page"], 1)
            # 清单里不能出现脱敏前的敏感原文
            raw = json.dumps(manifest, ensure_ascii=False)
            for secret in (ID_CARD, PHONE, EMAIL):
                self.assertNotIn(secret, raw)
            # 命中位置必须落在页面范围内
            for hit in manifest["hits"]:
                self.assertGreaterEqual(hit["box"][0], 0)
                self.assertLess(hit["box"][2], 612)

    def test_image_input_is_marked_for_manual_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "scan.png"
            from PIL import Image
            Image.new("RGB", (40, 40), (255, 255, 255)).save(source)
            manifest = redact_image(source, root / "out")
            self.assertTrue(manifest["needs_manual_redaction"])
            self.assertEqual(manifest["hit_total"], 0)


if __name__ == "__main__":
    unittest.main()
