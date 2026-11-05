"""Independent metric arithmetic and controlled-edit reconstruction, not UI output fixtures."""
import copy,unittest
from scripts.w11_eval_version_diff import score
from scripts.w11_make_version_pairs import make_case
class VersionEvaluationTests(unittest.TestCase):
    def test_false_positive_and_false_negative_are_not_hidden_by_unchanged_lines(self):
        gold=[{'change':'modified','left_start':1,'left_end':2,'right_start':1,'right_end':2}]
        pred=[{'change':'modified','left_start':2,'left_end':3,'right_start':2,'right_end':3}]
        m=score(gold,pred,10,10)
        self.assertEqual((m['tp'],m['fp'],m['fn'],m['tn']),(0,2,2,16));self.assertEqual(m['recall'],0)
    def test_adjacent_edits_can_have_perfect_line_coverage_but_not_event_boundaries(self):
        gold=[{'change':'added','left_start':1,'left_end':1,'right_start':i,'right_end':i+1} for i in (1,2)]
        pred=[{'change':'added','left_start':1,'left_end':1,'right_start':1,'right_end':3}]
        m=score(gold,pred,2,4)
        self.assertEqual((m['tp'],m['fp'],m['fn']),(2,0,0));self.assertEqual(m['strict_event_tp'],0)
    def test_controlled_insertion_does_not_silently_rewrite_original(self):
        original='甲\n乙\n';c=make_case(original,'a','clause_add',[{'start':2,'end':2,'replacement':'新增\n','change':'added'}])
        self.assertEqual(c['left_text'],original);self.assertEqual(c['right_text'],'甲\n新增\n乙\n');self.assertEqual(c['oracle'][0]['right_start'],1)
    def test_line_split_gold_covers_both_new_lines(self):
        c=make_case('甲乙\n丙\n','a','formatting',[{'start':1,'end':1,'replacement':'\n','change':'modified'}])
        self.assertEqual((c['oracle'][0]['right_start'],c['oracle'][0]['right_end']),(0,2))
    def test_empty_difference_is_not_a_division_error(self):
        m=score([],[],2,2);self.assertEqual((m['precision'],m['recall'],m['false_positive_rate']),(1,1,0))
    def test_outside_page_locations_are_rejected(self):
        with self.assertRaises(ValueError):score([{'change':'added','left_start':0,'left_end':0,'right_start':99,'right_end':100}],[],2,2)
