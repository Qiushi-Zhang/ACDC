import sys,unittest,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
from supplied_units import resolve,NATIVE,MOTOR_GENERIC,BEARING_ALIAS
from logical_inventory import trace

def fixture():
 parts=[dict(instance_id='bodyX',roles=['MOTOR','MOTOR_STATOR','SUPPLIED']),dict(instance_id='rotX',roles=['MOTOR','MOTOR_ROTOR','SUPPLIED'])]
 axis=dict(origin_mm=[0,0,5],direction=[0,0,1]);native=dict(id='t',face='bodyX:Face1',installation_operation='put')
 ex=lambda id,doc,ptr,ids,faces,model:dict(id=id,document=doc,json_pointer=ptr,reason='Explicit nominal bought-unit representation',instance_ids=ids,face_refs=faces,physical_definition={'description':'test fixture physical definition'},nominal_model_requested=model)
 return {'design_manifest.json':dict(instances=parts,motor=dict(model='MAD 5008 EEE 240KV',instances=['bodyX','rotX'])),'structural_interfaces.json':dict(connections=[],nominal_inserts=[native]),'rotational_support.json':dict(rotating=[dict(id='q',instance='rotX',reference='bodyX',axis=axis)],bearings=[]),'assembly_plan.json':dict(assembly_units=[dict(id='purchased_X',kind='purchased',members=['bodyX','rotX'])],operations=[dict(id='put',instances=['bodyX','rotX'],process_type='translate')]),'contract_extensions.json':dict(assembly_step_sha256='hash',extensions=[ex('native','structural_interfaces.json','/nominal_inserts/0/installation_operation',['bodyX'],['bodyX:Face1'],NATIVE),ex('motor','rotational_support.json','/rotating/0',['rotX','bodyX'],['bodyX:Face1','rotX:Face1'],MOTOR_GENERIC)])}
class SuppliedTests(unittest.TestCase):
 def test_bearing_contract_only_accepts_bound_motor_adapter(self):
  from bearing_contract import validate_support
  d=fixture();q=d['rotational_support.json'];q.update(assembly_step_sha256='hash',stationary=['bodyX'],grounded=['bodyX'],hardware=[])
  c=dict(id='c',a='bodyX',b='rotX',mechanism='supplied_motor',free_dofs=['rz'],frame=dict(origin_mm=[0,0,0],axis=[0,0,1]));d['structural_interfaces.json']['connections']=[c]
  parts={p['instance_id']:p for p in d['design_manifest.json']['instances']}
  issues=[];gaps=[]
  d['_nominal_extensions']=resolve(d,{'assembly.step':'hash'})
  validate_support(d,parts,{'c':c},{'assembly.step':'hash'},lambda p,r:issues.append(r),gaps)
  self.assertFalse(issues+gaps)
  d['_nominal_extensions']['motor_supports']=[]
  validate_support(d,parts,{'c':c},{'assembly.step':'hash'},lambda p,r:issues.append(r),gaps)
  self.assertTrue(gaps)
 def test_full_task_binds_missing_model_without_changing_manifest(self):
  d=fixture();del d['design_manifest.json']['motor']['model'];before=copy.deepcopy(d['design_manifest.json'])
  r=resolve(d,{'assembly.step':'hash'},benchmark_motor=True)
  self.assertFalse(r['issues']+r['capabilities']);self.assertEqual(len(r['motor_supports']),1)
  self.assertEqual(d['design_manifest.json'],before);self.assertEqual(r['model_binding']['source'],'published_full_benchmark_task')
 def test_nonbenchmark_missing_model_not_defaulted(self):
  d=fixture();del d['design_manifest.json']['motor']['model'];r=self.get(d)
  self.assertFalse(r['motor_supports']);self.assertTrue(r['capabilities'])
 def test_explicit_other_model_never_overridden(self):
  d=fixture();d['design_manifest.json']['motor']['model']='other'
  r=resolve(d,{'assembly.step':'hash'},benchmark_motor=True)
  self.assertFalse(r['motor_supports']);self.assertTrue(r['capabilities']);self.assertFalse(r['issues'])
 def test_full_default_does_not_excuse_wrong_roles(self):
  d=fixture();del d['design_manifest.json']['motor']['model'];d['design_manifest.json']['instances'][1]['roles']=['INPUT']
  r=resolve(d,{'assembly.step':'hash'},benchmark_motor=True);self.assertTrue(r['issues']);self.assertFalse(r['motor_supports'])
 def test_motor_alias_requires_resolved_unit_and_preserves_constraint_fields(self):
  d=fixture();c=dict(id='c',a='rotX',b='bodyX',mechanism='supplied_motor_internal_revolute',free_dofs=['rz'],mating_faces=[['rotX:Face1','bodyX:Face1']])
  d['structural_interfaces.json']['connections']=[c];r=self.get(d)
  self.assertFalse(r['issues']+r['capabilities']);self.assertEqual(c['mechanism'],'supplied_motor');self.assertEqual(c['free_dofs'],['rz'])
 def test_motor_alias_cannot_attach_external_part(self):
  d=fixture();c=dict(id='c',a='rotX',b='external',mechanism='supplied_motor_internal_revolute',free_dofs=['rz'])
  d['structural_interfaces.json']['connections']=[c];r=self.get(d)
  self.assertEqual(c['mechanism'],'supplied_motor_internal_revolute');self.assertTrue(r['capabilities'])
 def test_motor_alias_cannot_change_declared_freedom(self):
  d=fixture();c=dict(id='c',a='rotX',b='bodyX',mechanism='supplied_motor_internal_revolute',free_dofs=['rz','tz'])
  d['structural_interfaces.json']['connections']=[c];r=self.get(d)
  self.assertEqual(c['mechanism'],'supplied_motor_internal_revolute');self.assertTrue(r['capabilities'])
 def get(self,d=None):return resolve(d or fixture(),{'assembly.step':'hash'})
 def test_names_are_not_hardcoded(self):
  r=self.get();self.assertFalse(r['issues']+r['capabilities']);self.assertEqual(r['motor_supports'][0]['rotor'],'rotX');self.assertEqual(r['native_threads'][0]['owner'],'bodyX')
 def test_exact_step_binding(self):
  d=fixture();d['contract_extensions.json']['assembly_step_sha256']='wrong';self.assertTrue(self.get(d)['issues'])
 def test_bad_receiver_face_binding(self):
  d=fixture();d['contract_extensions.json']['extensions'][0]['face_refs']=['rotX:Face1'];self.assertTrue(self.get(d)['issues'])
 def test_external_part_does_not_gain_motor_support(self):
  d=fixture();d['design_manifest.json']['instances'][1]['roles']=['INPUT'];self.assertTrue(self.get(d)['issues'])
 def test_custom_unit_not_preinstalled_motor(self):
  d=fixture();d['assembly_plan.json']['assembly_units'][0]['kind']='custom';self.assertTrue(self.get(d)['capabilities'])
 def test_other_motor_requires_model_adapter(self):
  d=fixture();d['design_manifest.json']['motor']['model']='different device';r=self.get(d);self.assertFalse(r['motor_supports']);self.assertFalse(r['native_threads'])
 def test_off_axis_declaration_rejected(self):
  d=fixture();d['rotational_support.json']['rotating'][0]['axis']['origin_mm']=[8,0,5];self.assertTrue(self.get(d)['issues'])
 def test_native_not_an_installed_insert_operation(self):
  d=fixture();d['assembly_plan.json']['operations'][0]['instances']=[];self.assertTrue(self.get(d)['issues'])
 def test_unknown_model_not_silently_interpreted(self):
  d=fixture();d['contract_extensions.json']['extensions'][0]['nominal_model_requested']='mysterious support';self.assertTrue(self.get(d)['capabilities'])
 def test_bearing_alias_needs_matching_ring_pair(self):
  d=fixture();d['structural_interfaces.json']['connections']=[dict(id='b',a='bodyX',b='rotX',mechanism=BEARING_ALIAS)];self.assertTrue(self.get(d)['issues'])
 def test_bearing_alias_preserves_declared_mechanics(self):
  d=fixture();d['structural_interfaces.json']['connections']=[dict(id='b',a='bodyX',b='rotX',mechanism=BEARING_ALIAS)];d['rotational_support.json']['bearings']=[dict(bearing_id='B',type='single_row_deep_groove',inner_ring={'instance':'rotX'},outer_ring={'instance':'bodyX'})]
  r=self.get(d);self.assertEqual(d['structural_interfaces.json']['connections'][0]['mechanism'],'rolling_bearing');self.assertEqual(len(r['aliases']),1)
 def test_native_lifecycle_available_only_with_receiver(self):
  def op(id,body,path,kind):return dict(id=id,instances=[body],translation_path=path,process_type=kind,depends_on=[],requires_connections=[],removes_connections=[],establishes_connections=[],contact_interface_ids=[])
  p=dict(resources=[],assembly_units=[],initial_states={'body':dict(presence='staged',offset_mm=[0,0,10]),'screw':dict(presence='staged',offset_mm=[0,0,10])},final_requirements=dict(occurrences=['body','screw'],connections=[],logical_inserts=['thread']),operations=[op('put','body',[[0,0,10],[0,0,0]],'translate'),op('fasten','screw',[[0,0,10],[0,0,0]],'fasten')])
  insert=dict(id='thread',face='body:Face1',receiver_kind='native_thread',installation_operation='put');screw=dict(id='screw',insert_id='thread')
  r=trace(p,['body','screw'],{},[insert],[screw]);self.assertEqual(r['verdict'],'YES');self.assertEqual(r['evidence']['logical_insert_count'],0)
  p['operations'].reverse();r=trace(p,['body','screw'],{},[insert],[screw]);self.assertEqual(r['category'],'SUBMISSION_ERROR')
if __name__=='__main__':unittest.main()
