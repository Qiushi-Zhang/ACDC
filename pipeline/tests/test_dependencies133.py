import copy,json,unittest
from pathlib import Path
from mechascent.release import imports
imports()
from dependency_rules import conjunction,resolve,blocked_jobs
from execution import criterion_report
from product_dimensions import verified
from partial_credit import certificate,validate
def yes():return dict(status='DECIDED',verdict='YES',evidence={'measured':True})
def no():return dict(status='DECIDED',verdict='NO',evidence={'distance_mm':2.})
def error():return dict(status='EVALUATOR_ERROR',verdict=None,error='RuntimeError',reason='mesh failed')
def trgap():return dict(status='EVALUATOR_ERROR',verdict=None,evidence={'category':'PIPELINE_GAP','evidence':{'dependency_requirements':['bearing_support']}})
class DependencyTests(unittest.TestCase):
 def test_necessary_failure_survives_independent_error(self):
  r=conjunction('HC-04',['output','access'],{'output':no(),'access':error()})
  self.assertEqual(r['verdict'],'NO');self.assertEqual(r['evidence']['incomplete'],['access']);self.assertFalse(r['measurement_coverage']['complete'])
 def test_unknown_never_zero_and_corrupt_no_never_zero(self):
  for r in (error(),dict(no(),error='IntegrityError'),dict(status='DECIDED',verdict='NO',evidence={})):
   self.assertEqual(conjunction('X',['a','b'],{'a':yes(),'b':r})['status'],'EVALUATOR_ERROR')
 def test_incomplete_support_design_failure_propagates(self):
  jobs={'bearing_support':no(),'transmission':trgap()}
  rows=[dict(id='HC-02',status='EVALUATOR_ERROR',verdict=None,evidence={'incomplete':['transmission']})]
  r=resolve(rows,jobs)[0];self.assertEqual(r['verdict'],'NO');self.assertEqual(r['decision_basis'],'BENCHMARK_POLICY')
  self.assertFalse(r['evidence']['measured']);self.assertEqual(r['evidence']['causes'][0]['result'],jobs['bearing_support'])
  self.assertEqual(rows[0]['status'],'EVALUATOR_ERROR')
 def test_complete_support_failure_still_usable(self):
  s=no();s['evidence']['matrix']={'bodies':['A'],'equalities':[[1]],'unilateral_rows':[]}
  self.assertNotIn('transmission',blocked_jobs({'bearing_support':s,'transmission':trgap()}))
 def test_wrong_ratio_does_not_block_inertia(self):
  tr=no();tr['evidence'].update(motion={'status':'COMPLETE'},geometry_failures=[])
  self.assertNotIn('transmission',blocked_jobs({'transmission':tr}))
 def test_solver_error_does_not_propagate(self):
  self.assertEqual(blocked_jobs({'bearing_support':error(),'transmission':trgap()}),{})
 def test_known_infeasibility_survives_unknown_total(self):
  row=dict(id='HC-03',**no());r=criterion_report([row])
  self.assertIsNone(r['score']);self.assertIs(r['feasible'],False);self.assertIn('HC-03',r['known_failed_criteria'])
 def test_partial_units_not_globally_zeroed(self):
  c=certificate('FR-02',[{'instance':'one','verdict':'YES','evidence':{'measured':True}},{'instance':'two','verdict':None,'evidence':{'missing':True}}],'a'*64)
  r=dict(id='FR-02',status='EVALUATOR_ERROR',verdict=None,evidence={'incomplete':['functional_stages']},partial_credit=c,points=c['points'],points_bounds=c['points_bounds'],score_status='UNRESOLVED')
  out=resolve([r],{'bearing_support':no(),'transmission':trgap()})[0]
  self.assertEqual(r,out);self.assertIsNone(validate(out));self.assertGreater(out['points_bounds'][0],0)
 def test_dimensions_bound_to_exact_product(self):
  ctx={'compiled':{'input_hashes':{'assembly.step':'a'*64}},'documents':{'design_manifest.json':{'instances':[{'instance_id':'arbitrary'}]}}}
  proof={'model':'step-product-dimensions-v1','source_sha256':'a'*64,'parts':[{'instance_id':'arbitrary','bbox_mm':[[0,0,-3],[1,1,69.7]],'radial_bounds':{'radius_lower_mm':1,'radius_upper_mm':1}}]}
  self.assertTrue(verified(proof,ctx))
  from benchmark_inventory import dimensional_objectives
  self.assertEqual(dimensional_objectives({'parts':proof['parts']})['height_points'],0)
  for key,value in [('source_sha256','b'*64),('parts',[])]:
   bad=copy.deepcopy(proof);bad[key]=value;self.assertFalse(verified(bad,ctx))
 def test_explicit_tool_rule_delivered(self):
  from mechascent.agent.preparation import packet_prompt
  from mechascent.config import ROOT
  packet=ROOT/'designer_packet';text,hashes=packet_prompt(packet,packet)
  self.assertIn('EVALUATOR_REQUIREMENTS133.txt',hashes);self.assertIn('measured FAR',text);self.assertIn('c + a*(h-dot(c,a)) + q',text)
if __name__=='__main__':unittest.main()
