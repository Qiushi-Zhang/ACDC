"""Explicit policy change: deformation warnings cannot masquerade as solve errors."""
import copy,json,math,sys,unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(R/'fem'))
from criteria import decide
from config import PROFILE,STRESS_SCORING_POLICY
from evaluate import aggregate


class NominalStressPolicy(unittest.TestCase):
 def test_score_independent_of_finite_deformation_magnitude_for_both_signs(self):
  for sign in (-1,1):
   for utilization in (0.,.5,1.,1.000001,2.):
    for rotation,fraction in ((0.,0.),(.1,.05),(.4,.08),(2.,.3)):
     d=decide(True,utilization,rotation,fraction,sign*.119375)
     self.assertEqual(d['score'],6.2 if utilization<=1 else 0.)
     self.assertEqual(d['status'],'PASS' if utilization<=1 else 'FAIL')
     self.assertFalse(d['physical_strength_certified']);self.assertTrue(d['calibration_required'])

 def test_old_thresholds_retained_as_exact_diagnostic_boundaries(self):
  low=decide(True,.5,math.nextafter(.1,0),math.nextafter(.05,0),.119375)
  high=decide(True,.5,.1,.05,.119375)
  self.assertFalse(low['regime_warnings']);self.assertEqual(len(high['regime_warnings']),2)
  self.assertEqual(low['score'],high['score'])
  self.assertTrue(all(w['blocks_nominal_score'] is False for w in high['regime_warnings']))

 def test_numerical_failure_remains_unscored_even_with_nominal_overload(self):
  for util in (.5,2.):
   d=decide(False,util,.4,.2,.119375)
   self.assertEqual(d['status'],'NUMERICAL_ERROR');self.assertIsNone(d['score'])

 def test_nonfinite_or_invalid_quantities_do_not_receive_nominal_score(self):
  for i in range(4):
   for bad in (float('nan'),float('inf'),float('-inf'),True):
    args=[.5,.01,.001,.119375];args[i]=bad
    with self.assertRaises(ValueError):decide(True,*args)
  for args in ((-1,.01,.001,.1),(.5,-.01,.001,.1),(.5,.01,-.001,.1),(.5,.01,.001,0)):
   with self.assertRaises(ValueError):decide(True,*args)

 def test_scaled_overload_is_diagnostic_not_physical_failure(self):
  d=decide(True,2.,.4,.002,-.119375);w=d['failure_demonstration']
  self.assertEqual(d['status'],'FAIL');self.assertFalse(w['within_linear_regime'])
  self.assertAlmostEqual(w['max_utilization'],1.01);self.assertLess(w['input_torque_Nm'],0)
  self.assertFalse(w['physical_failure_certified'])

 def case(self,sign,util=2.,valid=True):
  d=decide(valid,util,.4,.002,sign*.119375)
  return dict(numerical_valid=valid,status=d['status'],strength_decision=d,input_torque_Nm=sign*.119375,
   parts=[dict(part='solid',nodes=4,elements=1,max_von_mises_MPa=10.,max_utilization=util)])

 def test_two_signed_case_aggregation_keeps_warning_and_exact_score(self):
  cases=[self.case(1,.5),self.case(-1,2.)];before=copy.deepcopy(cases);a=aggregate([(.6,cases)])
  self.assertEqual(cases,before);self.assertEqual(a['nominal_discrete_verdict'],'NO')
  self.assertEqual(a['nominal_discrete_score'],0.);self.assertEqual(len(a['levels'][0]['regime_warnings']),2)
  self.assertFalse(a['physical_strength_certified']);self.assertFalse(a['mesh_convergence']['established'])

 def test_invalid_signed_case_cannot_be_hidden_by_other_failure(self):
  a=aggregate([(.6,[self.case(1),self.case(-1,valid=False)])])
  self.assertIsNone(a['nominal_discrete_verdict']);self.assertIsNone(a['nominal_discrete_score'])

 def test_profile_and_model_policy_explicitly_identify_new_scoring_semantics(self):
  from general_model import POLICY
  p=json.loads((R/'fem/profile.json').read_text())
  self.assertEqual(p['profile'],PROFILE);self.assertEqual(p['scoring']['policy'],STRESS_SCORING_POLICY)
  self.assertTrue(POLICY['deformation_limits_are_diagnostic_only'])
  self.assertEqual(POLICY['stress_scoring_policy'],STRESS_SCORING_POLICY)
  self.assertNotIn('max_body_rotation_rad',p['valid_checks'])
  self.assertNotIn('max_elastic_displacement_span_fraction',p['valid_checks'])


if __name__=='__main__':unittest.main()
