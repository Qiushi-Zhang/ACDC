"""Abstract identifier/outcome/binding tests. No CAD or submission evaluation."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / 'vendor/release044/evaluator/engine'
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ENGINE))
import naming_policy as policy
from nominal import driver_compatibility
from outcomes import answer
from registry import CRITERIA


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class NamingProtocolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = Path(self.tmp.name)
        self.tools = policy.library()
        self.keys = sorted(self.tools)

    def driver(self, bad=None, field='drive_id'):
        key = self.keys[0]
        d = dict(drive_id=key, tool_id=key, envelope=copy.deepcopy(self.tools[key]))
        if bad is not None:
            d[field] = bad
        return d

    def context(self, groups=(), product=False, field='drive_id'):
        docs = {'structural_interfaces.json': {'installed_screws': []},
                'external_mounting.json': {'groups': []}}
        jobs = {}
        if product:
            d = self.driver('WRONG_PRODUCT_IDENTIFIER', field)
            docs['structural_interfaces.json']['installed_screws'].append(dict(id='free_product_name', driver=d))
            jobs['driver:free_product_name'] = dict(id='driver:free_product_name', method='driver',
                status=policy.CATEGORY, verdict=None, evidence=policy.driver_result(d, self.tools))
        saved = []
        for kind in ('base', 'output'):
            d = self.driver('WRONG_' + kind if kind in groups else None, field)
            docs['external_mounting.json']['groups'].append(dict(kind=kind,
                interfaces={'installed_screws': [dict(id='custom_' + kind, driver=d)]}))
            r = policy.driver_result(d, self.tools) or answer('YES', 'driver_compatibility', {'protocol': True})
            saved.append(dict(kind=kind, checks=[r]))
        jobs['external_mounting'] = dict(id='external_mounting', method='external_mounting',
            status='EVALUATOR_ERROR' if groups else 'DECIDED', verdict=None if groups else 'YES',
            evidence=dict(category='PIPELINE_GAP', verdict=None, predicate='external_mounting',
                          evidence=dict(groups=saved)))
        jobs['all_component_static_strength'] = dict(id='all_component_static_strength',
            method='all_component_static_strength', status='EVALUATOR_ERROR', verdict=None,
            evidence=dict(category='PIPELINE_GAP', verdict=None, predicate='all_component_static_strength',
                evidence=dict(reason_code='UNRESOLVED_INSTALLED_STATE_PREREQUISITES',
                    fem_execution='NOT_RUN_UNRESOLVED_PREREQUISITES',
                    dependency_requirements=['external_mounting'], prerequisites=[{'id': 'external_mounting'}])))
        for name, document in docs.items():
            (self.source / name).write_text(json.dumps(document))
        ctx = dict(source=self.source, documents=docs,
            compiled={'input_hashes': {k: sha(self.source / k) for k in docs}},
            code_binding={name: sha(policy.ROOT / name) for name in
                          (policy.LIBRARY, 'engine/naming_policy.py')})
        rows = [dict(id=k, status='EVALUATOR_ERROR', verdict=None, points=None,
                     evidence={'reason': 'abstract unresolved obligation'}) for k in CRITERIA]
        return ctx, jobs, rows

    def test_exact_library_matrix(self):
        for drive in self.keys:
            for tool in self.keys:
                with self.subTest(drive=drive, tool=tool):
                    result = driver_compatibility(drive, tool, self.tools[tool], self.tools)
                    self.assertEqual(result['category'], 'ENGINEERING')
                    self.assertEqual(result['verdict'], 'YES' if drive == tool else 'NO')

    def test_case_prefix_whitespace_alias_unknown_and_nontype(self):
        for key in self.keys:
            for value in (key.lower(), key + ' ', ' ' + key, 'hex_socket_' + key,
                          'hex_socket_1.3mm', 'UNKNOWN', '', None, 3, True, []):
                for field in ('drive_id', 'tool_id'):
                    with self.subTest(value=value, field=field):
                        d = self.driver(); d[field] = value
                        result = driver_compatibility(d['drive_id'], d['tool_id'], d['envelope'], self.tools)
                        self.assertEqual(result['category'], policy.CATEGORY)
                        self.assertIsNone(result['verdict'])
                        issue = result['evidence']['naming_errors'][0]
                        self.assertEqual(issue['received'], value)
                        self.assertEqual(issue['allowed_values'], self.keys)

    def test_suggestion_never_rewrites(self):
        d = self.driver(self.keys[0] + '_'); before = copy.deepcopy(d)
        result = policy.driver_result(d, self.tools)
        self.assertEqual(d, before)
        self.assertIsNone(result['verdict'])
        self.assertIn(self.keys[0], result['evidence']['naming_errors'][0]['suggestions'])

    def test_registered_vocabulary_is_not_hardcoded_to_hex(self):
        tools = {'NEW_EXACT_TOOL': self.tools[self.keys[0]]}
        self.assertIsNone(policy.driver_result({'drive_id': 'NEW_EXACT_TOOL', 'tool_id': 'NEW_EXACT_TOOL'}, tools))

    def test_bad_registry_is_not_designer_fault(self):
        for values in ([], ['X', 'X'], [None]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                policy.identifier_issue('X', values, 'tool_id')
        with patch('naming_policy.json.loads', return_value={'tools': {'OK': {}}}):
            with self.assertRaises(ValueError):
                policy.library()

    def test_valid_name_bad_envelope_is_separate(self):
        d = self.driver(); d['envelope']['tip_radius_mm'] *= .5
        self.assertEqual(driver_compatibility(d['drive_id'], d['tool_id'], d['envelope'], self.tools)['verdict'], 'NO')
        d['envelope']['tip_radius_mm'] = float('nan')
        with self.assertRaises(ValueError):
            driver_compatibility(d['drive_id'], d['tool_id'], d['envelope'], self.tools)

    def test_scoped_dependencies_for_both_fields(self):
        cases = [((), True, {'AS-01'}), (('base',), False, {'AS-01', 'FR-04', 'HC-05'}),
                 (('output',), False, {'AS-01', 'HC-04', 'FR-03', 'HC-05'}),
                 (('base', 'output'), False, {'AS-01', 'HC-04', 'FR-03', 'FR-04', 'HC-05'})]
        for groups, product, expected in cases:
            for field in ('drive_id', 'tool_id'):
                with self.subTest(groups=groups, field=field):
                    ctx, jobs, rows = self.context(groups, product, field)
                    before = copy.deepcopy((rows, jobs, ctx['documents']))
                    output = policy.resolve(rows, ctx, jobs)
                    self.assertEqual({r['id'] for r in output if r.get('policy_id') == policy.POLICY_ID}, expected)
                    self.assertEqual((rows, jobs, ctx['documents']), before)
                    for r in output:
                        if r['id'] in expected:
                            self.assertEqual(r['points'], 0.)
                            self.assertIsNone(r['physical_verdict'])
                            self.assertFalse(r['measurement_coverage']['complete'])
                            self.assertEqual(r['evidence']['original_criterion_sha256'], policy.digest(r['evidence']['original_criterion']))
                        else:
                            self.assertEqual(r, next(x for x in rows if x['id'] == r['id']))

    def test_independent_results_and_partial_credit_unchanged(self):
        ctx, jobs, rows = self.context(('base', 'output'))
        for r in rows:
            if r['id'] in ('HC-04', 'AS-01', 'HC-05'):
                r.update(status='DECIDED', verdict='YES', points=1.)
            if r['id'] == 'FR-02':
                r.update(partial_credit={'passed': 2, 'unresolved': 1}, points=None)
        output = policy.resolve(rows, ctx, jobs)
        for key in ('HC-04', 'AS-01', 'HC-05', 'FR-02'):
            self.assertEqual(next(r for r in rows if r['id'] == key), next(r for r in output if r['id'] == key))

    def test_no_receipt_no_inference_from_error_message(self):
        ctx, jobs, rows = self.context(('base', 'output'))
        jobs['external_mounting']['evidence'] = {'reason': 'Unknown tool hex_socket_HEX_1P3'}
        self.assertEqual(policy.resolve(rows, ctx, jobs), rows)

    def test_exception_not_converted_to_naming(self):
        ctx, jobs, rows = self.context(('base', 'output'))
        jobs['external_mounting']['error'] = 'KernelError'
        self.assertEqual(policy.resolve(rows, ctx, jobs), rows)

    def test_fem_numerical_or_unrelated_error_remains_unknown(self):
        for modification in ('exception', 'attempted', 'different_dependency', 'missing_receipt'):
            with self.subTest(modification=modification):
                ctx, jobs, rows = self.context(('base',))
                strength = jobs['all_component_static_strength']; ev = strength['evidence']['evidence']
                if modification == 'exception': strength['error'] = 'NumericalError'
                elif modification == 'attempted': ev['fem_execution'] = 'ATTEMPTED_NO_VALID_COMPLETE_RESULT'
                elif modification == 'different_dependency': ev['dependency_requirements'] = ['inventory']
                else: ev.pop('reason_code')
                output = policy.resolve(rows, ctx, jobs)
                self.assertEqual(next(r for r in output if r['id'] == 'HC-05'), next(r for r in rows if r['id'] == 'HC-05'))

    def test_stale_source_or_document_or_code_refused(self):
        for mode in ('source', 'documents', 'code', 'missing_binding'):
            with self.subTest(mode=mode):
                ctx, jobs, rows = self.context(('base',))
                if mode == 'source': (self.source / 'external_mounting.json').write_text('{}')
                elif mode == 'documents': ctx['documents']['external_mounting.json']['extra'] = 'changed'
                elif mode == 'code': ctx['code_binding'][policy.LIBRARY] = '0' * 64
                else: ctx['code_binding'].pop(policy.LIBRARY)
                with self.assertRaises(ValueError): policy.resolve(rows, ctx, jobs)

    def test_forged_receipt_wrong_group_or_registry_ignored(self):
        for mode in ('registry', 'value', 'group'):
            with self.subTest(mode=mode):
                ctx, jobs, rows = self.context(('base',))
                group = jobs['external_mounting']['evidence']['evidence']['groups'][0]
                issue = group['checks'][0]['evidence']['naming_errors'][0]
                if mode == 'registry': issue['registry_sha256'] = '0' * 64
                elif mode == 'value': issue['received'] = 'OTHER'
                else: group['kind'] = 'output'
                self.assertEqual(policy.resolve(rows, ctx, jobs), rows)

    def test_free_occurrence_names_are_not_library_identifiers(self):
        ctx, jobs, rows = self.context()
        self.assertEqual(policy.inspect_documents(ctx['documents']), [])
        self.assertEqual(policy.resolve(rows, ctx, jobs), rows)

    def test_schema_and_semantic_rule_agree_without_blanket_rejection(self):
        from schemas import DRIVER, validate
        from typed_schemas import documents
        d = self.driver('prefix_' + self.keys[0])
        self.assertEqual(validate(d, DRIVER), [])
        self.assertTrue(policy.driver_issues(d, self.tools))
        self.assertEqual(DRIVER['properties']['drive_id']['x-invalid-identifier-policy'], policy.POLICY_ID)
        for folder in ('packet', 'designer_packet', 'vendor/release044/evaluator/contract'):
            for name in ('structural_interfaces.json', 'external_mounting.json'):
                exported = json.loads((ROOT / folder / name.replace('.json', '.schema.json')).read_text())
                self.assertEqual(exported, documents()[name])
        for folder in ('packet', 'designer_packet'):
            self.assertEqual(json.loads((ROOT / folder / 'tools.json').read_text())['tools'], self.tools)

    def test_both_dispatchers_continue_after_scoped_name_error(self):
        import registry
        from execution import execute_jobs
        from mechascent.harness_engine import execute_one
        module = types.ModuleType('naming_protocol_handler')
        module.run = lambda ctx, args: policy.driver_result(args, self.tools)
        module.ok = lambda ctx, args: answer('YES', 'protocol', {'abstract': True})
        bad = self.driver('BAD')
        first = dict(id='driver:free_name', method='driver', arguments=bad, source_path='abstract')
        second = dict(id='protocol_next', method='assembly_state', arguments={}, source_path='abstract')
        methods = copy.deepcopy(registry.METHODS)
        methods['driver']['handler'] = 'naming_protocol_handler:run'
        methods['assembly_state']['handler'] = 'naming_protocol_handler:ok'
        with patch.dict(sys.modules, {'naming_protocol_handler': module}), patch.dict(registry.METHODS, methods):
            raw = execute_jobs({'scope': 'interfaces', 'jobs': [first, second]}, {})
            self.assertEqual(len(raw['results']), 2)
            self.assertEqual(raw['results'][0]['status'], policy.CATEGORY)
            self.assertEqual(raw['results'][1]['verdict'], 'YES')
            self.assertNotEqual(raw['status'], 'REJECTED_INPUT')
            self.assertEqual(execute_one({}, first)['status'], policy.CATEGORY)
            self.assertEqual(execute_one({}, second)['verdict'], 'YES')

    def test_feedback_and_report_keep_unknowns_and_no_fake_stress(self):
        from execution import criterion_report
        from mechascent.feedback import make, render
        from mechascent.harness import compact_result
        ctx, jobs, rows = self.context(('base', 'output'))
        output = policy.resolve(rows, ctx, jobs)
        report = criterion_report(output)
        self.assertIsNone(report['score'])  # other criteria still unresolved
        errors = {r['criterion'] for r in report['errors']}
        self.assertFalse(errors & {'HC-04', 'FR-03', 'FR-04', 'AS-01', 'HC-05'})
        self.assertIn('FIT-01', errors)
        summary = make(report, {'results': list(jobs.values())})
        strength = next(r for r in summary['criteria'] if r['criterion'] == 'HC-05')
        self.assertEqual(strength['outcome_kind'], 'SUBMISSION_NAMING_POLICY_ZERO')
        self.assertIsNone(strength['strength']['stress_measurement'])
        self.assertIn('allowed_values', render(summary))
        findings = policy.inspect_documents(ctx['documents'])
        brief = compact_result({'status': 'READY', 'naming_findings': findings})
        self.assertEqual(brief['naming_findings_total'], len(findings))


    def test_existing_signed_readiness_feedback_is_preserved(self):
        from mechascent.feedback import make
        row=dict(id='HC-05', status='DECIDED', verdict='NO', decision_basis='BENCHMARK_POLICY',
                 strength_report={'reason': 'summary only'},
                 evidence={'details': {'reason_code': 'RIGID_MODEL_NOT_LOAD_COMPATIBLE',
                    'failure_evidence': {'readiness': {'cases': [{'sign': -1, 'status': 'FAIL', 'nullity': 2}]}}}})
        result=make({'criteria': [row]})['criteria'][0]
        self.assertEqual(result['signed_readiness'][0]['nullity'], 2)
        self.assertEqual(result['strength']['reason_code'], 'RIGID_MODEL_NOT_LOAD_COMPATIBLE')

    def test_optional_legacy_projection_labels_policy_and_no_stress(self):
        from outcome_policy import project
        ctx,jobs,rows=self.context(('base', 'output'))
        selected=[r for r in policy.resolve(rows,ctx,jobs) if r.get('policy_id')==policy.POLICY_ID]
        profile={'maximum_points': len(selected), 'criteria': {r['id']: {'weight': 1.} for r in selected}}
        result=project({'results': list(jobs.values())}, {'criteria': selected}, profile, lambda r: None)
        self.assertEqual(result['score'], 0.)
        self.assertTrue(all(r['basis']=='POLICY_ZERO_SUBMISSION_NAMING' for r in result['criteria']))
        self.assertFalse(result['evaluation_complete'])
        strength=next(r for r in result['criteria'] if r['id']=='HC-05')
        self.assertIsNone(strength['physical_strength_verdict'])

    def test_score_assembler_preserves_valid_other_mount_group(self):
        from benchmark_score import assemble
        ctx,jobs,rows=self.context(('output',))
        # Abstract protocol, with no CAD handlers or physical acceptance claims.
        ctx['documents']['rotational_support.json']={'stationary':['protocol_body']}
        jobs['bearing_support']=dict(id='bearing_support', method='bearing_support', status='DECIDED', verdict='YES', evidence={'queries': [{'id':'stationary:protocol_body','a':'protocol_body','verdict':'YES'}]})
        jobs['assembly_translation']=dict(id='assembly_translation', method='assembly_translation', status='EVALUATOR_ERROR', verdict=None, evidence={'reason':'independent geometry gap'})
        with patch('partial_credit.attach', side_effect=lambda row,*args:row):
            report=assemble({'scope':'benchmark','results':list(jobs.values())},ctx)
        byid={r['id']:r for r in report['criteria']}
        self.assertEqual(byid['FR-04']['verdict'],'YES')
        self.assertNotIn('policy_id',byid['FR-04'])
        self.assertEqual(byid['HC-04']['policy_id'],policy.POLICY_ID)
        self.assertEqual(byid['FIT-01']['status'],'EVALUATOR_ERROR')


if __name__ == '__main__':
    unittest.main(verbosity=2)
