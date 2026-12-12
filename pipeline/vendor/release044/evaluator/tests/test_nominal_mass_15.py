import copy, math, sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine'))
import bootstrap; bootstrap.activate()
import nominal_mass_metric as nm
import benchmark_metrics as bm
from support_network import Network
import test_independent_metrics_6


class NominalMass(unittest.TestCase):
 def fixture(self):
  ctx=test_independent_metrics_6.IndependentMass().fixture()
  ctx['documents']['structural_interfaces.json']['nominal_inserts'][0].update(thread='M2',insert_length_mm=3)
  for p in ctx['job_results']['inventory']['evidence']['parts']:
   p.update(center_mm=[0,0,0],inertia_com_mm5=[[5,0,0],[0,5,0],[0,0,10]])
  return ctx
 def test_mass_resolves_without_any_catalog_or_motion(self):
  ctx=self.fixture();ctx['job_results'].pop('catalog');ctx['job_results'].pop('transmission')
  r=nm.evaluate(ctx)
  self.assertEqual(r['status'],'DECIDED')
  self.assertAlmostEqual(r['mass_g'],131+.124+.54+math.pi*3*.0027)
  self.assertTrue(r['mass_is_nominal_estimate']);self.assertFalse(r['supplier_mass_evidence_required'])
 def test_catalog_values_cannot_change_nominal_result(self):
  ctx=self.fixture();expected=nm.evaluate(ctx)
  ctx['job_results']['catalog']={'status':'DECIDED','evidence':{'units':{'bogus':{'dimensions':{'unit_mass_g':1e9}}}}}
  self.assertEqual(expected,nm.evaluate(ctx))
 def test_bearing_rings_have_distinct_volume_weights_not_equal_split(self):
  ctx=self.fixture();ctx['job_results']['inventory']['evidence']['parts'][2]['volume_mm3']=200
  rows={r['instance']:r for r in nm.evaluate(ctx)['contributions'] if 'instance' in r}
  self.assertAlmostEqual(rows['inner']['mass_g'],.27);self.assertAlmostEqual(rows['outer']['mass_g'],.54)
 def test_purchased_material_override_is_local_to_metric(self):
  ctx=self.fixture();before=copy.deepcopy(ctx)
  r=nm.evaluate(ctx);self.assertEqual(ctx,before)
  self.assertEqual({x['density_g_mm3'] for x in r['contributions'] if x.get('approximate_purchased_mass')},{.0027})
 def test_custom_printed_material_retained(self):
  r=nm.evaluate(self.fixture());row=next(x for x in r['contributions'] if x.get('instance')=='housing')
  self.assertAlmostEqual(row['mass_g'],.124);self.assertFalse(row['approximate_purchased_mass'])
 def test_tensor_density_scaling_and_units(self):
  r=nm.evaluate(self.fixture());row=next(x for x in r['contributions'] if x.get('instance')=='inner')
  expected=[[.0135,0,0],[0,.0135,0],[0,0,.027]]
  for i in range(3):
   for j in range(3):self.assertAlmostEqual(row['inertia_tensor_com_g_mm2'][i][j],expected[i][j])
 def test_logical_insert_uses_existing_cylinder(self):
  r=nm.logical_insert(dict(thread='M4',insert_length_mm=6))
  self.assertAlmostEqual(r['mass_g'],math.pi*24*.0027)
  self.assertAlmostEqual(r['axial_inertia_g_mm2'],r['mass_g']*2)
  self.assertAlmostEqual(r['transverse_inertia_g_mm2'],r['mass_g']*4)
 def test_native_thread_not_added(self):
  ctx=self.fixture();docs=ctx['documents']
  docs['structural_interfaces.json']['nominal_inserts'].append(dict(id='native',receiver_kind='native_thread',face='housing:Face2',thread='M2',insert_length_mm=3))
  docs['_nominal_extensions']={'native_threads':[{'id':'native'}]}
  self.assertEqual(nm.evaluate(ctx)['mass_g'],nm.evaluate(self.fixture())['mass_g'])
 def test_fixed_supplied_motor_counted_once(self):
  ctx=self.fixture();docs=ctx['documents']
  docs['design_manifest.json']['motor']={'instances':['rotor','stator']}
  for n in ['rotor','stator']:
   docs['design_manifest.json']['instances'].append(dict(instance_id=n,roles=['SUPPLIED','MOTOR'],material='aluminum'))
   ctx['job_results']['inventory']['evidence']['parts'].append(dict(instance_id=n,volume_mm3=1e9))
  self.assertEqual(nm.evaluate(ctx)['mass_g'],nm.evaluate(self.fixture())['mass_g'])
 def test_external_fixture_mass_excluded(self):
  ctx=self.fixture();docs=ctx['documents']
  docs['external_mounting.json']={'groups':[{'interfaces':{'installed_screws':[{'id':'ext'}]}}]}
  docs['purchase_unit_groups.json']['units'].append(dict(id='external',kind='screw',item_id='ext',members=['ext']))
  docs['purchase_bom.csv'].append(dict(item_id='ext',supplier='amazon'))
  self.assertEqual(nm.evaluate(ctx)['mass_g'],nm.evaluate(self.fixture())['mass_g'])
 def test_real_screw_occurrence_uses_aluminum(self):
  ctx=self.fixture();docs=ctx['documents']
  docs['design_manifest.json']['instances'].append(dict(instance_id='screw',roles=['SCREW'],material='steel'))
  docs['purchase_unit_groups.json']['units'].append(dict(id='s',kind='screw',item_id='s',members=['screw']))
  docs['purchase_bom.csv'].append(dict(item_id='s',supplier='amazon'))
  ctx['job_results']['inventory']['evidence']['parts'].append(dict(instance_id='screw',volume_mm3=20))
  self.assertAlmostEqual(nm.evaluate(ctx)['mass_g']-nm.evaluate(self.fixture())['mass_g'],.054)
 def test_duplicate_units_do_not_gain_numeric_mass(self):
  ctx=self.fixture();ctx['documents']['purchase_unit_groups.json']['units'].append(copy.deepcopy(ctx['documents']['purchase_unit_groups.json']['units'][0]))
  self.assertEqual(nm.evaluate(ctx)['status'],'UNRESOLVED')
 def test_missing_unit_is_not_silently_ignored(self):
  ctx=self.fixture();ctx['documents']['purchase_unit_groups.json']['units'].pop(0)
  self.assertEqual(nm.evaluate(ctx)['status'],'UNRESOLVED')
 def test_missing_inventory_is_not_silently_scored(self):
  ctx=self.fixture();ctx['job_results']['inventory']['status']='EVALUATOR_ERROR'
  self.assertIsNone(nm.evaluate(ctx)['mass_g'])
 def test_inventory_coverage_is_exact(self):
  ctx=self.fixture();ctx['job_results']['inventory']['evidence']['parts'].pop()
  with self.assertRaises(ValueError):nm.evaluate(ctx)
 def test_duplicate_inventory_is_invalid(self):
  ctx=self.fixture();ctx['job_results']['inventory']['evidence']['parts'].append(copy.deepcopy(ctx['job_results']['inventory']['evidence']['parts'][0]))
  with self.assertRaises(ValueError):nm.evaluate(ctx)
 def test_invalid_volumes_raise(self):
  for x in [0,-1,float('nan'),float('inf'),True,'100']:
   with self.subTest(x=x):
    ctx=self.fixture();ctx['job_results']['inventory']['evidence']['parts'][1]['volume_mm3']=x
    with self.assertRaises(ValueError):nm.evaluate(ctx)
 def test_invalid_insert_dimensions_raise(self):
  for thread,length in [('M0',3),('M-2',3),('Mnan',3),('M2',0),('M2',float('inf')),('M2',True),('X2',3)]:
   with self.subTest(thread=thread,length=length):
    with self.assertRaises(ValueError):nm.logical_insert(dict(thread=thread,insert_length_mm=length))
 def test_unbound_insert_identity_rejected(self):
  ctx=self.fixture();ctx['documents']['purchase_unit_groups.json']['units'][1]['members']=['other']
  self.assertEqual(nm.evaluate(ctx)['status'],'UNRESOLVED')
 def test_invalid_tensor_rejected(self):
  ctx=self.fixture();ctx['job_results']['inventory']['evidence']['parts'][1]['inertia_com_mm5'][0][0]=float('nan')
  with self.assertRaises(ValueError):nm.evaluate(ctx)
 def test_score_bounds(self):
  ctx=self.fixture();ctx['job_results']['inventory']['evidence']['parts'][1]['volume_mm3']=1e8
  self.assertEqual(nm.evaluate(ctx)['points'],0)
  self.assertLessEqual(nm.evaluate(self.fixture())['points'],4)
 def test_mass_retained_when_motion_unavailable(self):
  ctx=self.fixture();r=bm.evaluate(ctx,{})
  self.assertEqual(r['evidence']['mass_result']['status'],'DECIDED')
  self.assertEqual(r['evidence']['inertia_result']['status'],'UNRESOLVED')


class NominalOperatingInertia(unittest.TestCase):
 def fixture(self):
  ctx=NominalMass().fixture();docs=ctx['documents'];jobs=ctx['job_results']
  docs['structural_interfaces.json']['nominal_inserts']=[]
  docs['purchase_unit_groups.json']['units']=docs['purchase_unit_groups.json']['units'][:1]
  docs['purchase_bom.csv']=docs['purchase_bom.csv'][:1]
  docs['rotational_support.json']={'grounded':['housing'],'bearings':[]}
  docs['inertia_map.json']={'records':[dict(instance_id=n,motion_owner=n) for n in ['housing','inner','outer']]}
  net=Network({n:[0,0,0] for n in ['housing','inner','outer']})
  net.joint('housing',None,[0,0,1],[0,0,0],['tx','ty','tz','rx','ry','rz'],'ground')
  net.joint('outer','housing',[0,0,1],[0,0,0],['tx','ty','tz','rx','ry','rz'],'fixed')
  net.joint('inner','housing',[0,0,1],[0,0,0],['tx','ty','tz','rx','ry'],'revolute')
  jobs['bearing_support']=dict(status='DECIDED',evidence=dict(matrix=dict(bodies=net.names,length_scale_mm=net.scale,equalities=[x.tolist() for x in net.eq],unilateral_rows=[]),ring_ownership=[]))
  jobs['transmission']=dict(status='DECIDED',evidence=dict(motion=dict(status='COMPLETE',unique_angular_rates=True,free_motion=[],instantaneous_body_twists={n:dict(omega_rad_s=[0,0,2 if n=='inner' else 0]) for n in net.names}),measured_stages=[dict(declared=dict(sun='inner',ring='outer',carrier='housing'),measurements=[])]))
  jobs.pop('catalog');return ctx
 def test_complete_nominal_inertia_without_catalog(self):
  r=bm.evaluate(self.fixture(),{});self.assertEqual(r['category'],'ENGINEERING')
  e=r['evidence'];self.assertAlmostEqual(e['J_output_kg_m2'],10*.0027*4/1e9)
  self.assertTrue(e['inertia_is_nominal_estimate'])
  self.assertEqual(e['mass_g'],e['mass_result']['mass_g'])
 def test_nonunique_angular_rates_stay_unresolved(self):
  ctx=self.fixture();ctx['job_results']['transmission']['evidence']['motion']['unique_angular_rates']=False
  r=bm.evaluate(ctx,{});self.assertEqual(r['evidence']['inertia_result']['status'],'UNRESOLVED');self.assertEqual(r['evidence']['mass_result']['status'],'DECIDED')
 def test_unverified_axial_drift_not_granted_capture(self):
  ctx=self.fixture();ctx['job_results']['transmission']['evidence']['motion']['free_motion']=[dict(body='inner',component='vz')]
  r=bm.evaluate(ctx,{});self.assertEqual(r['evidence']['inertia_result']['status'],'UNRESOLVED')
 def test_transmission_failure_cannot_be_replaced_by_arbitrary_rates(self):
  ctx=self.fixture();ctx['job_results']['transmission']['status']='EVALUATOR_ERROR'
  r=bm.evaluate(ctx,{});self.assertEqual(r['evidence']['inertia_result']['status'],'UNRESOLVED')
 def test_no_catalog_dependency_added_back_by_bad_catalog(self):
  ctx=self.fixture();expected=bm.evaluate(ctx,{})
  ctx['job_results']['catalog']={'status':'EVALUATOR_ERROR','evidence':{'reason':'unverified source'}}
  self.assertEqual(expected,bm.evaluate(ctx,{}))


if __name__=='__main__':unittest.main(verbosity=2)
