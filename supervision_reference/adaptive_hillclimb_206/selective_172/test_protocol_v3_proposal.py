"""Inert contract tests; no CAD, original report replay, paid call, or launch."""
import copy
import unittest
import protocol_v3_proposal as p
import test_protocol_v2 as fixtures


class ProposalTests(unittest.TestCase):
    def setUp(self):
        f = fixtures.ProtocolTests(); f.setUp(); self.f = f
        self.prior = f.unresolved('HC-05')
        self.attribution = f.attribution({'SO-MASS':['metrics']})
        self.verified = []
        self.audit = self.make_audit()
        self.scope = self.make_scope()

    def make_audit(self):
        rows = {r['id']:r for r in self.prior['criteria']}
        projected = {r['id']:r for r in self.prior['score_projection']['criteria']}
        return dict(schema=p.AUDIT_SCHEMA, decision='INVALIDATE_REPORTED_RESOLUTION',
            scope=dict(experiment=208, design='D0', total_attempts=5, feedback_released=False,
                       review_request_sha256='1'*64, configuration_identity='2'*64),
            personal_audit_complete=True, prior_report_sha256=p.digest(self.prior),
            profile_sha256=p.digest(self.f.profile), old_binding=copy.deepcopy(self.f.old),
            input_hashes=copy.deepcopy(self.f.inputs),
            criteria=[dict(id='SO-MASS', classification='CONFIRMED_EVALUATOR_BUG',
                old_criterion_sha256=p.digest(rows['SO-MASS']), old_projection_sha256=p.digest(projected['SO-MASS']),
                reason='Inert omitted contribution example, no actual design fact asserted.',
                false_resolution_finding='The inert reported-resolved sum lacks a required supplied term.',
                producer_methods=['metrics'], evidence={role:dict(path='inert-'+role,sha256='f'*64)
                    for role in ('independent_audit','source','submission')})],
            unaffected_criterion_sha256={k:p.digest(r) for k,r in rows.items() if k!='SO-MASS'},
            dependency_conflicts=[], retention_reason='Inert independent scope audit verifies remaining rows, including metrics sibling inertia.')

    def make_scope(self):
        return dict(schema=p.SCOPE_SCHEMA, decision='ADMIT_INVALIDATED_CLAIMS_AS_REVIEW_UNRESOLVED',
            decisions=[171,172,174,175], scope=copy.deepcopy(self.audit['scope']),
            prior_report_sha256=p.digest(self.prior), invalidation_audit_sha256=p.digest(self.audit),
            invalidated_criteria=[r['id'] for r in self.audit['criteria']],
            valid_resolved_rows_retain_exact=True, published_prior_unchanged=True,
            feedback_release_allowed=False, reason='Explicit inert review scope; not a launch permission.')

    def verifier(self, path, sha):
        self.verified.append((path,sha)); return path.startswith('inert-') and sha=='f'*64

    def plan(self):
        return p.propose_plan(self.prior,self.f.profile,self.attribution,self.f.old,self.f.new,
                              self.audit,self.scope,self.verifier)

    def candidate(self, points=2):
        row=copy.deepcopy(next(r for r in self.f.raw['criteria'] if r['id']=='SO-MASS'))
        row['points']=points
        return dict(release=copy.deepcopy(self.f.new['release']),input_hashes=copy.deepcopy(self.f.inputs),criteria=[row])

    def stage(self, plan=None, candidate=None):
        return p.stage_candidate_rows(plan or self.plan(),self.prior,candidate or self.candidate(),self.f.profile,self.verifier)

    def test_v2_still_rejects_reported_resolved(self):
        with self.assertRaises(p.ProtocolError):
            p.v2.select_plan(self.prior,self.f.profile,self.attribution,self.f.old,self.f.new)

    def test_explicit_dispute_is_nonlaunchable_and_keeps_original_exact(self):
        before=p.digest(self.prior);plan=self.plan()
        self.assertEqual(plan['disputed_resolved_criteria'],['SO-MASS'])
        self.assertEqual(plan['originally_unresolved_criteria'],[])
        self.assertEqual(plan['review_overlay']['SO-MASS']['status'],'DISPUTED_RESOLUTION')
        self.assertFalse(plan['execution_authorized']);self.assertFalse(plan['feedback_release_allowed'])
        self.assertEqual(p.digest(self.prior),before)
        self.assertTrue(next(r for r in self.prior['score_projection']['criteria'] if r['id']=='SO-MASS')['fully_resolved'])

    def test_all_independent_source_submission_and_diagnosis_evidence_verified(self):
        self.plan()
        self.assertEqual({path for path,_ in self.verified},{'inert-independent_audit','inert-source','inert-submission','inert-test-evidence'})

    def test_scope_receipt_cannot_be_omitted_or_promote_to_feedback(self):
        for field,value in [('decision',''),('feedback_release_allowed',True),('published_prior_unchanged',False),('decisions',[171,172])]:
            with self.subTest(field=field):
                old=copy.deepcopy(self.scope);self.scope[field]=value
                with self.assertRaises(p.ProtocolError):self.plan()
                self.scope=old

    def test_unknown_design_fault_or_unaudited_claim_cannot_invalidate(self):
        for field,value in [('classification','UNKNOWN_CAUSE'),('classification','DESIGN_FAULT'),('false_resolution_finding','')]:
            with self.subTest(field=field,value=value):
                old=copy.deepcopy(self.audit);self.audit['criteria'][0][field]=value;self.scope=self.make_scope()
                with self.assertRaises(p.ProtocolError):self.plan()
                self.audit=old;self.scope=self.make_scope()
        self.audit['personal_audit_complete']=False;self.scope=self.make_scope()
        with self.assertRaises(p.ProtocolError):self.plan()

    def test_evidence_callback_must_return_exact_true(self):
        for result in (False,None,1):
            with self.subTest(result=result),self.assertRaises(p.ProtocolError):
                p.propose_plan(self.prior,self.f.profile,self.attribution,self.f.old,self.f.new,self.audit,self.scope,lambda *_:result)

    def test_stale_report_row_projection_source_or_input_binding_rejected(self):
        variants=[('prior_report_sha256','a'*64),('profile_sha256','a'*64),('input_hashes',{'changed':'a'*64})]
        for field,value in variants:
            old=copy.deepcopy(self.audit);self.audit[field]=value;self.scope=self.make_scope()
            with self.subTest(field=field),self.assertRaises(p.ProtocolError):self.plan()
            self.audit=old;self.scope=self.make_scope()
        for field in ('old_criterion_sha256','old_projection_sha256'):
            old=copy.deepcopy(self.audit);self.audit['criteria'][0][field]='a'*64;self.scope=self.make_scope()
            with self.subTest(field=field),self.assertRaises(p.ProtocolError):self.plan()
            self.audit=old;self.scope=self.make_scope()

    def test_released_boundary_or_cross_run_scope_rejected(self):
        self.audit['scope']['feedback_released']=True;self.scope=self.make_scope()
        with self.assertRaises(p.ProtocolError):self.plan()
        self.audit=self.make_audit();self.scope=self.make_scope();self.scope['scope']['experiment']=210
        with self.assertRaises(p.ProtocolError):self.plan()

    def test_unreviewed_sibling_or_dependency_conflict_rejected(self):
        for field,value in [('unaffected_criterion_sha256',{}),('retention_reason',''),('dependency_conflicts',['SO-INERTIA'])]:
            old=copy.deepcopy(self.audit);self.audit[field]=value;self.scope=self.make_scope()
            with self.subTest(field=field),self.assertRaises(p.ProtocolError):self.plan()
            self.audit=old;self.scope=self.make_scope()

    def test_valid_resolved_sibling_cannot_be_silently_selected(self):
        self.attribution=self.f.attribution({'SO-MASS':['metrics'],'SO-INERTIA':['metrics']})
        with self.assertRaises(p.ProtocolError):self.plan()

    def test_partial_credit_invalidation_requires_future_unit_contract(self):
        raw=copy.deepcopy(self.f.raw)
        raw['criteria']=[self.f.partial(['YES','NO','YES']) if r['id']=='MF-01' else r for r in raw['criteria']]
        self.prior=fixtures.project(raw,self.f.profile,self.f.engineering)
        self.audit=self.make_audit();finding=self.audit['criteria'][0];finding['id']='MF-01'
        rows={r['id']:r for r in self.prior['criteria']};projected={r['id']:r for r in self.prior['score_projection']['criteria']}
        finding.update(old_criterion_sha256=p.digest(rows['MF-01']),old_projection_sha256=p.digest(projected['MF-01']),producer_methods=['manufacturing'])
        self.audit['unaffected_criterion_sha256']={k:p.digest(r) for k,r in rows.items() if k!='MF-01'}
        self.attribution=self.f.attribution({'MF-01':['manufacturing']})
        self.scope=self.make_scope()
        with self.assertRaisesRegex(p.ProtocolError,'unit-level contract'):self.plan()

    def test_explicit_historical_exception_is_not_reopened(self):
        self.prior=fixtures.project(copy.deepcopy(self.f.raw),self.f.profile,self.f.engineering)
        self.audit=self.make_audit();self.audit['scope'].update(experiment=207,design='D1')
        self.audit['criteria'][0]['id']='HC-05';self.scope=self.make_scope()
        with self.assertRaisesRegex(p.ProtocolError,'explicitly deferred'):self.plan()

    def test_original_unresolved_and_disputed_claims_remain_distinct(self):
        self.attribution=self.f.attribution({'SO-MASS':['metrics'],'HC-05':['all_component_static_strength']})
        plan=self.plan()
        self.assertEqual(plan['originally_unresolved_criteria'],['HC-05'])
        self.assertEqual(plan['disputed_resolved_criteria'],['SO-MASS'])
        self.assertEqual(plan['producer_methods'],['all_component_static_strength','metrics'])

    def test_matching_metrics_job_is_shared_but_only_selected_row_is_staged(self):
        plan=self.plan();self.assertEqual(plan['producer_methods'],['metrics'])
        intent=self.stage(plan)
        self.assertEqual(len(intent['criteria']),17)
        for row in intent['criteria']:
            old=next(r for r in self.prior['criteria'] if r['id']==row['id'])
            self.assertEqual(row,old) if row['id']!='SO-MASS' else self.assertEqual(row['points'],2)
        self.assertIsNone(intent['proposed_score']);self.assertFalse(intent['final_score_approval_allowed'])

    def test_resolved_design_deduction_and_other_unknown_retained_exact(self):
        raw=copy.deepcopy(self.prior['raw_evaluation'])
        row=next(r for r in raw['criteria'] if r['id']=='HC-03');row.update(verdict='NO',points=0,evidence={'confirmed_design_fault':'inert'})
        self.prior=fixtures.project(raw,self.f.profile,self.f.engineering)
        self.audit=self.make_audit();self.scope=self.make_scope();intent=self.stage()
        for key in ('HC-03','HC-05','SO-INERTIA'):
            self.assertEqual(next(r for r in intent['criteria'] if r['id']==key),next(r for r in self.prior['criteria'] if r['id']==key))
            self.assertEqual(next(r for r in intent['retained_projection_rows'] if r['id']==key),next(r for r in self.prior['score_projection']['criteria'] if r['id']==key))

    def test_candidate_scope_binding_protected_or_extra_row_rejected(self):
        base=self.candidate();variants=[]
        x=copy.deepcopy(base);x['input_hashes']={'changed':'9'*64};variants.append(x)
        x=copy.deepcopy(base);x['criteria'].append(copy.deepcopy(next(r for r in self.f.raw['criteria'] if r['id']=='SO-INERTIA')));variants.append(x)
        x=copy.deepcopy(base);x['criteria'][0]['evidence']={'error_type':'IntegrityFailure'};variants.append(x)
        x=copy.deepcopy(base);x['criteria'][0]['points']=float('nan');variants.append(x)
        for index,item in enumerate(variants):
            with self.subTest(index=index),self.assertRaises(p.ProtocolError):self.stage(candidate=item)

    def test_tampered_plan_or_stale_audit_cannot_stage(self):
        plan=self.plan();plan['execution_authorized']=True
        with self.assertRaises(p.ProtocolError):self.stage(plan)
        plan=self.plan();self.prior['criteria'][0]['points']=0
        with self.assertRaises(p.ProtocolError):self.stage(plan)

    def test_invalidation_may_correct_upward_or_downward_without_arbitrary_penalty(self):
        for value in (0,1,4.35):
            with self.subTest(value=value):
                intent=self.stage(candidate=self.candidate(value))
                self.assertEqual(next(r for r in intent['criteria'] if r['id']=='SO-MASS')['points'],value)
                self.assertIsNone(intent['proposed_score'])


if __name__=='__main__':
    unittest.main(verbosity=2)
