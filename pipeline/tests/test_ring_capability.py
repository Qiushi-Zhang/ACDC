import copy,unittest
from mechascent.capability_dependencies import affected,blockers,can_attempt,blocked_row
from mechascent.release import imports
imports()
from coupled_ring import bind,MODEL
from test_sourcing_route import fixture
from mechascent.sourcing_route import ready

class IsolationTests(unittest.TestCase):
 def test_known_connection_gap_does_not_block_inventory(self):
  jobs=[dict(id=k,method=k,source_path='x') for k in ['inventory','bearing_support','assembly_translation','metrics','catalog']]
  c=dict(status='CAPABILITY_ERROR',issues=[],jobs=jobs,capability_errors=[dict(path='structural_interfaces.json/connections/clip')])
  self.assertTrue(can_attempt(c));self.assertFalse(blockers(c,jobs[0]));self.assertTrue(blockers(c,jobs[1]));self.assertFalse(blockers(c,jobs[-1]))
  row=blocked_row(jobs[1],blockers(c,jobs[1]));self.assertIsNone(row['verdict']);self.assertEqual(row['status'],'EVALUATOR_ERROR')
 def test_unknown_scope_and_invalid_submission_still_block(self):
  c=dict(status='CAPABILITY_ERROR',issues=[],jobs=[dict(method='inventory')],capability_errors=[dict(path='unknown.json')]);self.assertFalse(can_attempt(c))
  c['status']='REJECTED_INPUT';self.assertFalse(can_attempt(c))
 def test_sourcing_can_run_after_independent_capability_gap(self):
  h=fixture();h.raw['status']='EVALUATOR_ERROR';h.raw['expected_obligations']=['catalog','assembly_translation'];h.raw['checked_obligations']=['catalog','assembly_translation']
  h.raw['results'].append(dict(id='assembly_translation',status='EVALUATOR_ERROR',evidence={'category':'PIPELINE_GAP'}))
  next(r for r in h.raw['benchmark_report']['criteria'] if r['id']=='AS-01')['status']='EVALUATOR_ERROR'
  self.assertTrue(ready(h))
  h.raw['results'][-1]['error']='RuntimeError';self.assertFalse(ready(h))
 def test_partial_job_coverage_cannot_start_source(self):
  h=fixture();h.raw['status']='EVALUATOR_ERROR';h.raw['expected_obligations']=['catalog','missing'];h.raw['checked_obligations']=['catalog'];self.assertFalse(ready(h))

class BindingTests(unittest.TestCase):
 def fixture(self):
  c=dict(id='c',a='ring',b='owner',mechanism='split_ring_groove',assembly_operation_ids=['recover'])
  ops=[dict(id='move',instances=['owner']),dict(id='recover',instances=['ring'],translation_path=[[0,0,0],[0,0,0]],establishes_connections=['c'])]
  d={'assembly_plan.json':{'operations':ops},'structural_interfaces.json':{'connections':[c]}}
  e=dict(document='assembly_plan.json',json_pointer='/operations/0',instance_ids=['owner','ring'],physical_definition=dict(radial_contraction_mm=.6,translation_operation='move',recovery_operation='recover'))
  return e,d
 def test_bound_and_immutable(self):
  e,d=self.fixture();original=copy.deepcopy(d);b=bind(e,d);self.assertEqual(b['radial_offset_mm'],-.6);self.assertEqual(d,original)
 def test_bad_bindings_rejected(self):
  for change in ['stroke','pointer','delta','owner','adjacent']:
   e,d=self.fixture()
   if change=='stroke':d['assembly_plan.json']['operations'][1]['translation_path'][1]=[0,0,1]
   if change=='pointer':e['json_pointer']='/operations/3'
   if change=='delta':e['physical_definition']['radial_contraction_mm']=True
   if change=='owner':e['instance_ids']=['ring']
   if change=='adjacent':e['physical_definition']['recovery_operation']='missing'
   with self.subTest(change=change),self.assertRaises(ValueError):bind(e,d)

 def test_additional_compliant_connections_not_silently_skipped(self):
  from coupled_ring import UnsupportedBinding
  e,d=self.fixture();d['assembly_plan.json']['operations'][1]['establishes_connections'].append('extra')
  with self.assertRaises(UnsupportedBinding):bind(e,d)
  e,d=self.fixture();d['structural_interfaces.json']['connections'].append(dict(id='snap',mechanism='keyed_snap_fit'))
  d['assembly_plan.json']['operations'][0]['establishes_connections']=['snap']
  with self.assertRaises(UnsupportedBinding):bind(e,d)
