import sys,unittest,copy,math
from pathlib import Path
import numpy as np
R=Path(__file__).resolve().parents[1];sys.path[:0]=[str(R/'fem'),str(R/'engine')]
import bootstrap;bootstrap.activate()
import FreeCAD as A,Part
from seated_contacts import measure,planar_directions,authorized
from ports import integrate,clip
from fem import rigid

class Retainer(unittest.TestCase):
 def connection(self,mechanism='split_ring_groove'):
  return dict(id='joint',a='clip',b='owner',mechanism=mechanism)
 def shapes(self):
  shaft=Part.makeCylinder(2,6).cut(Part.makeCylinder(2,1,A.Vector(0,0,2)).cut(Part.makeCylinder(1.5,1,A.Vector(0,0,2))))
  clip=Part.makeCylinder(2.5,1,A.Vector(0,0,2)).cut(Part.makeCylinder(1.5,1,A.Vector(0,0,2)))
  clip=clip.cut(Part.makeBox(4,1,2,A.Vector(0,-.5,1.5)))
  return dict(clip=clip,owner=shaft)
 def test_actual_split_ring_contacts(self):
  s=self.shapes();before={k:v.Volume for k,v in s.items()};rows=measure(s,self.connection())
  self.assertTrue(any('cylindrical' in r['kind'] for r in rows));self.assertTrue(any('planar' in r['kind'] for r in rows))
  self.assertEqual(before,{k:v.Volume for k,v in s.items()})
  for r in rows:
   self.assertGreater(r['area_mm2'],0);self.assertTrue(np.isfinite(r['directions']).all())
   # Axisymmetric groove admits spin even though it restrains radial/axial motion.
   self.assertTrue(np.allclose(np.asarray(r['directions'])@np.array([0,0,0,0,0,1.]),0))
   if 'cylindrical' in r['kind']:self.assertTrue(np.allclose(r['point_mm'][:2],[0,0]))
 def test_keyed_contact_planes_not_whole_body_weld(self):
  core=Part.makeBox(1,2,3);outer=Part.makeBox(3,4,5,A.Vector(-1,-1,-1)).cut(core)
  rows=measure(dict(clip=core,owner=outer),self.connection('keyed_snap_fit'))
  self.assertEqual(len(rows),6)
  for r in rows:self.assertEqual(np.linalg.matrix_rank(r['directions']),3)
  # Combined opposed face families restrain the seated rigid relative motion.
  self.assertEqual(np.linalg.matrix_rank(np.concatenate([r['directions'] for r in rows])),6)
 def test_no_contact_and_overlap_rejected(self):
  s=self.shapes();s['clip'].translate(A.Vector(0,0,20))
  with self.assertRaisesRegex(ValueError,'No positive'):measure(s,self.connection())
  s=dict(clip=Part.makeBox(2,2,2),owner=Part.makeBox(2,2,2,A.Vector(1,0,0)))
  with self.assertRaisesRegex(ValueError,'overlap'):measure(s,self.connection())
 def test_current_proof_required(self):
  c=self.connection();p={'interpretation':{'compliant_connections':[{'connection':'joint'}]},'prerequisites':[]}
  with self.assertRaises(ValueError):authorized(p,c)
  proof=dict(category='ENGINEERING',verdict='YES',evidence={'connection':'joint'})
  p['prerequisites']=[dict(method='bearing_support',status='DECIDED',verdict='YES',evidence={'form_closure':[proof]})]
  authorized(p,c);proof['verdict']='NO'
  with self.assertRaises(ValueError):authorized(p,c)
 def test_planar_free_sliding_and_spin(self):
  n=np.array([1,2,3.]);n/=np.linalg.norm(n);d=planar_directions(n);t=np.cross(n,[1,0,0])
  self.assertTrue(np.allclose(d@np.r_[t,[0,0,0]],0));self.assertTrue(np.allclose(d@np.r_[[0,0,0],n],0))
  self.assertAlmostEqual((d@np.r_[n,[0,0,0]])[0],1)
 def test_arbitrary_planar_footprint_and_wrench(self):
  # Vertical patch (previous xy-only footprint adapter could not represent it).
  xyz=np.array([[0,0,0],[0,2,0],[0,2,2],[0,0,2.]])
  mesh=dict(arrays=(xyz,np.array([[0,1,2],[0,2,3]]),None,None,np.array([1,1])),bound=[dict(mesh_entity=1)])
  fp=[[[0,.5,.5],[0,1.5,.5],[0,.5,1.5]]];point=np.array([.2,.3,.4])
  cols,q,area=integrate(mesh,dict(body='x',faces=[1],footprint_3d=fp,expected_area_mm2=.5),point)
  self.assertAlmostEqual(area,.5);self.assertTrue(np.allclose(q@rigid(xyz,point),np.eye(6)))
  wrench=np.array([1,2,3,.1,.2,.3]);forces=(q.T@wrench).reshape(-1,3)
  result=np.r_[forces.sum(axis=0),np.cross(xyz-point,forces).sum(axis=0)/10]
  self.assertTrue(np.allclose(result,wrench))
 def test_nonplanar_footprint_rejected(self):
  xyz=np.array([[0,0,0],[1,0,0],[0,1,0.]])
  mesh=dict(arrays=(xyz,np.array([[0,1,2]]),None,None,np.array([1])),bound=[dict(mesh_entity=1)])
  fp=[xyz.tolist(),[[0,0,1],[1,0,1],[0,1,1]]]
  with self.assertRaisesRegex(ValueError,'Nonplanar'):integrate(mesh,dict(body='x',faces=[1],footprint_3d=fp),[0,0,0])
 def test_clip_near_boundary_never_extrapolates(self):
  p=np.array([[-.5e-12,0,0,1,0,0],[-2e-12,1,0,0,1,0],[1,0,0,0,0,1.]])
  q=clip(p,np.array([1,0,0]),0)
  self.assertTrue(np.all(q[:,3:]>=0));self.assertTrue(np.all(q[:,3:]<=1));self.assertTrue(np.allclose(q[:,3:].sum(axis=1),1))
 def test_cylinder_angular_clipping_preserves_rigid_modes(self):
  theta=np.linspace(0,2*math.pi,97);xyz=np.array([[math.cos(t),math.sin(t),z] for t in theta for z in (0,1)])
  tri=np.array([[2*i,2*i+2,2*i+3] for i in range(96)]+[[2*i,2*i+3,2*i+1] for i in range(96)])
  mesh=dict(arrays=(xyz,tri,None,None,np.ones(len(tri),int)),bound=[dict(mesh_entity=1)])
  for lo,hi in [(0,2*math.pi),(-.3,1.2),(1.,5.8)]:
   _,q,area=integrate(mesh,dict(body='x',faces=[1],angular_sector={'center_xy':[0,0],'range_rad':[lo,hi]},expected_area_mm2=hi-lo),[0,0,0])
   self.assertLess(abs(area/(hi-lo)-1),.002)
if __name__=='__main__':unittest.main()
