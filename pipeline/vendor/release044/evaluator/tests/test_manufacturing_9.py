import sys,unittest,copy,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
from benchmark_manufacturing import classify
class ManufacturingTests(unittest.TestCase):
 def fixture(self):return dict(instance_id='p',slice_summary={'slicing_succeeded':True},mesh_volume_relative_error=0,bed_envelope_pass=True,bed_contact_area_mm2=10,com_projection_in_contact_hull=True,layers_checked=10,unanchored_component_count=0,components_without_extrusion_count=0,unresolved_bridge_count=0,support_extrusion_filament_mm=0,raft_extrusion_filament_mm=0)
 def result(self,r):return classify({'part_results':[r]},[{'instance_id':'p'}])
 def test_all_measured_pass(self):self.assertEqual(self.result(self.fixture())['verdict'],'YES')
 def test_unknown_without_failure_stays_unknown(self):
  r=self.fixture();r['unresolved_bridge_count']=2;self.assertIsNone(self.result(r)['verdict'])
 def test_known_support_failure_with_unknown_bridge(self):
  r=self.fixture();r.update(unresolved_bridge_count=2,support_extrusion_filament_mm=1);v=self.result(r);self.assertEqual(v['verdict'],'NO');self.assertEqual(v['evidence']['incomplete'][0]['kind'],'ANALYSIS_GAP');self.assertFalse(v['evidence']['all_subchecks_resolved'])
 def test_incomplete_execution_not_hidden(self):
  r=self.fixture();r.update(unresolved_bridge_count=2,support_extrusion_filament_mm=1);r['slice_summary']['slicing_succeeded']=False;self.assertIsNone(self.result(r)['verdict'])
 def test_bad_mesh_not_hidden(self):
  r=self.fixture();r.update(mesh_volume_relative_error=.1,support_extrusion_filament_mm=1);self.assertIsNone(self.result(r)['verdict'])
 def test_missing_occurrence_not_hidden(self):self.assertIsNone(classify({'part_results':[]},[{'instance_id':'p'}])['verdict'])
 def test_real_d1_unknown_bridges_remain(self):
  r=json.loads(Path('/home/qiushi/Documents/Codex/2026-11-01/can-x20/mechascent_v2_gpt_6_astra_medium_full_no_fem_three_20261123/runs/20261123T192959Z-a3e1fd85/evaluations/E1/A000/worker/manufacturing_result.json').read_text());v=classify(r,[{'instance_id':x['instance_id']} for x in r['part_results']]);self.assertEqual(v['verdict'],'NO');self.assertEqual(len(v['evidence']['incomplete']),4);self.assertEqual(len(v['evidence']['demonstrated_nominal_screen_failures']),21)
if __name__=='__main__':unittest.main()
