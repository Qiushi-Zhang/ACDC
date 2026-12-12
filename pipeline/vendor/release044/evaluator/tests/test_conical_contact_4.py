import sys,unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'engine'))
import bootstrap;bootstrap.activate()
import FreeCAD as A,Part
from support_network import Network
from bearing_nominal_network import DOFS
from conical_contact import certificate,measure,ConicalGap


class Conical(unittest.TestCase):
 def fixture(self,axial=True,rotation=None):
  head=Part.makeCone(1,2,1);seat=Part.makeCylinder(4,1).cut(head).Solids[0]
  if rotation:
   for s in [head,seat]:s.Placement=A.Placement(A.Vector(8,-3,5),rotation)
  axis=list(rotation.multVec(A.Vector(0,0,1))) if rotation else [0,0,1]
  point=list(head.CenterOfMass)
  net=Network({'head':list(head.CenterOfMass),'seat':list(seat.CenterOfMass)})
  net.joint('head',None,axis,point,DOFS,'ground')
  if axial:net.joint('seat','head',axis,point,['tz'],'independent-clamp')
  faces=[next(f for f in s.Faces if type(f.Surface).__name__=='Cone') for s in [head,seat]]
  return head,seat,net,faces,axis,point
 def test_previously_false_motion_removed_spin_retained(self):
  h,s,n,fs,ax,p=self.fixture();self.assertEqual(n.query('q','seat','head',ax,p,['rz'])['verdict'],'NO')
  proof=certificate(n,n.null(),'seat','head',fs[1],fs[0]);n.joint('seat','head',proof['axis'],proof['point_mm'],proof['locks'],'measured-cone')
  q=n.query('q','seat','head',ax,p,['rz'],True)
  self.assertEqual(q['verdict'],'YES');self.assertTrue(all(w['available'] for w in q['intended_rotation'].values()))
 def test_arbitrary_world_rotation_translation(self):
  h,s,n,fs,ax,p=self.fixture(rotation=A.Rotation(A.Vector(1,3,2),137))
  c=certificate(n,n.null(),'head','seat',*fs);n.joint('head','seat',c['axis'],c['point_mm'],c['locks'],'cone')
  self.assertEqual(n.query('q','head','seat',ax,p,['rz'],True)['verdict'],'YES')
 def test_no_axial_clamp_no_invented_lock(self):
  h,s,n,fs,ax,p=self.fixture(False)
  with self.assertRaisesRegex(ConicalGap,'axial restraint'):certificate(n,n.null(),'head','seat',*fs)
 def test_partial_cone_stays_gap(self):
  h,s,n,fs,ax,p=self.fixture();partial=Part.makeCone(1,2,1,A.Vector(),A.Vector(0,0,1),180)
  f=next(f for f in partial.Faces if type(f.Surface).__name__=='Cone')
  with self.assertRaises(ConicalGap):measure(f,fs[1])
 def test_axially_partial_full_annulus_is_sufficient(self):
  h,s,n,fs,ax,p=self.fixture()
  # The same cone truncated to a smaller axial interval, still a full circle.
  cut=Part.makeCone(1.25,1.75,.5,A.Vector(0,0,.25))
  f=next(f for f in cut.Faces if type(f.Surface).__name__=='Cone')
  c=measure(f,fs[1]);self.assertAlmostEqual(c['geometry']['interval_mm'][1]-c['geometry']['interval_mm'][0],.5)
 def test_same_oriented_surface_rejected(self):
  h,s,n,fs,ax,p=self.fixture()
  with self.assertRaises(ConicalGap):measure(fs[0],fs[0])
 def test_clearance_stays_gap(self):
  h,s,n,fs,ax,p=self.fixture();seat=Part.makeCylinder(4,1).cut(Part.makeCone(1.1,2.1,1))
  f=next(f for f in seat.Faces if type(f.Surface).__name__=='Cone')
  with self.assertRaises(ConicalGap):measure(fs[0],f)
 def test_offset_axis_stays_gap(self):
  h,s,n,fs,ax,p=self.fixture();f=fs[1].copy();f.translate(A.Vector(.1,0,0))
  with self.assertRaisesRegex(ConicalGap,'coaxial'):measure(fs[0],f)
 def test_cylinder_not_misclassified(self):
  h,s,n,fs,ax,p=self.fixture();f=next(f for f in Part.makeCylinder(2,1).Faces if type(f.Surface).__name__=='Cylinder')
  with self.assertRaises(ConicalGap):measure(fs[0],f)
 def test_no_implicit_ground(self):
  h,s,n,fs,ax,p=self.fixture();n=Network({'head':list(h.CenterOfMass),'seat':list(s.CenterOfMass)})
  n.joint('head','seat',ax,p,['tz'],'clamp');c=certificate(n,n.null(),'head','seat',*fs)
  n.joint('head','seat',c['axis'],c['point_mm'],c['locks'],'cone')
  self.assertTrue(n.motion(n.row('head',None,[1,0,0],p))['available'])

if __name__=='__main__':unittest.main(verbosity=2)
