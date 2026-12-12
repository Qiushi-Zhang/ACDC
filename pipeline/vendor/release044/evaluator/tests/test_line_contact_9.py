import sys,unittest,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
import bootstrap
bootstrap.activate()
import FreeCAD as A,Part
from line_contact import measure,certificate,ContactGap
from bearing_support import face_bounds_separate
class LineContactTests(unittest.TestCase):
 def pair(self,offset=3):return Part.makeCylinder(2,4),Part.makeCylinder(1,2,A.Vector(offset,0,1))
 def test_complete_straight_contact(self):
  a,b=self.pair();p=measure(a,b,face_bounds_separate);self.assertEqual(len(p),1);self.assertAlmostEqual(p[0]['length_mm'],2);self.assertAlmostEqual(p[0]['normal'][0],1)
 def test_rigid_transform_preserves_certificate(self):
  a,b=self.pair()
  for s in (a,b):s.rotate(A.Vector(0,0,0),A.Vector(1,2,3),47);s.translate(A.Vector(9,-4,20))
  p=measure(a,b,face_bounds_separate);self.assertEqual(len(p),1);self.assertAlmostEqual(p[0]['length_mm'],2)
 def test_positive_gap_not_contact(self):
  a,b=self.pair(3.01)
  with self.assertRaises(ContactGap):measure(a,b,face_bounds_separate)
 def test_overlap_not_tangent(self):
  a,b=self.pair(2.99)
  with self.assertRaises(ContactGap):measure(a,b,face_bounds_separate)
 def test_point_only_contact_not_aliased(self):
  a,b=self.pair();b.translate(A.Vector(0,0,3))
  with self.assertRaises(ContactGap):measure(a,b,face_bounds_separate)
 def test_skew_cylinders_not_aliased(self):
  a,b=self.pair();b.rotate(A.Vector(3,0,1),A.Vector(1,0,0),10)
  with self.assertRaises(ContactGap):measure(a,b,face_bounds_separate)
 def test_partial_generator_hole_rejected(self):
  a,b=self.pair();b=b.cut(Part.makeBox(1.5,6,.5,A.Vector(1,-3,1.75)))
  with self.assertRaises(ContactGap):measure(a,b,face_bounds_separate)
class LineNetworkTests(unittest.TestCase):
 def network(self,locks):
  from support_network import Network
  net=Network({'a':[0,0,2],'b':[3,0,2]});net.joint('b',None,[0,0,1],[3,0,2],['tx','ty','tz','rx','ry','rz'],'ground')
  net.joint('a','b',[0,0,1],[0,0,2],locks,'connection')
  for p in ([2,0,1],[2,0,3]):net.ub.append(net.row('a','b',[1,0,0],p))
  return net
 def test_line_blocks_approach_but_not_separation(self):
  n=self.network([]);row=n.row('a','b',[1,0,0],[2,0,2]);self.assertFalse(n.motion(row,1)['available']);self.assertTrue(n.motion(row,-1)['available'])
 def test_endpoints_block_hidden_tipping(self):
  n=self.network([]);extra=[n.row('a','b',[1,0,0],[2,0,2])];row=n.row('a','b',[0,1,0],[2,0,2],True)
  for sign in (-1,1):self.assertFalse(n.motion(row,sign,extra)['available'])
 def test_line_does_not_grant_axial_retention(self):
  n=self.network(['tx','ty','rx','ry','rz']);self.assertTrue(n.motion(n.row('a','b',[0,0,1],[2,0,2]),1)['available'])
 def test_fixed_pair_has_no_relative_rotation(self):
  n=self.network(['tx','ty','tz','rx','ry','rz']);self.assertFalse(n.motion(n.row('a','b',[0,0,1],[2,0,2],True),1)['available'])
 def test_revolute_pair_has_rubbing_witness(self):
  n=self.network(['tx','ty','tz','rx','ry']);hold=[n.row('a','b',[1,0,0],p) for p in ([2,0,1],[2,0,3])]
  self.assertTrue(n.motion(n.row('a','b',[0,0,1],[2,0,2],True),1,hold)['available']);self.assertTrue(n.motion(n.row('a','b',[0,1,0],[2,0,2]),1,hold)['available'])
if __name__=='__main__':unittest.main()
