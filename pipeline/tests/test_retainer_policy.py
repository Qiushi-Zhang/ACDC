import copy,unittest
from mechascent.release import imports
imports()
from retainer_installation_policy import apply,decisions,POLICY_ID,EXHAUSTED
from execution import criterion_report
from registry import CRITERIA

class RetainerPolicyTests(unittest.TestCase):
 def fixture(self):
  c=dict(id='clip_retention',a='clip',b='shaft',mechanism='split_ring_groove')
  op=dict(id='insert_clip',instances=['clip'],establishes_connections=['clip_retention'])
  r=dict(category='PIPELINE_GAP',verdict=None,predicate='reversible_installation',evidence=dict(connection=c['id'],reason=EXHAUSTED,attempts=[dict(radial_displacement_mm=.2,initial_deformation_clear=False,recovery_clear=True)]))
  return r,op,{c['id']:c}
 def test_supported_exhaustion_rejected_with_original_evidence(self):
  r,op,c=self.fixture();original=copy.deepcopy(r);result=apply(r,op,c)
  self.assertEqual(result['verdict'],'NO');self.assertEqual(result['evidence']['policy_id'],POLICY_ID)
  self.assertIsNone(result['evidence']['physical_installability_verdict']);self.assertEqual(r,original)
  self.assertEqual(result['evidence']['original_result'],original)
  self.assertEqual(len(decisions({'evidence':{'operations':[result]}})),1)
 def test_pass_and_measured_fail_unchanged(self):
  for verdict in ['YES','NO']:
   r,op,c=self.fixture();r.update(category='ENGINEERING',verdict=verdict)
   self.assertIs(apply(r,op,c),r)
 def test_unknown_model_geometry_or_empty_search_not_faked(self):
  for mode in ['reason','predicate','empty','mechanism','operation','moving']:
   r,op,c=self.fixture()
   if mode=='reason':r['evidence']['reason']='Unsupported geometry'
   if mode=='predicate':r['predicate']='different'
   if mode=='empty':r['evidence']['attempts']=[]
   if mode=='mechanism':c['clip_retention']['mechanism']='keyed_snap_fit'
   if mode=='operation':op['establishes_connections']=[]
   if mode=='moving':op['instances'].append('gear')
   self.assertIs(apply(r,op,c),r)
 def test_nested_kernel_and_submission_errors_stay_errors(self):
  for error in [dict(category='EXECUTION_ERROR'),dict(category='SUBMISSION_ERROR'),dict(error='RuntimeError'),dict(error_type='IntegrityError')]:
   r,op,c=self.fixture();r['evidence']['attempts'][0]['translation']=error
   self.assertIs(apply(r,op,c),r)
 def test_retention_assembly_fit_each_remain_hard_feasibility_constraints(self):
  from test_weighted_scoring_059 import WeightedScoring
  for failed in ['RS-01','AS-01','FIT-01']:
   rows=WeightedScoring().rows()
   next(r for r in rows if r['id']==failed)['verdict']='NO'
   report=criterion_report(rows,'benchmark')
   self.assertEqual(report['status'],'COMPLETE');self.assertEqual(report['score'],100-(3 if failed=='FIT-01' else 5))
   self.assertIs(report['feasible'],False)
 def test_feedback_rejection_not_hidden_by_operation_preview(self):
  from mechascent.feedback import make,render
  r,op,c=self.fixture();rejected=apply(r,op,c)['evidence']
  criterion=dict(id='AS-01',status='DECIDED',verdict='NO',points=0,decision_basis='BENCHMARK_POLICY',policy_id=POLICY_ID,evidence={'details':{'retainer_installation_rejections':[rejected]}})
  original=copy.deepcopy(criterion);summary=make({'criteria':[criterion]})
  self.assertEqual(criterion,original);self.assertEqual(summary['criteria'][0]['retainer_installation_rejections'][0]['ring'],'clip')
  self.assertIn('Replace or redesign',render(summary));self.assertIn('mandatory benchmark rejection',render(summary))
if __name__=='__main__':unittest.main()
