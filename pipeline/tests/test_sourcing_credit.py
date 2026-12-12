import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vendor/release044/evaluator/engine'))
from sourcing_credit import certificate
from mechascent.feedback import make,render

class SourcingCreditTests(unittest.TestCase):
 def fixture(self):
  pop=[dict(id='bolt1',item_id='bolt',members=['screw1'],kind='screw'),dict(id='bolt2',item_id='bolt',members=['screw2'],kind='screw'),dict(id='bearing',item_id='bearing',members=['inner','outer'],kind='bearing')]
  ev=dict(units={u['id']:dict(unit=u,dimensions={'length':6},cad_dimensions={'length':6},binding={'evidence':['verified']}) for u in pop},failures=[],gaps=[],input_errors=[])
  return pop,ev
 def test_one_wrong_unit_preserves_other_credit(self):
  p,e=self.fixture();e['failures']=[dict(unit='bolt1',reason='wrong length')];old=copy.deepcopy(e);c=certificate(p,e)
  self.assertEqual(c['credited_units'],2);self.assertEqual(c['zero_credit_units'],1);self.assertAlmostEqual(c['percentage'],200/3);self.assertEqual(e,old)
  self.assertEqual(c['items'][1]['percentage'],50);self.assertAlmostEqual(c['points'],5.95*2/3);self.assertEqual(c['maximum_points'],5.95);self.assertFalse(c['full_sourcing_pass'])
 def test_wrong_sku_fails_its_item_only(self):
  p,e=self.fixture();e['failures']=[dict(item_id='bolt',reason='wrong SKU')];c=certificate(p,e)
  self.assertEqual([u['credit'] for u in c['units']],[0,0,1]);self.assertAlmostEqual(c['percentage'],100/3)
 def test_bearing_rings_count_once(self):
  p,e=self.fixture();c=certificate(p,e);self.assertEqual(c['total_units'],3);self.assertEqual(c['percentage'],100);self.assertTrue(c['full_sourcing_pass'])
 def test_missing_facts_never_invent_pass(self):
  p,e=self.fixture();del e['units']['bolt1'];c=certificate(p,e);self.assertIsNone(c['percentage']);self.assertEqual(c['percentage_bounds'],[200/3,100])
 def test_same_unit_failure_decided_despite_gap(self):
  p,e=self.fixture();e['failures']=[dict(unit='bolt1',reason='wrong length')];e['gaps']=[dict(unit='bolt1',reason='unknown material')];c=certificate(p,e);self.assertEqual(c['units'][0]['credit'],0);self.assertEqual(c['unresolved_units'],0)
 def test_different_unit_gap_remains_unknown(self):
  p,e=self.fixture();e['failures']=[dict(unit='bolt1',reason='wrong length')];e['gaps']=[dict(unit='bearing',reason='no source')];c=certificate(p,e);self.assertIsNone(c['percentage']);self.assertEqual(c['unresolved_units'],1)
 def test_duplicate_or_unbound_evidence_rejected(self):
  p,e=self.fixture()
  with self.assertRaises(ValueError):certificate(p+[p[0]],e)
  e['units']['bolt1']['unit']=dict(p[0],members=['changed'])
  with self.assertRaises(ValueError):certificate(p,e)
 def test_no_empty_population_perfect_score(self):
  c=certificate([],dict(units={},failures=[],gaps=[],input_errors=[]));self.assertIsNone(c['percentage']);self.assertFalse(c['full_sourcing_pass'])
 def test_feedback_keeps_separate_credit(self):
  p,e=self.fixture();e['failures']=[dict(unit='bolt1',reason='wrong length')];c=certificate(p,e)
  r=dict(score=42,feasible=False,criteria=[dict(id='SRC-01',status='DECIDED',verdict='NO',points=0,evidence={'details':e},sourcing_credit=c)])
  old=copy.deepcopy(r);f=make(r);self.assertEqual(r,old);self.assertEqual(f['criteria'][0]['sourcing_credit'],c);self.assertIn('wrong length',render(f));self.assertEqual(f['score'],42)

class FinalClassificationCreditTests(unittest.TestCase):
 def test_classifier_metadata_is_bound_before_scoring(self):
  from benchmark_catalog import classify_result
  from sourcing_credit import validate
  pop,ev=SourcingCreditTests().fixture();ev['sourcing_population']=pop;ev['failures']=[dict(unit='bolt1',reason='Measured mismatch')]
  result=classify_result(ev);final=result['evidence'];credit=final['sourcing_credit']
  row=dict(id='SRC-01',status='DECIDED',verdict='NO',points=credit['points'],sourcing_credit=credit,evidence={'details':final})
  self.assertAlmostEqual(validate(row),5.95*2/3)
  final['decision_rule']='tampered after scoring'
  with self.assertRaises(ValueError):validate(row)
