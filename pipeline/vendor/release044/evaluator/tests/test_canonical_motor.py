import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_supplied_units import fixture,resolve

def sample():
 d=fixture();d.pop('contract_extensions.json')
 d['structural_interfaces.json']['nominal_inserts']=[]
 d['structural_interfaces.json']['connections']=[dict(id='joint',a='bodyX',b='rotX',mechanism='supplied_motor',free_dofs=['rz'],frame=dict(origin_mm=[0,0,0],axis=[0,0,1]))]
 return d

class CanonicalMotorTests(unittest.TestCase):
 def run_case(self,d):return resolve(d,{'assembly.step':'hash'},benchmark_motor=True)
 def test_canonical_without_extension_unchanged(self):
  d=sample();before=copy.deepcopy(d);r=self.run_case(d)
  self.assertFalse(r['issues']+r['capabilities']);self.assertEqual(d,before)
  self.assertEqual(len(r['motor_supports']),1);self.assertEqual(r['motor_supports'][0]['model'],'supplied-motor-revolute-v1')
 def test_extension_not_duplicated(self):
  d=fixture();d['structural_interfaces.json']['connections']=sample()['structural_interfaces.json']['connections']
  r=self.run_case(d);self.assertFalse(r['issues']+r['capabilities']);self.assertEqual(len(r['motor_supports']),1)
 def test_wrong_model_not_overridden(self):
  d=sample();d['design_manifest.json']['motor']['model']='other';r=self.run_case(d)
  self.assertFalse(r['motor_supports']);self.assertTrue(r['capabilities'])
 def test_wrong_roles_rejected(self):
  d=sample();d['design_manifest.json']['instances'][1]['roles']=['INPUT'];r=self.run_case(d)
  self.assertFalse(r['motor_supports']);self.assertTrue(r['issues'])
 def test_custom_unit_not_supported(self):
  d=sample();d['assembly_plan.json']['assembly_units'][0]['kind']='custom';r=self.run_case(d)
  self.assertFalse(r['motor_supports']);self.assertTrue(r['capabilities'])
 def test_duplicate_units_not_supported(self):
  d=sample();d['assembly_plan.json']['assembly_units']*=2;r=self.run_case(d)
  self.assertFalse(r['motor_supports']);self.assertTrue(r['capabilities'])
 def test_missing_or_duplicate_queries_not_supported(self):
  for queries in ([],sample()['rotational_support.json']['rotating']*2):
   d=sample();d['rotational_support.json']['rotating']=queries;r=self.run_case(d)
   self.assertFalse(r['motor_supports']);self.assertTrue(r['capabilities'])
 def test_external_endpoint_not_supported(self):
  d=sample();d['structural_interfaces.json']['connections'][0]['b']='external';r=self.run_case(d)
  self.assertFalse(r['motor_supports']);self.assertTrue(r['capabilities'])
 def test_reversed_query_not_inferred(self):
  d=sample();q=d['rotational_support.json']['rotating'][0];q['instance'],q['reference']=q['reference'],q['instance'];r=self.run_case(d)
  self.assertFalse(r['motor_supports']);self.assertTrue(r['issues'])
 def test_extra_freedom_not_supported(self):
  d=sample();d['structural_interfaces.json']['connections'][0]['free_dofs'].append('tz');r=self.run_case(d)
  self.assertFalse(r['motor_supports']);self.assertTrue(r['capabilities'])
 def test_invalid_connection_axes_rejected(self):
  for axis,origin in [([1,0,0],[0,0,0]),([0,0,1],[1,0,0]),([0,0,2],[0,0,0])]:
   d=sample();d['structural_interfaces.json']['connections'][0]['frame']=dict(axis=axis,origin_mm=origin);r=self.run_case(d)
   self.assertFalse(r['motor_supports']);self.assertTrue(r['issues'])
 def test_invalid_query_axis_rejected(self):
  d=sample();d['rotational_support.json']['rotating'][0]['axis']['origin_mm']=[1,0,0];r=self.run_case(d)
  self.assertFalse(r['motor_supports']);self.assertTrue(r['issues'])
 def test_axis_sign_and_axial_origin_equivalent(self):
  d=sample();d['structural_interfaces.json']['connections'][0]['frame']=dict(axis=[0,0,-1],origin_mm=[0,0,25]);r=self.run_case(d)
  self.assertFalse(r['issues']+r['capabilities']);self.assertEqual(len(r['motor_supports']),1)
if __name__=='__main__':unittest.main()
