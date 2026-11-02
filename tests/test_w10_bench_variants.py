"""W10 A: variant definitions and positive heading gates; no native OCR."""
import hashlib,io,unittest
from unittest.mock import patch
from PIL import Image,ImageDraw
from scripts.w9_degraded_bench import FIELDS,VARIANTS,make_variant,protocol_checks,verdicts

def png_sha(image):
    stream=io.BytesIO();image.save(stream,format='PNG')
    return hashlib.sha256(stream.getvalue()).hexdigest()

class VariantProtocolTests(unittest.TestCase):
    def setUp(self):
        self.image=Image.new('RGB',(360,220),'white')
        draw=ImageDraw.Draw(self.image)
        for y in range(20,180,24):draw.text((20,y),'Contract 100 payment 200',fill='black')

    def test_grayscale_stays_single_channel_and_png_is_distinct(self):
        clean,_=make_variant(self.image,'clean200');gray,note=make_variant(self.image,'gray')
        self.assertEqual(gray.mode,'L');self.assertNotEqual(png_sha(clean),png_sha(gray))
        self.assertEqual(gray.convert('RGB').tobytes(),clean.tobytes())
        self.assertIn('PIL.Image.Image.convert',note['processing_functions'])

    def test_estimated_control_records_actual_estimate_not_a_fixed_inverse(self):
        audit={'applied':True,'angle':-2.6,'reason':'estimated','sharpness':.5,'text_ratio':.1}
        with patch('src.data_loader.ocr_deskew.preprocess_for_structure_ocr',
                   side_effect=lambda value:(value,audit)):
            _,note=make_variant(self.image,'rot2_dsk')
        self.assertEqual(note['injected_angle_degrees'],2.7)
        self.assertEqual(note['estimated_angle_degrees'],-2.6)
        self.assertNotIn('known_inverse_degrees',note)

    def test_known_and_estimated_controls_have_different_inputs_and_png(self):
        known,n1=make_variant(self.image,'rot2_dskx')
        estimated,n2=make_variant(self.image,'rot2_dsk')
        self.assertEqual(n1['injected_angle_degrees'],2)
        self.assertEqual(n2['injected_angle_degrees'],2.7)
        self.assertNotEqual(png_sha(known),png_sha(estimated))

    def test_every_variant_records_real_processing_function_names(self):
        for name in VARIANTS:
            with self.subTest(variant=name):
                _,note=make_variant(self.image,name)
                self.assertEqual(note['processing_function'],'make_variant')
                self.assertTrue(note['processing_functions'])

    def test_full_protocol_rejects_reused_images_and_wrong_grayscale_mode(self):
        rows=[{'variant':n,'image_sha256':'same','image_mode':'RGB'} for n in VARIANTS]
        result=protocol_checks(rows,VARIANTS)
        self.assertFalse(result['full14_at_least13_unique'])
        self.assertFalse(result['rotation_controls_distinct'])
        self.assertFalse(result['gray_single_channel'])

    def test_positive_heading_flag_controls_presence_gate(self):
        row={'status':'success','conclusion_status':'success','conclusion_count':1,
             'table_count':2,'structure_lost':False,'sig_field_duplicates':{f:2 for f in FIELDS},
             'heading_present':True,'seconds':1,'variant':'clean200','cer':1}
        self.assertTrue(verdicts(row)['heading_present_raw'])
        row['heading_present']=False
        self.assertFalse(verdicts(row)['heading_present_raw'])
