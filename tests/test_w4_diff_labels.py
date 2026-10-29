"""Render real diff entries without services, databases, law indexes or browsers."""
from __future__ import annotations

import copy
from html.parser import HTMLParser
import unittest

from src.ui.workspace import render_diff
from src.version_diff.service import compare_texts


class RenderedDiff(HTMLParser):
    def __init__(self, markup):
        super().__init__(convert_charrefs=True)
        self.elements = []
        self.capture = None
        self.feed(markup)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in {"h3", "pre"}:
            self.capture = {"tag": tag, "classes": dict(attrs).get("class", "").split(), "text": ""}

    def handle_data(self, data):
        if self.capture is not None:
            self.capture["text"] += data

    def handle_endtag(self, tag):
        if self.capture is not None and self.capture["tag"] == tag:
            self.elements.append(self.capture)
            self.capture = None

    def texts(self, tag, css=None):
        return [row["text"] for row in self.elements
                if row["tag"] == tag and (css is None or css in row["classes"])]

    def clause_texts(self):
        return [row["text"] for row in self.elements if row["tag"] == "pre"
                and any(css.startswith("diff-") for css in row["classes"])]


class W4DiffLabelTests(unittest.TestCase):
    def test_added_and_unchanged_titles_keep_their_clause_pairs(self):
        cases = (
            ({"change": "added", "left_text": "", "right_text": "新增的原文 <甲&乙>"}, "新增", "diff-add"),
            ({"change": "unchanged", "left_text": "同一原文\r\n第二行", "right_text": "同一原文\r\n第二行"},
             "未变", "diff-unchanged"),
        )
        for entry, label, css in cases:
            with self.subTest(change=entry["change"]):
                rendered = RenderedDiff(render_diff({"clause_diff": [entry]}))
                self.assertEqual(rendered.texts("h3", css), [label])
                self.assertEqual(rendered.clause_texts(), [entry["left_text"], entry["right_text"]])
                self.assertNotIn("差异", rendered.texts("h3"))

    def test_removed_real_clause_renders_deleted_title(self):
        result = compare_texts("第一条 标的\n提供货物。\n第二条 保密\n保留保密原文。", "第一条 标的\n提供货物。")
        removed = next(row for row in result["clause_diff"] if row["change"] == "removed")
        rendered = RenderedDiff(render_diff(result))
        self.assertEqual(rendered.texts("h3", "diff-remove"), ["删除"])
        self.assertEqual(rendered.texts("pre", "diff-remove"), [removed["left_text"], ""])
        self.assertEqual(rendered.texts("pre", "document-scroll"), [result["unified_diff"]])

    def test_modified_real_clause_renders_modified_title(self):
        result = compare_texts("第一条 费用\n支付十元。\n第二条 交付\n交付货物。",
                               "第一条 费用\n支付二十元。\n第二条 交付\n交付货物。")
        changed = next(row for row in result["clause_diff"] if row["change"] == "modified")
        rendered = RenderedDiff(render_diff(result))
        self.assertEqual(rendered.texts("h3", "diff-change"), ["修改"])
        self.assertEqual(rendered.texts("pre", "diff-change"), [changed["left_text"], changed["right_text"]])
        self.assertEqual(rendered.texts("h3", "diff-unchanged"), ["未变"])

    def test_missing_empty_unknown_and_legacy_fields_have_safe_fallbacks(self):
        cases = (
            ({"kind": "removed"}, "删除"),
            ({"tag": "insert"}, "新增"),
            ({"operation": "replace"}, "修改"),
            ({}, "差异"),
            ({"change": ""}, "差异"),
            ({"change": None, "kind": "modified"}, "差异"),
            ({"change": "unsupported", "kind": "modified"}, "差异"),
            ({"change": "removed", "kind": "modified"}, "删除"),
            ({"change": "added", "tag": "remove"}, "新增"),
            ({"change": "modified", "operation": "delete"}, "修改"),
        )
        for fields, expected in cases:
            with self.subTest(fields=fields):
                entry = {**fields, "left_text": "旧正文", "right_text": "新正文"}
                rendered = RenderedDiff(render_diff({"clause_diff": [entry]}))
                self.assertEqual(rendered.texts("h3"), [expected])
                self.assertEqual(rendered.clause_texts(), ["旧正文", "新正文"])
        for old_value in ("equal", "unchanged"):
            with self.subTest(legacy_skipped=old_value):
                rendered = RenderedDiff(render_diff({"clause_diff": [
                    {"kind": old_value, "left_text": "旧路径未变", "right_text": "旧路径未变"}]}))
                self.assertEqual(rendered.texts("h3"), [])
                self.assertEqual(rendered.clause_texts(), [])

    def test_original_clause_line_output_and_input_object_remain_unchanged(self):
        left = "第一条 标的\r\n提供 <甲&乙>。\r\n第二条 费用\r\n支付十元。"
        right = "第一条 标的\r\n提供 <甲&乙>。\r\n第二条 费用\r\n支付二十元。"
        result = compare_texts(left, right)
        original = copy.deepcopy(result)
        markup = render_diff(result)
        rendered = RenderedDiff(markup)
        expected_pairs = [row[side] for row in result["clause_diff"] for side in ("left_text", "right_text")]
        self.assertEqual(rendered.clause_texts(), expected_pairs)
        self.assertEqual(rendered.texts("pre", "document-scroll"), [result["unified_diff"]])
        self.assertIn("逐行文本差异", rendered.texts("h3"))
        self.assertIn("条款对齐与真实风险变化", markup)
        self.assertIn("&lt;甲&amp;乙&gt;", markup)
        self.assertNotIn("<甲&乙>", markup)
        self.assertEqual("".join(row["left_text"] for row in result["line_diff"]), left)
        self.assertEqual("".join(row["right_text"] for row in result["line_diff"]), right)
        self.assertEqual(result, original)


if __name__ == "__main__":
    unittest.main()
