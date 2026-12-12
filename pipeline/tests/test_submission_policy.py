import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mechascent.experiment import Experiment, feedback, select_best
from mechascent.files import write
from mechascent.submission_policy import POLICY, apply, can_continue
from test_package import config


def rejected():
    raw = dict(status='REJECTED_INPUT', score=None, issues={
        'issues': [{'reason': 'Final receiver list differs from inventory',
                    'omitted': ['native_motor_thread']}],
        'physical_trace': {'retained_in_raw_worker': True},
    })
    report = dict(status='REJECTED_INPUT', score=None, feasible=None, criteria=[],
                  coverage={'criterion_decisions_complete': False}, release={},
                  elapsed_seconds=1, paid_calls=0)
    return apply(report, raw)


class SubmissionPolicyTests(unittest.TestCase):
    def test_rejection_has_zero_and_exact_reasons_without_invented_measurements(self):
        raw = dict(status='REJECTED_INPUT', score=None,
                   issues={'issues': [{'reason': 'bad final list', 'missing': []}],
                           'physical_trace': {'original': True}})
        report = dict(status='REJECTED_INPUT', score=None, feasible=None,
                      coverage={'unresolved_criteria': ['HC-05']}, criteria=[])
        before = copy.deepcopy((raw, report))
        result = apply(report, raw)
        self.assertEqual((raw, report), before)
        self.assertEqual(result['score'], 0)
        self.assertIs(result['feasible'], False)
        self.assertEqual(result['status'], 'REJECTED_INPUT')
        self.assertEqual(result['criteria'], [])
        self.assertEqual(result['coverage'], report['coverage'])
        self.assertEqual(result['submission_rejection']['issues'], raw['issues']['issues'])
        self.assertEqual(result['scoring_policy']['id'], POLICY)
        self.assertTrue(can_continue(result))

    def test_preflight_issue_list_is_preserved(self):
        raw = dict(status='REJECTED_INPUT', issues=['assembly.step is missing'])
        result = apply(dict(status='REJECTED_INPUT'), raw)
        self.assertEqual(result['submission_rejection']['issues'], raw['issues'])

    def test_system_errors_never_become_zero_or_continue(self):
        for status in ('EVALUATOR_ERROR', 'EVALUATOR_INCOMPLETE', 'CAPABILITY_ERROR',
                       'RUNTIME_HALT', 'INTEGRITY_HALT', 'ERROR', 'TIMEOUT'):
            with self.subTest(status=status):
                report = dict(status=status, score=None)
                self.assertIs(apply(report, report), report)
                self.assertFalse(can_continue(report))
        self.assertFalse(can_continue(dict(status='REJECTED_INPUT', score=0)))

    def test_inconsistent_or_unexplained_rejection_halts(self):
        for raw in ({'status': 'EVALUATOR_ERROR'},
                    {'status': 'REJECTED_INPUT', 'issues': []},
                    {'status': 'REJECTED_INPUT', 'issues': [None]}):
            with self.assertRaises(ValueError):
                apply(dict(status='REJECTED_INPUT'), raw)

    def test_complete_result_is_unchanged(self):
        report = dict(status='COMPLETE', score=0, feasible=False)
        self.assertIs(apply(report, report), report)
        self.assertTrue(can_continue(report))

    def test_feedback_contains_rejection_and_policy_reason(self):
        report = rejected()
        result = feedback(report)
        self.assertEqual(result['submission_rejection'], report['submission_rejection'])
        self.assertEqual(result['scoring_policy'], report['scoring_policy'])
        result['submission_rejection']['issues'].clear()
        self.assertTrue(report['submission_rejection']['issues'])

    def test_valid_design_wins_zero_tie_and_positive_best_survives_rejection(self):
        bad = dict(rejected(), design='D0')
        valid_zero = dict(design='D1', status='COMPLETE', score=0)
        good = dict(design='D2', status='COMPLETE', score=30)
        self.assertEqual(select_best([bad]), 'D0')
        self.assertEqual(select_best([bad, valid_zero]), 'D1')
        self.assertEqual(select_best([good, bad]), 'D2')

    def test_six_iteration_chain_receives_rejection_and_continues_within_count(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            e = Experiment(config(), {}, root/'run', root/'ledger.sqlite', {})
            seen = []
            def stage(name, role, prior):
                folder, inp, _ = e.inputs(name, role, prior=prior)
                seen.append((name, len(prior), e.state['best_design']))
                if name == 'D1':
                    previous = json.loads((inp/'previous/D0/evaluation.json').read_text())
                    self.assertEqual(previous['score'], 0)
                    self.assertEqual(previous['status'], 'REJECTED_INPUT')
                    self.assertEqual(previous['submission_rejection']['issues'][0]['omitted'],
                                     ['native_motor_thread'])
                design = folder/'design';design.mkdir();(design/'new.txt').write_text(name)
                return design, {'status': 'SUBMITTED'}
            def evaluate(source, output, *args):
                result = rejected()
                if output.name == 'D2':
                    result.update(status='COMPLETE', score=12, feasible=False)
                    result.pop('scoring_policy');result.pop('submission_rejection')
                write(output/'result.json', result)
                return result
            with patch.object(e, 'stage', side_effect=stage), patch(
                    'mechascent.experiment.evaluate_via_runtime', side_effect=evaluate):
                e.run()
            self.assertEqual(e.state['status'], 'COMPLETE')
            self.assertEqual(len(seen), 6)
            self.assertEqual(seen[1], ('D1', 1, 'D0'))
            self.assertEqual(e.state['best_design'], 'D2')
            self.assertEqual([x['score'] for x in e.state['records']], [0, 0, 12, 0, 0, 0])
            self.assertEqual([x['status'] for x in e.state['records']].count('REJECTED_INPUT'), 5)
            self.assertEqual(json.loads((root/'run/freeze.json').read_text())['submission_failure_policy'], POLICY)

    def test_rejected_iteration_does_not_hide_later_evaluator_failure(self):
        with tempfile.TemporaryDirectory() as d:
            e = Experiment(config(), {}, Path(d)/'run', Path(d)/'ledger.sqlite', {})
            with patch.object(e, 'stage', return_value=(Path(d), {'status': 'SUBMITTED'})) as stage, patch(
                    'mechascent.experiment.evaluate_via_runtime', side_effect=[rejected(),
                    dict(status='EVALUATOR_ERROR', score=None, feasible=None, elapsed_seconds=1)]):
                e.run()
            self.assertEqual(stage.call_count, 2)
            self.assertEqual(e.state['status'], 'STOPPED_EVALUATOR_EVALUATOR_ERROR')
            self.assertEqual(e.state['records'][0]['score'], 0)
            self.assertIsNone(e.state['records'][1]['score'])


if __name__ == '__main__':
    unittest.main()
