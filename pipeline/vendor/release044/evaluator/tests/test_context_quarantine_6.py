import copy,json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_catalog_context_10 as old
from catalog_context_binding import qualified_context
from benchmark_catalog import bound_facts

class FieldQuarantine(unittest.TestCase):
 def setUp(self):
  self.fixture=old.BindingTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
 def conflict(self):
  f=self.fixture;p=json.loads(f.result['text']);fact=copy.deepcopy(next(x for x in p['facts'] if x['dimension']=='bore'));fact['value']=200;p['facts'].append(fact)
  f.result['text']=json.dumps(p);f.proposal['dimensions_mm']['bore']=200
  f.proposal['evidence'].append(copy.deepcopy(next(e for e in f.proposal['evidence'] if e['dimension']=='bore')));f.save()
 def test_quarantine_preserves_identity_not_conflicting_fact(self):
  self.conflict();f=self.fixture;ok,fields=qualified_context(f.row,f.proposal,f.root)
  self.assertTrue(ok);self.assertEqual(fields,{'bore'})
  receipts=json.loads((old.CATALOG/'receipts.json').read_text())['records'];dims,binding=bound_facts(f.row,f.proposal,f.root,receipts)
  self.assertNotIn('bore',dims);self.assertIn('od',dims);self.assertEqual(binding['unresolved_fields'],['bore'])
 def test_false_identity_still_rejected(self):
  self.conflict();f=self.fixture;p=json.loads(f.result['text']);p['identity_verified']=False;f.result['text']=json.dumps(p);f.save()
  self.assertFalse(qualified_context(f.row,f.proposal,f.root)[0])
 def test_altered_proposal_still_rejected(self):
  self.conflict();f=self.fixture;f.proposal['dimensions_mm']['od']=99
  self.assertFalse(qualified_context(f.row,f.proposal,f.root)[0])
 def test_missing_receipt_still_rejected(self):
  self.conflict();f=self.fixture;self.assertEqual(bound_facts(f.row,f.proposal,f.root,[])[0],{})
 def test_legacy_strict_api_remains_strict(self):
  self.conflict();self.assertFalse(self.fixture.check())

if __name__=='__main__':unittest.main(verbosity=2)
