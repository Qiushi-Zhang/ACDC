import sys,unittest,copy
from pathlib import Path
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'engine'))
import bootstrap;bootstrap.activate()
import FreeCAD as A,Part
from countersunk_dimensions import measure
from stock_modification import check

class Shortening(unittest.TestCase):
 def fixture(self):
  s=Part.makeCylinder(1,4).fuse(Part.makeCone(1,2,1,A.Vector(0,0,4))).removeSplitter()
  d=measure(s);row=dict(modification='distal_shank_cut',stock_length_mm='8',finished_overall_length_mm='5')
  facts=dict(d['dimensions_mm'],length=8,material='steel',drive_size=1.3)
  return s,d,row,facts
 def test_nominal_cut_and_input_unchanged(self):
  s,d,row,f=self.fixture();v=s.Volume;before=copy.deepcopy((d,row,f));r=check(s,d,row,f)
  self.assertEqual(r['status'],'CERTIFIED');self.assertEqual(r['removed_length_mm'],3);self.assertEqual(v,s.Volume);self.assertEqual((d,row,f),before)
 def test_reversed_rotated_axis(self):
  s,d,row,f=self.fixture();s.Placement=A.Placement(A.Vector(4,2,-3),A.Rotation(A.Vector(1,2,3),137))
  self.assertEqual(check(s,measure(s),row,f)['status'],'CERTIFIED')
 def test_missing_declaration_not_assumed(self):
  s,d,row,f=self.fixture();row.pop('modification');self.assertEqual(check(s,d,row,f)['status'],'UNRESOLVED')
 def test_missing_source_fact_not_invented(self):
  s,d,row,f=self.fixture();f.pop('head_height');self.assertEqual(check(s,d,row,f)['status'],'UNRESOLVED')
 def test_declared_cad_length_contradiction_is_input(self):
  s,d,row,f=self.fixture();row['finished_overall_length_mm']='6';self.assertEqual(check(s,d,row,f)['status'],'REJECTED_INPUT')
 def test_cut_cannot_lengthen(self):
  s,d,row,f=self.fixture();row['stock_length_mm']='4';f['length']=4;self.assertEqual(check(s,d,row,f)['status'],'NO')
 def test_head_cannot_be_modified(self):
  s,d,row,f=self.fixture();f['head_diameter']=5;self.assertEqual(check(s,d,row,f)['status'],'NO')
 def test_tip_hole_requires_adapter(self):
  s,d,row,f=self.fixture();s=s.cut(Part.makeCylinder(.2,1));d=measure(s);self.assertEqual(check(s,d,row,f)['status'],'UNRESOLVED')
 def test_nonfinite_declaration(self):
  s,d,row,f=self.fixture();row['stock_length_mm']='nan';self.assertEqual(check(s,d,row,f)['status'],'REJECTED_INPUT')
if __name__=='__main__':unittest.main()
