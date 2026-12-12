import unittest,math
import numpy as np
import FreeCAD as A,Part
from cylindrical_contact import measure,CylindricalGap
from support_network import Network

def pair(radius=2.,gap=0.,angle=360):
 a=Part.makeCylinder(radius,4,A.Vector(),A.Vector(0,0,1),angle)
 b=Part.makeCylinder(4,3,A.Vector(0,0,1)).cut(Part.makeCylinder(radius+gap,3,A.Vector(0,0,1)))
 af=next(f for f in a.Faces if type(f.Surface).__name__=='Cylinder')
 bf=next(f for f in b.Faces if type(f.Surface).__name__=='Cylinder' and abs(f.Surface.Radius-radius-gap)<1e-9)
 return af,bf

class CylindricalContactTests(unittest.TestCase):
 def test_full_band_preserves_spin_and_slide(self):
  af,bf=pair();p=measure(af,bf)
  self.assertEqual(p['locks'],['tx','ty','rx','ry']);self.assertEqual(p['preserved_freedom'],['tz','rz'])
  self.assertEqual(p['interval_mm'],[1.,4.]);self.assertAlmostEqual(p['area_mm2'],12*math.pi)
  net=Network({'a':[0,0,2],'b':[0,0,2]})
  net.joint('a','b',p['axis'],p['point_mm'],p['locks'],'measured')
  # Independent normal-velocity rows around both end circles annihilate the
  # same allowable motions, including arbitrary axial sliding and spinning.
  null=net.null()
  for z in p['interval_mm']:
   for theta in np.linspace(0,2*math.pi,25):
    n=[math.cos(theta),math.sin(theta),0];point=[2*n[0],2*n[1],z]
    self.assertLess(np.linalg.norm(net.row('a','b',n,point)@null),1e-12)
  for rotation in [False,True]:
   self.assertGreater(np.linalg.norm(net.row('a','b',[0,0,1],p['point_mm'],rotation)@null),.01)
 def test_positive_clearance_is_not_contact(self):
  with self.assertRaises(CylindricalGap):measure(*pair(gap=.01))
 def test_partial_circle_cannot_supply_four_locks(self):
  with self.assertRaises(CylindricalGap):measure(*pair(angle=180))
 def test_same_outward_normal_is_not_opposed_contact(self):
  af,bf=pair()
  with self.assertRaises(CylindricalGap):measure(af,af.copy())
 def test_observer_rotation_preserves_geometry(self):
  af,bf=pair();p=measure(af,bf)
  placement=A.Placement(A.Vector(12,-4,7),A.Rotation(A.Vector(1,2,3),39))
  for f in [af,bf]:f.Placement=placement.multiply(f.Placement)
  q=measure(af,bf)
  self.assertAlmostEqual(q['area_mm2'],p['area_mm2'],places=8)
  self.assertTrue(np.allclose(q['axis'],list(placement.Rotation.multVec(A.Vector(*p['axis'])))))
  self.assertTrue(np.allclose(q['point_mm'],list(placement.multVec(A.Vector(*p['point_mm'])))))

if __name__=='__main__':unittest.main()
