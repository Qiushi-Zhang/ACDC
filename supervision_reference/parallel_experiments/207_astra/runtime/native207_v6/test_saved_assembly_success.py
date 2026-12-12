"""Regression against saved actual success/error envelopes, no CAD or API."""
from pathlib import Path
import copy,json,sys,unittest
HERE=Path(__file__).resolve().parent;W=HERE.parents[3];N=W/'adaptive_hillclimb_206';T=W.parents[1]/'outputs/mechascent_v2/zero_shot_supervisor_20261125/adaptive_hillclimb_206';V=T/'reviews/207/D2'
sys.path.insert(0,str(HERE));import protocol_v6 as p
sys.path.insert(0,str(W/'RSS-pre-exp-supervised-206-s207-isolated/vendor/release044/evaluator/engine'))
from assembly_outcome import summarize
from test_native_scope207 import fixtures,PRIOR,PROFILE,OLD,NEW,ATTR,artifact
RAW=json.loads((V/'reevaluation_coupled_metrics_p_v3d_207/evaluation/engineering_report.json').read_text())
OLDJOB=next(r for r in RAW['results'] if r['id']=='assembly_translation')
FRESH=json.loads((V/'reevaluation_native_s207_v5/evaluation/selected_native/assembly_fresh_producer.json').read_text())
class SavedSuccessTests(unittest.TestCase):
 def test_old_adapter_fails_actual_flat_success(self):
  with self.assertRaises(KeyError):p.previous_v5.retain_decided_assembly_operations(OLDJOB,FRESH)
 def test_flat_success_preserves_all_71_decided_operations(self):
  result,a=p.merge_assembly_job(OLDJOB,FRESH,summarize)
  self.assertEqual(result['status'],'DECIDED');self.assertEqual(result['verdict'],'YES')
  self.assertEqual(a['retained_decided_operations'],71);self.assertTrue(result['evidence']['coverage_complete'])
  self.assertNotIn('category',result['evidence']);self.assertEqual(len(result['evidence']['operations']),72)
  for old,new,fresh in zip(p.assembly_payload(OLDJOB)['operations'],result['evidence']['operations'],FRESH['evidence']['operations']):
   self.assertEqual(new,old if old['category']=='ENGINEERING' else fresh)
 def test_actual_nested_error_remains_nested(self):
  r,a=p.merge_assembly_job(OLDJOB,OLDJOB,summarize);self.assertEqual(r['status'],'EVALUATOR_ERROR');self.assertIsNone(r['verdict']);self.assertIn('evidence',r['evidence'])
  self.assertEqual(p.assembly_payload(r)['operations'],p.assembly_payload(OLDJOB)['operations'])
 def test_source_objects_unchanged(self):
  before=copy.deepcopy((OLDJOB,FRESH));p.merge_assembly_job(OLDJOB,FRESH,summarize);self.assertEqual(before,(OLDJOB,FRESH))
 def test_contrary_flat_decision_fails_closed(self):
  z=copy.deepcopy(FRESH);z['evidence']['operations'][0]['verdict']='NO'
  with self.assertRaises(p.ProtocolError):p.merge_assembly_job(OLDJOB,z,summarize)
 def test_missing_flat_operation_fails_closed(self):
  z=copy.deepcopy(FRESH);z['evidence']['operations'].pop()
  with self.assertRaises(p.ProtocolError):p.merge_assembly_job(OLDJOB,z,summarize)
 def test_decided_nested_shape_rejected(self):
  z=copy.deepcopy(FRESH);z['evidence']={'evidence':z['evidence']}
  with self.assertRaises(p.ProtocolError):p.assembly_payload(z)
 def test_error_flat_shape_rejected(self):
  z=copy.deepcopy(FRESH);z.update(status='EVALUATOR_ERROR',verdict=None)
  with self.assertRaises(p.ProtocolError):p.assembly_payload(z)
 def test_protected_marker_not_swallowed(self):
  z=copy.deepcopy(FRESH);z['evidence']['error_type']='IntegrityFailure'
  with self.assertRaises(p.ProtocolError):p.merge_assembly_job(OLDJOB,z,summarize)
 def test_hc05_only_scope_requires_own_confirmed_defect(self):
  a,s=fixtures();a['criteria']=['HC-05'];a['confirmed_strength_transport_and_import_defect']=True
  s['selected_criteria']=['HC-05'];s['admission_audit_sha256']=p.digest(a);attr=dict(ATTR,criteria=[ATTR['criteria'][0]])
  plan=p.select_plan(PRIOR,PROFILE,attr,OLD,NEW,a,s,artifact,['HC-05'])
  self.assertEqual(plan['producer_methods'],['all_component_static_strength']);self.assertEqual(len(plan['retained_criteria']),16)
  a.pop('confirmed_strength_transport_and_import_defect');s['admission_audit_sha256']=p.digest(a)
  with self.assertRaises(p.ProtocolError):p.select_plan(PRIOR,PROFILE,attr,OLD,NEW,a,s,artifact,['HC-05'])
if __name__=='__main__':unittest.main(verbosity=2)
