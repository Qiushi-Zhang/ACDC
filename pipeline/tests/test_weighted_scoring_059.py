import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vendor/release044/evaluator/engine'))
from registry import CRITERIA,scoring_profile
from execution import criterion_report
from partial_credit import certificate as partial
from sourcing_credit import certificate as sourcing

class WeightedScoring(unittest.TestCase):
 def rows(self,wrong=0):
  rows=[]
  for k,c in CRITERIA.items():
   r=dict(id=k,status='DECIDED',verdict='YES',evidence={'test_certificate':True})
   if k.startswith('SO-'):r['points']=c['weight']
   if k in ('MF-01','FR-02'):
    cert=partial(k,[dict(instance='one',verdict='YES',evidence={'measured':True})],'a'*64)
    r.update(partial_credit=cert,points=cert['points'],points_bounds=cert['points_bounds'],score_status='DECIDED')
   if k=='SRC-01':
    pop=[dict(id=str(i),item_id=str(i),kind='screw',members=['s'+str(i)]) for i in range(5)]
    ev=dict(sourcing_population=pop,units={u['id']:dict(unit=u,dimensions={'length':6},cad_dimensions={'length':6},binding={'hash':'verified'}) for u in pop},failures=[dict(unit=str(i),reason='wrong length') for i in range(wrong)],gaps=[],input_errors=[])
    c=sourcing(pop,ev);ev['sourcing_credit']=c
    r.update(verdict='NO' if wrong else 'YES',evidence={'details':ev},sourcing_credit=c,points=c['points'])
   rows.append(r)
  return rows
 def test_exact_100_point_profile(self):
  self.assertEqual(scoring_profile('benchmark')['maximum_points'],100)
  self.assertEqual([CRITERIA[k]['weight'] for k in ['SRC-01','RS-01','FIT-01']],[5.95,5,3])
  self.assertEqual(CRITERIA['HC-05']['weight'],8.77)
 def test_all_pass_100_and_feasible(self):
  rows=self.rows();old=copy.deepcopy(rows);r=criterion_report(rows);self.assertEqual(r['score'],100);self.assertTrue(r['feasible']);self.assertEqual(rows,old)
 def test_partial_source_points_without_feasibility(self):
  r=criterion_report(self.rows(4));self.assertEqual(r['score'],95.24);self.assertFalse(r['feasible'])
 def test_all_wrong_sources_zero_only_source(self):
  r=criterion_report(self.rows(5));self.assertEqual(r['score'],94.05);self.assertFalse(r['feasible'])
 def test_support_and_fit_weighted(self):
  rows=self.rows()
  for r in rows:
   if r['id'] in ('RS-01','FIT-01'):r['verdict']='NO'
  r=criterion_report(rows);self.assertEqual(r['score'],92);self.assertFalse(r['feasible'])
 def test_unknown_source_cannot_be_scored(self):
  rows=self.rows();r=next(r for r in rows if r['id']=='SRC-01');ev=r['evidence']['details'];ev.pop('sourcing_credit');ev['gaps']=[dict(unit='0',reason='Not retrieved')];c=sourcing(ev['sourcing_population'],ev);ev['sourcing_credit']=c;r.update(sourcing_credit=c,points=None,status='EVALUATOR_ERROR',verdict=None)
  result=criterion_report(rows);self.assertIsNone(result['score']);self.assertEqual(result['status'],'EVALUATOR_ERROR')
 def test_forged_source_credit_not_accepted(self):
  rows=self.rows(4);r=next(r for r in rows if r['id']=='SRC-01');r['points']=5
  self.assertIsNone(criterion_report(rows)['score'])
 def test_boolean_not_numeric_source_points(self):
  rows=self.rows(4);r=next(r for r in rows if r['id']=='SRC-01');r['points']=True
  self.assertIsNone(criterion_report(rows)['score'])
 def test_objective_above_new_weight_rejected(self):
  rows=self.rows();next(r for r in rows if r['id']=='SO-MASS')['points']=5
  self.assertIsNone(criterion_report(rows)['score'])
 def test_partial_manufacturing_scaled(self):
  rows=self.rows();r=next(r for r in rows if r['id']=='MF-01');cert=partial('MF-01',[dict(instance='a',verdict='YES',evidence={'measured':True}),dict(instance='b',verdict='NO',evidence={'measured':True})],'a'*64);r.update(verdict='NO',partial_credit=cert,points=cert['points'],points_bounds=cert['points_bounds'])
  result=criterion_report(rows);self.assertEqual(r['points'],4.725);self.assertAlmostEqual(result['score'],95.275)
