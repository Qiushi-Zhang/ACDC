import sys,unittest
from unittest.mock import patch
from mechascent.config import ROOT
sys.path[:0]=[str(ROOT/'vendor/release044/evaluator/engine'),str(ROOT/'vendor/baseline')]
from stationary_certificate import METHOD,TOLERANCE
from benchmark_score import assemble
class IndependentStationary084Tests(unittest.TestCase):
 def case(self):
  proof=dict(method=METHOD,status='SUFFICIENT',tolerance=TOLERANCE,ground='base',queries=[dict(a='housing',reference='base',residuals=[0.]*6,verdict='YES')])
  support=dict(id='bearing_support',method='bearing_support',status='EVALUATOR_ERROR',verdict=None,evidence=dict(category='PIPELINE_GAP',evidence=dict(reason='seat unresolved',stationary_certificate=proof)))
  mount=dict(id='external_mounting',method='external_mounting',status='DECIDED',verdict='YES',evidence=dict(groups=[dict(kind='base',checks=[dict(category='ENGINEERING',verdict='YES')])]))
  return dict(scope='benchmark',results=[support,mount]),dict(documents={'rotational_support.json':dict(stationary=['housing'],grounded=['base'])})
 def evaluate(self,raw,ctx):
  with patch('partial_credit.attach',side_effect=lambda row,*args:row):return {c['id']:c for c in assemble(raw,ctx)['criteria']}
 def test_independent_stationary_pass_does_not_resolve_other_criteria(self):
  raw,ctx=self.case();out=self.evaluate(raw,ctx);self.assertEqual(out['FR-04']['verdict'],'YES')
  for k in ['RS-01','HC-02','FR-03','FR-02','HC-05','SO-INERTIA']:self.assertEqual(out[k]['status'],'EVALUATOR_ERROR',k)
 def test_incomplete_or_invalid_proof_does_not_gain_credit(self):
  for mutation in ['missing','population','residual','ground','status']:
   raw,ctx=self.case();p=raw['results'][0]['evidence']['evidence']['stationary_certificate']
   if mutation=='missing':p.clear()
   elif mutation=='population':p['queries']=[]
   elif mutation=='residual':p['queries'][0]['residuals'][0]=1e-4
   elif mutation=='ground':p['ground']='other'
   elif mutation=='status':p['status']='INCONCLUSIVE'
   self.assertEqual(self.evaluate(raw,ctx)['FR-04']['status'],'EVALUATOR_ERROR',mutation)
 def test_bad_mount_remains_fail_despite_stationary_proof(self):
  raw,ctx=self.case();raw['results'][1]['evidence']['groups'][0]['checks'][0]['verdict']='NO';self.assertEqual(self.evaluate(raw,ctx)['FR-04']['verdict'],'NO')

 def test_feedback_preserves_unknown_and_names_binding(self):
  from mechascent.feedback import make,render
  raw,ctx=self.case();raw['results'][0]['evidence']['evidence']['unresolved_seats']=[dict(connection='seat_x',faces=['clip:Face1','owner:Face2'],reason='No sufficient certificate',certificate_attempt={'matrix':[1,2]})]
  report={'score':None,'feasible':None,'criteria':[dict(id='RS-01',status='EVALUATOR_ERROR',verdict=None,points=None,evidence={'obligations':['bearing_support']})]}
  result=make(report,raw);row=result['criteria'][0]
  self.assertEqual(row['outcome_kind'],'EVALUATOR_ERROR');self.assertIsNone(row['points'])
  self.assertEqual(row['unresolved_seats'][0]['connection'],'seat_x')
  self.assertEqual(row['unresolved_seats'][0]['pointer'],'engineering_evidence.json#/results/0/evidence/evidence/unresolved_seats/0')
  self.assertIn('seat_x',render(result));self.assertNotIn('matrix',str(row['unresolved_seats']))
