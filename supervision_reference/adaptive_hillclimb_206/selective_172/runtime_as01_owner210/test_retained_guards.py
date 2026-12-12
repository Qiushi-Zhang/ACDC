"""Inert protocol and filesystem guard tests; no CAD/API/native execution."""
import ast, copy, hashlib, importlib.util, json, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.append(str(HERE.parent))
import protocol_v4 as p
from types import SimpleNamespace
base = SimpleNamespace(SOURCE=HERE.parents[2] / 'RSS-pre-exp-supervised-206-q210-as01')

def module(name, path):
    s = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m
runner = module('v3_runner_tests', HERE / 'runner.py')
worker = module('v3_worker_tests', HERE / 'selective_worker.py')

class RunnerTests(unittest.TestCase):

    def test_task_own_accounting_hold_blocks(self):
        with self.assertRaises(p.ProtocolError):
            runner.assert_task_admission({'accounting_holds': {'209D0': {}}}, {'experiment': 209, 'design': 'D0'})

    def test_other_run_hold_does_not_leak(self):
        runner.assert_task_admission({'accounting_holds': {'209D0': {}}}, {'experiment': 208, 'design': 'D0'})

    def test_launch_hold_and_protected_host_exit_block(self):
        states = [{'parallel_policy': {'launch_hold': True}}, {'parallel_runs': {'207': {'label': 'D2', 'stop_reason': 'HOST_EXIT_143_CAUSE_UNKNOWN'}}}]
        for state in states:
            with self.assertRaises(p.ProtocolError):
                runner.assert_task_admission(state, {'experiment': 207, 'design': 'D2'})

    def test_before_import_exact_source_and_external_artifacts(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            pkg = root / 'pkg'
            pkg.mkdir()
            (pkg / 'x.py').write_text('raise AssertionError("must never import")')
            extra = root / 'scope.json'
            extra.write_text('{}')
            sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
            plan = {'source_package': str(pkg), 'selective_plan': {'new_binding': {'package_sha256': p.digest({'x.py': sha(pkg / 'x.py')})}}, 'artifact_hashes': {str(extra): sha(extra)}}
            runner.before_import_guards(plan)
            extra.write_text('{"changed":true}')
            with self.assertRaises(p.ProtocolError):
                runner.before_import_guards(plan)

    def test_before_import_changed_source_refuses(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / 'x.py').write_text('changed')
            with self.assertRaises(p.ProtocolError):
                runner.before_import_guards({'source_package': td, 'selective_plan': {'new_binding': {'package_sha256': '0' * 64}}, 'artifact_hashes': {}})

    def test_duplicate_claim_refused_across_outer_plan_paths(self):
        old = runner.T
        with tempfile.TemporaryDirectory() as td:
            runner.T = Path(td)
            (runner.T / 'reviews/208/D0').mkdir(parents=True)
            plan = {'selective_plan': {'plan_sha256': 'f' * 64, 'scope_receipt': {'scope': {'experiment': 208, 'design': 'D0'}}}, 'output': str(Path(td) / 'out')}
            path = runner.claim_review(plan, 'one.json', 'a' * 64)
            before = path.read_bytes()
            with self.assertRaises(p.ProtocolError):
                runner.claim_review(plan, 'two.json', 'b' * 64)
            self.assertEqual(before, path.read_bytes())
        runner.T = old

    def test_dispatch_preserves_reused_and_executes_once(self):
        jobs = [dict(id='keep', method='inventory'), dict(id='run', method='metrics')]
        prior = {'keep': dict(id='keep', method='inventory', status='DECIDED', verdict='YES'), 'run': dict(id='run', method='metrics', status='EVALUATOR_ERROR', verdict=None)}
        calls = []
        checks = []

        def execute(job, current):
            self.assertNotIn('run', current)
            calls.append(job['id'])
            return dict(id='run', method='metrics', status='DECIDED', verdict='YES')
        result, executed = worker.execute_selected({'jobs': jobs}, prior, ['run'], execute, lambda c: c['jobs'], lambda: checks.append(True), lambda *args: None)
        self.assertEqual(calls, ['run'])
        self.assertEqual(executed, ['run'])
        self.assertEqual(result['keep'], prior['keep'])
        self.assertEqual(len(checks), 2)

    def test_dispatch_protected_fault_does_not_checkpoint(self):
        checkpoints = []
        with self.assertRaises(worker.IntegrityFailure):
            worker.execute_selected({'jobs': [dict(id='x', method='metrics')]}, {}, ['x'], lambda *args: dict(id='x', method='metrics', error_type='AccountingFault'), lambda c: c['jobs'], lambda: None, lambda *args: checkpoints.append(True))
        self.assertEqual(checkpoints, [])

    def test_cancellation_propagates_from_dispatch(self):

        def cancel():
            raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            worker.execute_selected({'jobs': [dict(id='x', method='metrics')]}, {}, ['x'], lambda *args: None, lambda c: c['jobs'], cancel, lambda *args: None)

    def test_native_worker_import_resolves_engine_code_binding(self):
        from importlib.machinery import PathFinder
        engine = base.SOURCE / 'vendor/release044/evaluator/engine'
        paths = [str(HERE), str(base.SOURCE), str(engine), str(HERE.parent)]
        spec = PathFinder.find_spec('worker', paths)
        self.assertEqual(Path(spec.origin).resolve(), (engine / 'worker.py').resolve())
        parsed = ast.parse(Path(spec.origin).read_text())
        self.assertTrue(any((isinstance(n, ast.FunctionDef) and n.name == 'code_binding' for n in parsed.body)))
        self.assertFalse((HERE / 'worker.py').exists())
        self.assertIn('from selective_worker import validate_reuse', (HERE / 'runner.py').read_text())

    def compatibility_fixture(self):
        plan = dict(plan_sha256='a' * 64, old_binding={}, new_binding={}, prior_criterion_sha256={'keep': 'b' * 64}, retained_criteria=['keep'])
        manifest = dict(compiled_sha256='c' * 64, selected_jobs=['metrics'], reused_jobs=['inventory'], prior_engineering_sha256='d' * 64)
        receipt = dict(schema='selective-prerequisite-review172-v1', plan_sha256=plan['plan_sha256'], old_binding={}, new_binding={}, compiled_sha256=manifest['compiled_sha256'], selected_jobs=['metrics'], reused_jobs=['inventory'], prior_engineering_sha256=manifest['prior_engineering_sha256'], retained_criterion_sha256={'keep': 'b' * 64}, personal_dependency_review_complete=True, invalidated_reused_jobs=[], invalidated_retained_criteria=[], reason='Inert reviewed sibling retention', evidence_hashes={'inert': 'f' * 64})
        return (plan, manifest, receipt)

    def test_compatibility_requires_exact_independent_evidence(self):
        plan, manifest, receipt = self.compatibility_fixture()
        self.assertEqual(worker.validate_reuse(plan, manifest, receipt, lambda *args: True), p.digest(receipt))
        for value in (False, None, 1):
            with self.subTest(value=value), self.assertRaises(p.ProtocolError):
                worker.validate_reuse(plan, manifest, receipt, lambda *args: value)

    def test_compatibility_rejects_invalidated_sibling_or_prior_job(self):
        for field in ('invalidated_reused_jobs', 'invalidated_retained_criteria'):
            plan, manifest, receipt = self.compatibility_fixture()
            receipt[field] = ['unknown']
            with self.assertRaises(p.ProtocolError):
                worker.validate_reuse(plan, manifest, receipt, lambda *args: True)

    def test_compatibility_rejects_stale_job_or_retained_hash(self):
        for field in ('compiled_sha256', 'retained_criterion_sha256', 'selected_jobs'):
            plan, manifest, receipt = self.compatibility_fixture()
            receipt[field] = 'stale'
            with self.assertRaises(p.ProtocolError):
                worker.validate_reuse(plan, manifest, receipt, lambda *args: True)

    def test_compatibility_rejects_pending_personal_review(self):
        plan, manifest, receipt = self.compatibility_fixture()
        receipt['personal_dependency_review_complete'] = False
        with self.assertRaises(p.ProtocolError):
            worker.validate_reuse(plan, manifest, receipt, lambda *args: True)

    def test_runtime_deadlines_limits_and_network_guard_retained(self):
        text = (HERE / 'runner.py').read_text()
        ast.parse(text)
        for token in ["cfg['evaluator']['seconds']!=2400", "'--unshare-net'", '8*1024**3', 'serial_evaluation(execute', 'validate(path,expected)', 'keys.clear()', "p['protocol_checks']"]:
            self.assertIn(token, text)
        self.assertIn("validate_plan(plan,read(control['prior_report'])", (HERE / 'selective_worker.py').read_text())
if __name__ == '__main__':
    unittest.main(verbosity=2)
