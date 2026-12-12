import sys,unittest,copy
from pathlib import Path
p=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(p/'vendor/release044'),str(p/'vendor/release044/evaluator/engine')]
import bootstrap;bootstrap.activate()
import FreeCAD as A,Part
from coupled_ring import install
from form_closure import certificate
class RingTests(unittest.TestCase):
 def fixture(self,groove=True):
  ring=Part.makeCylinder(3.6,.6).cut(Part.makeCylinder(2.7,.6)).cut(Part.makeBox(5,.8,2,A.Vector(0,-.4,-.5)))
  owner=Part.makeCylinder(5,4,A.Vector(0,0,-2)).cut(Part.makeCylinder(3,4,A.Vector(0,0,-2)))
  if groove:owner=owner.cut(Part.makeCylinder(3.6,.6))
  shaft=Part.makeCylinder(2,4,A.Vector(0,0,-2))
  c=dict(id='retention',a='clip',b='owner',mechanism='split_ring_groove',frame=dict(axis=[0,0,1],origin_mm=[0,0,0]))
  b=dict(radial_offset_mm=-.6,recovery='recover')
  return dict(clip=ring,owner=owner,shaft=shaft),c,b
 def test_owner_moves_over_contracted_ring(self):
  sh,c,b=self.fixture();op=dict(id='move',instances=['owner'],translation_path=[[0,0,-5],[0,0,0]])
  before=dict(clip=[0,0,0],shaft=[0,0,0]);vol={k:v.Volume for k,v in sh.items()}
  r=install(sh,op,before,c,b);self.assertEqual(r['verdict'],'YES',r)
  self.assertEqual(vol,{k:v.Volume for k,v in sh.items()});self.assertEqual(certificate(sh,c)['verdict'],'YES')
 def test_ring_and_shaft_move_into_owner(self):
  sh,c,b=self.fixture();op=dict(id='move',instances=['clip','shaft'],translation_path=[[0,0,5],[0,0,0]])
  r=install(sh,op,dict(owner=[0,0,0],clip=[0,0,5],shaft=[0,0,5]),c,b);self.assertEqual(r['verdict'],'YES',r)
 def test_missing_groove_is_not_accepted(self):
  sh,c,b=self.fixture(False);op=dict(id='move',instances=['owner'],translation_path=[[0,0,-5],[0,0,0]])
  r=install(sh,op,dict(clip=[0,0,0],shaft=[0,0,0]),c,b);self.assertIsNone(r['verdict']);self.assertEqual(certificate(sh,c)['verdict'],'NO')
 def test_friction_only_shaft_never_gets_axial_lock(self):
  sh,c,b=self.fixture();sh['owner']=Part.makeCylinder(2.7,4,A.Vector(0,0,-2));r=certificate(sh,c);self.assertNotEqual(r['verdict'],'YES')
 def test_radial_collapse_is_not_accepted(self):
  sh,c,b=self.fixture();b['radial_offset_mm']=-3;op=dict(id='move',instances=['owner'],translation_path=[[0,0,-5],[0,0,0]])
  self.assertIsNone(install(sh,op,dict(clip=[0,0,0],shaft=[0,0,0]),c,b)['verdict'])
 def test_tilted_frame(self):
  sh,c,b=self.fixture();rot=A.Rotation(A.Vector(0,0,1),A.Vector(1,0,0));pl=A.Placement(A.Vector(10,20,30),rot)
  for s in sh.values():s.Placement=pl.multiply(s.Placement)
  c['frame']=dict(axis=[1,0,0],origin_mm=[10,20,30]);op=dict(id='move',instances=['owner'],translation_path=[[-5,0,0],[0,0,0]])
  self.assertEqual(install(sh,op,dict(clip=[0,0,0],shaft=[0,0,0]),c,b)['verdict'],'YES')
if __name__=='__main__':unittest.main()
