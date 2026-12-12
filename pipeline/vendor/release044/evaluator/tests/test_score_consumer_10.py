import copy,json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'engine'),str(ROOT/'integration/prepared_app')]
from score_report import validate_report
from registry import CRITERIA
from execution import criterion_report
from score_fixture import scored_rows
from test_partial_credit_10 import row,unit
class ConsumerTests(unittest.TestCase):
 def report(self):
  rows=scored_rows([dict(id=k,status='DECIDED',verdict='YES',points=v['weight'],evidence={'internal':'test'}) for k,v in CRITERIA.items()])
  rows=[r for r in rows if r['id']!='FR-02']+[row('FR-02',[unit('a','YES',x=1),unit('b','NO',x=1)])]
  return criterion_report(rows)
 def validate(self,r):return validate_report(r,ROOT,{k:v['weight'] for k,v in CRITERIA.items()})
 def test_partial_complete_consumed(self):self.assertEqual(self.validate(self.report()),95.5)
 def test_old_binary_total_rejected(self):
  r=self.report();r['score']=91
  with self.assertRaises(ValueError):self.validate(r)
 def test_changed_profile_rejected(self):
  r=self.report();r['scoring_profile']['criteria']['FR-02'].pop('score_rule')
  with self.assertRaises(ValueError):self.validate(r)
 def test_forged_feasibility_rejected(self):
  r=self.report();r['feasible']=True
  with self.assertRaises(ValueError):self.validate(r)
 def test_unknown_contribution_not_zero(self):
  r=self.report();next(x for x in r['criteria'] if x['id']=='FR-02')['points']=None
  with self.assertRaises(ValueError):self.validate(r)
if __name__=='__main__':unittest.main()
