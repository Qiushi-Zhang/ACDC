import sys,unittest,json,hashlib
from pathlib import Path
from mechascent.config import ROOT
sys.path.insert(0,str(ROOT/'vendor/baseline'))
from gear_axis_selection import select,candidates

class AxisSelectionTests(unittest.TestCase):
 def test_fem_namespace_manifest_matches_selected_baseline(self):
  # FEM verifies the canonical mount, which is the selected vendored baseline,
  # not the historical host directory at that same absolute path.
  binding=json.loads((ROOT/'vendor/release044/evaluator/fem/runtime_binding.json').read_text())
  canonical='/home/qiushi/Documents/Codex/2026-11-01/can-x20/hybrid_eval/releases/v1_3_28/release_manifest.json'
  actual=hashlib.sha256((ROOT/'vendor/baseline/release_manifest.json').read_bytes()).hexdigest()
  self.assertEqual(binding['files'][canonical],actual)
 def spec(self,points):return dict(axis_candidates=points,teeth=18,pitch=7.65)
 def row(self,**kw):return dict(teeth=18,rmin=6.58,rmax=8.5,axis_periodicity_error_mm=.008,**kw)
 def test_face_order_cannot_choose_offaxis_hole(self):
  def measure(x,z):
   if x[1]!=0:raise ValueError('No resolved toothed radial envelope')
   return self.row()
  for points in [[[15.3,-4.7],[15.3,0]],[[15.3,0],[15.3,-4.7]]]:
   self.assertEqual(select(self.spec(points),42.2,measure)['axis_selection']['axis_xy_mm'],[15.3,0])
 def test_ambiguous_centers_remain_unresolved(self):
  with self.assertRaisesRegex(ValueError,'No uniquely verified'):select(self.spec([[0,0],[1,0]]),0,lambda x,z:self.row())
 def test_nonperiodic_matching_count_cannot_authorize_axis(self):
  def measure(x,z):
   r=self.row();r['axis_periodicity_error_mm']=.2;return r
  with self.assertRaises(ValueError):select(self.spec([[0,0]]),0,measure)
 def test_wrong_count_and_absent_coverage_remain_unresolved(self):
  for kind in ['teeth','rmin']:
   def measure(x,z):
    r=self.row();r[kind]=10;return r
   with self.assertRaises(ValueError):select(self.spec([[0,0]]),0,measure)
 def test_nearly_duplicate_axes_are_one_candidate(self):
  self.assertEqual(len(candidates([[0,0],[.0000001,0]])),1)
 def test_resource_bound_is_explicit(self):
  with self.assertRaises(ValueError):candidates([[x,0] for x in range(33)])
 def test_execution_errors_not_swallowed(self):
  def measure(x,z):raise RuntimeError('kernel failure')
  with self.assertRaises(RuntimeError):select(self.spec([[0,0]]),0,measure)
