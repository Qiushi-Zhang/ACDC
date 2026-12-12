import copy,json,sys,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
R=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(R/'engine'),str(R/'fem'),str(R/'tests')]
from test_assembly_failure_policy_9 import context
from fem_adapter import evaluate,admission,FEM_READINESS_METHODS
import fem_outcome_policy as policy
from execution import execution_plan
from integrated import main,NumericalValidationFailure

class IndependentFEM(unittest.TestCase):
 def test_early_plan_before_installation_source_and_manufacturing_preserves_all_jobs(self):
  with tempfile.TemporaryDirectory() as td:
   c=context(td);jobs=c['compiled']['jobs']
   jobs.extend(dict(id=m,method=m) for m in ['all_component_static_strength','manufacturing','catalog','metrics'])
   old=copy.deepcopy(jobs);ordered=execution_plan(c['compiled']);ids=[j['id'] for j in ordered]
   at=ids.index('all_component_static_strength')
   self.assertEqual(jobs,old);self.assertCountEqual(ids,[j['id'] for j in jobs])
   self.assertTrue(all(j['method'] in FEM_READINESS_METHODS for j in ordered[:at]))
   for m in ['assembly_tools','assembly_translation','catalog','manufacturing']:self.assertGreater(ids.index(m),at)
   self.assertLess(ids.index('bearing_support'),ids.index('transmission'))
 def test_installation_results_not_required_for_early_boundary_admission(self):
  with tempfile.TemporaryDirectory() as td:
   c=context(td)
   for m in ('assembly_tools','assembly_translation','driver'):c['job_results'].pop(m,None)
   packet,gaps=admission(c,independent=True)
   self.assertFalse(gaps);self.assertEqual(packet['nominal_mesh_size_mm'],.6)
   self.assertFalse({'assembly_tools','assembly_translation','driver'}&{r['method'] for r in packet['prerequisites']})
 def fake_child(self,c,verdict):
  def run(*args,**kw):
   packet=json.loads(kw['input']);out=Path(c['output'])/'fem'
   self.assertEqual(packet['assembly_scoring_policy'],policy.INDEPENDENCE_POLICY)
   (out/'admission.json').write_text(json.dumps(packet))
   r=dict(nominal_discrete_verdict=verdict,scoring_policy='nominal-linear-stress-v1',levels=[dict(critical_material_utilization={'part':'solid','material':'PLA','torque_Nm':-.119375,'max_utilization':.8 if verdict=='YES' else 1.2})])
   (out/'result.json').write_text(json.dumps(r))
  return run
 def test_assembly_no_still_solves_and_earns_normal_credit(self):
  for verdict,points in [('YES',6.2),('NO',0.)]:
   with self.subTest(verdict=verdict),tempfile.TemporaryDirectory() as td:
    c=context(td)
    with patch('fem_adapter.subprocess.run',side_effect=self.fake_child(c,verdict)) as child:r=evaluate(c,{})
    child.assert_called_once();self.assertEqual(r['category'],'ENGINEERING');self.assertEqual(r['verdict'],verdict)
    explanation=policy.report(dict(status='DECIDED',verdict=verdict,evidence=r['evidence']))
    self.assertEqual(explanation['points'],points);self.assertIn('allowable',explanation['reason'])
    self.assertEqual(c['job_results']['assembly_tools']['verdict'],'NO')
 def test_actual_executor_orders_boundary_first_and_report_preserves_credit_and_canonical_order(self):
  from execution import execute_jobs
  from benchmark_score import assemble
  from registry import METHODS
  from outcomes import answer
  import types
  with tempfile.TemporaryDirectory() as td:
   c=context(td);source=copy.deepcopy(c['job_results'])
   c['compiled']['jobs'].append(dict(id=policy.PREDICATE,method=policy.PREDICATE,arguments={},source_path='test'))
   def module(name):
    if name=='fem_adapter':return types.SimpleNamespace(evaluate=evaluate)
    funcs={}
    for j in c['compiled']['jobs']:
     mod,func=METHODS[j['method']]['handler'].split(':')
     if mod==name:
      row=source[j['id']];funcs[func]=lambda *_,row=row:answer(row['verdict'],row['id'],row['evidence'])
    return types.SimpleNamespace(**funcs)
   with patch('fem_adapter.subprocess.run',side_effect=self.fake_child(c,'YES')),patch('execution.importlib.import_module',side_effect=module):
    raw=execute_jobs(c['compiled'],c)
   self.assertEqual(raw['status'],'COMPLETE');self.assertEqual(raw['policy_decisions'],[])
   self.assertLess(raw['execution_order'].index(policy.PREDICATE),raw['execution_order'].index('assembly_tools'))
   self.assertEqual(raw['checked_obligations'],raw['expected_obligations'])
   # Other criterion fixtures deliberately absent; inspect independent AS/HC rows.
   raw['results']=[r for r in raw['results'] if r['id']!='inventory']
   rows={r['id']:r for r in assemble(raw,c)['criteria']}
   self.assertEqual(rows['AS-01']['verdict'],'NO');self.assertEqual(rows['HC-05']['verdict'],'YES')
   self.assertEqual(rows['HC-05']['strength_report']['points'],6.2)
 def blocked(self,c):
  c['job_results']['assembly_state']['verdict']='NO'
  c['job_results']['assembly_state']['evidence']={'reason':'Measured installed material overlap','pair':['a','b'],'volume_mm3':1.}
  return evaluate(c,{})
 def test_completed_readiness_failure_zero_has_actual_cause_and_null_stress(self):
  with tempfile.TemporaryDirectory() as td:
   c=context(td)
   with patch('fem_adapter.subprocess.run',side_effect=AssertionError('No invalid solve')):r=self.blocked(c)
   self.assertTrue(policy.valid_result(c,{'method':policy.PREDICATE},r));e=r['evidence']
   self.assertEqual(e['reason_code'],'READINESS_NOT_ESTABLISHED');self.assertIn('assembly_state',e['reason'])
   self.assertEqual(e['failure_evidence']['current_findings']['assembly_state']['evidence']['volume_mm3'],1.)
   self.assertIsNone(e['stress_measurement']);self.assertEqual(e['score_contributions'],{'HC-05':0.})
   self.assertEqual(json.loads((c['output']/'fem_readiness.json').read_text())['status'],'NOT_READY')
 def test_changed_source_or_current_evidence_invalidates_policy(self):
  with tempfile.TemporaryDirectory() as td:
   c=context(td);r=self.blocked(c);c['job_results']['assembly_state']['evidence']['volume_mm3']=2
   self.assertFalse(policy.valid_result(c,{'method':policy.PREDICATE},r))
   c['code_binding']['engine/fem_adapter.py']='bad'
   self.assertEqual(evaluate(c,{})['category'],'EXECUTION_ERROR')
 def test_forged_prior_or_mutated_reason_never_accepted(self):
  with tempfile.TemporaryDirectory() as td:
   c=context(td);r=self.blocked(c);fake=copy.deepcopy(r);fake['evidence']['reason']='other'
   self.assertFalse(policy.valid_result(c,{'method':policy.PREDICATE},fake))
   del c['_current_fem_zero_receipt'];c['documents']['claimed_zero']=r
   self.assertFalse(policy.valid_result(c,{'method':policy.PREDICATE},r))
 def test_timeout_is_bounded_explained_zero_and_artifact_tamper_rejected(self):
  with tempfile.TemporaryDirectory() as td:
   c=context(td)
   with patch('fem_adapter.subprocess.run',side_effect=subprocess.TimeoutExpired('FEM',7200)):r=evaluate(c,{})
   self.assertEqual(r['evidence']['reason_code'],'TIME_LIMIT_EXCEEDED');self.assertTrue(policy.valid_result(c,{'method':policy.PREDICATE},r))
   (c['output']/'fem/runner.log').write_text('changed')
   self.assertFalse(policy.valid_result(c,{'method':policy.PREDICATE},r))
 def test_unexpected_execution_and_incomplete_prerequisite_stay_visible_errors(self):
  with tempfile.TemporaryDirectory() as td:
   c=context(td);c['job_results']['bearing_support']['status']='EVALUATOR_ERROR'
   self.assertEqual(evaluate(c,{})['category'],'PIPELINE_GAP')
   c['job_results']['bearing_support']['status']='DECIDED'
   with patch('fem_adapter.subprocess.run',side_effect=subprocess.CalledProcessError(1,'FEM')):r=evaluate(c,{})
   self.assertEqual(r['category'],'EXECUTION_ERROR');self.assertIsNone(r['verdict'])
 def test_typed_numerical_guard_produces_unmeasured_result_but_bug_does_not(self):
  with tempfile.TemporaryDirectory() as td:
   out=Path(td);packet={'input_hashes':{},'code_binding':{}}
   with patch('integrated.run',side_effect=NumericalValidationFailure('Missing negative-torque field')),patch('integrated.verify'):
    main(packet,out)
   r=json.loads((out/'result.json').read_text());self.assertEqual(r['reason'],'Missing negative-torque field');self.assertIsNone(r['nominal_discrete_verdict'])
   with patch('integrated.run',side_effect=KeyError('implementation bug')):
    with self.assertRaises(KeyError):main(packet,out)
 def test_report_explanation_is_projected_without_invented_stress(self):
  from outcome_policy import project
  with tempfile.TemporaryDirectory() as td:
   c=context(td);r=self.blocked(c);strength=dict(status='DECIDED',verdict='NO',decision_basis='BENCHMARK_POLICY',evidence=r['evidence'])
   explanation=policy.report(strength)
   row=dict(id='HC-05',status='DECIDED',verdict='NO',points=0.,decision_basis='BENCHMARK_POLICY',policy_id=policy.POLICY_ID,
    evidence=r['evidence'],physical_strength_verdict=None,fem_execution=r['evidence']['fem_execution'],strength_report=explanation)
   raw=dict(status='COMPLETE',complete_coverage=True,expected_obligations=['stress'],checked_obligations=['stress'],results=[dict(id='stress',status='DECIDED',verdict='NO')])
   p=project(raw,{'criteria':[row]},dict(maximum_points=6.2,criteria={'HC-05':{'weight':6.2}}),lambda row:None)
   self.assertEqual(p['criteria'][0]['zero_or_partial_reason'],explanation['reason']);self.assertIsNone(p['criteria'][0]['physical_strength_verdict'])

if __name__=='__main__':unittest.main()
