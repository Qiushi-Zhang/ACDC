import sys,unittest,copy,math
from pathlib import Path
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'engine'))
import bootstrap;bootstrap.activate()
import FreeCAD as A,Part
from countersunk_dimensions import measure,drive_anchor
from stock_modification import check
from tool_paths import evaluate_trace
from outcomes import answer

def screw(rim=.4):
 s=Part.makeCylinder(1,4).fuse(Part.makeCone(1,2,1,A.Vector(0,0,4)))
 if rim:s=s.fuse(Part.makeCylinder(2,rim,A.Vector(0,0,5)))
 return s.removeSplitter()

class ScrewRim(unittest.TestCase):
 def good(self,s):
  r=measure(s);self.assertEqual(r['status'],'PASS',r);return r
 def test_rimless_backwards_compatible(self):
  r=self.good(screw(0));self.assertEqual(r['dimensions_mm'],dict(diameter=2.,length=5.,head_diameter=4.,head_height=1.));self.assertIsNone(r['head_rim'])
 def test_rim_height_and_plane(self):
  r=self.good(screw());self.assertAlmostEqual(r['dimensions_mm']['head_height'],1.4);self.assertAlmostEqual(r['dimensions_mm']['length'],5.4);self.assertEqual(r['drive_point_mm'],[0.,0.,5.4])
 def test_unequal_rim_height_not_hardcoded(self):
  r=self.good(screw(.73));self.assertAlmostEqual(r['drive_point_mm'][2],5.73)
 def test_rotated_translated_profile(self):
  s=screw();pl=A.Placement(A.Vector(4,2,-3),A.Rotation(A.Vector(1,2,3),137));s.Placement=pl;r=self.good(s)
  self.assertAlmostEqual(r['dimensions_mm']['length'],5.4);self.assertLess((A.Vector(*r['drive_point_mm'])-pl.multVec(A.Vector(0,0,5.4))).Length,1e-7)
 def test_reversed_axis(self):
  s=screw();s.rotate(A.Vector(),A.Vector(1,0,0),180);r=self.good(s);self.assertAlmostEqual(r['drive_point_mm'][2],-5.4);self.assertAlmostEqual(r['drive_outward_axis'][2],-1)
 def test_no_geometry_mutation(self):
  s=screw();v=s.Volume;b=s.exportBrepToString();self.good(s);self.assertEqual(v,s.Volume);self.assertEqual(b,s.exportBrepToString())
 def test_detached_rim_is_gap(self):
  s=Part.makeCompound([screw(0),Part.makeCylinder(2,.4,A.Vector(0,0,5.1))]);self.assertEqual(measure(s)['status'],'FAIL')
 def test_wrong_rim_radius_is_gap(self):
  s=screw(0).fuse(Part.makeCylinder(1.8,.4,A.Vector(0,0,5)));self.assertEqual(measure(s)['status'],'FAIL')
 def test_off_axis_rim_is_gap(self):
  s=screw(0).fuse(Part.makeCylinder(2,.4,A.Vector(.1,0,5)));self.assertEqual(measure(s)['status'],'FAIL')
 def test_partial_rim_is_gap(self):
  s=screw().cut(Part.makeBox(3,3,.4,A.Vector(0,0,5)));self.assertEqual(measure(s)['status'],'FAIL')
 def test_partial_cone_is_gap(self):
  s=screw().cut(Part.makeBox(3,3,.5,A.Vector(0,0,4.2)));self.assertEqual(measure(s)['status'],'FAIL')
 def test_socket_preserves_exterior_semantics_only(self):
  s=screw().cut(Part.makeCylinder(.4,.2,A.Vector(0,0,5.2)));r=self.good(s);self.assertIn('socket',r['scope']);self.assertAlmostEqual(r['drive_point_mm'][2],5.4)
 def test_bound_faces_required(self):
  s=screw();r=self.good(s);self.assertEqual(drive_anchor(s,s.Faces[r['shank_face_index']-1],s.Faces[r['head_face_index']-1])['status'],'PASS')
  self.assertEqual(drive_anchor(s,s.Faces[r['head_rim']['face_index']-1],s.Faces[r['head_face_index']-1])['status'],'FAIL')
 def test_rimmed_stock_shortening(self):
  s=screw();r=self.good(s);row=dict(modification='distal_shank_cut',stock_length_mm='8',finished_overall_length_mm='5.4');facts=dict(r['dimensions_mm'],length=8,material='steel',drive_size=1.3)
  self.assertEqual(check(s,r,row,facts)['status'],'CERTIFIED')
 def path_case(self,end=5.4,shape=None):
  s=shape if shape is not None else screw();r=measure(s)
  si=next(i for i,f in enumerate(s.Faces,1) if type(f.Surface).__name__=='Cylinder' and abs(f.Surface.Radius-1)<1e-7)
  hi=next(i for i,f in enumerate(s.Faces,1) if type(f.Surface).__name__=='Cone')
  op=dict(id='tighten',instances=['bolt'],process_type='fasten',translation_path=[[0,0,20],[0,0,0]],tool_axis=[0,0,1],tool_tip_path=[[0,0,100],[0,0,end+20]],tool_withdrawal_tip_path=[[0,0,end],[0,0,100]])
  docs={'structural_interfaces.json':{'installed_screws':[dict(id='bolt',driver={'tool_id':'HEX_1P5'},head={'shank_face':f'bolt:Face{si}','head_face':f'bolt:Face{hi}'})]},'assembly_plan.json':{'operations':[op]}}
  state=answer('YES','assembly_state',{'steps':[dict(operation='tighten',poses_before={},poses_after={'bolt':[0,0,0]})]})
  return evaluate_trace(dict(documents=docs,shapes={'bolt':s}),state)
 def test_tool_path_at_outer_rim_passes(self):
  r=self.path_case();self.assertEqual(r['verdict'],'YES',r)
 def test_tool_path_at_old_cone_top_fails(self):
  r=self.path_case(5);self.assertEqual(r['category'],'ENGINEERING');self.assertEqual(r['verdict'],'NO')
 def test_unknown_profile_is_gap_not_physical_no(self):
  s=screw(0).fuse(Part.makeCylinder(1.8,.4,A.Vector(0,0,5)))
  r=self.path_case(shape=s);self.assertEqual(r['category'],'PIPELINE_GAP');self.assertIsNone(r['verdict'])

if __name__=='__main__':unittest.main()
