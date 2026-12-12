import sys,unittest,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE));import runner
class OwnPathTests(unittest.TestCase):
 def setUp(self):
  self.base=Path('/inert');self.original=self.base/'runs/207/D2';self.review=self.base/'reviews/207/D2';self.own=self.base/'parallel_experiments/207_astra'
 def allowed(self,field,path):return runner.evidence_path_allowed(field,path,self.original,self.review,self.own)
 def test_compiled_in_own_plans_admitted(self):self.assertTrue(self.allowed('prior_compiled',self.own/'plans/strength/compiled.json'))
 def test_report_in_own_plans_refused(self):self.assertFalse(self.allowed('prior_report',self.own/'plans/report.json'))
 def test_engineering_in_own_plans_refused(self):self.assertFalse(self.allowed('prior_engineering',self.own/'plans/engineering.json'))
 def test_sibling_workspace_refused(self):self.assertFalse(self.allowed('prior_compiled',self.own.parent/'208_fable/plans/compiled.json'))
 def test_parent_traversal_refused(self):self.assertFalse(self.allowed('prior_compiled',self.own/'plans/../../208_fable/plans/compiled.json'))
 def test_original_own_evidence_preserved(self):
  for field in ['prior_report','prior_engineering','prior_compiled']:
   self.assertTrue(self.allowed(field,self.original/'saved.json'));self.assertTrue(self.allowed(field,self.review/'saved.json'))
 def test_sibling_review_refused(self):self.assertFalse(self.allowed('prior_report',self.review.parent.parent/'208/D0/report.json'))
if __name__=='__main__':unittest.main(verbosity=2)
