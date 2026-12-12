import copy
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from mechascent.config import ROOT, load, validate
from mechascent.files import digest, tree, write
from mechascent.harness import Harness, report_from_raw, evaluate
from mechascent.harness_protocol import TOOLS, validate_call
from mechascent.harness_interpretation import normalize, create_view
from mechascent.release import verify, imports
from mechascent.agent.providers import Adapter

imports()
from registry import CRITERIA


def config():
    c = load(ROOT/'config/sonnet-medium-046.json')
    c['evaluation_mode'] = 'agent_led'
    c['agent_harness'] = dict(max_agent_calls=8, max_tool_calls=32, max_preparations=3, max_research_calls=2)
    return validate(c)


def motor_docs():
    return {
        'design_manifest.json': dict(motor=dict(instances=['r', 's']), instances=[
            dict(instance_id='r', roles=['SUPPLIED', 'MOTOR_ROTOR']),
            dict(instance_id='s', roles=['SUPPLIED', 'MOTOR_STATOR'])]),
        'structural_interfaces.json': dict(connections=[dict(a='r', b='s', free_dofs=['rz'], mechanism='supplied_motor_internal_revolute')]),
        'assembly_plan.json': dict(assembly_units=[dict(kind='purchased', members=['r', 's'])]),
        'rotational_support.json': dict(rotating=[dict(instance='r', reference='s')]),
    }


def proposals():
    return [dict(file='design_manifest.json', pointer='/instances/'+str(i)+'/roles', rule='motor-role-implies-generic-motor', reason='Original explicit supplied rotor/stator') for i in range(2)] + [
        dict(file='structural_interfaces.json', pointer='/connections/0/mechanism', rule='published-motor-connection-alias', reason='Original exact purchased revolute pair')]


class InterpretationTests(unittest.TestCase):
    def test_only_vocabulary_changes_and_original_is_immutable(self):
        original = motor_docs(); old = copy.deepcopy(original)
        new, records = normalize(original, proposals())
        self.assertEqual(original, old); self.assertEqual(len(records), 3)
        self.assertEqual(new['structural_interfaces.json']['connections'][0]['free_dofs'], ['rz'])
        for row in new['design_manifest.json']['instances']: self.assertIn('MOTOR', row['roles'])
    def test_no_invented_motor_or_restraints(self):
        for change in ('different_model', 'wrong_unit', 'different_freedom', 'missing_query', 'contradictory_role'):
            docs = motor_docs()
            if change == 'different_model': docs['design_manifest.json']['motor']['model'] = 'other'
            if change == 'wrong_unit': docs['assembly_plan.json']['assembly_units'][0]['members'] = ['r']
            if change == 'different_freedom': docs['structural_interfaces.json']['connections'][0]['free_dofs'] = []
            if change == 'missing_query': docs['rotational_support.json']['rotating'] = []
            if change == 'contradictory_role': docs['design_manifest.json']['instances'][0]['roles'].append('MOTOR_STATOR')
            with self.subTest(change=change), self.assertRaises(ValueError): normalize(docs, proposals())
    def test_arbitrary_geometry_and_duplicate_changes_rejected(self):
        p = proposals()
        with self.assertRaises(ValueError): normalize(motor_docs(), p+p)
        p[0]['pointer'] = '/instances/0/position'
        with self.assertRaises(ValueError): normalize(motor_docs(), p)
    def test_view_preserves_every_nonsemantic_byte(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)/'source'; source.mkdir()
            for n, doc in motor_docs().items(): write(source/n, doc)
            (source/'assembly.step').write_bytes(b'original geometric artifact')
            before = tree(source); receipt = create_view(source, Path(tmp)/'view', proposals())
            self.assertEqual(tree(source), before)
            self.assertEqual(receipt['interpreted_hashes']['assembly.step'], before['assembly.step'])
            self.assertEqual(set(receipt['changed_files']), {'design_manifest.json', 'structural_interfaces.json'})
    def test_malformed_original_json_reaches_admission_without_interpretation(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)/'source'; source.mkdir(); (source/'bad.json').write_text('{invalid')
            receipt = create_view(source, Path(tmp)/'view', [])
            self.assertEqual(receipt['original_hashes'], receipt['interpreted_hashes'])
    def test_frozen_source_permissions_are_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)/'source'; source.mkdir()
            for n, doc in motor_docs().items():
                write(source/n, doc); (source/n).chmod(0o444)
            source.chmod(0o555); before = tree(source)
            receipt = create_view(source, Path(tmp)/'view', proposals())
            self.assertEqual(tree(source), before)
            self.assertEqual(source.stat().st_mode & 0o777, 0o555)
            self.assertEqual((Path(tmp)/'view').stat().st_mode & 0o777, 0o555)
            self.assertEqual(len(receipt['records']), 3)


class ProtocolTests(unittest.TestCase):
    def test_provider_tools_and_validator_use_same_schema(self):
        for provider, model in [('openai', 'gpt-6-astra'), ('claude', 'claude-sonnet-5-5')]:
            _, body = Adapter(provider, model, 'not-a-credential', 'system', 'task', TOOLS, 'high').payload(4096)
            schemas = [t['parameters' if provider == 'openai' else 'input_schema'] for t in body['tools']]
            self.assertEqual(schemas, [t['parameters'] for t in TOOLS])
            self.assertNotIn('not-a-credential', json.dumps(body))
    def test_old_malformed_wrappers_cannot_be_misread_as_actions(self):
        for value in [{'read_issue': {'pointer': ''}}, {'action': 'read_issue', 'pointer': ''}]:
            with self.assertRaises(ValueError): validate_call('read_submission', value)
    def test_native_arguments_need_no_hidden_wrapper(self):
        self.assertEqual(validate_call('run_checks', '{"group":"fem"}'), {'group': 'fem'})
        with self.assertRaises(ValueError): validate_call('run_checks', '{"group":"fem","group":"all"}')
        with self.assertRaises(ValueError): validate_call('run_checks', {'group': 'fem', 'load': 0})
        with self.assertRaises(ValueError): validate_call('inspect_body', {'instance': 'x', 'face_start': True, 'face_count': 1})
    def test_configuration_is_explicit_and_legacy_default_preserved(self):
        self.assertEqual(config()['evaluation_mode'], 'agent_led')
        old = load(ROOT/'config/sonnet-medium-046.json'); self.assertNotIn('evaluation_mode', old)
        for key, value in [('max_agent_calls', True), ('max_tool_calls', 0), ('max_preparations', 4)]:
            c = config(); c['agent_harness'][key] = value
            with self.assertRaises(ValueError): validate(c)


class ReportTests(unittest.TestCase):
    def test_all_early_outcomes_have_seventeen_explicit_rows(self):
        for status in ['CAPABILITY_ERROR', 'EVALUATOR_ERROR', 'NOT_STARTED', 'PARTIAL']:
            report = report_from_raw(dict(status=status, capability_errors=[dict(reason='bound original issue')]), CRITERIA)
            self.assertEqual(len(report['criteria']), 17); self.assertIsNone(report['score'])
            self.assertFalse(report['coverage']['criterion_decisions_complete'])
    def test_rejection_zero_is_distinct_and_continues(self):
        from mechascent.submission_policy import can_continue
        report = report_from_raw(dict(status='REJECTED_INPUT', issues=[dict(reason='Missing required file')]), CRITERIA)
        self.assertEqual(report['score'], 0); self.assertTrue(can_continue(report))
        self.assertFalse(report['scoring_policy']['criterion_measurements'])
    def test_worker_rejection_reason_is_preserved(self):
        r = report_from_raw(dict(status='REJECTED_INPUT', reason='STEP/manifest inventory mismatch'), CRITERIA)
        self.assertEqual(r['submission_rejection']['issues'], [dict(reason='STEP/manifest inventory mismatch')])
    def test_forged_complete_population_rejected(self):
        with self.assertRaises(ValueError):
            report_from_raw(dict(status='COMPLETE', benchmark_report=dict(status='COMPLETE', criteria=[])), CRITERIA)


class HarnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name); self.source = self.root/'submission'; self.source.mkdir()
        for name, doc in motor_docs().items(): write(self.source/name, doc)
        self.calls = []
        def backend(source, case, folder, name, args, deadline):
            self.calls.append((name, copy.deepcopy(args)))
            result = dict(status='CAPABILITY_ERROR', capability_errors=[dict(reason='Unresolved supplied unit')]) if name == 'prepare_checks' else dict(status='PARTIAL', results=[])
            result['binding'] = dict(inputs=tree(source), release=verify(), tool=name, arguments_sha256=digest(args))
            return result
        self.h = Harness(self.source, self.root/'output', config(), time.monotonic()+60, backend)
    def tearDown(self): self.tmp.cleanup()
    def test_primary_agent_controls_prepare_and_execution(self):
        self.assertEqual(self.calls, [])
        self.h.call('prepare_checks', {'normalizations': proposals()})
        self.h.call('run_checks', {'group': 'manufacturing'})
        self.assertEqual([n for n,a in self.calls], ['prepare_checks', 'run_checks'])
        with self.assertRaises(ValueError): self.h.call('prepare_checks', {'normalizations': []})
    def test_same_interpretation_is_cached_across_changed_view(self):
        first = self.h.call('prepare_checks', {'normalizations': proposals()})
        second = self.h.call('prepare_checks', {'normalizations': proposals()})
        self.assertTrue(second['cached']); self.assertEqual(first['evidence_id'], second['evidence_id'])
        self.assertEqual(len(self.calls), 1)
    def test_capability_is_readable_and_final_report_does_not_crash(self):
        evidence = self.h.call('prepare_checks', {'normalizations': []})
        r = self.h.call('read_result', dict(evidence_id=evidence['evidence_id'], pointer='/capability_errors'))
        self.assertEqual(len(r['result']['value']), 1)
        self.h.call('finish', {'summary': 'Supplied unit remains unresolved.'})
        report = json.loads((self.h.output/'result.json').read_text())
        self.assertEqual(report['status'], 'CAPABILITY_ERROR'); self.assertIsNone(report['score'])
    def test_citations_must_come_from_current_tools(self):
        with self.assertRaises(ValueError):
            self.h.call('explain_criterion', dict(criterion='HC-05', explanation='Claim', evidence_ids=['invented']))
    def test_submission_and_artifact_path_are_read_only(self):
        with self.assertRaises(ValueError):
            self.h.call('read_submission', dict(file='../secret.json', pointer='', start_line=1, line_count=10))
        write(self.source/'extra.json', {'tamper': True})
        with self.assertRaises(RuntimeError): self.h.call('finish', {'summary': 'Cannot hide changed inputs'})
    def test_bound_response_cannot_be_swapped(self):
        self.h.backend = lambda *args: dict(status='COMPLETE', binding={})
        with self.assertRaises(RuntimeError): self.h.call('prepare_checks', {'normalizations': []})
    def test_native_loop_reports_transport_failure_without_scoring_zero(self):
        class Failed:
            def request(self, *args): raise RuntimeError('Recorded transport fixture failure')
        report = evaluate(self.source, self.root/'native', config(), Failed(), {'openai': 'unused'})
        self.assertEqual(report['status'], 'EVALUATOR_ERROR'); self.assertIsNone(report['score'])
        self.assertEqual(len(report['criteria']), 17)
    def test_native_conversation_uses_tools_and_precise_error_feedback_both_providers(self):
        from mechascent.config import select
        for provider, model in [('openai', 'gpt-6-astra'), ('anthropic', 'claude-sonnet-5-5')]:
            with self.subTest(provider=provider):
                bodies = []
                actions = [('read_submission', {'action': 'read_submission'}),
                           ('prepare_checks', {'normalizations': []}),
                           ('finish', {'summary': 'Recorded capability problem; no invented engineering result.'})]
                class API:
                    def request(self, p, key, path, body, deadline, cancel, stream):
                        self_body = copy.deepcopy(body); bodies.append(self_body)
                        name, args = actions[len(bodies)-1]; cid = 'call_'+str(len(bodies))
                        native = ([dict(type='function_call', call_id=cid, name=name, arguments=json.dumps(args))]
                                  if p == 'openai' else dict(role='assistant', content=[dict(type='tool_use', id=cid, name=name, input=args)]))
                        return dict(native=native, calls=[dict(id=cid, name=name, arguments=json.dumps(args))],
                                    usage=dict(input=100, cached_input=0, output=20))
                with patch('mechascent.harness_engine.dispatch', self.h.backend):
                    report = evaluate(self.source, self.root/provider, select(config(), 'evaluator', model, 'high'), API(), {provider: 'test-placeholder'})
                self.assertEqual(report['status'], 'CAPABILITY_ERROR'); self.assertIsNone(report['score'])
                self.assertEqual(report['controller_calls'], 3)
                self.assertIn('expected_native_schema', json.dumps(bodies[1]))
                self.assertNotIn('test-placeholder', json.dumps(bodies))
                self.assertEqual(len(report['criteria']), 17)


class EngineDispatchTests(unittest.TestCase):
    def test_incremental_result_categories_match_original_executor(self):
        import types
        from execution import execute_jobs
        from registry import METHODS
        from mechascent.harness_engine import execute_one
        result_types = [dict(category='ENGINEERING', verdict='YES', evidence={'measurement': 1}),
                        dict(category='ENGINEERING', verdict='NO', evidence={'measurement': 2}),
                        dict(category='SUBMISSION_ERROR', evidence={'reason': 'Original missing declaration'}),
                        dict(category='PIPELINE_GAP', evidence={'reason': 'Unsupported original geometry'})]
        for result in result_types:
            with self.subTest(category=result['category'], verdict=result.get('verdict')):
                module = types.ModuleType('harness_test_handler'); module.evaluate = lambda ctx, args: copy.deepcopy(result)
                job = dict(id='case', method='inventory', arguments={}, source_path='original')
                compiled = dict(scope='interfaces', jobs=[job])
                with patch.dict('sys.modules', {'harness_test_handler': module}), patch.dict(METHODS, {'inventory': dict(handler='harness_test_handler:evaluate')}):
                    new = execute_one({}, job)
                    old = execute_jobs(compiled, {})['results'][0]
                for key in ('status', 'verdict', 'evidence', 'id', 'method', 'source_path'):
                    self.assertEqual(new.get(key), old.get(key))
    def test_fem_dependency_closure_cannot_omit_original_readiness_rows(self):
        from mechascent.harness_engine import closure
        from registry import METHODS
        from fem_adapter import FEM_READINESS_METHODS
        compiled = dict(jobs=[dict(id=n, method=n) for n in METHODS])
        self.assertTrue(FEM_READINESS_METHODS <= closure('fem', compiled))
        self.assertEqual(closure('all', compiled), set(METHODS))


if __name__ == '__main__': unittest.main()
