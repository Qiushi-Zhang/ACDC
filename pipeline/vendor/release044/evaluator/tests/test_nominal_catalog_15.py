import unittest,tempfile,json,hashlib
from pathlib import Path
import test_full_units as fixtures
from benchmark_catalog import evaluate

class NominalCatalogPolicy(unittest.TestCase):
 def result(self,field=None,wrong_material=False):
  with tempfile.TemporaryDirectory() as t:
   ctx=fixtures.CatalogConsumer().fixture(Path(t));cat=ctx['catalog']
   obj=json.loads((cat/'catalog.json').read_text());p=obj['products'][0]
   p.pop('unit_mass_g');p['evidence']=[e for e in p['evidence'] if e['dimension']!='unit_mass_g']
   if field:
    p['dimensions_mm'].pop(field);p['evidence']=[e for e in p['evidence'] if e['dimension']!=field]
   if wrong_material:
    for p in ctx['documents']['design_manifest.json']['instances']:p['material']='aluminum'
   (cat/'catalog.json').write_text(json.dumps(obj))
   marker=json.loads((cat/'complete.json').read_text());marker['catalog_sha256']=hashlib.sha256((cat/'catalog.json').read_bytes()).hexdigest();(cat/'complete.json').write_text(json.dumps(marker))
   return evaluate(ctx,{})
 def test_no_mass_or_mass_evidence_needed(self):
  r=self.result();self.assertEqual(r['verdict'],'YES');self.assertEqual(r['evidence']['gaps'],[])
 def test_missing_dimension_still_unverified(self):
  r=self.result('bore');self.assertIsNone(r['verdict']);self.assertTrue(any('bore' in g.get('missing',[]) for g in r['evidence']['gaps']))
 def test_metric_aluminum_does_not_override_supplier_material_conformity(self):
  r=self.result(wrong_material=True);self.assertEqual(r['verdict'],'NO');self.assertTrue(any(g.get('dimension')=='material' for g in r['evidence']['failures']))
