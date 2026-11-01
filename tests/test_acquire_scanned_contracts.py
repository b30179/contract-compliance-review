import unittest
from scripts.acquire_scanned_contracts import inspect_pdf,license_details


class ScannedSourceChecks(unittest.TestCase):
    def test_text_layer_pdf_is_rejected_even_when_it_has_an_image(self):
        import fitz
        doc=fitz.open();page=doc.new_page();page.insert_text((30,30),'not a scan')
        data=doc.tobytes();doc.close()
        with self.assertRaisesRegex(ValueError,'Text layer present'):inspect_pdf(data)

    def test_actual_image_only_pdf_is_checked_page_by_page(self):
        import fitz,io
        from PIL import Image
        buf=io.BytesIO();Image.new('RGB',(10,10),'white').save(buf,format='PNG')
        doc=fitz.open()
        for _ in range(2):
            page=doc.new_page();page.insert_image(page.rect,stream=buf.getvalue())
        data=doc.tobytes();doc.close();value=inspect_pdf(data)
        self.assertEqual(value['page_count'],2)
        self.assertTrue(all(r['text_characters']==0 and r['image_count'] for r in value['pages']))

    def test_download_requires_explicit_license_and_original_host(self):
        with self.assertRaisesRegex(ValueError,'No explicit'):license_details('<html>publicly accessible</html>')
        html='<span class="licensetpl_short">Public domain</span>mere mechanical scan or photocopy<div class="fullImageLink"><a href="https://upload.wikimedia.org/x.pdf">Original file</a></div>'
        self.assertEqual(license_details(html)['original_url'],'https://upload.wikimedia.org/x.pdf')
