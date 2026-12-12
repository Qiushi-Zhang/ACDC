import copy, math, sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine'))
import bootstrap; bootstrap.activate()
import mass_metric
import test_full_units
from benchmark_score import assemble

class IndependentMass(unittest.TestCase):
 def fixture(self):
  unit=dict(id='b',item_id='bearing',kind='bearing',members=['inner','outer'])
  insert=dict(id='i',item_id='insert',kind='insert',members=['insert'])
  docs={'design_manifest.json':dict(instances=[dict(instance_id='housing',roles=['CUSTOM_PRINTED'],material='PLA')]+[dict(instance_id=n,roles=['BEARING'],material='steel') for n in ['inner','outer']]),
   'structural_interfaces.json':dict(nominal_inserts=[dict(id='insert',face='housing:Face1')]),
   'purchase_unit_groups.json':dict(units=[unit,insert]),
   'purchase_bom.csv':[dict(item_id=n,supplier='amazon') for n in ['bearing','insert']]}
  inv=dict(status='DECIDED',evidence=dict(parts=[dict(instance_id=n,volume_mm3=100) for n in ['housing','inner','outer']]))
  facts={u['id']:dict(unit=copy.deepcopy(u),dimensions={'unit_mass_g':m}) for u,m in [(unit,2.),(insert,.5)]}
  return dict(documents=docs,job_results=dict(inventory=inv,catalog=dict(status='EVALUATOR_ERROR',evidence=dict(category='PIPELINE_GAP',evidence=dict(units=facts))),transmission=dict(status='EVALUATOR_ERROR')))
 def test_mass_independent_of_catalog_dimensions_and_motion(self):
  r=mass_metric.evaluate(self.fixture());self.assertEqual(r['status'],'DECIDED');self.assertAlmostEqual(r['mass_g'],133.624)
  self.assertEqual(len(r['contributions']),3)
 def test_missing_complete_bearing_mass_is_not_proxy_volume(self):
  ctx=self.fixture();del ctx['job_results']['catalog']['evidence']['evidence']['units']['b']['dimensions']['unit_mass_g']
  r=mass_metric.evaluate(ctx);self.assertIsNone(r['mass_g']);self.assertIsNone(r['points']);self.assertAlmostEqual(r['known_subtotal_g'],131.624);self.assertEqual(r['missing'][0]['kind'],'bearing')
 def test_missing_logical_insert_mass_not_zero(self):
  ctx=self.fixture();del ctx['job_results']['catalog']['evidence']['evidence']['units']['i']
  r=mass_metric.evaluate(ctx);self.assertIsNone(r['mass_g']);self.assertEqual(r['missing'][0]['kind'],'insert')
 def test_wrong_unit_binding_not_usable(self):
  ctx=self.fixture();ctx['job_results']['catalog']['evidence']['evidence']['units']['b']['unit']['members']=['other']
  self.assertIsNone(mass_metric.evaluate(ctx)['mass_g'])
 def test_invalid_unit_mass_never_scored(self):
  for value in [0,-1,float('nan'),float('inf'),True,'2']:
   with self.subTest(value=value):
    ctx=self.fixture();ctx['job_results']['catalog']['evidence']['evidence']['units']['b']['dimensions']['unit_mass_g']=value
    self.assertIsNone(mass_metric.evaluate(ctx)['mass_g'])
 def test_duplicate_units_rejected(self):
  ctx=self.fixture();ctx['documents']['purchase_unit_groups.json']['units'].append(copy.deepcopy(ctx['documents']['purchase_unit_groups.json']['units'][0]))
  self.assertEqual(mass_metric.evaluate(ctx)['status'],'UNRESOLVED')
 def test_external_fixture_not_added_to_actuator_mass(self):
  ctx=self.fixture();ctx['documents']['external_mounting.json']=dict(groups=[dict(interfaces=dict(installed_screws=[dict(id='external')]))])
  ctx['documents']['purchase_unit_groups.json']['units'].append(dict(id='ext',kind='screw',item_id='external',members=['external']))
  ctx['documents']['purchase_bom.csv'].append(dict(item_id='external',supplier='amazon'))
  self.assertAlmostEqual(mass_metric.evaluate(ctx)['mass_g'],133.624)
 def test_mass_decided_while_inertia_unresolved(self):
  jobs,ctx=test_full_units.ScoreWiring().fixture()
  jobs['metrics'].update(status='EVALUATOR_ERROR',verdict=None,evidence=dict(category='PIPELINE_GAP',evidence=dict(mass_result=dict(status='DECIDED',points=3),inertia_result=dict(status='UNRESOLVED',points=None))))
  r=assemble(dict(results=list(jobs.values())),ctx);rows={x['id']:x for x in r['criteria']}
  self.assertEqual(rows['SO-MASS']['points'],3);self.assertEqual(rows['SO-MASS']['status'],'DECIDED');self.assertIsNone(rows['SO-INERTIA']['points']);self.assertIsNone(r['score'])

if __name__=='__main__':unittest.main(verbosity=2)
