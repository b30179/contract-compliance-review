"""W9 B：表格阅读顺序按检测几何重建。

表格识别器只给 HTML，劣化图上这份 HTML 会失真（签署区可能变成"每行三格"，
也可能整块塌成"一行两格"），现有的列优先渲染因此被跳过，两个主体的字段
被逐行交错。B 件用检测几何重建顺序，目标是"列块优先 + 块内行优先"，
与参考文字层的读法一致。

这些用例不依赖 OCR 模型，只用合成的检测框与 HTML。
"""
from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace

from src.data_loader.ocr_table_order import (
    geometry_table_body,
    party_name,
    party_names_in,
    row_major_text,
)
from src.data_loader.ocr_worker import structure_result, table_body, table_rows

ROOT = Path(__file__).resolve().parents[1]

DEGRADED_HTML = (
    "<table>"
    "<tr><td>出卖人</td><td>买受人</td><td></td></tr>"
    "<tr><td>营业执照号码：</td><td>营业执照号码：</td><td>营业执照号码：</td></tr>"
    "<tr><td>住所：</td><td>住所：</td><td>住所：</td></tr>"
    "<tr><td>法定代表人：</td><td>委托代理人：</td><td>法定代表人：</td></tr>"
    "</table>"
)

CLEAN_HTML = (
    "<table>"
    "<tr><td>出卖人（章）</td><td>买受人（章）</td></tr>"
    "<tr><td>住所：甲地\n电话：甲号</td><td>住所：乙地\n电话：乙号</td></tr>"
    "</table>"
)

MERGED_HTML = (
    "<table>"
    "<tr><td>出卖人</td><td>买受人</td></tr>"
    "<tr><td>营业执照号码： 住所：</td><td>营业执照号码： 住所：</td></tr>"
    "</table>"
)

TABLE_BBOX = [0, 0, 600, 400]

DET_BOXES = [
    ("出卖人", [10, 10, 120, 40]),
    ("买受人", [330, 10, 440, 40]),
    ("营业执照号码：", [10, 60, 200, 90]),
    ("营业执照号码：", [330, 60, 520, 90]),
    ("住所：", [10, 110, 120, 140]),
    ("住所：", [330, 110, 440, 140]),
    ("法定代表人：", [10, 160, 180, 190]),
    ("委托代理人：", [330, 160, 500, 190]),
]


def make_overall(polys=False):
    texts = [text for text, _ in DET_BOXES]
    boxes = [box for _, box in DET_BOXES]
    if polys:
        shapes = [[(box[0], box[1]), (box[2], box[1]),
                   (box[2], box[3]), (box[0], box[3])] for box in boxes]
    else:
        shapes = boxes
    return {
        "rec_texts": texts,
        "rec_boxes": shapes,
        "rec_polys": shapes if polys else None,
        "rec_scores": [0.99 for _ in texts],
    }


class GeometryOrderTests(unittest.TestCase):
    def setUp(self):
        self.rows, self.cells = table_rows(DEGRADED_HTML)

    def test_geometry_orders_party_blocks_before_rows(self):
        text, audit = geometry_table_body(
            self.rows, self.cells, make_overall(), TABLE_BBOX)
        self.assertIsNotNone(text)
        self.assertTrue(audit["applied"])
        self.assertEqual(audit["stage"], "table_order")
        self.assertEqual(audit["parties"], ["出卖人", "买受人"])
        left, right = text.split("\n\n")
        self.assertIn("出卖人", left)
        self.assertNotIn("买受人", left)
        self.assertIn("买受人", right)
        self.assertLess(text.index("法定代表人："), text.index("委托代理人："))

    def test_row_major_would_interleave_the_two_parties(self):
        row_major = row_major_text(self.rows)
        self.assertIn("出卖人\t买受人", row_major)
        self.assertLess(row_major.index("法定代表人："), row_major.index("委托代理人："))
        text, _ = geometry_table_body(self.rows, self.cells, make_overall(), TABLE_BBOX)
        self.assertLess(text.index("法定代表人："), text.index("委托代理人："))

    def test_missing_geometry_falls_back(self):
        text, audit = geometry_table_body(self.rows, self.cells, None, TABLE_BBOX)
        self.assertIsNone(text)
        self.assertEqual(audit["reason"], "no_geometry")
        text, audit = geometry_table_body(self.rows, self.cells, make_overall(), None)
        self.assertIsNone(text)
        self.assertEqual(audit["reason"], "no_geometry")

    def test_too_few_detections_falls_back(self):
        overall = make_overall()
        overall["rec_texts"] = overall["rec_texts"][:2]
        overall["rec_boxes"] = overall["rec_boxes"][:2]
        overall["rec_polys"] = None
        text, audit = geometry_table_body(self.rows, self.cells, overall, TABLE_BBOX)
        self.assertIsNone(text)
        self.assertEqual(audit["reason"], "too_few_detections")

    def test_table_without_party_header_falls_back(self):
        html = "<table><tr><td>金额</td><td>数量</td><td>备注</td></tr></table>"
        rows, cells = table_rows(html)
        text, audit = geometry_table_body(rows, cells, make_overall(), TABLE_BBOX)
        self.assertIsNone(text)
        self.assertEqual(audit["reason"], "no_party_header")

    def test_polygon_detections_are_supported(self):
        text, audit = geometry_table_body(
            self.rows, self.cells, make_overall(polys=True), TABLE_BBOX)
        self.assertIsNotNone(text)
        self.assertTrue(audit["applied"])
        self.assertLess(text.index("出卖人"), text.index("买受人"))


class PartyNameTests(unittest.TestCase):
    def test_party_names_are_found_without_noise(self):
        self.assertEqual(party_names_in("出卖人（章）："), ["出卖人"])
        self.assertEqual(party_names_in("买受人（章）： 营业执照号码："), ["买受人"])
        self.assertEqual(party_name("甲方（章）"), "甲方")
        self.assertEqual(party_names_in("法定代表人：住所："), [])

    def test_unknown_text_has_no_party(self):
        self.assertEqual(party_name("金额：1000 元"), "")
        self.assertEqual(party_names_in(""), [])


class StructureResultTests(unittest.TestCase):
    def _page(self, html, bbox=TABLE_BBOX, overall=None):
        block = SimpleNamespace(label="table", content=html, bbox=bbox)
        return {"parsing_res_list": [block], "overall_ocr_res": overall}

    def test_degraded_table_uses_geometry_order(self):
        page = self._page(DEGRADED_HTML, overall=make_overall())
        result = structure_result([page])
        rows, cells = table_rows(DEGRADED_HTML)
        self.assertEqual(result["tables"], [
            {"html": DEGRADED_HTML, "rows": rows, "cells": cells, "verified": False}])
        text = result["text"]
        self.assertLess(text.index("法定代表人："), text.index("委托代理人："))
        self.assertLess(text.index("出卖人"), text.index("买受人"))
        entry = result["layout_audit"][0]
        self.assertIn("status", entry)
        self.assertEqual(len(entry["table_order"]), 1)
        self.assertTrue(entry["table_order"][0]["applied"])
        self.assertTrue(any("按检测几何重建" in item for item in result["warnings"]))

    def test_clean_signature_table_keeps_existing_order(self):
        page = self._page(CLEAN_HTML, overall=make_overall())
        result = structure_result([page])
        text = result["text"]
        self.assertLess(text.index("出卖人（章）"), text.index("买受人（章）"))
        # 检测框里没有"（章）"，几何正文覆盖不住 HTML 正文 ⇒ 保留原列优先渲染
        entry = result["layout_audit"][0]
        self.assertEqual(len(entry["table_order"]), 1)
        self.assertFalse(entry["table_order"][0]["applied"])
        self.assertEqual(entry["table_order"][0]["reason"], "body_not_covered")
        self.assertFalse(any("按检测几何重建" in item for item in result["warnings"]))

    def test_table_without_geometry_is_unchanged(self):
        page = self._page(DEGRADED_HTML, bbox=None, overall=None)
        result = structure_result([page])
        rows, _ = table_rows(DEGRADED_HTML)
        self.assertIn(row_major_text(rows), result["text"])
        self.assertNotIn("table_order", result["layout_audit"][0])

    def test_geometry_is_rejected_when_body_text_is_not_covered(self):
        overall = make_overall()
        keep = [index for index, (text, _) in enumerate(DET_BOXES)
                if text != "委托代理人："]
        overall["rec_texts"] = [overall["rec_texts"][index] for index in keep]
        overall["rec_boxes"] = [overall["rec_boxes"][index] for index in keep]
        overall["rec_polys"] = None
        page = self._page(DEGRADED_HTML, overall=overall)
        result = structure_result([page])
        rows, _ = table_rows(DEGRADED_HTML)
        self.assertIn(row_major_text(rows), result["text"])
        entry = result["layout_audit"][0]
        self.assertEqual(len(entry["table_order"]), 1)
        self.assertFalse(entry["table_order"][0]["applied"])
        self.assertEqual(entry["table_order"][0]["reason"], "body_not_covered")
        self.assertFalse(any("按检测几何重建" in item for item in result["warnings"]))

    def test_geometry_takes_precedence_over_pair_rendering(self):
        page = self._page(MERGED_HTML, overall=make_overall())
        result = structure_result([page])
        text = result["text"]
        self.assertIn("营业执照号码：\n住所：", text)
        self.assertNotIn("营业执照号码： 住所：", text)
        self.assertTrue(result["layout_audit"][0]["table_order"][0]["applied"])

    def test_pair_rendering_is_kept_when_no_detections_exist(self):
        page = self._page(MERGED_HTML, overall=None)
        result = structure_result([page])
        self.assertIn("营业执照号码： 住所：", result["text"])
        self.assertNotIn("table_order", result["layout_audit"][0])


class TableBodyContractTests(unittest.TestCase):
    def test_degraded_table_stays_row_major(self):
        rows, cells = table_rows(DEGRADED_HTML)
        self.assertEqual(table_body(rows, cells), row_major_text(rows))

    def test_clean_signature_table_keeps_pair_order(self):
        rows, cells = table_rows(CLEAN_HTML)
        body = table_body(rows, cells)
        self.assertNotIn("\t", body)
        self.assertLess(body.index("出卖人（章）"), body.index("买受人（章）"))

    def test_spans_are_not_flattened(self):
        html = ("<table>"
                "<tr><td colspan=\"2\">共用</td></tr>"
                "<tr><td rowspan=\"2\">甲</td><td>乙</td></tr>"
                "<tr><td>丙</td></tr>"
                "</table>")
        rows, cells = table_rows(html)
        spans = {(cell["row"], cell["text"]): (cell["rowspan"], cell["colspan"])
                 for cell in cells}
        self.assertEqual(spans[(0, "共用")], (1, 2))
        self.assertEqual(spans[(1, "甲")], (2, 1))


if __name__ == "__main__":
    unittest.main()
