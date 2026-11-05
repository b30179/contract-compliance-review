import unittest
from scripts.w12_demo import ui_line,uncited_numbers

class DemoEvidenceTests(unittest.TestCase):
    def test_ui_source_locator_rejects_an_invented_button(self):
        source='gr.Button("保存本人人工判定")\n'
        self.assertEqual(ui_line(source,'保存本人人工判定'),1)
        with self.assertRaises(ValueError):ui_line(source,'自动生成全部人工标签')

    def test_numbers_need_citations_in_both_metrics_and_ui_captions(self):
        self.assertEqual(uncited_numbers('预算15—30秒'),['15','30'])
        text='<span data-fact="a">15</span>—<span data-fact="b">30</span>秒\n'
        text+='<span data-ui="x">手动检查30／60／90天窗口</span>'
        self.assertEqual(uncited_numbers(text),[])
