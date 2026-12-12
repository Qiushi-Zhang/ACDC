import copy
import json
import tempfile
import time
import unittest
from pathlib import Path
from mechascent.files import write, tree, digest
from mechascent.information import resolve
from mechascent.inspection import inventory, exception_issue, EvidenceStore, InspectionIntegrityError
from test_information import unresolved


def failure(category='EXECUTION_ERROR', method='all_component_static_strength'):
    row=dict(id='failed',method=method,status='EVALUATOR_ERROR',source_path='/test',
             evidence=dict(category=category,evidence={'reason':'A measured geometric ambiguity'}))
    return dict(status='EVALUATOR_ERROR',input_hashes={},source_unchanged=True,results=[row],
                benchmark_report={'criteria':[{'id':'HC-05','status':'EVALUATOR_ERROR'}]})


def finish(*_):return dict(tool='finish',arguments={'reason':'No validated repair available'})


class InspectionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.source=self.root/'source';self.source.mkdir();write(self.source/'design.json',{'x':1})
        self.raw=failure();self.raw['input_hashes']=tree(self.source)
    def tearDown(self):self.temp.cleanup()
    def run_loop(self,agent=finish,backend=lambda *_:None,raw=None,**kw):
        return resolve(raw or self.raw,self.source,self.root/'audit',agent,backend,time.monotonic()+30,**kw)
    def test_every_unknown_method_and_category_is_inspected(self):
        calls=[]
        raw=copy.deepcopy(self.raw)
        raw['results']=[dict(row,id=str(i),method='future_method_'+str(i),
            evidence={'category':category}) for i,category in enumerate(
                ['PIPELINE_GAP','EXECUTION_ERROR','NUMERICAL_ERROR','CAPABILITY_ERROR','FUTURE_UNKNOWN'])
            for row in self.raw['results']]
        def agent(p,d):calls.append(p['issue']);return finish()
        current,audit=self.run_loop(agent,raw=raw)
        self.assertEqual(len(calls),5);self.assertEqual(current,raw)
        self.assertTrue(audit['inspection_coverage_complete'])
    def test_missing_criteria_or_report_only_error_still_inspected(self):
        raw=dict(status='CAPABILITY_ERROR',capability_errors=['new geometry'])
        _,audit=self.run_loop(raw=raw)
        self.assertEqual(audit['agent_calls'],1)
        self.assertEqual(audit['issue_records'][0]['issue']['family'],'UNRESOLVED_REPORT')
    def test_rejected_submission_registered_without_paid_opinion(self):
        _,audit=self.run_loop(lambda *_:self.fail('Paid call'),raw={'status':'REJECTED_INPUT','issues':['missing STEP']})
        self.assertEqual(audit['agent_calls'],0)
        self.assertEqual(audit['issue_records'][0]['disposition'],'DETERMINISTIC_SUBMISSION_REJECTION')
    def test_policy_zero_is_not_an_error_or_new_inference(self):
        raw=failure();raw['benchmark_report']['criteria'][0].update(status='DECIDED',decision_basis='BENCHMARK_POLICY')
        raw['results'][0].update(status='DECIDED',decision_basis='BENCHMARK_POLICY')
        _,audit=self.run_loop(lambda *_:self.fail('Already decided'),raw=raw)
        self.assertEqual(audit['agent_calls'],0)
    def test_execution_fault_is_not_hidden_by_already_decided_criterion(self):
        raw=failure();raw['benchmark_report']['criteria'][0].update(status='DECIDED')
        _,audit=self.run_loop(raw=raw)
        self.assertEqual(audit['agent_calls'],1)
    def test_incomplete_retention_context_gets_diagnostic_not_exception(self):
        raw=unresolved();raw['results'][0]['evidence']['evidence'].pop('matrix')
        _,audit=self.run_loop(raw=raw)
        self.assertEqual(audit['agent_calls'],1)
        self.assertIsNone(audit['issue_records'][0]['issue']['registered_validator'])
    def test_new_issue_after_validated_adoption_is_rescanned(self):
        raw=unresolved();raw['input_hashes']=tree(self.source);seen=[]
        def agent(p,d):
            seen.append(p['issue']['family'])
            if p['issue']['registered_validator']:
                return dict(tool='certify_axial_escape',arguments=dict(ring='ring',moving=['ring'],sign=1))
            return finish()
        def backend(a,current,g):
            updated=copy.deepcopy(current)
            # Same affected job, new downstream exception; no fixed initial queue.
            updated['results'][0]['evidence']={'category':'EXECUTION_ERROR','evidence':{'reason':'Later FEM preparation'}}
            return dict(status='VALIDATED_AND_REEVALUATED',result=updated,evidence_sha256='proof',
                binding=dict(inputs=tree(self.source),prior_report_sha256=digest(current),action_sha256=digest(a),extension={'test':'bound'}))
        state,audit=self.run_loop(agent,backend,raw=raw)
        self.assertEqual(seen,['PIPELINE_GAP','EXECUTION_ERROR'])
        self.assertEqual(audit['agent_calls'],2);self.assertEqual(audit['status'],'ADOPTED')
        self.assertEqual(state['benchmark_report']['criteria'][0]['status'],'EVALUATOR_ERROR')
    def test_adoption_cannot_change_other_obligations(self):
        raw=unresolved();raw['results'].append(dict(id='other',method='catalog',status='DECIDED',verdict='NO'))
        def backend(a,current,g):
            r=copy.deepcopy(current);r['results'][1]['verdict']='YES'
            return dict(status='VALIDATED_AND_REEVALUATED',result=r,evidence_sha256='proof',binding=dict(inputs=tree(self.source),
                prior_report_sha256=digest(current),action_sha256=digest(a),extension={'test':'bound'}))
        with self.assertRaises(InspectionIntegrityError):
            self.run_loop(lambda *_:dict(tool='certify_axial_escape',arguments=dict(ring='ring',moving=['ring'],sign=1)),backend,raw=raw)
    def test_late_issues_do_not_reset_total_calls(self):
        raw=failure();raw['results']*=1
        raw['results'] += [dict(raw['results'][0],id='another')]
        _,audit=self.run_loop(raw=raw,max_calls=1)
        self.assertEqual(audit['agent_calls'],1)
        self.assertEqual(audit['issue_records'][1]['disposition'],'TOTAL_CALL_CAP')
    def test_transport_exception_is_saved_once_and_reraised(self):
        count=[]
        def dead(*_):count.append(1);raise ValueError('private request must not enter diagnosis')
        with self.assertRaises(ValueError):self.run_loop(dead)
        audit=json.loads((self.root/'audit/audit.json').read_text())
        self.assertEqual(len(count),1);self.assertEqual(audit['inspection_status'],'HALTED')
        self.assertNotIn('private request',json.dumps(audit))
    def test_backend_error_is_visible_to_same_bounded_inspector(self):
        count=[]
        def agent(p,d):
            count.append(1)
            if len(count)==1:return dict(tool='inspect_body',arguments=dict(instance='gear',face_start=1,face_count=1))
            self.assertEqual(p['history'][-1]['result']['status'],'TOOL_EXECUTION_ERROR');return finish()
        def backend(*_):raise RuntimeError('worker failed')
        _,audit=self.run_loop(agent,backend)
        self.assertEqual(audit['agent_calls'],2)
        self.assertEqual(audit['events'][0]['status'],'TOOL_EXECUTION_ERROR')
    def test_repeated_failed_backend_is_not_rerun(self):
        count=[]
        def backend(*_):count.append(1);raise RuntimeError('failed')
        _,audit=self.run_loop(lambda *_:dict(tool='inspect_body',arguments=dict(instance='gear',face_start=1,face_count=1)),backend)
        self.assertEqual(len(count),1);self.assertEqual(audit['agent_calls'],2)
        self.assertEqual(audit['events'][-1]['status'],'DUPLICATE_NO_PROGRESS')
    def test_diagnosis_cannot_fabricate_evidence_or_a_score(self):
        def agent(p,d):return dict(tool='diagnose',arguments=dict(classification='evaluator_defect',reason='invented',
             evidence_ids=['invented-file'],next_action='new_evaluator_revision_required'))
        state,audit=self.run_loop(agent,max_calls=1)
        self.assertEqual(state,self.raw);self.assertEqual(audit['events'][0]['status'],'REJECTED')
    def test_no_validator_cannot_request_a_scoring_tool(self):
        state,audit=self.run_loop(lambda *_:dict(tool='certify_axial_escape',arguments=dict(ring='ring',moving=['ring'],sign=1)),max_calls=1)
        self.assertEqual(state,self.raw);self.assertIn('unavailable',audit['events'][0]['reason'])
    def test_local_only_has_full_issue_inventory(self):
        _,audit=self.run_loop(lambda *_:self.fail('Call'),disabled_reason='LOCAL_ONLY')
        self.assertEqual(audit['agent_calls'],0);self.assertTrue(audit['inspection_coverage_complete'])
        self.assertEqual(audit['issue_records'][0]['disposition'],'LOCAL_ONLY')
    def test_all_resource_and_integrity_errors_have_halt_reasons(self):
        class SpendLimit(RuntimeError):pass
        pairs=[('freeze',ValueError(),'INTEGRITY_HALT'),('source_acquisition',ValueError(),'TRANSPORT_HALT'),
               ('worker',SpendLimit(),'BUDGET_HALT'),('worker',TimeoutError(),'DEADLINE_HALT'),
               ('worker',KeyboardInterrupt(),'CANCELLED'),('admission',ValueError(),'DETERMINISTIC_INPUT_ERROR')]
        for stage,error,expected in pairs:
            with self.subTest(stage=stage,error=type(error).__name__):
                self.assertEqual(exception_issue(stage,error)['suppression'],expected)
        self.assertIsNone(exception_issue('mechanical_worker',ValueError())['suppression'])
    def test_deadline_recorded_without_inference(self):
        _,audit=resolve(self.raw,self.source,self.root/'audit',lambda *_:self.fail('Call'),None,time.monotonic()-1)
        self.assertEqual(audit['agent_calls'],0);self.assertEqual(audit['issue_records'][0]['disposition'],'DEADLINE_HALT')
    def test_agent_reads_bound_error_log_and_issue_then_diagnoses(self):
        root=self.root/'A000';(root/'fem').mkdir(parents=True)
        log=root/'fem'/'extract_123.log';log.write_text('ValueError: Selected flank does not have one measured normal\n')
        actions=[]
        def agent(p,d):
            actions.append(1)
            identity=next(iter(p['evidence_files']))
            if len(actions)==1:return dict(tool='read_evidence',arguments=dict(evidence_id=identity,start_line=1,line_count=10))
            self.assertIn('one measured normal',p['history'][-1]['result']['text'])
            return dict(tool='diagnose',arguments=dict(classification='ambiguous_geometry',reason='Conflicting measured normals need a validated interpretation',
                evidence_ids=[identity,p['issue']['id']],next_action='new_validator_required'))
        state,audit=self.run_loop(agent,evidence_roots=[root])
        self.assertEqual(state,self.raw);self.assertEqual(audit['agent_calls'],2)
        self.assertEqual(audit['events'][-1]['status'],'DIAGNOSTIC_HYPOTHESIS');self.assertIs(audit['events'][-1]['validated'],False)
    def test_evidence_allowlist_excludes_credentials_api_and_arbitrary_paths(self):
        root=self.root/'A000';root.mkdir();(root/'runner.log').write_text('public CAD failure')
        (root/'request.json').write_text('secret');(root/'arbitrary.py').write_text('private')
        store=EvidenceStore([root]);self.assertEqual(len(store.entries),1)
        with self.assertRaises(ValueError):store.read('../request.json',1,1)
        identity=next(iter(store.entries));(root/'runner.log').write_text('changed')
        with self.assertRaises(InspectionIntegrityError):store.read(identity,1,1)
    def test_evidence_symlink_and_hardlink_rejected(self):
        import os
        root=self.root/'A000';root.mkdir();other=self.root/'secret';other.write_text('not evaluator evidence')
        (root/'runner.log').symlink_to(other)
        with self.assertRaises(InspectionIntegrityError):EvidenceStore([root])
        (root/'runner.log').unlink();os.link(other,root/'runner.log')
        with self.assertRaises(InspectionIntegrityError):EvidenceStore([root])
    def test_elapsed_changes_do_not_create_new_issue_ids(self):
        a=copy.deepcopy(self.raw);b=copy.deepcopy(a)
        a['results'][0]['elapsed_seconds']=1;b['results'][0]['elapsed_seconds']=999
        self.assertEqual(inventory(a)[0]['id'],inventory(b)[0]['id'])

if __name__=='__main__':unittest.main()
