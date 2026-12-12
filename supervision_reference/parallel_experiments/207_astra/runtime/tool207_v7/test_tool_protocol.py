"""Inert protocol objects only; no CAD fixture/evaluation or provider call."""
import unittest,copy,sys
from pathlib import Path
N=Path(__file__).resolve().parents[4]/'adaptive_hillclimb_206/selective_172';sys.path.append(str(N))
import protocol_v7 as p
import test_protocol_v2 as f
import selective_worker as worker
class Tests(unittest.TestCase):
 def setUp(self):
  self.f=f.ProtocolTests();self.f.setUp();self.prior=self.f.unresolved();rows={r['id']:r for r in self.prior['criteria']};pr={r['id']:r for r in self.prior['score_projection']['criteria']}
  self.attr=self.f.attribution({'AS-01':['assembly_tools']})
  self.audit=dict(schema='criterion-resolution-invalidation-v1',decision='INVALIDATE_REPORTED_RESOLUTION',scope=dict(experiment=207,design='D4',total_attempts=5,feedback_released=False,review_request_sha256='1'*64,configuration_identity='2'*64),personal_audit_complete=True,prior_report_sha256=p.digest(self.prior),profile_sha256=p.digest(self.f.profile),old_binding=copy.deepcopy(self.f.old),input_hashes=copy.deepcopy(self.f.inputs),criteria=[dict(id='AS-01',classification='CONFIRMED_EVALUATOR_BUG',old_criterion_sha256=p.digest(rows['AS-01']),old_projection_sha256=p.digest(pr['AS-01']),reason='Inert tool discrepancy',false_resolution_finding='Inert required dimension differs',producer_methods=['assembly_tools'],evidence={role:dict(path='inert-'+role,sha256='f'*64) for role in ['independent_audit','source','submission']})],unaffected_criterion_sha256={k:p.digest(r) for k,r in rows.items() if k!='AS-01'},dependency_conflicts=[],retention_reason='Inert sibling review',evidence_hashes={'inert-check':'f'*64})
  self.scope=self.make_scope()
 def make_scope(self):
  return dict(schema='explicit-disputed-criterion-scope-v1',decision='ADMIT_INVALIDATED_CLAIMS_AS_REVIEW_UNRESOLVED',decisions=[171,172,174,175],scope=copy.deepcopy(self.audit['scope']),prior_report_sha256=p.digest(self.prior),invalidation_audit_sha256=p.digest(self.audit),invalidated_criteria=['AS-01'],valid_resolved_rows_retain_exact=True,published_prior_unchanged=True,feedback_release_allowed=False,reason='Inert explicit scope',execution_authorized=True,execution_scope='SELECTIVE_REEVALUATION_ONLY',reviewer_role='DELEGATED_EXPERIMENT_SUPERVISOR',final_score_approval_allowed=False)
 def verifier(self,path,sha):return path.startswith('inert-') and sha=='f'*64
 def plan(self):return p.select_plan(self.prior,self.f.profile,self.attr,self.f.old,self.f.new,self.audit,self.scope,self.verifier)
 def test_explicit_dispute_leaves_original_intact(self):
  before=copy.deepcopy(self.prior);x=self.plan();self.assertEqual(x['selected_criteria'],['AS-01']);self.assertEqual(x['retained_criteria'],[k for k in self.f.profile['criteria'] if k!='AS-01']);self.assertEqual(self.prior,before);p.validate_plan(x,self.prior,self.f.profile,self.verifier)
 def test_merge_deducts_only_tool_criterion(self):
  c=self.f.candidate(self.prior,['AS-01']);c['criteria'][0].update(verdict='NO',points=0)
  result,audit=p.merge_reports(self.plan(),self.prior,c,self.f.profile,f.project,self.f.engineering,self.f.engineering,self.verifier)
  self.assertFalse(result['final_score_approval_allowed']);self.assertFalse(result['feedback_release_allowed'])
  self.assertAlmostEqual(result['score'],100-self.f.profile['criteria']['AS-01']['weight'])
  for key in self.plan()['retained_criteria']:
   self.assertEqual(next(r for r in result['criteria'] if r['id']==key),next(r for r in self.prior['criteria'] if r['id']==key));self.assertEqual(next(r for r in result['score_projection']['criteria'] if r['id']==key),next(r for r in self.prior['score_projection']['criteria'] if r['id']==key))
 def test_original_unresolved_is_not_dispute(self):
  self.prior=self.f.unresolved('AS-01');self.audit['prior_report_sha256']=p.digest(self.prior);self.scope=self.make_scope()
  with self.assertRaises(p.ProtocolError):self.plan()
 def test_missing_or_unapproved_scope_rejected(self):
  for k,v in [('execution_authorized',False),('execution_scope','ALL'),('reviewer_role','DESIGNER'),('final_score_approval_allowed',True),('feedback_release_allowed',True)]:
   with self.subTest(k=k):
    old=copy.deepcopy(self.scope);self.scope[k]=v
    with self.assertRaises(p.ProtocolError):self.plan()
    self.scope=old
 def test_design_unknown_and_unreviewed_rejected(self):
  for kind in ['DESIGN_FAULT','UNKNOWN_CAUSE']:
   self.audit['criteria'][0]['classification']=kind;self.scope=self.make_scope()
   with self.assertRaises(p.ProtocolError):self.plan()
  self.audit['criteria'][0]['classification']='CONFIRMED_EVALUATOR_BUG';self.audit['personal_audit_complete']=False;self.scope=self.make_scope()
  with self.assertRaises(p.ProtocolError):self.plan()
 def test_stale_bindings_rejected(self):
  for k in ['prior_report_sha256','profile_sha256']:
   old=copy.deepcopy(self.audit);self.audit[k]='a'*64;self.scope=self.make_scope()
   with self.assertRaises(p.ProtocolError):self.plan()
   self.audit=old;self.scope=self.make_scope()
 def test_sibling_or_dependency_loss_rejected(self):
  for k,v in [('unaffected_criterion_sha256',{}),('dependency_conflicts',['HC-05']),('evidence_hashes',{})]:
   old=copy.deepcopy(self.audit);self.audit[k]=v;self.scope=self.make_scope()
   with self.assertRaises(p.ProtocolError):self.plan()
   self.audit=old;self.scope=self.make_scope()
 def test_other_producer_rejected(self):
  self.attr['criteria'][0]['producer_methods']=['assembly_translation'];self.audit['criteria'][0]['producer_methods']=['assembly_translation'];self.scope=self.make_scope()
  with self.assertRaises(p.ProtocolError):self.plan()
 def test_cross_run_scope_rejected(self):
  self.scope['scope']['design']='D3'
  with self.assertRaises(p.ProtocolError):self.plan()
 def test_bad_evidence_rejected(self):
  for val in [None,False,1]:
   with self.assertRaises(p.ProtocolError):p.select_plan(self.prior,self.f.profile,self.attr,self.f.old,self.f.new,self.audit,self.scope,lambda *_:val)
 def test_edited_plan_rejected(self):
  plan=self.plan();plan['producer_methods'].append('metrics');plan['plan_sha256']=p.digest({k:v for k,v in plan.items() if k!='plan_sha256'})
  with self.assertRaises(p.ProtocolError):p.validate_plan(plan,self.prior,self.f.profile,self.verifier)
 def test_job_selection_and_retention(self):
  jobs=[dict(id=k,method=k,source_path=k+'.json',arguments={}) for k in ['assembly_state','assembly_translation','assembly_tools','all_component_static_strength','metrics']];previous=dict(results=[dict(id=x['id'],method=x['method'],source_path=x['source_path'],status='DECIDED',verdict='YES') for x in jobs],expected_obligations=[x['id'] for x in jobs]);m=p.select_jobs(self.plan(),jobs,previous);self.assertEqual(m['selected_jobs'],['assembly_tools']);self.assertEqual(len(m['reused_jobs']),4)
  old={x['id']:x for x in previous['results']};calls=[]
  def execute(j,r):calls.append(j['id']);return dict(id=j['id'],method=j['method'],source_path=j['source_path'],status='DECIDED',verdict='NO')
  result,done=worker.execute_selected({'jobs':jobs},old,m['selected_jobs'],execute,lambda c:c['jobs'],lambda:None,lambda *_:None)
  self.assertEqual(done,calls);self.assertEqual(done,['assembly_tools']);self.assertTrue(all(result[k]==old[k] for k in m['reused_jobs']))
 def test_protected_native_result_rejected(self):
  for x in [dict(reason='INTEGRITY_HALT changed'),dict(status='CANCELLED'),dict(error='SpendLimit'),dict(error_type='AccountingFault'),dict(type='Cancelled')]:
   with self.assertRaises(p.ProtocolError):worker.normalize_native_result(x)
if __name__=='__main__':unittest.main(verbosity=2)
