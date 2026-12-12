import sys,unittest,tempfile,hashlib,copy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'engine'))
import bootstrap;bootstrap.activate()
from benchmark_catalog import bound_facts
from benchmark_score import assemble

class CatalogBinding(unittest.TestCase):
 def values(self,folder):
  text='Selected bearing 3 x 8 x 4 mm, unit mass 1 g.';p=folder/'source.txt';p.write_text(text);h=hashlib.sha256(text.encode()).hexdigest()
  request=dict(source_url='https://www.amazon.com/dp/B000000001',sku='B000000001',variant='3x8x4')
  evidence=[dict(dimension=k,file='source.txt',sha256=h,quote=text,url=request['source_url']) for k in ['selected_variant','bore','unit_mass_g']]
  proposal=dict(source_url=request['source_url'],sku=request['sku'],selected_variant=request['variant'],identity_verified=True,evidence=evidence,dimensions_mm=dict(bore=3),unit_mass_g=1)
  receipts=[dict(source_url=request['source_url'],text_sha256=h,status='FETCHED')]
  return request,proposal,receipts
 def test_real_transport_receipt_and_quote(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);q,p,r=self.values(root);self.assertEqual(bound_facts(q,p,root,r)[0],dict(bore=3,unit_mass_g=1))
 def test_helper_written_page_without_receipt_is_not_source(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);q,p,r=self.values(root);self.assertEqual(bound_facts(q,p,root,[])[0],{})
 def test_modified_source_rejected(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);q,p,r=self.values(root);(root/'source.txt').write_text('changed');self.assertEqual(bound_facts(q,p,root,r)[0],{})
 def test_other_variant_rejected(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);q,p,r=self.values(root);p['selected_variant']='4x9x4';self.assertEqual(bound_facts(q,p,root,r)[0],{})
 def test_quote_must_exist(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);q,p,r=self.values(root)
   for ev in p['evidence']:ev['quote']='fabricated claim'
   self.assertEqual(bound_facts(q,p,root,r)[0],{})

class ScoreWiring(unittest.TestCase):
 def fixture(self):
  names=['inventory','bearing_support','transmission','external_mounting','catalog','manufacturing','metrics','envelope','output_inserts','assembly_state','assembly_translation','assembly_tools','nominal_receiver','installed_thread','screw_head','driver','interference_compatibility']
  jobs={n:dict(id=n,method=n,status='DECIDED',verdict='YES',evidence={'fixture':'synthetic prerequisite for score wiring only'}) for n in names}
  jobs['inventory']['evidence']=dict(parts=[dict(radial_bounds=dict(radius_lower_mm=28,radius_upper_mm=28),bbox_mm=[[0,0,0],[56,56,30.7]])])
  jobs['bearing_support']['evidence']=dict(queries=[dict(id='stationary:ground',a='ground',verdict='YES'),dict(id='rot_r',a='r',b='ground',verdict='YES')],matrix=dict(bodies=['ground','r'],equalities=[],unilateral_rows=[]),ring_ownership=[],rubbing_contacts=[])
  jobs['transmission']['evidence']=dict(functional_two_stages=True,motion=dict(status='COMPLETE',unique=True,input_output_ratio_interval=[16,16]))
  jobs['external_mounting']['evidence']=dict(groups=[dict(kind=kind,checks=[dict(category='ENGINEERING',verdict='YES')]) for kind in ['base','output']])
  jobs['metrics']['evidence']=dict(mass_points=4,inertia_points=10)
  ctx=dict(documents={'rotational_support.json':dict(stationary=['ground'],rotating=[dict(id='rot_r',instance='r',reference='ground')],bearings=[]),'design_manifest.json':dict(instances=[])})
  return jobs,ctx
 def test_full_maximum_no_fem(self):
  jobs,ctx=self.fixture();r=assemble(dict(results=list(jobs.values())),ctx)
  self.assertEqual(r['status'],'COMPLETE');self.assertAlmostEqual(r['score'],93.8);self.assertEqual(len(r['criteria']),16)
 def test_assembly_failure_does_not_erase_other_points(self):
  jobs,ctx=self.fixture();jobs['assembly_tools']['verdict']='NO';r=assemble(dict(results=list(jobs.values())),ctx)
  self.assertAlmostEqual(r['score'],83.8);self.assertFalse(r['feasible'])
 def test_missing_measurement_is_null_not_zero(self):
  jobs,ctx=self.fixture();jobs.pop('manufacturing');self.assertIsNone(assemble(dict(results=list(jobs.values())),ctx)['score'])
 def test_wrong_ratio_need_not_erase_usable_output_or_function(self):
  jobs,ctx=self.fixture();jobs['transmission']['verdict']='NO';jobs['transmission']['evidence']['motion']['input_output_ratio_interval']=[15,15]
  r=assemble(dict(results=list(jobs.values())),ctx);self.assertAlmostEqual(r['score'],87.6)
  self.assertTrue(all(x['verdict']=='YES' for x in r['criteria'] if x['id'] in ('FR-02','FR-03')))
 def test_no_catalog_gap_hidden_by_other_passes(self):
  jobs,ctx=self.fixture();jobs['catalog'].update(status='EVALUATOR_ERROR',verdict=None)
  self.assertIsNone(assemble(dict(results=list(jobs.values())),ctx)['score'])

class CatalogConsumer(unittest.TestCase):
 def fixture(self,root):
  import json
  source=root/'source';source.mkdir();(source/'assembly.step').write_text('test STEP hash binding only')
  cat=root/'catalog';cat.mkdir();output=root/'output';output.mkdir()
  text='B000000001 single-row deep-groove steel 3x8x4 mm unit mass 1 gram.'
  (cat/'source.txt').write_text(text);h=hashlib.sha256(text.encode()).hexdigest()
  url='https://www.amazon.com/dp/B000000001'
  dimensions={'bore':3.,'od':8.,'width':4.}
  product=dict(item_id='purchase',source_url=url,sku='B000000001',selected_variant='3x8x4',identity_verified=True,dimensions_mm=dimensions,unit_mass_g=1.,bearing_type='single_row_deep_groove',material='steel')
  product['evidence']=[dict(dimension=k,file='source.txt',sha256=h,quote=text,url=url) for k in ['bore','od','width','unit_mass_g','bearing_type','material','selected_variant']]
  for n,data in [('catalog',{'products':[product]}),('receipts',{'records':[dict(source_url=url,status='FETCHED',text_sha256=h)]})]:(cat/(n+'.json')).write_text(json.dumps(data))
  marker=dict(status='COMPLETE',**{n+'_sha256':hashlib.sha256((cat/(n+'.json')).read_bytes()).hexdigest() for n in ('catalog','receipts')});(cat/'complete.json').write_text(json.dumps(marker))
  docs={'purchase_unit_groups.json':{'units':[dict(id='bearing',item_id='purchase',kind='bearing',members=['inner','outer'])]},
   'purchase_bom.csv':[dict(item_id='purchase',source_url=url,sku='B000000001',variant='3x8x4',supplier='amazon',quantity='1',occurrence_ids='inner;outer')],
   'design_manifest.json':{'instances':[dict(instance_id=n,roles=['BEARING'],material='steel') for n in ['inner','outer']]},
   'rotational_support.json':{'bearings':[dict(type='single_row_deep_groove',inner_ring={'instance':'inner'},outer_ring={'instance':'outer'})]},
   'structural_interfaces.json':{'nominal_inserts':[],'installed_screws':[]}}
  inventory=dict(status='DECIDED',evidence={'parts':[dict(instance_id=n,turned_dimensions=dict(status='PASS',dimensions_mm={'bore':3,'od':8,'width':4})) for n in ['inner','outer']]})
  return dict(source=source,output=output,catalog=cat,documents=docs,job_results={'inventory':inventory})
 def test_complete_independent_unit_is_yes(self):
  from benchmark_catalog import evaluate
  with tempfile.TemporaryDirectory() as t:self.assertEqual(evaluate(self.fixture(Path(t)),{})['verdict'],'YES')
 def test_corrupted_completion_not_physical_failure(self):
  from benchmark_catalog import evaluate
  with tempfile.TemporaryDirectory() as t:
   ctx=self.fixture(Path(t));(ctx['catalog']/'catalog.json').write_text('{}');r=evaluate(ctx,{})
   self.assertEqual(r['category'],'EXECUTION_ERROR');self.assertIsNone(r['verdict'])
 def test_wrong_geometry_is_no(self):
  from benchmark_catalog import evaluate
  with tempfile.TemporaryDirectory() as t:
   ctx=self.fixture(Path(t));ctx['job_results']['inventory']['evidence']['parts'][0]['turned_dimensions']['dimensions_mm']['bore']=4
   self.assertEqual(evaluate(ctx,{})['verdict'],'NO')
 def test_missing_mass_optional_under_nominal_aluminum_policy(self):
  from benchmark_catalog import evaluate
  import json
  with tempfile.TemporaryDirectory() as t:
   ctx=self.fixture(Path(t));cat=ctx['catalog'];p=json.loads((cat/'catalog.json').read_text());p['products'][0].pop('unit_mass_g');(cat/'catalog.json').write_text(json.dumps(p))
   marker=json.loads((cat/'complete.json').read_text());marker['catalog_sha256']=hashlib.sha256((cat/'catalog.json').read_bytes()).hexdigest();(cat/'complete.json').write_text(json.dumps(marker))
   r=evaluate(ctx,{})
   self.assertEqual(r['category'],'ENGINEERING');self.assertEqual(r['verdict'],'YES')
   self.assertNotIn('unit_mass_g',r['evidence']['units']['bearing']['dimensions'])

if __name__=='__main__':unittest.main(verbosity=2)
