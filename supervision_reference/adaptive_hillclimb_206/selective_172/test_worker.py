"""Inert selective-dispatch protocol tests; no CAD, provider, or paid replay."""
import copy
import unittest
from unittest.mock import Mock

from protocol import ProtocolError, digest
from worker import execute_selected, validate_reuse


def job(identity):
    return dict(id=identity, method='producer_' + identity, arguments={}, source_path='inert/' + identity)


def result(identity, label='old', verdict='YES'):
    return dict(id=identity, method='producer_' + identity, source_path='inert/' + identity,
                status='DECIDED', verdict=verdict, evidence={'inert_protocol': label})


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.compiled = {'jobs': [job(k) for k in ('a', 'b', 'c', 'd')]}
        self.previous = {k: result(k, verdict='NO' if k == 'b' else 'YES') for k in ('a', 'b', 'c', 'd')}
        self.executed = []
        self.seen = []
        self.checkpoints = []
        self.integrity = Mock()

    def execute(self, item, previous):
        self.executed.append(item['id'])
        self.seen.append(copy.deepcopy(previous))
        return result(item['id'], label='new')

    def checkpoint(self, rows, executed):
        self.checkpoints.append((copy.deepcopy(rows), list(executed)))

    def run_selected(self, selected=('a', 'c'), execute=None, order=None):
        return execute_selected(self.compiled, self.previous, list(selected), execute or self.execute,
                                order or (lambda c: c['jobs']), self.integrity, self.checkpoint)

    def test_only_selected_once_in_supplied_execution_order(self):
        rows, executed = self.run_selected(order=lambda c: list(reversed(c['jobs'])))
        self.assertEqual(executed, ['c', 'a'])
        self.assertEqual(self.executed, executed)
        self.assertEqual(self.integrity.call_count, 4)
        self.assertEqual([item[1] for item in self.checkpoints], [['c'], ['c', 'a']])
        self.assertEqual(rows['a']['evidence']['inert_protocol'], 'new')
        self.assertEqual(rows['c']['evidence']['inert_protocol'], 'new')

    def test_reused_success_and_design_failure_are_exact(self):
        original = copy.deepcopy(self.previous)
        rows, _ = self.run_selected()
        self.assertEqual(rows['b'], original['b'])
        self.assertEqual(rows['d'], original['d'])
        self.assertEqual(self.previous, original)
        rows['b']['evidence']['external_mutation'] = True
        self.assertEqual(self.previous, original)

    def test_all_selected_stale_rows_removed_before_first_dispatch(self):
        self.run_selected()
        self.assertEqual(set(self.seen[0]), {'b', 'd'})
        self.assertNotIn('c', self.seen[1])
        self.assertEqual(self.seen[1]['a']['evidence']['inert_protocol'], 'new')

    def test_partial_error_is_retained_and_next_selected_still_runs(self):
        def execute(item, rows):
            self.execute(item, rows)
            if item['id'] == 'a':
                return dict(result('a'), status='EVALUATOR_ERROR', verdict=None, error='TimeoutError')
            return result(item['id'], 'new')
        rows, executed = self.run_selected(execute=execute)
        self.assertEqual(executed, ['a', 'c'])
        self.assertEqual(rows['a']['status'], 'EVALUATOR_ERROR')
        self.assertEqual(rows['c']['status'], 'DECIDED')

    def test_protected_exception_propagates_without_later_dispatch(self):
        class IntegrityFailure(Exception):
            pass
        original = IntegrityFailure('bound evidence changed')
        def execute(item, rows):
            self.executed.append(item['id'])
            raise original
        with self.assertRaises(IntegrityFailure) as raised:
            self.run_selected(execute=execute)
        self.assertIs(raised.exception, original)
        self.assertEqual(self.executed, ['a'])
        self.assertEqual(self.checkpoints, [])

    def test_keyboard_interrupt_propagates(self):
        with self.assertRaises(KeyboardInterrupt):
            self.run_selected(execute=lambda *args: (_ for _ in ()).throw(KeyboardInterrupt()))

    def test_protected_row_is_rejected(self):
        for extra in ({'error_type': 'AccountingFault'}, {'status': 'CANCELLED'},
                      {'evidence': {'reason': 'INTEGRITY_HALT changed source'}}):
            with self.subTest(extra=extra), self.assertRaises(ProtocolError):
                self.run_selected(execute=lambda item, rows: dict(result(item['id']), **extra))

    def test_nonfinite_result_is_rejected(self):
        with self.assertRaises(ProtocolError):
            self.run_selected(execute=lambda item, rows: dict(result(item['id']), elapsed_seconds=float('nan')))

    def test_unknown_or_empty_selection_rejected_before_execution(self):
        for selected in ([], ['missing']):
            with self.subTest(selected=selected), self.assertRaises(ProtocolError):
                self.run_selected(selected=selected)
        self.assertEqual(self.executed, [])

    def test_duplicate_compiled_ids_rejected_before_execution(self):
        self.compiled['jobs'].append(job('a'))
        with self.assertRaises(ProtocolError):
            self.run_selected()
        self.assertEqual(self.executed, [])

    def test_duplicate_selected_ids_rejected_before_execution(self):
        with self.assertRaises(ProtocolError):
            self.run_selected(selected=['a', 'a'])
        self.assertEqual(self.executed, [])

    def test_order_must_preserve_whole_compiled_population(self):
        for order in (lambda c: c['jobs'][:-1], lambda c: c['jobs'] + [job('a')]):
            with self.subTest(order=order), self.assertRaises(ProtocolError):
                self.run_selected(order=order)
        self.assertEqual(self.executed, [])

    def test_wrong_returned_job_identity_rejected(self):
        for field, value in [('id', 'b'), ('method', 'another')]:
            with self.subTest(field=field), self.assertRaises(ProtocolError):
                self.run_selected(execute=lambda item, rows: dict(result(item['id']), **{field: value}))

    def test_reused_row_mutation_is_rejected(self):
        def execute(item, rows):
            rows['b']['verdict'] = 'YES'
            return result(item['id'])
        with self.assertRaises(ProtocolError):
            self.run_selected(execute=execute)
        self.assertEqual(self.previous['b']['verdict'], 'NO')

    def test_integrity_checks_bracket_execution(self):
        events = []
        execute_selected(self.compiled, self.previous, ['a'],
                         lambda item, rows: (events.append('execute') or result(item['id'])),
                         lambda c: c['jobs'], lambda: events.append('integrity'),
                         lambda rows, executed: events.append('checkpoint'))
        self.assertEqual(events, ['integrity', 'execute', 'integrity', 'checkpoint'])


class ReuseReceiptTests(unittest.TestCase):
    def setUp(self):
        self.plan = dict(plan_sha256='p', old_binding={'origin': 'old'}, new_binding={'origin': 'new'},
                         retained_criteria=['HC-03'], prior_criterion_sha256={'HC-03': 'c'})
        self.manifest = dict(compiled_sha256='jobs', selected_jobs=['a'], reused_jobs=['b'],
                             prior_engineering_sha256='engine')
        self.receipt = dict(schema='selective-prerequisite-review172-v1',
                            plan_sha256='p', old_binding={'origin': 'old'}, new_binding={'origin': 'new'},
                            compiled_sha256='jobs', selected_jobs=['a'], reused_jobs=['b'],
                            prior_engineering_sha256='engine', retained_criterion_sha256={'HC-03': 'c'},
                            personal_dependency_review_complete=True, invalidated_reused_jobs=[],
                            invalidated_retained_criteria=[], reason='Inert reviewed compatibility premise',
                            evidence_hashes={'inert-evidence': 'e'})

    def test_bound_review_checks_all_evidence(self):
        checker = Mock()
        self.assertEqual(validate_reuse(self.plan, self.manifest, self.receipt, checker), digest(self.receipt))
        checker.assert_called_once_with('inert-evidence', 'e')

    def test_missing_or_incomplete_personal_review_fails(self):
        for field, value in [('personal_dependency_review_complete', False), ('reason', ''),
                             ('evidence_hashes', {}), ('schema', 'other')]:
            with self.subTest(field=field), self.assertRaises(ProtocolError):
                validate_reuse(self.plan, self.manifest, dict(self.receipt, **{field: value}), Mock())

    def test_invalidated_reused_or_retained_evidence_fails(self):
        for field in ('invalidated_reused_jobs', 'invalidated_retained_criteria'):
            with self.subTest(field=field), self.assertRaises(ProtocolError):
                validate_reuse(self.plan, self.manifest, dict(self.receipt, **{field: ['affected']}), Mock())

    def test_binding_mismatch_fails(self):
        for field, value in [('plan_sha256', 'wrong'), ('selected_jobs', ['b']),
                             ('reused_jobs', ['a']), ('old_binding', {'origin': 'new'}),
                             ('compiled_sha256', 'wrong'), ('prior_engineering_sha256', 'wrong'),
                             ('retained_criterion_sha256', {'HC-03': 'wrong'})]:
            with self.subTest(field=field), self.assertRaises(ProtocolError):
                validate_reuse(self.plan, self.manifest, dict(self.receipt, **{field: value}), Mock())

    def test_artifact_checker_exception_is_not_downgraded(self):
        problem = RuntimeError('artifact differs')
        with self.assertRaises(RuntimeError) as raised:
            validate_reuse(self.plan, self.manifest, self.receipt, Mock(side_effect=problem))
        self.assertIs(raised.exception, problem)


if __name__ == '__main__':
    unittest.main(verbosity=2)
