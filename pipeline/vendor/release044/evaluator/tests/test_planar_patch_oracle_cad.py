import unittest,math
import FreeCAD as A,Part
import numpy as np
from support_network import Network
from planar_patch_oracle import measure,extremum

class PlanarPatchCADTests(unittest.TestCase):
 def fixture(self):
  shapes={'a':Part.makeCylinder(3,1),'b':Part.makeCylinder(3,1,A.Vector(0,0,1))}
  faces=[]
  for n in ['a','b']:
   faces.append(next(n+':Face'+str(i) for i,f in enumerate(shapes[n].Faces,1) if type(f.Surface).__name__=='Plane' and abs(f.CenterOfMass.z-1)<1e-10))
  net=Network({n:list(s.CenterOfMass) for n,s in shapes.items()})
  contact=dict(faces=faces,point_mm=[0,0,1],normal=[0,0,1])
  return shapes,net,contact
 def test_actual_boundary_extrema_match_disk_formula(self):
  sh,net,c=self.fixture();p=measure(net,sh,c);rng=np.random.default_rng(17)
  for x in rng.normal(size=(20,12)):
   v=(x[:3]-x[6:9]);w=(x[3:6]-x[9:12])/net.scale
   # Centers lie on the normal axis: centroid normal speed is relative vz.
   expected=v[2]+3*np.linalg.norm(w[:2])
   self.assertAlmostEqual(extremum(p,x)[0],expected,places=10)
 def test_network_accepts_lift_but_not_fixed_height_tilt(self):
  sh,net,c=self.fixture();net.planar_patches=[measure(net,sh,c)]
  ground=[net.row('b',None,np.eye(3)[i%3],net.centers['b'],i>=3) for i in range(6)]
  net.eq=ground
  self.assertTrue(net.motion(net.row('a','b',[0,0,1],[0,0,1]),-1)['available'])
  tilt=net.row('a','b',[1,0,0],[0,0,1],True);hold=net.row('a','b',[0,0,1],[0,0,1])
  self.assertFalse(net.motion(tilt,1,[hold])['available'])
 def test_rigid_transform_preserves_extrema(self):
  sh,net,c=self.fixture();placement=A.Placement(A.Vector(8,-9,4),A.Rotation(A.Vector(1,2,3),27))
  for s in sh.values():s.Placement=placement.multiply(s.Placement)
  c['point_mm']=list(placement.multVec(A.Vector(*c['point_mm'])));c['normal']=list(placement.Rotation.multVec(A.Vector(*c['normal'])))
  new=Network({n:list(s.CenterOfMass) for n,s in sh.items()});p=measure(new,sh,c)
  x=np.array([1.,2.,3.,.2,.3,.4,0,0,0,0,0,0])
  xx=np.concatenate([list(placement.Rotation.multVec(A.Vector(*x[i:i+3]))) for i in range(0,12,3)])
  oldsh,old,c0=self.fixture();pp=measure(old,oldsh,c0)
  self.assertAlmostEqual(extremum(p,xx)[0],extremum(pp,x)[0],places=10)

if __name__=='__main__':unittest.main()
