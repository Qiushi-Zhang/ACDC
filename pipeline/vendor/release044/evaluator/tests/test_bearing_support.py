"""Actual STEP fixtures for support, not designer verdicts or historic edits."""
import sys,json,hashlib,tempfile,unittest,copy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'engine'))
import bootstrap
bootstrap.activate()
import FreeCAD as A,Part,Import
from cad import objects
from compiler import compile_submission
from worker import run
from bearing_support import evaluate

def annulus(r0,r1,z,h):return Part.makeCylinder(r1,h,A.Vector(0,0,z)).cut(Part.makeCylinder(r0,h,A.Vector(0,0,z)))
def pick(sh,n,kind,r=None,z=None):
 found=[]
 for i,f in enumerate(sh[n].Faces,1):
  if type(f.Surface).__name__!=kind:continue
  if r is not None and abs(f.Surface.Radius-r)>1e-5:continue
  if z is not None and abs(f.CenterOfMass.z-z)>1e-5:continue
  found.append(n+':Face'+str(i))
 if len(found)!=1:raise ValueError(str((n,kind,r,z,found)))
 return found[0]
def build(dest,case='located',transform=False,rename=False):
 dest.mkdir(parents=True)
 zs=[2,12] if case!='single_bearing' else [2]
 sh={'shaft':Part.makeCylinder(3,20),'housing':annulus(5,7,0,20)}
 for i,z in enumerate(zs):
  sh['I'+str(i)]=annulus(3,3.5,z,3);sh['O'+str(i)]=annulus(4.5,5,z,3)
  for owner,r0,r1 in [('shaft',3,3.5),('housing',4.5,5)]:
   positions=[z-1,z+3]
   if case=='axial_escape' and owner=='shaft':positions=[z-1]
   if case in ('floating','unbounded_float') and i==1:positions=[z-2,z+4] if case=='floating' else []
   if case in ('sandwich','remote_screw','loose_retainer') and owner=='shaft' and i==1:positions=[z-1]
   for s in positions:sh[owner]=sh[owner].fuse(annulus(r0,r1,s,1)).removeSplitter()
 if case=='rubbing_thrust':sh['shaft']=sh['shaft'].fuse(Part.makeCylinder(7,1,A.Vector(0,0,-1))).removeSplitter()
 if case=='loose_seat':
  # Preserve shoulders while shrinking the actual shaft seat; gross radial gap.
  sh['shaft']=sh['shaft'].cut(annulus(0.5,3,2,3))
 if case in ('sandwich','remote_screw'):
  sh['shaft']=sh['shaft'].common(Part.makeCylinder(8,15)).cut(Part.makeCylinder(1,6,A.Vector(0,0,9)))
  cone=Part.makeCone(1,2,1,A.Vector(0,0,16))
  sh['screw']=Part.makeCylinder(1,6.5,A.Vector(0,0,9.5)).fuse(cone)
  sh['washer']=annulus(1,3.5,15,2).cut(cone)
 if case=='loose_retainer':sh['collar']=annulus(3,3.5,15,1)
 doc=A.newDocument('BearingFixture');features=[]
 for n,s in sh.items():
  o=doc.addObject('PartDesign::Feature',n);o.Label=n;o.Shape=s;features.append(o)
 Import.export(features,str(dest/'assembly.step'));A.closeDocument(doc.Name);sh=objects(dest/'assembly.step')
 digest=lambda:hashlib.sha256((dest/'assembly.step').read_bytes()).hexdigest()
 si=dict(profile_version='mechascent-v2.0',assembly_step_sha256=digest(),connections=[])
 fits=[]
 def connection(key,a,b,refs,mechanism='interference_fit',axis=[0,0,1],origin=[0,0,0],hardware=[]):
  si['connections'].append(dict(id=key,a=a,b=b,mechanism=mechanism,mating_faces=[refs],free_dofs=[],frame=dict(origin_mm=origin,axis=axis),hardware=hardware,fit_ids=[key] if mechanism=='interference_fit' else [],assembly_operation_ids=[]))
  if mechanism=='interference_fit':fits.append(dict(interface_id=key,face_ids=refs))
 r=dict(units='mm',assembly_step_sha256=digest(),nominal_model='bearing-support-rigid-v1',grounded=['housing'],stationary=['housing'],rotating=[dict(id='spin',instance='shaft',reference='housing',axis=dict(origin_mm=[0,0,0],direction=[0,0,1]))],hardware=[],bearings=[])
 for i,z in enumerate(zs):
  bearing=dict(bearing_id='B'+str(i),type='single_row_deep_groove',axis=dict(origin_mm=[0,0,z+1.5],direction=[0,0,1]))
  for prefix,owner,rad in [('I','shaft',3),('O','housing',5)]:
   n=prefix+str(i);key='seat'+n
   # Floating owners have one longer cylindrical face. Select by axial span.
   rf=pick(sh,n,'Cylinder',r=rad)
   ownerfaces=[(j,f) for j,f in enumerate(sh[owner].Faces,1) if type(f.Surface).__name__=='Cylinder' and abs(f.Surface.Radius-(.5 if case=='loose_seat' and n=='I0' else rad))<1e-5 and f.BoundBox.ZMin<=z+1e-5 and f.BoundBox.ZMax>=z+3-1e-5]
   assert len(ownerfaces)==1,(n,ownerfaces)
   of=owner+':Face'+str(ownerfaces[0][0]);connection(key,n,owner,[rf,of])
   bearing['inner_ring' if prefix=='I' else 'outer_ring']=dict(instance=n,owner=owner,seat_connection=key,axial_mode='floating' if case in ('floating','unbounded_float') and i==1 else 'located')
  r['bearings'].append(bearing)
 if case=='outer_rotates':
  r['grounded']=['shaft'];r['stationary']=['shaft'];r['rotating']=[dict(id='outer_spin',instance='housing',reference='shaft',axis=dict(origin_mm=[0,0,0],direction=[0,0,1]))]
 if case=='loose_retainer':
  of=next('shaft:Face'+str(i) for i,f in enumerate(sh['shaft'].Faces,1) if type(f.Surface).__name__=='Cylinder' and abs(f.Surface.Radius-3)<1e-5 and f.BoundBox.ZMin<=15 and f.BoundBox.ZMax>=16)
  connection('collar_seat','collar','shaft',[pick(sh,'collar','Cylinder',r=3),of]);r['rotating'].append(dict(id='collar_spin',instance='collar',reference='housing',axis=dict(origin_mm=[0,0,0],direction=[0,0,1])))
 if case in ('sandwich','remote_screw'):
  sf=pick(sh,'screw','Cylinder',r=1);rf=pick(sh,'shaft','Cylinder',r=1)
  contacts=[[pick(sh,'screw','Cone'),pick(sh,'washer','Cone')],[pick(sh,'washer','Plane',z=15),pick(sh,'I1','Plane',z=15)],[pick(sh,'I1','Plane',z=12),pick(sh,'shaft','Plane',z=12)]]
  connection('retain','I1','shaft',contacts[-1],'bolted',axis=[0,0,-1],hardware=['screw','washer'])
  connection('washer_pilot','washer','screw',[pick(sh,'washer','Cylinder',r=1),sf])
  tools=json.loads((ROOT/'reference/baseline_mechanism_v2/tools.json').read_text())['tools']
  si['nominal_inserts']=[dict(id='insert',face=rf,insertion_axis=[0,0,-1],thread='M2',insert_length_mm=3,installed_offset_mm=0,through=False,installation_operation='install',purchase_unit='M2insert')]
  si['installed_screws']=[dict(id='screw',insert_id='insert',head=dict(screw='screw',shank_face=sf,head_face=contacts[0][0],seat_face=contacts[0][1],thread='M2'),thread=dict(screw_face=sf,receiver_face=rf,insertion_axis=[0,0,-1],screw_thread='M2',receiver_thread='M2',through=False),driver=dict(drive_id='HEX_1P5',tool_id='HEX_1P5',envelope=tools['HEX_1P5']))]
  si['clamp_stacks']=[dict(id='stack',connection_id='retain',screw='screw',receiver='shaft',target='I1',members=['screw','washer','I1','shaft'],axis=[0,0,-1],thread_faces=[sf,rf],contact_faces=contacts)]
  r['hardware']=['screw'];r['rotating'].append(dict(id='washer_spin',instance='washer',reference='housing',axis=dict(origin_mm=[0,0,0],direction=[0,0,1])))
 man=dict(instances=[dict(instance_id=n,roles=['BEARING'] if n.startswith(('I','O')) else ['FASTENER'] if n=='screw' else []) for n in sh])
 docs={'design_manifest.json':man,'structural_interfaces.json':si,'fit_table.json':{'records':fits},'rotational_support.json':r}
 if case=='remote_screw':
  sh['screw'].translate(A.Vector(0,0,100));sh['washer'].translate(A.Vector(0,0,100))
 if transform or rename or case=='remote_screw':
  # Export transformed geometry with the exact same face references re-identified
  # by preserved face order; topology is checked again by worker admission.
  placement=A.Placement(A.Vector(37,-19,23),A.Rotation(A.Vector(1,2,3),43)) if transform else A.Placement()
  names={n:'item_'+str(i) for i,n in enumerate(sorted(sh))} if rename else {n:n for n in sh}
  if transform:
   def point(p):return list(placement.multVec(A.Vector(*p)))
   def vector(v):return list(placement.Rotation.multVec(A.Vector(*v)))
   for c in si['connections']:c['frame']['origin_mm']=point(c['frame']['origin_mm']);c['frame']['axis']=vector(c['frame']['axis'])
   for b in r['bearings']:b['axis']['origin_mm']=point(b['axis']['origin_mm']);b['axis']['direction']=vector(b['axis']['direction'])
   for q in r['rotating']:q['axis']['origin_mm']=point(q['axis']['origin_mm']);q['axis']['direction']=vector(q['axis']['direction'])
  def renamevalue(x):
   if isinstance(x,str):
    if ':Face' in x:
     n,f=x.rsplit(':Face',1);return names.get(n,n)+':Face'+f
    return names.get(x,x)
   if isinstance(x,list):return [renamevalue(v) for v in x]
   if isinstance(x,dict):return {k:renamevalue(v) for k,v in x.items()}
   return x
  docs=renamevalue(docs);doc=A.newDocument('MovedFixture');features=[]
  for n,s in sh.items():
   s=s.copy();s.Placement=placement.multiply(s.Placement);o=doc.addObject('PartDesign::Feature',names[n]);o.Label=names[n];o.Shape=s;features.append(o)
  Import.export(features,str(dest/'assembly.step'));A.closeDocument(doc.Name)
  docs['structural_interfaces.json']['assembly_step_sha256']=digest();docs['rotational_support.json']['assembly_step_sha256']=digest()
 for n,d in docs.items():(dest/n).write_text(json.dumps(d,indent=2)+'\n')
 return docs

class BearingTests(unittest.TestCase):
 def check(self,case,expected,**kw):
  with tempfile.TemporaryDirectory() as t:
   s=Path(t)/'input';build(s,case,**kw);r=run(s,Path(t)/'output','bearing')
   detail=[{k:v for k,v in x.items() if k not in ['elapsed_seconds']} for x in r.get('results',[]) if x.get('status')!='DECIDED' or x.get('verdict')!=expected];self.assertEqual(r['status'],'COMPLETE',str(detail)[:7000]);self.assertEqual(r['verdict'],expected,str(detail)[:7000])
   self.assertTrue(r['source_unchanged']);return r
 def test_removed_assembly_fixture_is_not_product_support_or_obstruction(self):
  with tempfile.TemporaryDirectory() as t:
   source=Path(t)/'input';docs=build(source);sh=objects(source/'assembly.step')
   # This temporary tool occupies the protected bearing core in its storage CAD
   # pose. Assembly checks its actual state; bearing support uses product only.
   sh['temporary_press_tool']=Part.makeCylinder(8,20)
   r=evaluate(dict(shapes=sh,documents=docs),dict(support=docs['rotational_support.json']))
   self.assertEqual(r['verdict'],'YES',str(r)[:5000])
 def test_pilot_does_not_assume_staged_group_is_already_assembled(self):
  with tempfile.TemporaryDirectory() as t:
   source=Path(t)/'input';docs=build(source)
   parts=[p['instance_id'] for p in docs['design_manifest.json']['instances']]
   cons=[c['id'] for c in docs['structural_interfaces.json']['connections']]
   docs['design_manifest.json'].update(output_instance_id='shaft',output_insert_seat_ids=[])
   for c in docs['structural_interfaces.json']['connections']:c['assembly_operation_ids']=['move']
   docs['assembly_plan.json']=dict(resources=[],assembly_units=[],initial_states={n:dict(presence='staged',offset_mm=[0,0,30]) for n in parts},final_requirements=dict(occurrences=parts,connections=cons,logical_inserts=[]),operations=[dict(id='move',process_type='translate',instances=parts,translation_path=[[0,0,30],[0,0,0]],depends_on=[],requires_connections=[],removes_connections=[],establishes_connections=cons,contact_interface_ids=cons)])
   for n,d in docs.items():(source/n).write_text(json.dumps(d))
   r=run(source,Path(t)/'output','pilot')
   self.assertEqual(r['status'],'CAPABILITY_ERROR');self.assertIsNone(r['score']);self.assertTrue(r['source_unchanged'])
   self.assertIn('unverified multi-part group',r['issues']['evidence']['reason'])
 def test_explicit_extension_is_a_versioned_capability_case(self):
  with tempfile.TemporaryDirectory() as t:
   source=Path(t)/'input';docs=build(source);(source/'contract_extensions.json').write_text(json.dumps(dict(assembly_step_sha256=docs['rotational_support.json']['assembly_step_sha256'],extensions=[dict(id='unknown',document='rotational_support.json',json_pointer='/rotating/0',reason='Unimplemented test model',instance_ids=['shaft'],face_refs=['shaft:Face1'],physical_definition={'model':'test-only'},nominal_model_requested='unknown_test_model')])))
   r=run(source,Path(t)/'output','bearing');self.assertEqual(r['status'],'CAPABILITY_ERROR');self.assertIsNone(r['score']);self.assertIsNone(r['verdict'])
 def test_supplied_motor_joint_is_measured_and_does_not_support_external_parts(self):
  with tempfile.TemporaryDirectory() as t:
   source=Path(t)/'input';docs=build(source);sh=objects(source/'assembly.step')
   sh['purchased_base']=Part.makeCylinder(10,2,A.Vector(0,0,25))
   sh['purchased_rotor']=Part.makeCylinder(9,2,A.Vector(0,0,28))
   man=docs['design_manifest.json'];man['instances'] += [dict(instance_id=n,roles=[]) for n in ['purchased_base','purchased_rotor']]
   r=docs['rotational_support.json'];r['grounded'].append('purchased_base');r['stationary'].append('purchased_base');r['rotating'].append(dict(id='motor',instance='purchased_rotor',reference='purchased_base',axis=dict(origin_mm=[0,0,0],direction=[0,0,1])))
   docs['_nominal_extensions']=dict(motor_supports=[dict(unit='purchased',rotor='purchased_rotor',stator='purchased_base',axis=r['rotating'][-1]['axis'])])
   ctx=dict(shapes=sh,documents=docs);result=evaluate(ctx,dict(support=r));self.assertEqual(result['verdict'],'YES',str(result)[:3000])
   # A separate part has not inherited the motor's support by naming or grouping.
   sh['external']=Part.makeCylinder(1,1,A.Vector(20,0,25));man['instances'].append(dict(instance_id='external',roles=[]));r['rotating'].append(dict(id='external',instance='external',reference='purchased_base',axis=dict(origin_mm=[20,0,25],direction=[0,0,1])))
   result=evaluate(ctx,dict(support=r));self.assertEqual(result['verdict'],'NO')
   sh['purchased_rotor'].translate(A.Vector(2,0,0));result=evaluate(ctx,dict(support=r));self.assertEqual(result['verdict'],'NO');self.assertIn('declared axis',result['evidence']['reason'])
 def test_located_two_bearings(self):self.check('located','YES')
 def test_outer_ring_owner_rotates_like_bearing_in_gear(self):self.check('outer_rotates','YES')
 def test_float_plus_locator(self):self.check('floating','YES')
 def test_shaft_axial_escape(self):
  r=self.check('axial_escape','NO');q=next(x for x in r['results'][-1]['evidence']['queries'] if x['id']=='spin');self.assertIn('tz-',q['unwanted_motion_witnesses'])
 def test_rubbing_thrust_not_bearing_support(self):
  r=self.check('rubbing_thrust','NO');self.assertTrue(r['results'][-1]['evidence']['rubbing_contacts'])
 def test_float_cannot_slide_off_seat(self):
  r=self.check('unbounded_float','NO');rows=r['results'][-1]['evidence']['ring_ownership'];self.assertTrue(any(q.get('axial_exit',{}).get('verdict')=='NO' for q in rows))
 def test_retention_gap_keeps_instantaneous_network_and_other_failure(self):
  from unittest.mock import patch
  from bearing_support import Gap
  with tempfile.TemporaryDirectory() as t:
   source=Path(t)/'input';docs=build(source,'unbounded_float');sh=objects(source/'assembly.step')
   ctx=dict(shapes=sh,documents=docs);args=dict(support=docs['rotational_support.json'])
   with patch('bearing_support.escape_certificate',side_effect=Gap('bounded search did not prove escape')):
    result=evaluate(ctx,args)
   self.assertEqual(result['category'],'PIPELINE_GAP');self.assertIn('matrix',result['evidence'])
   sh['unrestrained']=Part.makeCylinder(1,1,A.Vector(20,0,25));docs['design_manifest.json']['instances'].append(dict(instance_id='unrestrained',roles=[]))
   docs['rotational_support.json']['rotating'].append(dict(id='extra',instance='unrestrained',reference='housing',axis=dict(origin_mm=[20,0,25],direction=[0,0,1])))
   with patch('bearing_support.escape_certificate',side_effect=Gap('bounded search did not prove escape')):
    result=evaluate(ctx,args)
   self.assertEqual(result['verdict'],'NO');self.assertIn('matrix',result['evidence'])
   self.assertTrue(any(q['verdict'] is None for q in result['evidence']['ring_ownership']))
 def test_gross_seat_gap(self):self.check('loose_seat','NO')
 def test_single_row_tilt(self):
  r=self.check('single_bearing','NO');q=next(x for x in r['results'][-1]['evidence']['queries'] if x['id']=='spin');self.assertTrue(any(k.startswith(('rx','ry')) for k in q['unwanted_motion_witnesses']))
 def test_unsecured_retainer(self):self.check('loose_retainer','NO')
 def test_actual_screw_sandwich(self):self.check('sandwich','YES')
 def test_remote_screw(self):self.check('remote_screw','NO')
 def test_rigid_transform_and_rename(self):self.check('located','YES',transform=True,rename=True)
 def test_locked_rotation_is_not_a_supported_rotor(self):
  from support_network import Network
  net=Network({'base':[0,0,0],'rotor':[0,0,0]})
  net.joint('base',None,[0,0,1],[0,0,0],['tx','ty','tz','rx','ry','rz'],'ground')
  net.joint('rotor','base',[0,0,1],[0,0,0],['tx','ty','tz','rx','ry','rz'],'locked')
  q=net.query('spin','rotor','base',[0,0,1],[0,0,0],['rz'],True)
  self.assertEqual(q['verdict'],'NO');self.assertFalse(q['intended_rotation']['1']['available'])
 def test_solver_failure_is_not_a_physical_no(self):
  from unittest.mock import patch
  with tempfile.TemporaryDirectory() as t:
   s=Path(t)/'input';build(s)
   with patch('support_network.linprog',side_effect=RuntimeError('deliberate offline solver fault')):
    r=run(s,Path(t)/'result','bearing')
   self.assertEqual(r['status'],'EVALUATOR_ERROR');self.assertIsNone(r['verdict'])
 def test_designer_pass_flags_cannot_override_escape(self):
  with tempfile.TemporaryDirectory() as t:
   s=Path(t)/'input';d=build(s,'axial_escape');d['rotational_support.json'].update(verdict='YES',all_supported=True)
   (s/'rotational_support.json').write_text(json.dumps(d['rotational_support.json']));r=run(s,Path(t)/'result','bearing')
   self.assertEqual(r['verdict'],'NO')
 def test_motion_inventory_cannot_omit_rotor(self):
  with tempfile.TemporaryDirectory() as t:
   s=Path(t)/'input';d=build(s);d['rotational_support.json']['rotating']=[];(s/'rotational_support.json').write_text(json.dumps(d['rotational_support.json']))
   self.assertEqual(compile_submission(s,'bearing')['status'],'REJECTED_INPUT')
 def test_unrecognized_bearing_not_physical_no(self):
  with tempfile.TemporaryDirectory() as t:
   s=Path(t)/'input';d=build(s);d['rotational_support.json']['bearings'][0]['type']='spherical_roller';(s/'rotational_support.json').write_text(json.dumps(d['rotational_support.json']))
   self.assertEqual(compile_submission(s,'bearing')['status'],'CAPABILITY_ERROR')
if __name__=='__main__':unittest.main(verbosity=2)
