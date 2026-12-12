import sys,json,tempfile,unittest,hashlib,copy
from unittest.mock import patch
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'engine'))
import bootstrap
bootstrap.activate()
import FreeCAD as A,Part,Import
from cad import objects
from compiler import compile_submission
from worker import run
from sweep import pair
from adapters import output_inserts,envelope,installed_thread,nominal_receiver
from cad_predicates import fit,clamp_stack

def face(shapes,name,kind,z=None,radius=None):
 result=[]
 for i,f in enumerate(shapes[name].Faces,1):
  if type(f.Surface).__name__!=kind:continue
  if z is not None and abs(f.CenterOfMass.z-z)>1e-5:continue
  if radius is not None and abs(f.Surface.Radius-radius)>1e-5:continue
  result.append(name+':Face'+str(i))
 assert len(result)==1,result
 return result[0]

def fixture(dest):
 dest.mkdir();cone=Part.makeCone(2,1,1,A.Vector(0,0,-1))
 sh={'screw':Part.makeCylinder(1,7).fuse(cone),
  'washer':Part.makeCylinder(5,2,A.Vector(0,0,-1)).cut(Part.makeCylinder(1,2,A.Vector(0,0,-1))).cut(cone),
  'ring':Part.makeCylinder(4,3,A.Vector(0,0,1)).cut(Part.makeCylinder(3,3,A.Vector(0,0,1))),
  'base':Part.makeCylinder(6,3,A.Vector(0,0,4)).cut(Part.makeCylinder(1,3,A.Vector(0,0,4)))}
 doc=A.newDocument('Fixture');features=[]
 for name,s in sh.items():
  o=doc.addObject('PartDesign::Feature',name);o.Label=name;o.Shape=s;features.append(o)
 doc.recompute();Import.export(features,str(dest/'assembly.step'));A.closeDocument(doc.Name)
 sh=objects(dest/'assembly.step')
 f=lambda n,k,z=None,r=None:face(sh,n,k,z,r)
 thread=[f('screw','Cylinder',r=1),f('base','Cylinder',r=1)]
 contact=[[f('screw','Cone'),f('washer','Cone')],[f('washer','Plane',1),f('ring','Plane',1)],[f('ring','Plane',4),f('base','Plane',4)]]
 tools=json.loads((ROOT/'reference/baseline_mechanism_v2/tools.json').read_text())['tools']
 man={'instances':[{'instance_id':n,'roles':['FASTENER'] if n=='screw' else []} for n in sh]}
 si={'profile_version':'mechascent-v2.0','assembly_step_sha256':hashlib.sha256((dest/'assembly.step').read_bytes()).hexdigest(),
  'connections':[dict(id='retention',a='ring',b='base',mechanism='bolted',mating_faces=[contact[-1]],free_dofs=[],frame={'origin_mm':[0,0,4],'axis':[0,0,1]},hardware=['screw','washer'],fit_ids=[],assembly_operation_ids=['tighten'])],
  'nominal_inserts':[dict(id='insert',face=thread[1],insertion_axis=[0,0,1],thread='M2',insert_length_mm=3,installed_offset_mm=0,through=True,installation_operation='insert',purchase_unit='insert_sku')],
  'installed_screws':[dict(id='screw',insert_id='insert',
   head=dict(screw='screw',shank_face=thread[0],head_face=contact[0][0],seat_face=contact[0][1],thread='M2'),
   thread=dict(screw_face=thread[0],receiver_face=thread[1],insertion_axis=[0,0,1],screw_thread='M2',receiver_thread='M2',through=True),
   driver=dict(drive_id='HEX_1P5',tool_id='HEX_1P5',envelope=tools['HEX_1P5']))],
  'clamp_stacks':[dict(id='stack',connection_id='retention',screw='screw',receiver='base',target='ring',members=['screw','washer','ring','base'],axis=[0,0,1],thread_faces=thread,contact_faces=contact)]}
 for n,d in [('design_manifest.json',man),('structural_interfaces.json',si),('fit_table.json',{'records':[]})]:(dest/n).write_text(json.dumps(d))
 return sh,si

def assembly_plan(source):
 def op(key,member,path,process='translate',completes=[]):
  return dict(id=key,instances=[member],translation_path=path,process_type=process,depends_on=[],requires_connections=[],removes_connections=[],establishes_connections=completes,contact_interface_ids=[])
 base=op('base','base',[[0,0,20],[0,0,0]])
 insert=op('insert','insert',[[0,0,-3],[0,0,0]],'insert_install')
 insert.update(tool_axis=[0,0,-1],tool_tip_path=[[0,0,-100],[0,0,4]],tool_withdrawal_tip_path=[[0,0,7],[0,0,-100]])
 screw=op('tighten','screw',[[0,0,-20],[0,0,0]],'fasten',['retention'])
 screw.update(tool_axis=[0,0,-1],tool_tip_path=[[0,0,-100],[0,0,-21]],tool_withdrawal_tip_path=[[0,0,-1],[0,0,-100]])
 plan=dict(resources=[],assembly_units=[],initial_states={n:dict(presence='staged',offset_mm=[0,0,20 if n=='base' else -20]) for n in ['base','ring','washer','screw']},
  final_requirements={'occurrences':['base','ring','washer','screw'],'connections':['retention'],'logical_inserts':['insert']},
  operations=[base,insert,op('ring','ring',[[0,0,-20],[0,0,0]]),op('washer','washer',[[0,0,-20],[0,0,0]]),screw])
 (source/'assembly_plan.json').write_text(json.dumps(plan));return plan

class CADPipeline(unittest.TestCase):
 def test_tool_can_arrive_between_workspace_stations(self):
  from initial_layout import exterior_arrival
  from assembly import tool_shape
  spec=json.loads((ROOT/'reference/baseline_mechanism_v2/tools.json').read_text())['tools']['HEX_2P0']
  tool=tool_shape([0,0,0],[0,0,-1],spec)
  obstacles={'left':Part.makeBox(5,5,250,A.Vector(-100,-100,-200)),'right':Part.makeBox(5,5,250,A.Vector(100,100,-200))}
  from unittest.mock import patch
  with patch('initial_layout.exterior_stage',side_effect=AssertionError('Expensive fallback should not be needed')):
   r=exterior_arrival(tool,[0,0,0],obstacles)
  self.assertEqual(r['verdict'],'YES');self.assertIn('reverse_extraction_certificate',r['evidence'])
  obstacles['collision']=Part.makeBox(50,50,250,A.Vector(-25,-25,-200))
  r=exterior_arrival(tool,[0,0,0],obstacles);self.assertIsNone(r['verdict'])
 def test_tool_in_sealed_cavity_has_no_exterior_certificate(self):
  from initial_layout import exterior_arrival
  cage=Part.makeBox(10,10,10).cut(Part.makeBox(8,8,8,A.Vector(1,1,1)))
  r=exterior_arrival(Part.makeCylinder(.5,1),[5,5,5],{'cage':cage})
  self.assertIsNone(r['verdict']);self.assertEqual(r['category'],'PIPELINE_GAP')

 def test_axis_exterior_tool_uses_whole_body_bound(self):
  from initial_layout import exterior_arrival
  from unittest.mock import patch
  with patch('initial_layout.exterior_stage',side_effect=AssertionError('Expensive fallback should not be needed')):
   r=exterior_arrival(Part.makeBox(1,1,1),[20,0,0],{'box':Part.makeBox(10,10,10)})
  self.assertEqual(r['verdict'],'YES');self.assertEqual(r['evidence']['certificate']['method'],'whole-BRep-exterior-AABB-separation')

 def test_incoming_cannot_start_trapped_in_closed_cavity(self):
  from initial_layout import incoming
  cage=Part.makeBox(10,10,10).cut(Part.makeBox(8,8,8,A.Vector(1,1,1)))
  shapes={'shell':cage,'part':Part.makeBox(1,1,1,A.Vector(4,4,4))}
  op=dict(instances=['part'],translation_path=[[0,0,0],[0,0,1]])
  r=incoming(shapes,op,{'shell':[0,0,0]});self.assertEqual(r['category'],'PIPELINE_GAP');self.assertIsNone(r['verdict'])
 def test_incoming_between_spaced_obstacles_can_find_exterior_ray(self):
  from initial_layout import incoming
  shapes={'one':Part.makeBox(1,1,1,A.Vector(-5,-5,0)),'two':Part.makeBox(1,1,1,A.Vector(5,5,0)),'part':Part.makeBox(1,1,1)}
  op=dict(instances=['part'],translation_path=[[0,0,0],[0,0,1]])
  r=incoming(shapes,op,{'one':[0,0,0],'two':[0,0,0]});self.assertEqual(r['verdict'],'YES',r);self.assertIn('reverse_extraction_certificate',r['evidence'])

 def test_discontinuous_tools_rejected_before_geometry(self):
  with tempfile.TemporaryDirectory() as t:
   s=Path(t)/'source';fixture(s);plan=assembly_plan(s)
   plan['operations'][1]['tool_withdrawal_tip_path'][0]=[0,0,4]
   (s/'assembly_plan.json').write_text(json.dumps(plan))
   r=compile_submission(s,'assembly');self.assertEqual(r['status'],'REJECTED_INPUT')
   self.assertTrue(any('Discontinuous declared tool' in i['reason'] for i in r['issues']))
   r=run(s,Path(t)/'result','assembly');self.assertEqual(r['status'],'REJECTED_INPUT');self.assertIsNone(r['verdict']);self.assertIsNone(r['score'])
 def fit_motion_context(self,shaft_radius=1):
  shapes={'shaft':Part.makeCylinder(shaft_radius,3),'holder':Part.makeCylinder(2,3).cut(Part.makeCylinder(1,3))}
  refs=[face(shapes,'shaft','Cylinder',radius=shaft_radius),face(shapes,'holder','Cylinder',radius=1)]
  op=dict(id='move',instances=['shaft'],process_type='place',translation_path=[[0,0,10],[0,0,0]],contact_interface_ids=['seat'],establishes_connections=['seat'])
  plan=dict(resources=[],operations=[op],initial_states={'holder':dict(presence='present',offset_mm=[0,0,0]),'shaft':dict(presence='staged',offset_mm=[0,0,10])})
  return dict(shapes=shapes,documents={'assembly_plan.json':plan,'structural_interfaces.json':dict(connections=[dict(id='seat',mechanism='interference_fit',mating_faces=[refs])])})
 def test_zero_clearance_seat_uses_full_rigid_sweep(self):
  from adapters import assembly_translation
  ctx=self.fit_motion_context()
  with patch('adapters.assembly_state',return_value={'verdict':'YES'}):
   r=assembly_translation(ctx,{});self.assertEqual(r['verdict'],'YES',r)
   ctx['shapes']['obstacle']=Part.makeBox(4,4,1,A.Vector(-2,-2,5));ctx['documents']['assembly_plan.json']['initial_states']['obstacle']=dict(presence='present',offset_mm=[0,0,0])
   r=assembly_translation(ctx,{});self.assertEqual(r['verdict'],'NO',r)
 def test_negative_clearance_is_elastic_gap_not_rigid_no(self):
  from adapters import assembly_translation
  ctx=self.fit_motion_context(1.01)
  with patch('adapters.assembly_state',return_value={'verdict':'YES'}):
   r=assembly_translation(ctx,{});self.assertIsNone(r['verdict']);self.assertIn('Elastic',r['evidence']['operations'][0]['evidence']['reason'])
 def test_swept_bounds_use_complete_curve_and_complete_segment(self):
  from sweep import separated_bounds
  cylinder=Part.makeCylinder(5,2);obstacle=Part.makeBox(1,1,1,A.Vector(-.5,4,0))
  self.assertIsNone(separated_bounds(cylinder,obstacle,[0,0,-10],[0,0,10]))
  self.assertEqual(pair(cylinder,obstacle,[[0,0,-10],[0,0,10]])['verdict'],'NO')
  far=Part.makeBox(1,1,1,A.Vector(20,0,0));self.assertIsNotNone(separated_bounds(cylinder,far,[0,0,-10],[0,0,10]));self.assertEqual(pair(cylinder,far,[[0,0,-10],[0,0,10]])['verdict'],'YES')

 def initial_context(self,shapes,offsets=None,units=None):
  return dict(shapes=shapes,documents={'assembly_plan.json':dict(assembly_units=units or [],initial_states={n:dict(presence='present',offset_mm=(offsets or {}).get(n,[0,0,0])) for n in shapes})})
 def test_place_alias_keeps_all_translation_checks(self):
  from assembly_contract import replay
  with tempfile.TemporaryDirectory() as t:
   source=Path(t);p=assembly_plan(source)
   p['operations']=[o for o in p['operations'] if o['process_type']!='insert_install']
   p['operations'][0]['process_type']='place'
   # Alias does not waive teleportation or the rest of procedure validation.
   p['operations'][0]['translation_path'][0]=[99,0,0]
   r=replay(p,['base','ring','washer','screw'],{'retention':dict(members=['base','screw','washer','ring'],mechanism='bolted')})
   self.assertEqual(r['category'],'SUBMISSION_ERROR');self.assertTrue(any('Teleportation' in x['reason'] for x in r['evidence']['issues']))
 def test_initial_single_free_base(self):
  from initial_layout import certify
  ctx=self.initial_context({'base':Part.makeBox(10,10,10)})
  r=certify(ctx);self.assertEqual(r['verdict'],'YES');self.assertEqual(r['evidence']['free_base'],['base'])
 def test_initial_separated_bodies_are_not_required_to_have_install_operations(self):
  from initial_layout import certify
  from assembly_contract import replay
  ctx=self.initial_context({'one':Part.makeBox(1,1,1),'two':Part.makeBox(1,1,1,A.Vector(10,0,0))})
  plan=ctx['documents']['assembly_plan.json'];plan.update(resources=[],operations=[],final_requirements=dict(occurrences=['one','two'],connections=[]))
  cert=certify(ctx);self.assertEqual(cert['verdict'],'YES');self.assertEqual(len(cert['evidence']['peeling']),1)
  self.assertEqual(replay(plan,['one','two'],{},cert)['verdict'],'YES')
  plan['trusted_initial_certificate']=True
  self.assertIsNone(replay(plan,['one','two'],{})['verdict'])
  plan['initial_states']['two']['offset_mm']=[1,0,0]
  # Certificate must bind a snapshot, not mutable shared dictionaries.
  self.assertIsNone(replay(plan,['one','two'],{},cert)['verdict'])
 def test_initial_trapped_and_overlapping_parts_are_not_granted_yes(self):
  from initial_layout import certify
  cage=Part.makeBox(10,10,10).cut(Part.makeBox(8,8,8,A.Vector(1,1,1)))
  ctx=self.initial_context({'cage':cage,'inside':Part.makeBox(1,1,1,A.Vector(4,4,4))})
  self.assertEqual(certify(ctx)['category'],'PIPELINE_GAP')
  ctx['shapes']['inside']=Part.makeBox(2,2,2)
  self.assertEqual(certify(ctx)['category'],'PIPELINE_GAP')
 def test_initial_custom_unit_cannot_hide_preassembly(self):
  from initial_layout import certify
  ctx=self.initial_context({'a':Part.makeBox(1,1,1),'b':Part.makeBox(1,1,1)},units=[dict(id='claimed',kind='custom',members=['a','b'])])
  self.assertEqual(certify(ctx)['category'],'PIPELINE_GAP')
  ctx['documents']['assembly_plan.json']['assembly_units'][0]['kind']='purchased'
  self.assertEqual(certify(ctx)['category'],'PIPELINE_GAP')
 def test_initial_recognized_motor_unit_and_external_obstacle(self):
  from initial_layout import certify
  ctx=self.initial_context({'r':Part.makeCylinder(2,2),'s':Part.makeCylinder(3,3)},units=[dict(id='u',kind='purchased',members=['r','s'])])
  ctx['documents']['_nominal_extensions']={'motor_supports':[dict(unit='u',rotor='r',stator='s')]}
  self.assertEqual(certify(ctx)['verdict'],'YES')
  ctx['shapes']['external']=Part.makeBox(1,1,1)
  ctx['documents']['assembly_plan.json']['initial_states']['external']=dict(presence='present',offset_mm=[0,0,0])
  self.assertIsNone(certify(ctx)['verdict'])
  ctx['documents']['assembly_plan.json']['initial_states']['external']['offset_mm']=[100,0,0]
  self.assertEqual(certify(ctx)['verdict'],'YES')
 def test_initial_unit_cannot_split_offsets_or_presence(self):
  from initial_layout import certify
  ctx=self.initial_context({'r':Part.makeCylinder(2,2),'s':Part.makeCylinder(3,3)},units=[dict(id='u',kind='purchased',members=['r','s'])])
  ctx['documents']['_nominal_extensions']={'motor_supports':[dict(unit='u',rotor='r',stator='s')]}
  ctx['documents']['assembly_plan.json']['initial_states']['r']['offset_mm']=[0,0,10]
  self.assertEqual(certify(ctx)['category'],'SUBMISSION_ERROR')
  ctx['documents']['assembly_plan.json']['initial_states']['r']['presence']='staged'
  self.assertEqual(certify(ctx)['category'],'SUBMISSION_ERROR')
 def test_non_cylindrical_screw_tip_bottoming_is_checked(self):
  screw=Part.makeCylinder(1,6).fuse(Part.makeCone(1,.5,2,A.Vector(0,0,6)))
  receiver=Part.makeCylinder(4,4,A.Vector(0,0,4)).cut(Part.makeCylinder(1,3,A.Vector(0,0,4)))
  shapes={'screw':screw,'receiver':receiver}
  args=dict(screw_face=face(shapes,'screw','Cylinder',radius=1),receiver_face=face(shapes,'receiver','Cylinder',radius=1),insertion_axis=[0,0,1],screw_thread='M2',receiver_thread='M2',through=False,insert_offset_mm=0,insert_length_mm=3)
  r=installed_thread({'shapes':shapes},args);self.assertEqual(r['verdict'],'NO');self.assertIn('tip',r['evidence']['reason'])
 def test_hole_depth_does_not_substitute_for_insert_engagement(self):
  shapes={'screw':Part.makeCylinder(1,5),'receiver':Part.makeCylinder(4,4,A.Vector(0,0,4)).cut(Part.makeCylinder(1,4,A.Vector(0,0,4)))}
  args=dict(screw_face=face(shapes,'screw','Cylinder',radius=1),receiver_face=face(shapes,'receiver','Cylinder',radius=1),insertion_axis=[0,0,1],screw_thread='M2',receiver_thread='M2',through=True,insert_offset_mm=1,insert_length_mm=2)
  r=installed_thread({'shapes':shapes},args);self.assertEqual(r['verdict'],'NO');self.assertEqual(r['evidence']['overlap_mm'],0)
  shapes['screw']=Part.makeCylinder(1,7);args['screw_face']=face(shapes,'screw','Cylinder',radius=1)
  self.assertEqual(installed_thread({'shapes':shapes},args)['verdict'],'YES')
 def test_insert_interval_outside_receiver_is_no(self):
  shape=Part.makeBox(10,10,5,A.Vector(-5,-5,0)).cut(Part.makeCylinder(1,3));ctx={'shapes':{'body':shape}}
  r=dict(face=face(ctx['shapes'],'body','Cylinder',radius=1),insertion_axis=[0,0,1],thread='M2',insert_length_mm=2,installed_offset_mm=2,through=False)
  self.assertEqual(nominal_receiver(ctx,r)['verdict'],'NO')
 def test_envelope_uses_product_inventory_not_temporary_fixtures(self):
  ctx={'shapes':{'product':Part.makeCylinder(10,10),'fixture':Part.makeBox(1,1,1,A.Vector(100,0,0))},'documents':{'design_manifest.json':{'instances':[{'instance_id':'product'}]}}}
  self.assertEqual(envelope(ctx,{})['verdict'],'YES')
  ctx['shapes']['product'].translate(A.Vector(40,0,0));self.assertEqual(envelope(ctx,{})['verdict'],'NO')
 def test_original_gross_gap_counterexample(self):
  p=Path('/home/qiushi/Documents/Codex/2026-11-20/read-home-qiushi-documents-codex-2026/work/bearing_rigor_audit/gross_gap')
  shapes=objects(p/'assembly.step');rows=json.loads((p/'structural_interfaces.json').read_text())['connections'];c=next(c for c in rows if c['id']=='seatI0')
  r=fit(shapes,c['mating_faces'][0]);self.assertEqual(r['verdict'],'NO');self.assertAlmostEqual(r['evidence']['diametral_gap_mm'],5)
 def test_original_remote_screw_counterexample(self):
  p=Path('/home/qiushi/Documents/Codex/2026-11-20/read-home-qiushi-documents-codex-2026/work/bearing_rigor_audit/remote_correct_refs')
  shapes=objects(p/'assembly.step');c={r['id']:r for r in json.loads((p/'structural_interfaces.json').read_text())['connections']}
  for i in (0,1):
   ring='I'+str(i);claim=c['claimed_clamp'+str(i)];boltface=next(r for r in c['remote_head']['mating_faces'][0] if r.startswith('remote_bolt:'))
   r=dict(screw='remote_bolt',receiver='shaft',target=ring,members=['remote_bolt',ring,'shaft'],axis=[0,0,-1],thread_faces=list(reversed(c['remote_thread']['mating_faces'][0])),contact_faces=[[boltface,claim['mating_faces'][0][0]],claim['mating_faces'][0]])
   self.assertEqual(clamp_stack(shapes,r)['verdict'],'NO')
 def test_external_output_inserts_without_product_screws(self):
  s=Part.makeBox(20,20,5,A.Vector(-10,-10,0))
  for x,y in [(-5,-5),(-5,5),(5,-5),(5,5)]:s=s.cut(Part.makeCylinder(1,3,A.Vector(x,y,0)))
  refs=['out:Face'+str(i) for i,f in enumerate(s.Faces,1) if type(f.Surface).__name__=='Cylinder']
  rows=[dict(id='insert'+str(i),face=f,insertion_axis=[0,0,1],thread='M2',insert_length_mm=2,installed_offset_mm=0,through=False) for i,f in enumerate(refs)]
  ctx={'shapes':{'out':s},'documents':{'design_manifest.json':{'output_instance_id':'out','output_insert_seat_ids':refs},'structural_interfaces.json':{'nominal_inserts':rows}}}
  self.assertEqual(output_inserts(ctx,{})['verdict'],'YES')
  ctx['documents']['design_manifest.json']['output_insert_seat_ids']=refs[:3]
  self.assertEqual(output_inserts(ctx,{})['verdict'],'NO')
 def test_full_scoped_assembly_with_logical_insert_and_tool_paths(self):
  with tempfile.TemporaryDirectory() as t:
   s=Path(t)/'source';fixture(s);assembly_plan(s);r=run(s,Path(t)/'result','assembly')
   self.assertEqual(r['status'],'COMPLETE',r);self.assertEqual(r['verdict'],'YES',r);self.assertEqual(len(r['results']),8)
 def test_withdrawal_staging_contains_installed_screw_at_final_pose(self):
  with tempfile.TemporaryDirectory() as t:
   s=Path(t)/'source';fixture(s);assembly_plan(s);r=run(s,Path(t)/'result','assembly')
   self.assertEqual(r['status'],'COMPLETE',r)
   tools=next(x for x in r['results'] if x['id']=='assembly_tools')
   proof=next(x for x in tools['evidence']['checks'] if x['predicate']=='tool_staging' and x['evidence']['operation']=='tighten')['evidence']['staging']
   self.assertNotIn('screw',proof['entry']['evidence']['workspace_poses'])
   self.assertEqual(proof['withdrawal']['evidence']['workspace_poses']['screw'],[0,0,0])
 def test_detached_clear_tool_path_does_not_pass(self):
  with tempfile.TemporaryDirectory() as t:
   s=Path(t)/'source';fixture(s);p=assembly_plan(s)
   for name in ['tool_tip_path','tool_withdrawal_tip_path']:
    for pt in p['operations'][-1][name]:pt[0]+=100
   (s/'assembly_plan.json').write_text(json.dumps(p));r=run(s,Path(t)/'result','assembly')
   self.assertEqual(r['status'],'COMPLETE',r);self.assertEqual(r['verdict'],'NO');self.assertIn('assembly_tools',r['demonstrated_failures'])
 def test_bad_logical_order_fails_admission(self):
  with tempfile.TemporaryDirectory() as t:
   s=Path(t)/'source';fixture(s);p=assembly_plan(s);p['operations'].append(p['operations'].pop(1));(s/'assembly_plan.json').write_text(json.dumps(p))
   self.assertEqual(run(s,Path(t)/'result','assembly')['status'],'REJECTED_INPUT')
 def test_complete_contract_to_real_cad_decision(self):
  with tempfile.TemporaryDirectory() as t:
   source=Path(t)/'source';fixture(source)
   self.assertEqual(compile_submission(source)['status'],'READY')
   r=run(source,Path(t)/'result','interfaces')
   self.assertEqual(r['status'],'COMPLETE',r);self.assertEqual(r['verdict'],'YES',r);self.assertEqual(len(r['results']),5);self.assertTrue(r['source_unchanged'])
 def test_complete_wrong_thread_is_engineering_no(self):
  with tempfile.TemporaryDirectory() as t:
   s=Path(t)/'source';_,si=fixture(s);si['installed_screws'][0]['thread']['screw_thread']='M3';si['installed_screws'][0]['head']['thread']='M3';(s/'structural_interfaces.json').write_text(json.dumps(si))
   self.assertEqual(compile_submission(s)['status'],'READY');r=run(s,Path(t)/'result','interfaces')
   self.assertEqual(r['status'],'COMPLETE',r);self.assertEqual(r['verdict'],'NO');self.assertIn('thread:screw',r['demonstrated_failures'])
 def test_missing_clamp_rejected_before_cad(self):
  with tempfile.TemporaryDirectory() as t:
   s=Path(t)/'source';_,si=fixture(s);si['clamp_stacks']=[];(s/'structural_interfaces.json').write_text(json.dumps(si));r=compile_submission(s)
   self.assertEqual(r['status'],'REJECTED_INPUT');self.assertTrue(any('clamp stack' in e['reason'] for e in r['issues']))
 def test_invalid_face_rejected_at_cad_admission(self):
  with tempfile.TemporaryDirectory() as t:
   s=Path(t)/'source';_,si=fixture(s);si['installed_screws'][0]['head']['head_face']='screw:Face999';(s/'structural_interfaces.json').write_text(json.dumps(si))
   self.assertEqual(run(s,Path(t)/'result','interfaces')['status'],'REJECTED_INPUT')
 def test_undersized_driver_complete_no(self):
  with tempfile.TemporaryDirectory() as t:
   s=Path(t)/'source';_,si=fixture(s);si['installed_screws'][0]['driver']['envelope']['shaft_radius_mm']=0.1;(s/'structural_interfaces.json').write_text(json.dumps(si))
   r=run(s,Path(t)/'result','interfaces');self.assertEqual(r['verdict'],'NO');self.assertIn('driver:screw',r['demonstrated_failures'])
 def test_cube_clear_sweep(self):
  r=pair(Part.makeBox(1,1,1),Part.makeBox(1,1,1,A.Vector(0,4,0)),[[0,0,0],[10,0,0]])
  self.assertEqual(r['verdict'],'YES',r)
 def test_collision_between_clear_endpoints(self):
  r=pair(Part.makeBox(1,1,1),Part.makeBox(.01,1,1,A.Vector(5,0,0)),[[0,0,0],[10,0,0]])
  self.assertEqual(r['verdict'],'NO',r)
 def test_cylinder_axial_slide_touching_bore(self):
  hole=Part.makeCylinder(3,8).cut(Part.makeCylinder(1,8))
  r=pair(Part.makeCylinder(1,2),hole,[[0,0,-3],[0,0,0],[0,0,6]])
  self.assertEqual(r['verdict'],'YES',r)
 def test_blind_bottom_is_no(self):
  hole=Part.makeCylinder(3,8).cut(Part.makeCylinder(1,5))
  r=pair(Part.makeCylinder(1,2),hole,[[0,0,-3],[0,0,6]])
  self.assertEqual(r['verdict'],'NO',r)

if __name__=='__main__':unittest.main(verbosity=2)
