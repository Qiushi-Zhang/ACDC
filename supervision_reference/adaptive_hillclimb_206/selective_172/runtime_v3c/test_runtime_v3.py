"""Inert protocol and filesystem guard tests; no CAD/API/native execution."""
import ast,copy,hashlib,importlib.util,json,sys,tempfile,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE));sys.path.append(str(HERE.parent))
import protocol_v3 as p
import test_protocol_v3_proposal as fixture
import test_protocol_v2 as base

def module(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
runner=module('v3_runner_tests',HERE/'runner.py')
worker=module('v3_worker_tests',HERE/'selective_worker.py')

class ProtocolTests(unittest.TestCase):
 def setUp(self):
  f=fixture.ProposalTests();f.setUp();self.f=f
  self.scope=copy.deepcopy(f.scope);self.scope.update(reviewer_role='ROOT_SUPERVISOR',execution_scope='SELECTIVE_REEVALUATION_ONLY',execution_authorized=True,final_score_approval_allowed=False)
 def plan(self):
  f=self.f
  return p.select_plan(f.prior,f.f.profile,f.attribution,f.f.old,f.f.new,f.audit,self.scope,f.verifier)
 def merge(self,candidate=None):
  f=self.f
  return p.merge_reports(self.plan(),f.prior,candidate or f.candidate(),f.f.profile,base.project,f.f.engineering,f.f.engineering,f.verifier)
 def reset_scope(self):
  self.scope=self.f.make_scope();self.scope.update(reviewer_role='ROOT_SUPERVISOR',execution_scope='SELECTIVE_REEVALUATION_ONLY',execution_authorized=True,final_score_approval_allowed=False)
 def test_bound_mass_only_and_parent_proposal_unchanged(self):
  before=p.digest(self.f.prior);plan=self.plan()
  self.assertEqual(plan['disputed_resolved_criteria'],['SO-MASS']);self.assertTrue(plan['execution_authorized']);self.assertFalse(plan['feedback_release_allowed'])
  self.assertEqual(before,p.digest(self.f.prior));self.assertEqual(p.digest(self.f.audit),plan['invalidation_audit_sha256'])
 def test_missing_root_scope_refuses(self):
  for key in ('reviewer_role','execution_scope','execution_authorized','final_score_approval_allowed'):
   old=self.scope.pop(key)
   with self.subTest(key=key),self.assertRaises(p.ProtocolError):self.plan()
   self.scope[key]=old
 def test_root_scope_cannot_approve_feedback(self):
  self.scope['feedback_release_allowed']=True
  with self.assertRaises(p.ProtocolError):self.plan()
 def test_nonmass_invalidation_rejected(self):
  f=self.f;rows={r['id']:r for r in f.prior['criteria']};proj={r['id']:r for r in f.prior['score_projection']['criteria']}
  finding=f.audit['criteria'][0];finding.update(id='SO-INERTIA',old_criterion_sha256=p.digest(rows['SO-INERTIA']),old_projection_sha256=p.digest(proj['SO-INERTIA']))
  f.audit['unaffected_criterion_sha256']={k:p.digest(r) for k,r in rows.items() if k!='SO-INERTIA'}
  f.attribution=f.f.attribution({'SO-INERTIA':['metrics']});self.reset_scope()
  with self.assertRaisesRegex(p.ProtocolError,'Only SO-MASS'):self.plan()
 def test_selected_sourcing_disabled_until_accounting_postflight_validated(self):
  f=self.f;f.prior=f.f.unresolved('HC-05','SRC-01');f.audit=f.make_audit();f.attribution=f.f.attribution({'SO-MASS':['metrics'],'SRC-01':['catalog']});self.reset_scope()
  with self.assertRaisesRegex(p.ProtocolError,'separate tested accounting postflight'):self.plan()
 def test_nonbug_unknown_selection_refuses(self):
  f=self.f;f.attribution=f.f.attribution({'SO-MASS':['metrics'],'HC-05':['all_component_static_strength']})
  f.attribution['criteria'][1]['classification']='UNKNOWN_CAUSE'
  with self.assertRaises(p.ProtocolError):self.plan()
 def test_changed_evidence_refuses(self):
  self.f.verifier=lambda *args:False
  with self.assertRaises(p.ProtocolError):self.plan()
 def test_stale_row_or_dependency_conflict_refuses(self):
  self.f.audit['dependency_conflicts']=['SO-INERTIA'];self.reset_scope()
  with self.assertRaises(p.ProtocolError):self.plan()
 def test_retained_rows_projection_exact_and_unresolved_provisional(self):
  original=copy.deepcopy(self.f.prior);result,audit=self.merge()
  self.assertEqual(self.f.prior,original)
  self.assertEqual(result['status'],'PROVISIONAL_UNRESOLVED');self.assertIsNone(result['accepted_final_score']);self.assertFalse(result['feedback_release_allowed']);self.assertFalse(result['final_review_approved'])
  self.assertEqual(result['score_projection']['unresolved_criteria'],['HC-05'])
  for row in result['criteria']:
   if row['id']!='SO-MASS':self.assertEqual(row,next(r for r in original['criteria'] if r['id']==row['id']))
  for row in result['score_projection']['criteria']:
   if row['id']!='SO-MASS':self.assertEqual(row,next(r for r in original['score_projection']['criteria'] if r['id']==row['id']))
  self.assertEqual(audit['provisional_report_sha256'],p.digest(result));self.assertNotIn('accepted_report_sha256',audit)
 def test_even_all_resolved_stays_unapproved(self):
  self.f.prior=base.project(copy.deepcopy(self.f.f.raw),self.f.f.profile,self.f.f.engineering);self.f.audit=self.f.make_audit();self.reset_scope()
  result,audit=self.merge();self.assertEqual(result['status'],'PROVISIONAL_AWAITING_ROOT_REVIEW');self.assertFalse(result['feedback_release_allowed']);self.assertIsNone(result['accepted_final_score'])
 def test_provisional_projection_reproduces(self):
  result,_=self.merge();rebuilt=p.reproduce_projection(result,self.f.f.profile,base.project,self.f.f.engineering)
  p._projection_equal(result,rebuilt)
 def test_candidate_protected_nonfinite_input_mismatch_refuse(self):
  for change in ('protected','nonfinite','input'):
   c=self.f.candidate()
   if change=='protected':c['criteria'][0]['evidence']={'error_type':'AccountingFault'}
   if change=='nonfinite':c['criteria'][0]['points']=float('nan')
   if change=='input':c['input_hashes']={'changed':'f'*64}
   with self.subTest(change=change),self.assertRaises(p.ProtocolError):self.merge(c)
 def test_shared_metrics_job_once_retains_inertia(self):
  plan=self.plan();jobs=[dict(id='metrics',method='metrics',source_path='compiled/metrics',arguments={}),dict(id='inventory',method='inventory',source_path='compiled/inventory',arguments={})]
  prior={'results':[dict(id=j['id'],method=j['method'],source_path=j['source_path'],status='DECIDED',verdict='YES')for j in jobs],'expected_obligations':[j['id']for j in jobs]}
  manifest=p.select_jobs(plan,jobs,prior);self.assertEqual(manifest['selected_jobs'],['metrics']);self.assertEqual(manifest['reused_jobs'],['inventory'])
  result,_=self.merge();self.assertEqual(next(r for r in result['criteria']if r['id']=='SO-INERTIA'),next(r for r in self.f.prior['criteria']if r['id']=='SO-INERTIA'))
 def test_decided_partial_units_and_denominator_preserved(self):
  f=self.f;f.prior=f.f.partial_prior();f.audit=f.make_audit();f.attribution=f.f.attribution({'SO-MASS':['metrics'],'MF-01':['manufacturing']});self.reset_scope()
  c=f.candidate();c['criteria'].append(f.f.partial(['YES','NO','YES']))
  result,audit=self.merge(c);row=next(r for r in result['criteria']if r['id']=='MF-01');old=next(r for r in f.prior['criteria']if r['id']=='MF-01')
  self.assertEqual(row['partial_credit']['total'],3);self.assertEqual(row['partial_credit']['units'][:2],old['partial_credit']['units'][:2]);self.assertEqual(audit['retained_decided_units']['MF-01'],['0','1'])
 def test_partial_decided_no_cannot_be_flipped(self):
  f=self.f;f.prior=f.f.partial_prior();f.audit=f.make_audit();f.attribution=f.f.attribution({'SO-MASS':['metrics'],'MF-01':['manufacturing']});self.reset_scope();c=f.candidate();c['criteria'].append(f.f.partial(['YES','YES','YES']))
  with self.assertRaises(p.ProtocolError):self.merge(c)
 def test_design_fault_rows_retained(self):
  f=self.f;raw=copy.deepcopy(f.prior['raw_evaluation']);row=next(r for r in raw['criteria']if r['id']=='HC-03');row.update(status='DECIDED',verdict='NO',points=0,evidence={'design_fault':'inert'})
  f.prior=base.project(raw,f.f.profile,f.f.engineering);f.audit=f.make_audit();self.reset_scope();result,_=self.merge()
  self.assertEqual(next(r for r in result['criteria']if r['id']=='HC-03'),row)

class RunnerTests(unittest.TestCase):
 def test_task_own_accounting_hold_blocks(self):
  with self.assertRaises(p.ProtocolError):runner.assert_task_admission({'accounting_holds':{'209D0':{}}},{'experiment':209,'design':'D0'})
 def test_other_run_hold_does_not_leak(self):
  runner.assert_task_admission({'accounting_holds':{'209D0':{}}},{'experiment':208,'design':'D0'})
 def test_launch_hold_and_protected_host_exit_block(self):
  states=[{'parallel_policy':{'launch_hold':True}},{'parallel_runs':{'207':{'label':'D2','stop_reason':'HOST_EXIT_143_CAUSE_UNKNOWN'}}}]
  for state in states:
   with self.assertRaises(p.ProtocolError):runner.assert_task_admission(state,{'experiment':207,'design':'D2'})
 def test_before_import_exact_source_and_external_artifacts(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);pkg=root/'pkg';pkg.mkdir();(pkg/'x.py').write_text('raise AssertionError("must never import")')
   extra=root/'scope.json';extra.write_text('{}');sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
   plan={'source_package':str(pkg),'selective_plan':{'new_binding':{'package_sha256':p.digest({'x.py':sha(pkg/'x.py')})}},'artifact_hashes':{str(extra):sha(extra)}}
   runner.before_import_guards(plan);extra.write_text('{"changed":true}')
   with self.assertRaises(p.ProtocolError):runner.before_import_guards(plan)
 def test_before_import_changed_source_refuses(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);(root/'x.py').write_text('changed')
   with self.assertRaises(p.ProtocolError):runner.before_import_guards({'source_package':td,'selective_plan':{'new_binding':{'package_sha256':'0'*64}},'artifact_hashes':{}})
 def test_duplicate_claim_refused_across_outer_plan_paths(self):
  old=runner.T
  with tempfile.TemporaryDirectory() as td:
   runner.T=Path(td);(runner.T/'reviews/208/D0').mkdir(parents=True)
   plan={'selective_plan':{'plan_sha256':'f'*64,'scope_receipt':{'scope':{'experiment':208,'design':'D0'}}},'output':str(Path(td)/'out')}
   path=runner.claim_review(plan,'one.json','a'*64);before=path.read_bytes()
   with self.assertRaises(p.ProtocolError):runner.claim_review(plan,'two.json','b'*64)
   self.assertEqual(before,path.read_bytes())
  runner.T=old
 def test_scope_receipt_files_and_actual_request_exact(self):
  f=ProtocolTests();f.setUp();plan=f.plan();request=dict(experiment=208,design='D0',configuration_identity='2'*64)
  with tempfile.TemporaryDirectory() as td:
   paths={};hashes={}
   for key in ('scope_receipt','invalidation_audit'):
    q=Path(td)/key;q.write_text(json.dumps(plan[key]));paths[key]=str(q);hashes[str(q)]=hashlib.sha256(q.read_bytes()).hexdigest()
   outer=dict(selective_plan=plan,artifact_hashes=hashes,**paths)
   verify=lambda path,h:hashlib.sha256(Path(path).read_bytes()).hexdigest()==h
   runner.validate_scope_binding(outer,request,'1'*64,f.f.prior,verify)
   with self.assertRaises(p.ProtocolError):runner.validate_scope_binding(outer,dict(request,experiment=210),'1'*64,f.f.prior,verify)
   q=Path(paths['scope_receipt']);q.write_text('{}')
   with self.assertRaises(p.ProtocolError):runner.validate_scope_binding(outer,request,'1'*64,f.f.prior,verify)
 def test_dispatch_preserves_reused_and_executes_once(self):
  jobs=[dict(id='keep',method='inventory'),dict(id='run',method='metrics')];prior={'keep':dict(id='keep',method='inventory',status='DECIDED',verdict='YES'),'run':dict(id='run',method='metrics',status='EVALUATOR_ERROR',verdict=None)};calls=[];checks=[]
  def execute(job,current):
   self.assertNotIn('run',current);calls.append(job['id']);return dict(id='run',method='metrics',status='DECIDED',verdict='YES')
  result,executed=worker.execute_selected({'jobs':jobs},prior,['run'],execute,lambda c:c['jobs'],lambda:checks.append(True),lambda *args:None)
  self.assertEqual(calls,['run']);self.assertEqual(executed,['run']);self.assertEqual(result['keep'],prior['keep']);self.assertEqual(len(checks),2)
 def test_dispatch_protected_fault_does_not_checkpoint(self):
  checkpoints=[]
  with self.assertRaises(worker.IntegrityFailure):worker.execute_selected({'jobs':[dict(id='x',method='metrics')]},{},['x'],lambda *args:dict(id='x',method='metrics',error_type='AccountingFault'),lambda c:c['jobs'],lambda:None,lambda *args:checkpoints.append(True))
  self.assertEqual(checkpoints,[])
 def test_cancellation_propagates_from_dispatch(self):
  def cancel():raise KeyboardInterrupt()
  with self.assertRaises(KeyboardInterrupt):worker.execute_selected({'jobs':[dict(id='x',method='metrics')]},{},['x'],lambda *args:None,lambda c:c['jobs'],cancel,lambda *args:None)
 def test_native_worker_import_resolves_engine_code_binding(self):
  from importlib.machinery import PathFinder
  engine=base.SOURCE/'vendor/release044/evaluator/engine'
  paths=[str(HERE),str(base.SOURCE),str(engine),str(HERE.parent)]
  spec=PathFinder.find_spec('worker',paths)
  self.assertEqual(Path(spec.origin).resolve(),(engine/'worker.py').resolve())
  parsed=ast.parse(Path(spec.origin).read_text())
  self.assertTrue(any(isinstance(n,ast.FunctionDef) and n.name=='code_binding' for n in parsed.body))
  self.assertFalse((HERE/'worker.py').exists())
  self.assertIn('from selective_worker import validate_reuse',(HERE/'runner.py').read_text())
 def compatibility_fixture(self):
  plan=dict(plan_sha256='a'*64,old_binding={},new_binding={},prior_criterion_sha256={'keep':'b'*64},retained_criteria=['keep'])
  manifest=dict(compiled_sha256='c'*64,selected_jobs=['metrics'],reused_jobs=['inventory'],prior_engineering_sha256='d'*64)
  receipt=dict(schema='selective-prerequisite-review172-v1',plan_sha256=plan['plan_sha256'],old_binding={},new_binding={},compiled_sha256=manifest['compiled_sha256'],selected_jobs=['metrics'],reused_jobs=['inventory'],prior_engineering_sha256=manifest['prior_engineering_sha256'],retained_criterion_sha256={'keep':'b'*64},personal_dependency_review_complete=True,invalidated_reused_jobs=[],invalidated_retained_criteria=[],reason='Inert reviewed sibling retention',evidence_hashes={'inert':'f'*64})
  return plan,manifest,receipt
 def test_compatibility_requires_exact_independent_evidence(self):
  plan,manifest,receipt=self.compatibility_fixture()
  self.assertEqual(worker.validate_reuse(plan,manifest,receipt,lambda *args:True),p.digest(receipt))
  for value in (False,None,1):
   with self.subTest(value=value),self.assertRaises(p.ProtocolError):worker.validate_reuse(plan,manifest,receipt,lambda *args:value)
 def test_compatibility_rejects_invalidated_sibling_or_prior_job(self):
  for field in ('invalidated_reused_jobs','invalidated_retained_criteria'):
   plan,manifest,receipt=self.compatibility_fixture();receipt[field]=['unknown']
   with self.assertRaises(p.ProtocolError):worker.validate_reuse(plan,manifest,receipt,lambda *args:True)
 def test_compatibility_rejects_stale_job_or_retained_hash(self):
  for field in ('compiled_sha256','retained_criterion_sha256','selected_jobs'):
   plan,manifest,receipt=self.compatibility_fixture();receipt[field]='stale'
   with self.assertRaises(p.ProtocolError):worker.validate_reuse(plan,manifest,receipt,lambda *args:True)
 def test_compatibility_rejects_pending_personal_review(self):
  plan,manifest,receipt=self.compatibility_fixture();receipt['personal_dependency_review_complete']=False
  with self.assertRaises(p.ProtocolError):worker.validate_reuse(plan,manifest,receipt,lambda *args:True)
 def test_runtime_deadlines_limits_and_network_guard_retained(self):
  text=(HERE/'runner.py').read_text();ast.parse(text)
  for token in ["cfg['evaluator']['seconds']!=2400","'--unshare-net'","8*1024**3","serial_evaluation(execute","validate(path,expected)","keys.clear()","p['protocol_checks']"]:self.assertIn(token,text)
  self.assertIn('validate_plan(plan,read(control[\'prior_report\'])',(HERE/'selective_worker.py').read_text())

if __name__=='__main__':unittest.main(verbosity=2)
