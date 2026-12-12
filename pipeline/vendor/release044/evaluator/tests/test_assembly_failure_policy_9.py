import sys,copy,json,tempfile,unittest,hashlib,types
from pathlib import Path
from unittest.mock import patch
R=Path(__file__).resolve().parents[1];sys.path[:0]=[str(R/'engine'),str(R/'tests')]
import test_fem_integration as fem_test_fixture
from assembly_failure_policy import certificate,result,ASSEMBLY_METHODS
from fem_adapter import evaluate
from score_fixture import scored_rows
from execution import execute_jobs,criterion_report
from benchmark_score import assemble
from registry import METHODS,criteria_for_scope
from outcomes import answer

def context(path):
 c=fem_test_fixture.Integration().ctx(path)
 c['output']=Path(path)/'evaluation';c['output'].mkdir(exist_ok=True)
 for m in ASSEMBLY_METHODS:
  if m not in c['job_results']:
   c['compiled']['jobs'].append(dict(id=m,method=m))
   c['job_results'][m]=dict(id=m,method=m,status='DECIDED',verdict='YES',evidence={'measured':'test'})
 c['job_results']['assembly_tools']['verdict']='NO'
 c['documents']['rotational_support.json']={'stationary':[]}
 for j in c['compiled']['jobs']:j.update(arguments={},source_path='test')
 c['code_binding']['engine/assembly_failure_policy.py']=hashlib.sha256((R/'engine/assembly_failure_policy.py').read_bytes()).hexdigest()
 return c

class AssemblyFailurePolicy(unittest.TestCase):
 def test_each_assembly_failure_qualifies(self):
  with tempfile.TemporaryDirectory() as t:
   for m in ASSEMBLY_METHODS:
    c=context(t);c['job_results']['assembly_tools']['verdict']='YES';c['job_results'][m]['verdict']='NO';p=certificate(c)
    self.assertEqual(p['failed_assembly_obligations'],[m]);self.assertEqual(p['score_contributions'],{'AS-01':0.,'HC-05':0.});self.assertIsNone(p['physical_strength_verdict'])
 def test_historical_policy_certificate_preserved(self):
  with tempfile.TemporaryDirectory() as t:
   c=context(t);before=copy.deepcopy(c)
   r=result(c)
   self.assertEqual(r['category'],'BENCHMARK_POLICY');self.assertEqual(r['evidence']['fem_execution'],'NOT_RUN_ASSEMBLY_FAILURE');self.assertEqual(c,before)
 def test_changed_input_is_error_not_zero(self):
  with tempfile.TemporaryDirectory() as t:
   c=context(t);(Path(t)/'assembly.step').write_text('changed');c['compiled']['input_hashes']={'assembly.step':'invalid'}
   self.assertEqual(evaluate(c,{})['category'],'EXECUTION_ERROR');self.assertIsNone(evaluate(c,{})['verdict'])
 def test_changed_code_is_error_not_zero(self):
  with tempfile.TemporaryDirectory() as t:
   c=context(t);c['code_binding']['engine/fem_adapter.py']='invalid';self.assertEqual(evaluate(c,{})['category'],'EXECUTION_ERROR')
 def test_input_rejection_cannot_be_scored(self):
  with tempfile.TemporaryDirectory() as t:
   c=context(t);c['compiled']['status']='REJECTED_INPUT';self.assertIsNone(certificate(c))
 def test_missing_or_unresolved_assembly_never_zero(self):
  with tempfile.TemporaryDirectory() as t:
   for status in ['EVALUATOR_ERROR','REJECTED_INPUT','NOT_EVALUATED']:
    c=context(t);c['job_results']['assembly_translation']['status']=status;self.assertIsNone(certificate(c))
   c=context(t);del c['job_results']['assembly_translation'];self.assertIsNone(certificate(c))
 def test_missing_compiled_coverage_not_empty_pass(self):
  with tempfile.TemporaryDirectory() as t:
   c=context(t);c['compiled']['jobs']=[j for j in c['compiled']['jobs'] if j['method']!='assembly_translation'];self.assertIsNone(certificate(c))
 def test_method_mismatch_or_duplicate_binding_rejected(self):
  with tempfile.TemporaryDirectory() as t:
   c=context(t);c['job_results']['assembly_tools']['method']='envelope';self.assertIsNone(certificate(c))
   c=context(t);c['compiled']['jobs'].append(copy.deepcopy(c['compiled']['jobs'][-1]));self.assertIsNone(certificate(c))
 def test_nonfem_scope_preserved(self):
  with tempfile.TemporaryDirectory() as t:
   c=context(t);c['scope']=c['compiled']['scope']='benchmark_no_torque';self.assertIsNone(certificate(c))
 def test_no_or_only_unrelated_failure_no_policy(self):
  with tempfile.TemporaryDirectory() as t:
   c=context(t);c['job_results']['assembly_tools']['verdict']='YES';self.assertIsNone(certificate(c))
   c['job_results']['bearing_support']['verdict']='NO';self.assertIsNone(certificate(c))
 def test_measured_fem_still_uses_original_admission(self):
  with tempfile.TemporaryDirectory() as t:
   c=context(t);c['job_results']['assembly_tools']['verdict']='YES'
   with patch('fem_adapter.admission',return_value=(None,[{'reason':'actual numerical readiness remains unresolved'}])) as a:r=evaluate(c,{})
   a.assert_called_once_with(c,independent=True);self.assertEqual(r['category'],'PIPELINE_GAP');self.assertIsNone(r['verdict'])
 def execute(self,t):
  c=context(t);source=copy.deepcopy(c['job_results'])
  c['compiled']['jobs'].append(dict(id='all_component_static_strength',method='all_component_static_strength',arguments={},source_path='test'))
  def module(name):
   if name=='fem_adapter':return types.SimpleNamespace(evaluate=lambda ctx,args:result(ctx))
   methods={}
   for j in c['compiled']['jobs']:
    mod,func=METHODS[j['method']]['handler'].split(':')
    if mod==name:
     row=source[j['id']]
     methods[func]=lambda *_,row=row:answer(row['verdict'],row['id'],row['evidence'])
   return types.SimpleNamespace(**methods)
  with patch('execution.execution_plan',side_effect=lambda compiled:compiled['jobs']),patch('execution.importlib.import_module',side_effect=module):raw=execute_jobs(c['compiled'],c)
  return c,raw
 def test_executor_records_policy_without_strength_failure(self):
  with tempfile.TemporaryDirectory() as t:
   c,raw=self.execute(t);self.assertEqual(raw['status'],'COMPLETE');self.assertEqual(raw['policy_decisions'],['all_component_static_strength']);self.assertEqual(raw['demonstrated_failures'],['assembly_tools'])
   strength=raw['results'][-1];self.assertIsNone(strength['physical_strength_verdict']);self.assertEqual(strength['decision_basis'],'BENCHMARK_POLICY')
 def test_score_rows_keep_zero_separate_from_stress(self):
  with tempfile.TemporaryDirectory() as t:
   c,raw=self.execute(t)
   # Synthetic inventory is intentionally absent here; dimensional rows remain
   # unknown while the assembly and strength score consequences are decided.
   raw['results']=[x for x in raw['results'] if x['id']!='inventory']
   r=assemble(raw,c);rows={x['id']:x for x in r['criteria']}
   self.assertEqual(rows['AS-01']['points'],0);self.assertEqual(rows['HC-05']['points'],0);self.assertEqual(rows['HC-05']['decision_basis'],'BENCHMARK_POLICY');self.assertIsNone(rows['HC-05']['physical_strength_verdict']);self.assertIsNone(r['score'])
 def test_complete_arithmetic_zeroes_exact_two_weights(self):
  for scope,maximum in [('benchmark',100.),('benchmark_no_torque',93.8)]:
   rows=scored_rows([dict(id=k,status='DECIDED',verdict='NO' if k in ('AS-01','HC-05') else 'YES',points=0 if k in ('AS-01','HC-05') else v['weight'],evidence={'internal':'test'}) for k,v in criteria_for_scope(scope).items()])
   r=criterion_report(rows,scope);self.assertAlmostEqual(r['score'],83.8);self.assertFalse(r['feasible'])
 def test_policy_not_accepted_for_other_job(self):
  from assembly_failure_policy import valid_result
  with tempfile.TemporaryDirectory() as t:
   c=context(t);r=result(c);self.assertFalse(valid_result(c,{'method':'manufacturing'},r));r['evidence']['physical_strength_verdict']='NO';self.assertFalse(valid_result(c,{'method':'all_component_static_strength'},r))
 def test_prior_or_designer_policy_certificate_not_read(self):
  with tempfile.TemporaryDirectory() as t:
   c=context(t);p=result(c);c['job_results']['assembly_tools']['verdict']='YES';c['documents']['claimed_policy']=p;c['prior_result']=p;self.assertIsNone(certificate(c))

if __name__=='__main__':unittest.main()
