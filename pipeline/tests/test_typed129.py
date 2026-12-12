import copy,json,tempfile,unittest
from pathlib import Path
from mechascent.release import imports
from mechascent.config import ROOT,load
imports()
from typed_registry import VERSION,LAWS,bearing_locks
from typed_contract import validate
from typed_schemas import documents
from registry import CRITERIA

def sample():
 b=[dict(instance_id=n,body_class='mechanical_body',manufacturing='printed',roles=['CUSTOM_PRINTED'],material='PLA') for n in ['a','b']]
 c=dict(id='seat',a='a',b='b',mechanism='interference_fit',relation='prismatic',realization=LAWS['interference_fit']['realization'],free_dofs=['tz'],feature_ids=['fa','fb'],mating_faces=[['a:Face1','b:Face1']],frame=dict(origin_mm=[0,0,0],axis=[0,0,1],x_axis=[1,0,0]))
 return {'submission_contract.json':dict(version=VERSION,assembly_step_sha256='a'*64,features=[dict(id='f'+n,body=n,type='cylinder',faces=[n+':Face1']) for n in ['a','b']],assembly_path_model='piecewise_linear_translation_world_mm',holding_model='ideal_external_assembly_holding_only'),
 'design_manifest.json':dict(submission_version=VERSION,instances=b,axis=dict(origin_mm=[0,0,0],direction=[0,0,1])),
 'structural_interfaces.json':dict(connections=[c]),'rotational_support.json':dict(bearings=[]),'purchase_unit_groups.json':dict(units=[]),'assembly_plan.json':dict(operations=[])}

class TypedContract(unittest.TestCase):
 def test_valid_and_name_invariance(self):
  d=sample();self.assertEqual(validate(d,{'assembly.step':'a'*64}),[])
  raw=json.dumps(d).replace('a:Face1','planet_fake:Face1').replace('"a"','"planet_fake"').replace('"b"','"bearing_fake"').replace('b:Face1','bearing_fake:Face1')
  self.assertEqual(validate(json.loads(raw),{'assembly.step':'a'*64}),[])
 def test_unknown_tokens_and_false_role_rejected(self):
  for field,value in [('mechanism','Axial_Shoulder_Contact'),('relation','fixed'),('free_dofs',[]),('feature_ids',[]),('realization','trust_me')]:
   d=sample();d['structural_interfaces.json']['connections'][0][field]=value
   self.assertTrue(validate(d,{'assembly.step':'a'*64}),field)
  d=sample();d['design_manifest.json']['instances'][0]['roles']=['BEARING'];self.assertTrue(validate(d,{'assembly.step':'a'*64}))
 def test_hash_frame_missing_and_duplicate_features(self):
  d=sample();self.assertTrue(validate(d,{'assembly.step':'b'*64}))
  d['submission_contract.json']['features'].append(d['submission_contract.json']['features'][0]);self.assertTrue(validate(d,{'assembly.step':'a'*64}))
  d=sample();d['structural_interfaces.json']['connections'][0]['frame']['x_axis']=[0,0,1];self.assertTrue(validate(d,{'assembly.step':'a'*64}))
 def test_no_hidden_extensions_or_rotational_paths(self):
  d=sample();d['contract_extensions.json']={};self.assertTrue(validate(d,{'assembly.step':'a'*64}))
  d=sample();d['assembly_plan.json']['operations']=[dict(id='rotate',process_type='translate',rotation_path=[])];self.assertTrue(validate(d,{'assembly.step':'a'*64}))
 def test_schema_registry_exports_match(self):
  for name,schema in documents().items():self.assertEqual(json.loads((ROOT/'designer_packet'/name.replace('.json','.schema.json')).read_text()),schema)
 def test_weights_exact(self):
  self.assertAlmostEqual(sum(v['weight'] for v in CRITERIA.values()),100)
  self.assertEqual(CRITERIA['FR-04']['weight'],3);self.assertEqual(CRITERIA['FIT-01']['weight'],3)
  self.assertEqual(CRITERIA['FR-02']['weight'],8.6);self.assertEqual(CRITERIA['SRC-01']['weight'],5.95)
 def test_ball_unit_shared_revolute_law(self):
  self.assertEqual(bearing_locks(dict(type='single_row_deep_groove',internal_law='ideal_ball_bearing_revolute'),True),['tx','ty','tz','rx','ry'])
  with self.assertRaises(ValueError):bearing_locks(dict(type='crossed_roller',internal_law='ideal_ball_bearing_revolute'),True)
 def test_missing_contract_no_model_call(self):
  from mechascent.typed_evaluate import evaluate
  with tempfile.TemporaryDirectory() as t:
   src=Path(t)/'source';src.mkdir();c=load(ROOT/'config/typed-astra-low-129.json')
   class FailAPI:
    def request(self,*a,**kw):raise AssertionError('Paid call on format rejection')
   r=evaluate(src,Path(t)/'out',c,FailAPI(),{'openai':'unused'},False)
   self.assertEqual(r['score'],0);self.assertEqual(r['paid_calls'],0)
 def test_production_refuses_general_evaluator(self):
  from mechascent.evaluate import evaluate
  with self.assertRaisesRegex(ValueError,'typed_programmatic'):evaluate('none','none',{'evaluation_mode':'agent_led'})

 def test_legacy_launch_rejected_before_files_or_transport(self):
  from mechascent.experiment import Experiment
  with tempfile.TemporaryDirectory() as t:
   root=Path(t)/'never_created'
   with self.assertRaisesRegex(ValueError,'before any designer/API'):
    Experiment({'evaluation_mode':'agent_led'},{},root,Path(t)/'ledger',{})
   self.assertFalse(root.exists());self.assertFalse((Path(t)/'ledger').exists())
 def test_closed_authoritative_records_reject_alternate_constraint_fields(self):
  from schemas import validate as shape_validate
  schemas=documents();schema=schemas['structural_interfaces.json']['properties']['connections']['items']
  c=sample()['structural_interfaces.json']['connections'][0]
  c.update(hardware=[],fit_ids=[],assembly_operation_ids=[])
  self.assertEqual(shape_validate(c,schema),[])
  c['stiffness_override']=1e12
  self.assertTrue(any(x['reason']=='Unknown field in strict object' for x in shape_validate(c,schema)))
 def test_empty_printed_inventory_not_admitted(self):
  d=sample()
  for b in d['design_manifest.json']['instances']:b['manufacturing']='purchased';b['roles']=[]
  self.assertTrue(any('at least one printed' in e['reason'] for e in validate(d,{'assembly.step':'a'*64})))
