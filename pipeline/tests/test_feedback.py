import copy,json,tempfile,unittest
from pathlib import Path
from mechascent.feedback import make,compact,render
from mechascent.experiment import Experiment,feedback
from mechascent.files import write
class FeedbackTests(unittest.TestCase):
 def test_support_and_sources_are_evidence_bound(self):
  raw={'results':[{'id':'bearing_support','status':'DECIDED','verdict':'NO','evidence':{'queries':[dict(id='rot_x',a='x',b='housing',verdict='NO',allowed_free_dofs=['rz'],unwanted_motion_witnesses={'tz+':{}},intended_rotation={})]}},{'id':'catalog','status':'DECIDED','verdict':'NO','evidence':{'failures':[{'item_id':'sku1','reason':'Not exact SKU'}]}}]}
  report={'score':1,'feasible':False,'criteria':[dict(id=k,status='DECIDED',verdict='NO',evidence={'obligations':[j]}) for k,j in [('RS-01','bearing_support'),('SRC-01','catalog')]]}
  old=copy.deepcopy((report,raw));s=make(report,raw);self.assertEqual((report,raw),old)
  self.assertEqual(s['criteria'][0]['support_failures'][0]['forbidden_motion_components'],['tz+']);self.assertEqual(s['criteria'][1]['source_failures'][0]['item_id'],'sku1');self.assertEqual(s['criteria'][0]['evidence_links'][0]['pointer'],'engineering_evidence.json#/results/0')
 def test_error_is_not_zero(self):
  s=make({'score':None,'criteria':[dict(id='HC-05',status='EVALUATOR_ERROR',verdict=None,evidence={})]});self.assertEqual(s['criteria'][0]['outcome_kind'],'EVALUATOR_ERROR');self.assertIsNone(s['score'])
 def test_policy_not_measured(self):
  r={'criteria':[dict(id='HC-05',status='DECIDED',verdict='NO',decision_basis='BENCHMARK_POLICY',evidence={'details':{'reason_code':'RIGID_MODEL_NOT_LOAD_COMPATIBLE','stress_measurement':None}})]};s=make(r);self.assertEqual(s['criteria'][0]['outcome_kind'],'POLICY_ZERO');self.assertIsNone(s['criteria'][0]['strength']['stress_measurement'])
 def test_measured_failure_not_policy(self):
  s=make({'criteria':[dict(id='HC-05',status='DECIDED',verdict='NO',evidence={'details':{'stress_measurement':{'utilization':2}}})]});self.assertEqual(s['criteria'][0]['outcome_kind'],'CRITERION_FAILURE')
 def test_rejection_reason_preserved(self):
  r={'status':'REJECTED_INPUT','score':0,'criteria':[],'submission_rejection':{'issues':['Missing STEP']}};self.assertEqual(make(r)['submission_rejection'],r['submission_rejection']);self.assertIn('Missing STEP',render(make(r)))
 def test_large_preview_marks_truncation(self):
  x=compact({'items':list(range(100)),'null_basis':[[1]]});self.assertEqual(x['items']['total'],100);self.assertTrue(x['items']['preview_truncated']);self.assertNotIn('null_basis',x)
 def test_inertia_nested(self):
  cert=dict(reason='unrestrained',selected_component=dict(body='b',component='vz',range=[0,None]),interpretation='local ray');r={'criteria':[dict(id='SO-INERTIA',status='DECIDED',verdict='NO',evidence={'evidence':{'unrestrained_motion_certificate':cert}})]};s=make(r)['criteria'][0];self.assertEqual(s['inertia_failure']['body'],'b');self.assertEqual(s['outcome_kind'],'POLICY_ZERO');self.assertIsNone(s['inertia_failure']['physical_inertia'])
 def test_partial_population_not_rewritten(self):
  pc={'passed':1,'total':2,'expected_instances':['a','b'],'units':[{'instance':'a','verdict':'YES'},{'instance':'b','verdict':'NO','evidence':{'failed_necessary_conditions':['support_free']}}]};r={'criteria':[dict(id='MF-01',status='DECIDED',verdict='NO',points=5,partial_credit=pc,evidence={})]};s=make(r)['criteria'][0];self.assertEqual(s['points'],5);self.assertEqual(s['failed_occurrences'][0]['instance'],'b')
 def test_input_bundle_and_mutation_refusal(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);design=root/'design';design.mkdir();(design/'part.txt').write_text('unchanged');raw={'results':[]};ep=root/'raw.json';write(ep,raw)
   r=dict(status='COMPLETE',score=1,feasible=False,criteria=[],coverage={},release={},elapsed_seconds=1,paid_calls=0,engine_report=str(ep));r['diagnostics']=make(r,raw)
   e=Experiment.__new__(Experiment);e.root=root/'run';e.release={'source_sha256':'fixture'};e.state={'best_design':'D0','designs_total':6}
   stage,inp,_=e.inputs('D1','design',prior=[('D0',design,r)]);self.assertTrue((inp/'previous/D0/feedback.txt').exists());self.assertEqual(json.loads((inp/'previous/D0/engineering_evidence.json').read_text()),raw);self.assertEqual(json.loads((inp/'previous/D0/evaluation.json').read_text()),feedback(r))
   write(ep,{'results':[{'changed':True}]})
   with self.assertRaisesRegex(RuntimeError,'binding changed'):e.inputs('D2','design',prior=[('D0',design,r)])
