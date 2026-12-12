import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
import bootstrap;bootstrap.activate()
import FreeCAD as A,Part
from contact_index import ContactIndex
class Tests(unittest.TestCase):
 def verify(self,a,b,expected):
  sh={'a':a,'b':b};c=ContactIndex(sh);self.assertEqual(c.intersects_or_touches('a','b'),expected);self.assertEqual(c.intersects_or_touches('b','a'),expected);self.assertEqual(c.statistics['cache_hits'],1)
 def test_disjoint_boxes(self):self.verify(Part.makeBox(1,1,1),Part.makeBox(1,1,1,A.Vector(2,0,0)),False)
 def test_touching_faces(self):self.verify(Part.makeBox(1,1,1),Part.makeBox(1,1,1,A.Vector(1,0,0)),True)
 def test_touching_edge(self):self.verify(Part.makeBox(1,1,1),Part.makeBox(1,1,1,A.Vector(1,1,0)),True)
 def test_touching_point(self):self.verify(Part.makeBox(1,1,1),Part.makeBox(1,1,1,A.Vector(1,1,1)),True)
 def test_material_intersection(self):self.verify(Part.makeBox(1,1,1),Part.makeBox(1,1,1,A.Vector(.5,.5,.5)),True)
 def test_nested_solid(self):self.verify(Part.makeBox(3,3,3),Part.makeBox(1,1,1,A.Vector(1,1,1)),True)
 def test_empty_hole_not_containment(self):
  a=Part.makeCylinder(3,3).cut(Part.makeCylinder(2,3)).Solids[0];self.verify(a,Part.makeCylinder(1,1,A.Vector(0,0,1)),False)
 def test_external_cylinder_tangency(self):self.verify(Part.makeCylinder(1,1),Part.makeCylinder(1,1,A.Vector(2,0,0)),True)
 def test_coaxial_end_circle(self):
  a=Part.makeCylinder(2,1);b=Part.makeCylinder(3,1,A.Vector(0,0,1)).cut(Part.makeCylinder(2,1,A.Vector(0,0,1))).Solids[0];self.verify(a,b,True)
 def test_within_tolerance(self):self.verify(Part.makeBox(1,1,1),Part.makeBox(1,1,1,A.Vector(1.000005,0,0)),True)
 def test_beyond_tolerance(self):self.verify(Part.makeBox(1,1,1),Part.makeBox(1,1,1,A.Vector(1.00002,0,0)),False)
 def test_transformed_geometries(self):
  a=Part.makeBox(2,2,2);b=Part.makeBox(1,1,1,A.Vector(.5,.5,.5));p=A.Placement(A.Vector(8,-9,17),A.Rotation(A.Vector(1,2,3),43));a.Placement=p;b.Placement=p.multiply(b.Placement);self.verify(a,b,True)
if __name__=='__main__':unittest.main()
