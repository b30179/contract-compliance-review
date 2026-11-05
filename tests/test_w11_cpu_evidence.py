"""Check real Windows sampler and evidence arithmetic without an index or network."""
import os
import unittest

from scripts.w11_cpu_validation import experiment_checks, own_resources, summarize_samples
from src.agents.replay import compare_states


class CpuEvidenceTests(unittest.TestCase):
    @unittest.skipUnless(os.name == 'nt', 'Win32 process counters')
    def test_sampler_uses_this_pid_and_nonzero_memory_and_threads(self):
        row = own_resources()
        self.assertEqual(row['pid'], os.getpid())
        self.assertGreater(row['working_set_bytes'], 0)
        self.assertGreaterEqual(row['os_lifetime_peak_working_set_bytes'], row['working_set_bytes'])
        self.assertGreaterEqual(row['threads'], 1)

    def test_phase_peaks_do_not_discard_larger_prior_sample(self):
        rows = [dict(phase=p, seconds=i, working_set_bytes=w,
                     os_lifetime_peak_working_set_bytes=100, private_commit_bytes=w+1, threads=t)
                for i, (p, w, t) in enumerate([('a', 80, 9), ('a', 40, 3), ('b', 50, 4)])]
        result = summarize_samples(rows)
        self.assertEqual(result[0]['working_set_bytes_max'], 80)
        self.assertEqual(result[0]['threads_max'], 9)
        self.assertEqual(result[0]['samples'], 2)
        self.assertEqual(result[1]['working_set_bytes_max'], 50)

    def test_existing_comparator_reports_actual_semantic_change(self):
        rows = compare_states({'risk_score': 1, 'errors': []}, {'risk_score': 2, 'errors': ['failed']})
        differences = {r['key'] for r in rows if not r['equal']}
        self.assertEqual(differences, {'risk_score', 'errors'})

    def test_consistency_does_not_hide_total_rejection(self):
        result = dict(groups=[], runs=[], summary={'accepted': 0, 'identical_accepted': 0,
                      'accepted_with_state_errors': 0, 'accepted_with_llm_requests': 0},
                      stepwise_replay_identical=True, sampler_errors=[], resource_summary=[{}],
                      validation_snapshot={'source_unchanged': True, 'new_copy_removed': True})
        checks = experiment_checks(result)
        self.assertFalse(checks['all_isolated_requests_accepted'])
        self.assertFalse(checks['single_service_one_accepted_three_busy'])
