"""W9 C：回填去重改成文本级判定。

原来的去重只看"与相交块的重叠"：必须 `intersection(b, box) > 0` 才会拿文字
去比对。噪声把版面切碎之后，原来的版面块和新的检测框不再相交，同一段文字
就被当成"漏检"又插一遍——签署区的营业执照号码、开户银行这些字段因此出现四次
（参考文字层里本来只有两次，出卖人和买受人各一次）。

C 件把判定改成"文本级 + 区域"：
- 同一段文字落在同一片区域里 ⇒ 认定是噪声切碎造成的重复，不再注入；
- 同一段文字落在不同区域 ⇒ 那是合同里本来就有的合法重复，必须保留；
- 插入位置在几何位置之外，再加一层语义锚点（与某块文字相近就插到那块后面）；
- 全文一致性检查：标题缺失或同一区域重复，写进 layout_audit 并给可见告警。

这些用例不依赖 OCR 模型，只用合成的版面块与检测框。
"""
from __future__ import annotations

import unittest
from types import SimpleNamespace

from src.data_loader.ocr_layout import (
    backfill_parts,
    page_extent,
    region_key,
    same_region,
    text_contained,
)


def block(text, box, label='text'):
    return SimpleNamespace(content=text, bbox=box, label=label)


def overall(items):
    return {'rec_texts': [i[0] for i in items], 'rec_scores': [i[2] for i in items],
            'rec_boxes': [i[1] for i in items]}


class W9BackfillDedupTests(unittest.TestCase):
    def recover(self, blocks, items):
        return backfill_parts(blocks, [b.content for b in blocks], overall(items))

    def test_noise_duplicate_in_same_region_is_not_injected_again(self):
        """噪声把版面切碎后，同区域的同一段文字只应保留一份。"""
        blocks = [block('合同正文', [0, 0, 1000, 40]),
                  block('营业执照号码：', [100, 1000, 400, 1040])]
        parts, audit, _ = self.recover(
            blocks, [('营业执照号码：', [110, 1055, 410, 1095], .95)])
        self.assertEqual(audit['decisions'][0]['reason'], 'duplicate_text_same_region')
        self.assertEqual(audit['accepted'], [])
        self.assertEqual(parts, ['合同正文', '营业执照号码：'])
        self.assertEqual(''.join(parts).count('营业执照号码：'), 1)

    def test_legal_repetition_in_two_columns_is_kept(self):
        """出卖人、买受人各写一次开户银行：两处都要保留。"""
        blocks = [block('合同正文', [0, 0, 1000, 40]),
                  block('开户银行：中国银行', [0, 1000, 300, 1040]),
                  block('开户银行：中国银行', [700, 1000, 1000, 1040])]
        parts, audit, _ = self.recover(
            blocks, [('开户银行：中国银行', [710, 1055, 1000, 1095], .95)])
        self.assertEqual(audit['decisions'][0]['reason'], 'duplicate_text_same_region')
        self.assertEqual(audit['accepted'], [])
        self.assertEqual(''.join(parts).count('开户银行：中国银行'), 2)

    def test_same_text_in_another_region_is_still_recovered(self):
        """文字相同但落在另一片区域时，仍然允许回填，不能一刀切按文本去重。"""
        blocks = [block('合同正文', [0, 0, 1000, 40]),
                  block('开户银行：中国银行', [0, 1000, 300, 1040]),
                  block('开户银行：中国银行', [700, 1000, 1000, 1040])]
        parts, audit, _ = self.recover(
            blocks, [('开户银行：中国银行', [0, 1500, 300, 1540], .95)])
        self.assertEqual(audit['decisions'][0]['reason'], 'accepted')
        self.assertEqual(len(audit['accepted']), 1)
        self.assertEqual(audit['accepted'][0]['source'], 'overall_ocr_det')
        self.assertEqual(audit['accepted'][0]['placement'], 'between_adjacent_blocks')
        self.assertEqual(''.join(parts).count('开户银行：中国银行'), 3)

    def test_buyer_clause_is_still_recovered_after_deskew(self):
        """纠偏之后，买受人违约责任：仍要能回填，且落在相邻块之间。"""
        blocks = [block('出卖人违约责任：', [0, 1000, 400, 1040]),
                  block('第十六条 争议解决', [0, 1200, 600, 1240])]
        parts, audit, _ = self.recover(
            blocks, [('买受人违约责任：', [0, 1100, 400, 1140], .99)])
        self.assertEqual(audit['decisions'][0]['reason'], 'accepted')
        self.assertEqual(audit['accepted'][0]['placement'], 'between_adjacent_blocks')
        self.assertEqual(parts, ['出卖人违约责任：', '买受人违约责任：', '第十六条 争议解决'])
        self.assertEqual(audit['consistency'], [])

    def test_missing_heading_is_reported_with_a_visible_warning(self):
        """标题缺失必须写进审计并给出可见告警，不许静默通过。"""
        blocks = [block('合同正文', [0, 0, 600, 40]),
                  block('第十六条 争议解决', [0, 60, 600, 100])]
        parts, audit, warnings = self.recover(
            blocks, [('第五条 付款方式', [10, 70, 200, 90], .9)])
        self.assertEqual(audit['decisions'][0]['reason'], 'covered_geometry')
        self.assertEqual(audit['consistency'][0]['type'], 'missing_heading')
        self.assertEqual(audit['consistency'][0]['text'], '第五条 付款方式')
        self.assertTrue(any('全文一致性检查发现1处标题不一致' in w for w in warnings), warnings)
        self.assertEqual(parts, ['合同正文', '第十六条 争议解决'])

    def test_recovered_text_uses_the_text_anchor_when_geometry_has_no_slot(self):
        """几何位置放不下时，用语义锚点把回填内容插到相近文字后面。"""
        blocks = [block('第一条 总则', [0, 0, 600, 40]),
                  block('第二条 交付', [0, 60, 600, 100])]
        parts, audit, _ = self.recover(
            blocks, [('第一条 补充说明', [0, 120, 600, 160], .95)])
        self.assertEqual(audit['decisions'][0]['reason'], 'accepted')
        self.assertEqual(audit['accepted'][0]['placement'], 'text_anchor_after_similar_block')
        self.assertEqual(parts, ['第一条 总则', '第一条 补充说明', '第二条 交付'])

    def test_text_anchor_does_not_drag_content_across_the_page(self):
        """表头字段「买受人：」不能把签署区的「买受人违约责任：」拽到页面顶部。"""
        blocks = [block('买受人：', [0, 0, 600, 40]),
                  block('第一条 标的物', [0, 300, 600, 340]),
                  block('第二条 质量要求', [0, 360, 600, 400]),
                  block('第三条 付款方式', [0, 420, 600, 460]),
                  block('第四条 违约责任', [0, 480, 600, 520])]
        parts, audit, _ = self.recover(
            blocks, [('买受人违约责任：', [0, 540, 600, 580], .95)])
        self.assertEqual(audit['decisions'][0]['reason'], 'accepted')
        self.assertEqual(audit['accepted'][0]['placement'], 'between_adjacent_blocks')
        self.assertEqual(parts[-1], '买受人违约责任：')
        self.assertEqual(audit['consistency'], [])

    def test_region_helpers_separate_columns_and_keep_nearby_boxes_together(self):
        extent = page_extent([[0, 0, 1000, 40], [100, 1000, 400, 1040], [110, 1055, 410, 1095]])
        self.assertTrue(same_region([110, 1055, 410, 1095], [100, 1000, 400, 1040], extent))
        self.assertFalse(same_region([710, 1055, 1000, 1095], [100, 1000, 400, 1040], extent))
        self.assertTrue(text_contained('营业执照号码：', '营业执照号码：'))
        self.assertFalse(text_contained('买受人违约责任：', '出卖人违约责任：'))
        left = region_key([100, 1000, 400, 1040], extent)
        right = region_key([700, 1000, 1000, 1040], extent)
        self.assertNotEqual(left[1], right[1])
