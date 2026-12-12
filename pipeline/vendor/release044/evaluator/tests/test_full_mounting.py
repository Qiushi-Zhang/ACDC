import sys,json,tempfile,unittest,copy,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'engine'))
import bootstrap;bootstrap.activate()
import FreeCAD as A,Part,Import
from cad import objects
from benchmark_mounting import evaluate

def fixture(folder):
 product={};external={};locations={};positions=[(-3,-3),(-3,3),(3,-3),(3,3)]
 for group,x0 in [('base',0),('output',30)]:
  body=Part.makeCylinder(10,3,A.Vector(x0,0,4));plate=Part.makeCylinder(9,3,A.Vector(x0,0,1))
  for i,(x,y) in enumerate(positions):
   x+=x0;locations[group+str(i)]=[x,y]
   body=body.cut(Part.makeCylinder(1,3,A.Vector(x,y,4)))
   cone=Part.makeCone(2,1,1,A.Vector(x,y,1));screw=Part.makeCylinder(1,5,A.Vector(x,y,2)).fuse(cone)
   plate=plate.cut(Part.makeCylinder(1,3,A.Vector(x,y,1))).cut(cone);external[group+'_screw'+str(i)]=screw
  product[group+'_body']=body;external[group+'_plate']=plate
 doc=A.newDocument('ExternalMountFixture');features=[]
 for n,s in external.items():
  obj=doc.addObject('PartDesign::Feature',n);obj.Label=n;obj.Shape=s;features.append(obj)
 Import.export(features,str(folder/'external_mounting.step'));A.closeDocument(doc.Name);external=objects(folder/'external_mounting.step')
 def f(name,kind,x=None,y=None,z=None,r=None):
  s=product.get(name,external.get(name));found=[]
  for j,face in enumerate(s.Faces,1):
   if type(face.Surface).__name__!=kind:continue
   if z is not None and abs(face.CenterOfMass.z-z)>1e-6:continue
   if r is not None and abs(face.Surface.Radius-r)>1e-6:continue
   if x is not None and abs(face.Surface.Center.x-x)>1e-6:continue
   if y is not None and abs(face.Surface.Center.y-y)>1e-6:continue
   found.append(name+':Face'+str(j))
  assert len(found)==1,(name,kind,x,y,z,found)
  return found[0]
 tools=json.loads((ROOT/'reference/baseline_mechanism_v2/tools.json').read_text())['tools'];inserts=[];groups=[]
 for group,x0 in [('base',0),('output',30)]:
  body=group+'_body';plate=group+'_plate';screws=[];clamps=[]
  ops=[dict(id=group+'_place',instances=[plate],process_type='place',translation_path=[[0,0,-20],[0,0,0]])]
  for i in range(4):
   x,y=locations[group+str(i)];n=group+'_screw'+str(i);identity=group+'_insert'+str(i)
   thread=[f(n,'Cylinder',r=1),f(body,'Cylinder',x=x,y=y,r=1)];head=[f(n,'Cone'),f(plate,'Cone',x=x,y=y)]
   inserts.append(dict(id=identity,face=thread[1],insertion_axis=[0,0,1],thread='M2',insert_length_mm=3,installed_offset_mm=0,through=True))
   screws.append(dict(id=n,insert_id=identity,head=dict(screw=n,shank_face=thread[0],head_face=head[0],seat_face=head[1],thread='M2'),thread=dict(screw_face=thread[0],receiver_face=thread[1],insertion_axis=[0,0,1],screw_thread='M2',receiver_thread='M2',through=True),driver=dict(drive_id='HEX_1P5',tool_id='HEX_1P5',envelope=tools['HEX_1P5'])))
   clamps.append(dict(id=n+'_clamp',screw=n,receiver=body,target=plate,members=[n,plate,body],axis=[0,0,1],thread_faces=thread,contact_faces=[head,[f(plate,'Plane',z=4),f(body,'Plane',z=4)]]))
   ops.append(dict(id=n+'_fasten',instances=[n],process_type='fasten',translation_path=[[0,0,-20],[0,0,0]],tool_axis=[0,0,-1],tool_tip_path=[[x,y,-100],[x,y,-19]],tool_withdrawal_tip_path=[[x,y,1],[x,y,-100]]))
  groups.append(dict(kind=group,plate=plate,interfaces=dict(installed_screws=screws,clamp_stacks=clamps),operations=ops))
 docs={'design_manifest.json':dict(instances=[dict(instance_id=n) for n in product],ground_interface=dict(inserts=[r['id'] for r in inserts if r['id'].startswith('base')]),output_insert_seat_ids=[r['face'] for r in inserts if r['id'].startswith('output')]),'structural_interfaces.json':dict(nominal_inserts=inserts),'external_mounting.json':dict(groups=groups)}
 return dict(source=folder,shapes=product,documents=docs)

class MountingTests(unittest.TestCase):
 def test_complete_external_nominal_mounts(self):
  with tempfile.TemporaryDirectory() as tmp:
   ctx=fixture(Path(tmp));r=evaluate(ctx,{})
   self.assertEqual(r['verdict'],'YES',r)
   self.assertTrue(all(any(c['predicate']=='external_mount_attachment' for c in g['checks']) for g in r['evidence']['groups']))
 def test_wrong_external_thread_is_physical_no(self):
  with tempfile.TemporaryDirectory() as tmp:
   ctx=fixture(Path(tmp));ctx['documents']['external_mounting.json']['groups'][0]['interfaces']['installed_screws'][0]['thread']['screw_thread']='M3'
   self.assertEqual(evaluate(ctx,{})['verdict'],'NO')
 def test_missing_external_screw_cannot_pass(self):
  with tempfile.TemporaryDirectory() as tmp:
   ctx=fixture(Path(tmp));ctx['documents']['external_mounting.json']['groups'][0]['operations'].pop()
   with self.assertRaises(ValueError):evaluate(ctx,{})
 def test_disconnected_tool_is_input_error(self):
  with tempfile.TemporaryDirectory() as tmp:
   ctx=fixture(Path(tmp));ctx['documents']['external_mounting.json']['groups'][0]['operations'][-1]['tool_withdrawal_tip_path'][0][2]=2
   r=evaluate(ctx,{});self.assertIsNone(r['verdict'])

if __name__=='__main__':unittest.main(verbosity=2)
