import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
from benchmark_metrics import measured_gear_occurrences
class GearSubtotal(unittest.TestCase):
 def test_uses_actual_measured_roles_without_manifest_role_duplication(self):
  rows=[dict(instance_id=n,role=r) for n,r in [('s','sun'),('p','planet'),('r','ring'),('c','carrier')]]
  self.assertEqual(measured_gear_occurrences([dict(measurements=rows)]),{'s','p','r'})
 def test_shared_ring_and_compound_sun_carrier_count_once(self):
  stages=[dict(measurements=[dict(instance_id='ring',role='ring'),dict(instance_id='sun',role='sun'),dict(instance_id='compound',role='carrier')]),dict(measurements=[dict(instance_id='ring',role='ring'),dict(instance_id='compound',role='sun')])]
  self.assertEqual(measured_gear_occurrences(stages),{'ring','sun','compound'})
 def test_no_measured_gears_has_empty_subtotal(self):
  self.assertEqual(measured_gear_occurrences([dict(measurements=[])]),set())
 def test_malformed_measurements_do_not_invent_classification(self):
  with self.assertRaises(KeyError):measured_gear_occurrences([dict(measurements=[dict(instance_id='s')])])
