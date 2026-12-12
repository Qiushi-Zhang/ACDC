import unittest,copy,sys,tempfile,json,os
from pathlib import Path
from unittest.mock import patch
R=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(R/'engine'),str(R/'fem'),str(R/'tests')]
from fem_adapter import admission,MECHANICAL,MANDATORY
from full_format import adapt
from supplied_units import resolve
from test_supplied_units import fixture
from registry import scoring_profile,criteria_for_scope
from score_fixture import scored_rows
from execution import criterion_report
from runtime_env import clean_env
from criteria import decide

def sample():
 d=fixture();m=d['design_manifest.json'];del m['motor']['model']
 for p in m['instances']:p['material']='supplied_motor'
 m['instances'] += [dict(instance_id=n,roles=[],material='PLA') for n in ('base','output')]
 m.update(axis=dict(origin_mm=[0,0,0],direction=[0,0,1]),ground_interface={'inserts':['g'+str(i) for i in range(4)]},output_instance_id='output',output_insert_seat_ids=['output:Face'+str(i+1) for i in range(4)])
 d['structural_interfaces.json']['nominal_inserts'] += [dict(id='g'+str(i),face='base:Face'+str(i+1),installation_operation='place',receiver_kind='helical_insert') for i in range(4)]
 d['structural_interfaces.json']['connections']=[dict(id='motor',a='rotX',b='bodyX',mechanism='supplied_motor_internal_revolute',free_dofs=['rz'],frame=dict(origin_mm=[0,0,0],axis=[0,0,1]),mating_faces=[])]
 original=copy.deepcopy(d);interp=resolve(d,{'assembly.step':'hash'},benchmark_motor=True)
 assert not interp['issues']+interp['capabilities'],interp
 d['_nominal_extensions']=interp
 packet=dict(interpretation=interp,connections=d['structural_interfaces.json']['connections'],anchors=dict(base=['base:Face'+str(i+1) for i in range(4)],output=m['output_insert_seat_ids']))
 return d,{k.removesuffix('.json'):v for k,v in original.items()},packet

class Integration(unittest.TestCase):
 def test_full_default_motor_and_native_thread_adapt_without_input_edits(self):
  d,original,p=sample();before=copy.deepcopy(original);out,motors=adapt(original,p)
  self.assertEqual(original,before);self.assertEqual(motors,['bodyX','rotX']);self.assertEqual(out['structural_interfaces']['connections'][0]['mechanism'],'supplied_motor')
  self.assertEqual(p['interpretation']['native_threads'][0]['face'],'bodyX:Face1')
 def test_ordinary_supplied_motor_material_cannot_escape_stress(self):
  d,o,p=sample();o['design_manifest']['instances'][2]['material']='supplied_motor'
  with self.assertRaisesRegex(ValueError,'Unsupported deformable'):adapt(o,p)
 def test_motor_role_spoof(self):
  d,o,p=sample();o['design_manifest']['instances'][2]['roles']=['MOTOR_ROTOR']
  with self.assertRaises(ValueError):adapt(o,p)
 def test_motor_alias_wrong_freedom(self):
  d,o,p=sample();p['connections'][0]['free_dofs']=['rz','tz']
  with self.assertRaises(ValueError):adapt(o,p)
 def test_alias_geometry_changed(self):
  d,o,p=sample();p['connections'][0]['frame']['origin_mm']=[1,0,0]
  with self.assertRaises(ValueError):adapt(o,p)
 def test_wrong_anchor_owner(self):
  d,o,p=sample();o['design_manifest']['output_insert_seat_ids'][0]='base:Face5';p['anchors']['output']=o['design_manifest']['output_insert_seat_ids']
  with self.assertRaises(ValueError):adapt(o,p)
 def test_wrong_anchor_split(self):
  d,o,p=sample();o['design_manifest']['ground_interface']['inserts']=o['design_manifest']['ground_interface']['inserts'][:3]
  with self.assertRaises(ValueError):adapt(o,p)
 def ctx(self,path):
  d,o,p=sample();jobs=[dict(id=m,method=m) for m in sorted(MANDATORY)]
  rows={j['id']:dict(id=j['id'],method=j['method'],status='DECIDED',verdict='YES',evidence={'certificate':'test-double'}) for j in jobs}
  rows['bearing_support']['evidence']['matrix']=dict(bodies=['base','output'],equalities=[[1]+[0]*11],unilateral_rows=[])
  rows['transmission']['evidence']=dict(measured_stages=[1,2],geometry_failures=[],motion={'status':'COMPLETE'})
  return dict(scope='benchmark',source=path,documents=d,code_binding={'engine/fem_adapter.py':__import__('hashlib').sha256((R/'engine/fem_adapter.py').read_bytes()).hexdigest()},compiled=dict(status='READY',scope='benchmark',jobs=jobs,input_hashes={}),job_results=rows)
 def test_unrelated_no_does_not_erase_fem(self):
  with tempfile.TemporaryDirectory() as td:
   c=self.ctx(td);c['compiled']['jobs'].append(dict(id='envelope',method='envelope'));c['job_results']['envelope']=dict(status='DECIDED',verdict='NO')
   self.assertIsNotNone(admission(c)[0])
 def test_wrong_ratio_alone_does_not_block(self):
  with tempfile.TemporaryDirectory() as td:
   c=self.ctx(td);c['job_results']['transmission']['verdict']='NO';self.assertIsNotNone(admission(c)[0])
 def test_mechanical_gap_not_zero(self):
  with tempfile.TemporaryDirectory() as td:
   c=self.ctx(td);c['job_results']['bearing_support']['status']='EVALUATOR_ERROR';p,g=admission(c);self.assertIsNone(p);self.assertTrue(g)
 def test_mechanical_no_not_strength_no(self):
  with tempfile.TemporaryDirectory() as td:
   c=self.ctx(td);c['job_results']['external_mounting']['verdict']='NO';self.assertIsNone(admission(c)[0])
 def test_missing_prerequisite_not_report_authorized(self):
  with tempfile.TemporaryDirectory() as td:
   c=self.ctx(td);del c['job_results']['inventory'];c['prior_result']={'status':'COMPLETE','verdict':'YES'};self.assertIsNone(admission(c)[0])
 def test_changed_input_or_evaluator(self):
  with tempfile.TemporaryDirectory() as td:
   c=self.ctx(td);c['compiled']['input_hashes']={'assembly.step':'fake'}
   with self.assertRaises(ValueError):admission(c)
   c['compiled']['input_hashes']={};c['code_binding']['engine/fem_adapter.py']='fake'
   with self.assertRaises(ValueError):admission(c)
 def test_scope_cannot_inject_fem_into_nonfem(self):
  with tempfile.TemporaryDirectory() as td:
   c=self.ctx(td);c['scope']='benchmark_no_torque'
   with self.assertRaises(ValueError):admission(c)
 def test_scoring_profiles_100_and_93_8(self):
  for scope,count,total in [('benchmark',17,100),('benchmark_no_torque',16,93.8)]:
   criteria=criteria_for_scope(scope);self.assertEqual(len(criteria),count);self.assertAlmostEqual(scoring_profile(scope)['maximum_points'],total)
   rows=scored_rows([dict(id=k,status='DECIDED',verdict='YES',points=v['weight'],evidence={'test':'arithmetic'}) for k,v in criteria.items()])
   self.assertAlmostEqual(criterion_report(rows,scope)['score'],total)
   if scope=='benchmark':
    rows=[r for r in rows if r['id']!='HC-05'];self.assertIsNone(criterion_report(rows,scope)['score'])
 def test_runtime_drops_parent_python_loader_and_credentials(self):
  with tempfile.TemporaryDirectory() as td,patch.dict(os.environ,{'PYTHONHOME':'bad','LD_LIBRARY_PATH':'bad','ANTHROPIC_API_KEY':'test-not-real','OPENAI_API_KEY':'test-not-real'}):
   env=clean_env(td);self.assertFalse(set(env)&{'PYTHONHOME','LD_LIBRARY_PATH','ANTHROPIC_API_KEY','OPENAI_API_KEY'});self.assertEqual(env['OMP_NUM_THREADS'],'1')
 def test_nominal_failure_and_error_distinct(self):
  self.assertEqual(decide(True,2,.01,.001,.119375)['status'],'FAIL')
  self.assertEqual(decide(True,.5,.01,.001,.119375)['status'],'PASS')
  nominal=decide(True,.5,.2,.001,.119375)
  self.assertEqual(nominal['score'],6.2);self.assertTrue(nominal['regime_warnings'])
  self.assertFalse(nominal['physical_strength_certified'])
  self.assertIsNone(decide(False,2,.01,.001,.119375)['score'])
if __name__=='__main__':unittest.main()
