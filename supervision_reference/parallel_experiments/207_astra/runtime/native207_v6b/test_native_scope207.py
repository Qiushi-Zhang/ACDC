"""Pure protocol tests on own207D2 saved JSON; no synthetic CAD or regrade."""
import copy,json,sys,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE));sys.path.append(str(HERE.parent))
import protocol_v6 as p
W=HERE.parents[3];N=W/'adaptive_hillclimb_206';T=W.parents[1]/'outputs/mechascent_v2/zero_shot_supervisor_20261125/adaptive_hillclimb_206';V=T/'reviews/207/D2'
P=W/'RSS-pre-exp-supervised-206-s207-isolated'
sys.path.insert(0,str(P))
from mechascent.rss_scoring import project
from mechascent.files import sha
def read(path):return json.loads(Path(path).read_text())
PRIOR=read(V/'reevaluation_coupled_metrics_p_v3d_207/evaluation/result.json')
RAW=read(V/'reevaluation_coupled_metrics_p_v3d_207/evaluation/engineering_report.json')
PROFILE=read(P/'designer_packet/criteria.json')
OLD=read(V/'coupled_metrics_preparation179/plan.json')['selective_plan']['new_binding']
NEW=copy.deepcopy(OLD);NEW['package_sha256']=read(N/'thread_split_179/contributions/207/isolated_export_candidate179/candidate.json')['package_sha256']
lock=read(P/'release.lock.json');NEW['release']=dict(release_id=lock['release_id'],source_sha256=lock['source_sha256'],files=len(lock['files']),baseline_files=OLD['release']['baseline_files'])
req=read(T/'experiments/207/D2/review_request.json')
SCOPE=dict(experiment=207,design='D2',total_attempts=5,feedback_released=False,configuration_identity=req['configuration_identity'],review_request_sha256=sha(T/'experiments/207/D2/review_request.json'))
E=V/'transport_and_assembly_diagnostic_review179.json';EVIDENCE={str(E):sha(E)}
WANTED=['HC-05','AS-01','FIT-01']
ATTR=dict(decisions=[171,172],criteria=[dict(id=k,classification='CONFIRMED_EVALUATOR_BUG',reason='Bound exact-native transport failure or redundant verified-cover construction; protocol test only.',evidence_hashes=EVIDENCE,producer_methods=['all_component_static_strength'] if k=='HC-05' else ['assembly_translation']) for k in WANTED])
def artifact(path,h):return sha(path)==h
def fixtures():
 a=dict(schema='unresolved-criterion-admission179-v1',scope=SCOPE,prior_report_sha256=p.digest(PRIOR),criteria=WANTED,diagnosis_review_complete=True,confirmed_native_transport_and_redundant_assembly_work=True,evidence_hashes=EVIDENCE)
 s=dict(schema='explicit-unresolved-execution-scope179-v1',scope=SCOPE,prior_report_sha256=p.digest(PRIOR),admission_audit_sha256=p.digest(a),selected_criteria=WANTED,reviewer_role='DELEGATED_EXPERIMENT_SUPERVISOR',execution_scope='SELECTIVE_REEVALUATION_ONLY',execution_authorized=True,final_score_approval_allowed=False,feedback_release_allowed=False)
 return a,s
def plan(a=None,s=None,attr=None,selected=None):
 aa,ss=fixtures();return p.select_plan(PRIOR,PROFILE,ATTR if attr is None else attr,OLD,NEW,aa if a is None else a,ss if s is None else s,artifact,WANTED if selected is None else selected)
class NativeScopeTests(unittest.TestCase):
 def test_actual_prior_coupled_projection_reproduces(self):
  p._projection_equal(PRIOR,p.reproduce_projection(PRIOR,PROFILE,project,RAW))
 def test_only_two_producers_for_three_unresolved(self):
  q=plan();jobs=read(V/'coupled_metrics_preparation179/compiled_original_jobs.json')['jobs'];m=p.select_jobs(q,jobs,RAW)
  self.assertEqual(set(m['selected_jobs']),{'all_component_static_strength','assembly_translation'});self.assertEqual(len(m['reused_jobs']),148)
 def test_partial_unsupported_scope_refused(self):
  with self.assertRaises(p.ProtocolError):plan(selected=['HC-05'])
 def test_resolved_mass_not_reopened(self):
  attr=copy.deepcopy(ATTR);attr['criteria'].append(dict(attr['criteria'][0],id='SO-MASS',producer_methods=['metrics']))
  with self.assertRaises(p.ProtocolError):plan(attr=attr,selected=WANTED+['SO-MASS'])
 def test_wrong_producer_refused(self):
  attr=copy.deepcopy(ATTR);attr['criteria'][1]['producer_methods']=['assembly_tools']
  with self.assertRaises(p.ProtocolError):plan(attr=attr)
 def test_unconfirmed_native_cause_refused(self):
  a,s=fixtures();a['confirmed_native_transport_and_redundant_assembly_work']=False
  with self.assertRaises(p.ProtocolError):plan(a=a)
 def test_unknown_attribution_refused(self):
  a=copy.deepcopy(ATTR);a['criteria'][0]['classification']='UNKNOWN'
  with self.assertRaises(p.ProtocolError):plan(attr=a)
 def test_unbound_diagnostic_refused(self):
  a=copy.deepcopy(ATTR);a['criteria'][0]['evidence_hashes'][str(E)]='0'*64
  with self.assertRaises(p.ProtocolError):plan(attr=a)
 def test_unchanged_candidate_preserves_corrected_metrics(self):
  candidate=dict(status='EVALUATOR_ERROR',score=None,criteria=[copy.deepcopy(r) for r in PRIOR['criteria'] if r['id'] in WANTED],release=NEW['release'],input_hashes=NEW['input_hashes'],elapsed_seconds=0)
  got,a=p.merge_reports(plan(),PRIOR,candidate,PROFILE,project,RAW,RAW,artifact)
  self.assertEqual(got['score'],PRIOR['score']);self.assertEqual(got['score_projection']['unresolved_criteria'],WANTED)
  for old,new in zip(PRIOR['criteria'],got['criteria']):
   if old['id'] not in WANTED:self.assertEqual(old,new)
  self.assertIsNone(got['accepted_final_score']);self.assertFalse(got['feedback_release_allowed'])
 def test_71_decided_operations_retain_exact(self):
  row=next(r for r in RAW['results'] if r['id']=='assembly_translation')
  ops,a=p.retain_decided_assembly_operations(row,row)
  self.assertEqual(ops,row['evidence']['evidence']['operations']);self.assertEqual(a['retained_decided_operations'],71)
 def test_contrary_new_decided_operation_refused(self):
  row=next(r for r in RAW['results'] if r['id']=='assembly_translation');new=copy.deepcopy(row);new['evidence']['evidence']['operations'][0]['verdict']='NO'
  with self.assertRaises(p.ProtocolError):p.retain_decided_assembly_operations(row,new)
 def test_incomplete_repeat_does_not_erase_old_proof(self):
  row=next(r for r in RAW['results'] if r['id']=='assembly_translation');new=copy.deepcopy(row);new['evidence']['evidence']['operations'][0].update(category='EXECUTION_ERROR',verdict=None)
  ops,a=p.retain_decided_assembly_operations(row,new);self.assertEqual(ops[0],row['evidence']['evidence']['operations'][0]);self.assertEqual(a['observations'][0]['fresh_category'],'EXECUTION_ERROR')
 def test_reordered_operation_population_refused(self):
  row=next(r for r in RAW['results'] if r['id']=='assembly_translation');new=copy.deepcopy(row);new['evidence']['evidence']['operations'].reverse()
  with self.assertRaises(p.ProtocolError):p.retain_decided_assembly_operations(row,new)
if __name__=='__main__':unittest.main(verbosity=2)
