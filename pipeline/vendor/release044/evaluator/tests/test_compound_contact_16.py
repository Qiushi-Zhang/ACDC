"""Surface integrals must not depend on the OCCT intersection wrapper."""
import sys,unittest,math
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'engine'))
import bootstrap;bootstrap.activate()
import FreeCAD as A,Part
from cad_predicates import contact_surface_centroid,clamp_stack
from test_cad_pipeline import fixture
import tempfile,copy

def rectangle(x,y,w,h,z=0):
 return Part.makePlane(w,h,A.Vector(x,y,z))

class CompoundContact(unittest.TestCase):
 def vector(self,a,b):
  self.assertLess((a-A.Vector(*b)).Length,1e-9)
 def test_single_face(self):
  f=rectangle(2,4,6,3,7);self.vector(contact_surface_centroid(f),list(f.CenterOfMass))
 def test_shell_equivalence(self):
  f=rectangle(2,4,6,3,7);s=Part.makeShell([f]);self.vector(contact_surface_centroid(s),list(s.CenterOfMass))
 def test_single_face_compound(self):
  f=rectangle(2,4,6,3,7);self.vector(contact_surface_centroid(Part.makeCompound([f])),list(f.CenterOfMass))
 def test_unequal_disconnected_patches_area_weighted(self):
  f=rectangle(0,0,2,2);g=rectangle(10,0,4,2,5)
  self.vector(contact_surface_centroid(Part.makeCompound([f,g])),[(4*1+8*12)/12,1,40/12])
 def test_face_subdivision_invariance(self):
  whole=rectangle(0,0,4,3,5);split=[rectangle(0,0,1,3,5),rectangle(1,0,3,3,5)]
  self.vector(contact_surface_centroid(Part.makeCompound(split)),list(contact_surface_centroid(whole)))
 def test_rigid_transform_covariance(self):
  sh=Part.makeCompound([rectangle(0,0,2,2),rectangle(10,0,4,2,5)]);c=contact_surface_centroid(sh)
  p=A.Placement(A.Vector(7,-11,19),A.Rotation(A.Vector(1,3,2),37));sh.Placement=p
  self.vector(contact_surface_centroid(sh),list(p.multVec(c)))
 def test_curved_shell_uses_surface_not_volume_center(self):
  f=next(f for f in Part.makeCone(3,1,4).Faces if type(f.Surface).__name__=='Cone')
  self.vector(contact_surface_centroid(Part.makeCompound([f])),list(f.CenterOfMass))
 def test_edges_add_no_surface_weight(self):
  f=rectangle(0,0,2,2);e=Part.makeLine(A.Vector(100,100,100),A.Vector(200,200,200))
  self.vector(contact_surface_centroid(Part.makeCompound([f,e])),list(f.CenterOfMass))
 def test_real_disconnected_face_intersection(self):
  def u(y):
   points=[(0,0),(6,0),(6,6),(5,6),(5,1),(1,1),(1,6),(0,6),(0,0)]
   if y:points=[(x,6-z) for x,z in points]
   return Part.Face(Part.makePolygon([A.Vector(x,z,0) for x,z in points]))
  a=u(0);b=u(5);self.assertEqual(len(a.Faces),1);self.assertEqual(len(b.Faces),1)
  common=a.Faces[0].common(b.Faces[0]);self.assertGreater(len(common.Faces),1)
  self.vector(contact_surface_centroid(common),[3,3,0]);self.assertAlmostEqual(common.Area,12)
 def test_empty_contact_is_error(self):
  with self.assertRaisesRegex(ValueError,'No positive'):contact_surface_centroid(Part.makeCompound([]))
 def test_line_contact_is_error(self):
  with self.assertRaisesRegex(ValueError,'No positive'):contact_surface_centroid(Part.makeLine(A.Vector(),A.Vector(1,0,0)))
 def test_nonfinite_face_measure_is_error(self):
  for area,center in [(float('nan'),[0,0,0]),(-1,[0,0,0]),(1,[float('inf'),0,0])]:
   with self.subTest(area=area,center=center),self.assertRaises(ValueError):
    contact_surface_centroid(SimpleNamespace(Faces=[SimpleNamespace(Area=area,CenterOfMass=center)],Area=area))
 def test_missing_area_is_not_silently_discarded(self):
  with self.assertRaisesRegex(ValueError,'does not match'):
   contact_surface_centroid(SimpleNamespace(Faces=[rectangle(0,0,1,1)],Area=2))
 def test_clamp_existing_success_and_failed_contact_preserved(self):
  with tempfile.TemporaryDirectory() as tmp:
   sh,si=fixture(Path(tmp)/'fixture');record=si['clamp_stacks'][0];r=clamp_stack(sh,record)
   self.assertEqual(r['verdict'],'YES');self.assertFalse(r['evidence']['grants_full_rigid_constraint'])
   sh['ring'].translate(A.Vector(0,0,.2));failed=clamp_stack(sh,record)
   self.assertEqual(failed['verdict'],'NO');self.assertEqual(failed['category'],'ENGINEERING')
