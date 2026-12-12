import unittest,tempfile,json,hashlib
from pathlib import Path
from unittest.mock import patch
from mechascent.design_restrictions import check,declared_violations,POLICY
from mechascent.harness import report_from_raw
from mechascent.experiment import REQUIRED
class Tests(unittest.TestCase):
 def test_required_and_aliases(self):
  self.assertIn('design_policy.json',REQUIRED)
  for name in ['split_ring_groove','split ring','slit-ring','circlip','SNAP RING']:
   self.assertTrue(declared_violations({'structural_interfaces.json':{'connections':[{'mechanism':name,'id':'renamed'}]}}))
  self.assertFalse(declared_violations({'structural_interfaces.json':{'connections':[{'mechanism':'interference_fit'}]}}))
 def test_missing_false_bad_hash_rejections(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);(p/'assembly.step').write_text('opaque')
   self.assertEqual(check(p)['status'],'REJECTED_INPUT')
   for flag,h in [(False,hashlib.sha256(b'opaque').hexdigest()),(True,'wrong')]:
    (p/'design_policy.json').write_text(json.dumps(dict(schema_version=POLICY,assembly_step_sha256=h,no_split_ring_retention=flag)))
    r=check(p);self.assertEqual(r['status'],'REJECTED_INPUT');self.assertIsNone(r['issues'][0]['physical_verdict'])
 def test_policy_zero_continues_without_physical_results(self):
  from mechascent.release import imports
  imports()
  from registry import CRITERIA
  from mechascent.design_restrictions import rejection
  from mechascent.submission_policy import can_continue
  r=report_from_raw(rejection([{'kind':'test'}]),CRITERIA)
  self.assertEqual(r['score'],0);self.assertEqual(r['benchmark_coverage']['measured_criteria'],0);self.assertTrue(can_continue(r))
