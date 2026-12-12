import unittest,math
import FreeCAD as A,Part
from brep_bounds import bounds
from sweep import pair,separated_bounds
from contact_index import ContactIndex
from bearing_support import face_bounds_separate

class BrepBoundsTests(unittest.TestCase):
 def fixture(self):
  cylinder=Part.makeCylinder(2,3);cylinder.tessellate(.05)
  # This original solid penetrates the cylindrical cap between mesh samples.
  box=Part.makeBox(.04,.0002,1,A.Vector(-.02,1.9995,1))
  self.assertGreater(box.common(cylinder).Volume,1e-7)
  self.assertLess(cylinder.BoundBox.YMax,box.BoundBox.YMin)
  return cylinder,box
 def test_original_extrema_are_cache_independent(self):
  a=Part.makeCylinder(2,3);cold=bounds(a,include_shape_tolerance=False)
  a.tessellate(.05);warm=bounds(a,include_shape_tolerance=False)
  for k in 'XYZ':
   for end in ['Min','Max']:self.assertEqual(getattr(cold,k+end),getattr(warm,k+end))
  self.assertEqual(warm.YMax,2.)
 def test_kernel_tolerance_only_expands_bounds(self):
  a,b=self.fixture();nominal=bounds(a,include_shape_tolerance=False);broad=bounds(a)
  for k in 'XYZ':
   self.assertLessEqual(getattr(broad,k+'Min'),getattr(nominal,k+'Min'))
   self.assertGreaterEqual(getattr(broad,k+'Max'),getattr(nominal,k+'Max'))
 def test_whole_sweep_does_not_drop_thin_penetration(self):
  a,b=self.fixture();self.assertIsNone(separated_bounds(a,b,[0,0,0],[0,0,0]))
  self.assertEqual(pair(a,b,[[0,0,0],[0,0,0]])['verdict'],'NO')
 def test_face_broad_phase_does_not_drop_thin_penetration(self):
  a,b=self.fixture();self.assertFalse(face_bounds_separate(a,b))
  self.assertTrue(ContactIndex({'a':a,'b':b}).intersects_or_touches('a','b'))
 def test_full_translation_retains_real_gap_certificate(self):
  a=Part.makeCylinder(2,3);b=Part.makeBox(1,1,1,A.Vector(8,8,1))
  cold=separated_bounds(a,b,[0,0,0],[1,0,0]);a.tessellate(.05);b.tessellate(.05)
  self.assertEqual(cold,separated_bounds(a,b,[0,0,0],[1,0,0]));self.assertGreater(cold['gap_mm'],0)
 def test_transformed_geometry_extrema_enclose_analytic_circle(self):
  a=Part.makeCylinder(2,3);p=A.Placement(A.Vector(11,-7,4),A.Rotation(A.Vector(1,2,3),31));a.Placement=p;a.tessellate(.05);bb=bounds(a)
  for z in [0,3]:
   for i in range(361):
    q=p.multVec(A.Vector(2*math.cos(i*math.pi/180),2*math.sin(i*math.pi/180),z))
    for k,v in zip('XYZ',q):self.assertLessEqual(getattr(bb,k+'Min'),v);self.assertGreaterEqual(getattr(bb,k+'Max'),v)
 def test_no_shape_or_cached_mesh_mutation(self):
  a,b=self.fixture();mesh=a.tessellate(.05);before=a.exportBrepToString();bounds(a);bounds(a,include_shape_tolerance=False)
  self.assertEqual(before,a.exportBrepToString());self.assertEqual(mesh,a.tessellate(.05))
if __name__=='__main__':unittest.main()
