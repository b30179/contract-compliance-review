"""Signature reading order invariants, independent of table recognition quality."""
from collections import Counter
from copy import deepcopy
import json,re,unittest
from types import SimpleNamespace
from pathlib import Path
from src.data_loader.ocr_worker import table_body,table_rows,structure_result

ROOT=Path(__file__).resolve().parents[1]


class W8SignatureOrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data=json.loads((ROOT/'docs/reports/evidence/W7/ocr_benchmark.json').read_text(encoding='utf-8'))
        cls.tables=next(row['tables'] for row in data['samples'] if row.get('table_count'))

    def test_signature_all_seller_fields_precede_buyer_without_character_edits(self):
        rows,cells=table_rows(self.tables[1]['html']);saved=deepcopy((rows,cells))
        value=table_body(rows,cells);flat=lambda t:re.sub(r'\s+','',t)
        self.assertNotIn('\t',value)
        self.assertIn('住所：\n法定代表人：',value)
        self.assertEqual(Counter(flat(value)),Counter(flat(''.join(''.join(r) for r in rows))))
        left,right=value.split('\n\n')
        self.assertIn('出卖人（章）',left);self.assertNotIn('买受人',left)
        self.assertIn('买受人（章）',right);self.assertNotIn('出卖人',right)
        for field in ('营业执照号码','开户银行','账号','税号','邮政编码'):
            self.assertEqual(value.count(field),2)
        self.assertEqual((rows,cells),saved)

    def test_amount_table_remains_exact_row_major_with_seventy_four_anchors(self):
        rows,cells=table_rows(self.tables[0]['html'])
        self.assertEqual(len(rows),11);self.assertEqual(len(cells),74)
        self.assertEqual(table_body(rows,cells),'\n'.join('\t'.join(row) for row in rows))

    def test_serialized_table_objects_remain_unchanged(self):
        blocks=[SimpleNamespace(label='table',content=t['html']) for t in self.tables]
        result=structure_result([{'parsing_res_list':blocks}])
        self.assertEqual(result['tables'],self.tables)

    def test_two_column_signature_is_supported(self):
        rows,cells=table_rows('<table><tr><td>甲方（章）</td><td>乙方（章）</td></tr><tr><td>住所：甲地\n电话：甲号</td><td>住所：乙地\n电话：乙号</td></tr></table>')
        result=table_body(rows,cells)
        self.assertLess(result.index('甲号'),result.index('乙方'))

    def test_party_comparison_without_signature_fields_stays_row_major(self):
        rows,cells=table_rows('<table><tr><td>甲方</td><td>乙方</td></tr><tr><td>金额100</td><td>金额200</td></tr></table>')
        self.assertEqual(table_body(rows,cells),'甲方\t乙方\n金额100\t金额200')

    def test_cell_crossing_party_boundary_is_not_reordered(self):
        rows,cells=table_rows('<table><tr><td>甲方</td><td>乙方</td></tr><tr><td colspan="2">住所 电话 双方共用</td></tr></table>')
        self.assertEqual(table_body(rows,cells),'甲方\t乙方\n住所 电话 双方共用')


if __name__=='__main__':unittest.main()
