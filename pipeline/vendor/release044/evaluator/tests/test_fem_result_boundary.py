import unittest,sys,tempfile,copy
from pathlib import Path
import numpy as np
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'fem'))
from integrated import validate_case,NumericalValidationFailure
from criteria import decide
from config import PROFILE

def fixture(out,util=.5,rotation=.01):
 xyz=np.array([[0.,0,0],[1,0,0],[0,1,0],[0,0,1]])
 np.savez(out/'solid_field.npz',xyz=xyz,tets=np.array([[0,1,2,3]]),displacement_mm=np.zeros((4,3)),stress_MPa=np.zeros((1,6)),principal_MPa=np.zeros((1,3)),von_mises_MPa=np.array([1.]),utilization=np.array([util]),reaction_N=np.zeros((4,3)),applied_N=np.zeros((4,3)))
 decision=decide(True,util,rotation,.001,.119375)
 return dict(profile=PROFILE,input_torque_Nm=.119375,parts=[dict(part='solid',nodes=4,elements=1,equilibrium_relative_residual=0.,mesh_volume_relative_error=0.,max_utilization=util,max_von_mises_MPa=1.,body_rotation_rad=rotation,elastic_displacement_span_fraction=.001)],checks={**{k:0. for k in ('interface_relative_residual','rigid_equilibrium_relative_residual','energy_relative_error','force_relative_error','moment_relative_error')},'max_motor_rotation_rad':rotation},gear_normal_forces=[{'normal_force_N':1}],numerical_valid=True,strength_decision=decision,status=decision['status'])

class FieldBoundary(unittest.TestCase):
 def test_pass_and_overload_with_deformation_warning_preserved(self):
  with tempfile.TemporaryDirectory() as t:
   for u,r in [(.5,.01),(2.,.01),(.5,.2)]:
    c=fixture(Path(t),u,r);validate_case(c,{'solid'},1,Path(t))
    self.assertEqual(c['status'],'PASS' if u<=1 else 'FAIL')
    self.assertEqual(bool(c['strength_decision']['regime_warnings']),r>=.1)
 def test_missing_extra_duplicate_stress_parts(self):
  with tempfile.TemporaryDirectory() as t:
   c=fixture(Path(t))
   for expected in ({'solid','missing'},set(),{'extra'}):
    with self.assertRaises(ValueError):validate_case(c,expected,1,Path(t))
   c['parts']*=2
   with self.assertRaises(ValueError):validate_case(c,{'solid'},1,Path(t))
 def test_wrong_load_and_profile(self):
  with tempfile.TemporaryDirectory() as t:
   for key,value in [('input_torque_Nm',.01),('profile','other')]:
    c=fixture(Path(t));c[key]=value
    with self.assertRaises(ValueError):validate_case(c,{'solid'},1,Path(t))
 def test_numerical_residual_never_failure(self):
  with tempfile.TemporaryDirectory() as t:
   c=fixture(Path(t),2);c['checks']['energy_relative_error']=1e-3
   with self.assertRaises(ValueError):validate_case(c,{'solid'},1,Path(t))
 def test_missing_and_nonfinite_field(self):
  with tempfile.TemporaryDirectory() as t:
   c=fixture(Path(t));p=Path(t)/'solid_field.npz';p.unlink()
   with self.assertRaises(NumericalValidationFailure):validate_case(c,{'solid'},1,Path(t))
   fixture(Path(t));data=dict(np.load(p));data['utilization'][0]=np.nan;np.savez(p,**data)
   with self.assertRaises(ValueError):validate_case(c,{'solid'},1,Path(t))
 def test_resource_limit_does_not_become_zero(self):
  with tempfile.TemporaryDirectory() as t:
   c=fixture(Path(t));c['parts'][0]['nodes']=180001
   with self.assertRaises(ValueError):validate_case(c,{'solid'},1,Path(t))
 def test_tensile_gear_contact_and_fabricated_failure(self):
  with tempfile.TemporaryDirectory() as t:
   c=fixture(Path(t));c['gear_normal_forces'][0]['normal_force_N']=-1
   with self.assertRaises(ValueError):validate_case(c,{'solid'},1,Path(t))
   c=fixture(Path(t));c['status']='FAIL'
   with self.assertRaises(ValueError):validate_case(c,{'solid'},1,Path(t))
if __name__=='__main__':unittest.main()
