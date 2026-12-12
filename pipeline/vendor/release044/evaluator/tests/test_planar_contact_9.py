import sys,unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
import bootstrap;bootstrap.activate()
import FreeCAD as A,Part
from support_network import Network
from planar_contact import resolve
class Tests(unittest.TestCase):
 def make(self,locks=(),normal=(0,0,1),point=(0,0,0)):
  n=Network({'a':[0,0,0],'b':[0,0,0]});n.joint('a','b',normal,point,locks,'measured')
  c=dict(faces=['a:Face1','b:Face1'],normal=list(normal),point_mm=list(point),area_mm2=3.14)
  n.ub.append(n.row('a','b',normal,point));return n,c
 def test_fixed_centroid_blocks_both_tilts(self):
  n,c=self.make(['tz']);r=resolve(n,[c]);self.assertFalse(r['unresolved'])
  for direction in [[1,0,0],[0,1,0]]:
   for sign in [-1,1]:self.assertFalse(n.motion(n.row('a','b',direction,[0,0,0],True),sign)['available'])
 def test_spin_preserved(self):
  n,c=self.make(['tz']);resolve(n,[c]);self.assertTrue(n.motion(n.row('a','b',[0,0,1],[0,0,0],True))['available'])
 def test_tangential_slide_preserved(self):
  n,c=self.make(['tz']);resolve(n,[c]);self.assertTrue(n.motion(n.row('a','b',[1,0,0],[0,0,0]))['available'])
 def test_separable_centroid_stays_gap(self):
  n,c=self.make();r=resolve(n,[c]);self.assertEqual(r['unresolved'],[c['faces']]);self.assertEqual(len(n.eq),0)
 def test_uniform_normal_velocity_exact(self):
  n,c=self.make(['rx','ry']);r=resolve(n,[c]);self.assertFalse(r['unresolved']);self.assertEqual(r['certificates'][0]['model'],'uniform-normal-velocity');self.assertTrue(n.motion(n.row('a','b',[0,0,1],[0,0,0]),-1)['available'])
 def test_opposed_necessary_contacts(self):
  n,c=self.make();d=dict(c,faces=['a:Face2','b:Face2'],normal=[0,0,-1]);n.ub.append(n.row('a','b',d['normal'],d['point_mm']));r=resolve(n,[c,d]);self.assertFalse(r['unresolved']);self.assertTrue(any(x['model']=='zero-area-average-nonpenetration' for x in r['certificates']))
 def test_nonzero_offset(self):
  n,c=self.make(['tz'],point=[7,3,2]);r=resolve(n,[c]);self.assertFalse(r['unresolved']);self.assertFalse(n.motion(n.row('a','b',[1,0,0],[7,3,2],True))['available'])
 def test_rotated_normal(self):
  normal=np.array([1.,2.,3.]);normal/=np.linalg.norm(normal);n,c=self.make(['tz'],normal=normal);r=resolve(n,[c]);self.assertFalse(r['unresolved']);self.assertTrue(n.motion(n.row('a','b',normal,[0,0,0],True))['available'])
 def test_actual_annular_patch_centroid(self):
  ring=Part.makeCylinder(3,1).cut(Part.makeCylinder(2,1));face=next(f for f in ring.Faces if type(f.Surface).__name__=='Plane' and f.CenterOfMass.z>.5)
  n,c=self.make(['tz'],point=list(face.CenterOfMass));c['area_mm2']=face.Area;r=resolve(n,[c]);self.assertFalse(r['unresolved']);self.assertAlmostEqual(face.Area,5*np.pi)
if __name__=='__main__':unittest.main()
