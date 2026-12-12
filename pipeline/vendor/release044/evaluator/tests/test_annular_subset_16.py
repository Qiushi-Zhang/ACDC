import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'engine'),str(ROOT/'tests')]
from test_conical_contact_4 import Conical
from conical_contact import measure,certificate,ConicalGap
import FreeCAD as A,Part
class AnnularSubset(unittest.TestCase):
 def fixture(self,full_height=False,rotation=None):
  h,s,n,fs,axis,point=Conical().fixture()
  cut=Part.makeBox(5,5,2,A.Vector(0,-2.5,0 if full_height else .7))
  face=fs[1].cut(cut).Faces[0]
  if rotation:
   placement=A.Placement(A.Vector(11,-7,3),rotation)
   fs[0].Placement=placement;face.Placement=placement
  return fs[0],face,n
 def test_partial_top_preserves_exact_full_band(self):
  a,b,_=self.fixture();r=measure(a,b);proof=r['annular_subset']
  self.assertAlmostEqual(proof['interval_mm'][0],0);self.assertAlmostEqual(proof['interval_mm'][1],.7)
  self.assertAlmostEqual(proof['measured_common_area_mm2'],proof['analytic_band_area_mm2'])
  self.assertFalse(proof['physical_geometry_changed']);self.assertFalse(proof['missing_contact_added'])
 def test_full_height_half_contact_not_filled(self):
  a,b,_=self.fixture(True)
  with self.assertRaises(ConicalGap):measure(a,b)
 def test_arbitrary_placement(self):
  a,b,_=self.fixture(rotation=A.Rotation(A.Vector(1,2,3),67));r=measure(a,b)
  self.assertAlmostEqual(r['geometry']['interval_mm'][1]-r['geometry']['interval_mm'][0],.7)
 def test_no_axial_constraint_still_rejected(self):
  a,b,_=self.fixture();h,s,n,fs,axis,p=Conical().fixture(False)
  with self.assertRaisesRegex(ConicalGap,'axial restraint'):certificate(n,n.null(),'head','seat',a,b)
 def test_certificate_preserves_spin(self):
  a,b,n=self.fixture();r=certificate(n,n.null(),'head','seat',a,b)
  n.joint('head','seat',r['axis'],r['point_mm'],r['locks'],'cone')
  self.assertEqual(n.query('q','head','seat',r['axis'],r['point_mm'],['rz'],True)['verdict'],'YES')
 def test_gap_still_rejected(self):
  a,b,n=self.fixture();b.translate(A.Vector(.01,0,0))
  with self.assertRaises(ConicalGap):measure(a,b)
