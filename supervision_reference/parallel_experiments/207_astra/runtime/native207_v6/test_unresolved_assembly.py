"""Inert protocol tests on immutable actual210 JSON; no CAD/API/regrading."""
import copy,importlib.util,json,sys,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE));sys.path.append(str(HERE.parent))
import protocol_v6 as p
W=HERE.parents[3];N=W/'adaptive_hillclimb_206';T=W.parents[1]/'outputs/mechascent_v2/zero_shot_supervisor_20261125/adaptive_hillclimb_206';V=T/'reviews/210/D0'
S=W/'RSS-pre-exp-supervised-206-q210-as01'
sys.path.insert(0,str(S))
from mechascent.rss_scoring import project
from mechascent.files import sha
spec=importlib.util.spec_from_file_location('candidate_policy',S/'vendor/release044/evaluator/engine/assembly_submission_policy175.py');policy=importlib.util.module_from_spec(spec);spec.loader.exec_module(policy)
def read(path):return json.loads(Path(path).read_text())
PRIOR=read(V/'reevaluation_mass_p_v3c_owner210/evaluation/result.json');RAW=read(V/'reevaluation_mass_p_v3c_owner210/evaluation/engineering_report.json');PROFILE=read(S/'designer_packet/criteria.json')
OLD=read(V/'mass_preparation175_v3c_owner210/plan.json')['selective_plan']['new_binding'];NEW=copy.deepcopy(OLD);NEW['package_sha256']=read(N/'thread_split_179/contributions/210/revision_as01/candidate.json')['package_sha256'];lock=read(S/'release.lock.json');NEW['release']=dict(release_id=lock['release_id'],source_sha256=lock['source_sha256'],files=len(lock['files']),baseline_files=OLD['release']['baseline_files'])
E=V/'contract_occurrence_diagnosis175.json';EVIDENCE={str(E):sha(E)}
ATTR=dict(decisions=[171,172],criteria=[dict(id='AS-01',classification='CONFIRMED_EVALUATOR_BUG',reason='Specific mandatory physical-inventory contradiction is recorded but not classified into AS-01 binary policy.',evidence_hashes=EVIDENCE,producer_methods=['assembly_state'])])
REQ=read(T/'experiments/210/D0/review_request.json')
SCOPE=dict(experiment=210,design='D0',total_attempts=5,feedback_released=False,configuration_identity=REQ['configuration_identity'],review_request_sha256=sha(T/'experiments/210/D0/review_request.json'))
def fixtures():
 a=dict(schema='unresolved-criterion-admission179-v1',scope=SCOPE,prior_report_sha256=p.digest(PRIOR),criteria=['AS-01'],diagnosis_review_complete=True,confirmed_design_contract_failure=True,confirmed_evaluator_classification_gap=True,evidence_hashes=EVIDENCE)
 s=dict(schema='explicit-unresolved-execution-scope179-v1',scope=SCOPE,prior_report_sha256=p.digest(PRIOR),admission_audit_sha256=p.digest(a),selected_criteria=['AS-01'],reviewer_role='DELEGATED_EXPERIMENT_SUPERVISOR',execution_scope='SELECTIVE_REEVALUATION_ONLY',execution_authorized=True,final_score_approval_allowed=False,feedback_release_allowed=False)
 return a,s

def artifact(path,h):return sha(path)==h

def plan(a=None,s=None,attr=None,selected=None,prior=None,new=None):
 aa,ss=fixtures();return p.select_plan(PRIOR if prior is None else prior,PROFILE,ATTR if attr is None else attr,OLD,NEW if new is None else new,aa if a is None else a,ss if s is None else s,artifact,['AS-01'] if selected is None else selected)

def candidate():
 job=next(x for x in RAW['results'] if x['id']=='assembly_state');sub=Path(REQ['work_snapshot']);docs={n:read(sub/n) for n in policy.FILES}
 rows=policy._project(PRIOR['criteria'],policy.inventory_contradiction(docs,job),job,NEW['input_hashes'],{'engine/assembly_contract.py':sha(S/'vendor/release044/evaluator/engine/assembly_contract.py'),'engine/assembly_submission_policy175.py':sha(S/'vendor/release044/evaluator/engine/assembly_submission_policy175.py')})
 return dict(criteria=[r for r in rows if r['id']=='AS-01'],release=NEW['release'],input_hashes=NEW['input_hashes'],status='EVALUATOR_ERROR',score=None,elapsed_seconds=0)

class UnresolvedTests(unittest.TestCase):
 def test_actual_prior_v3_projection_reproduces(self):
  got=p.reproduce_projection(PRIOR,PROFILE,project,RAW);p._projection_equal(PRIOR,got)
 def test_scope_only_one_unresolved_assembly(self):
  q=plan();self.assertEqual(q['selected_criteria'],['AS-01']);self.assertEqual(len(q['retained_criteria']),16);self.assertEqual(q['disputed_resolved_criteria'],[])
 def test_mass_is_not_reopened(self):
  a=copy.deepcopy(ATTR);a['criteria'][0]['id']='SO-MASS';a['criteria'][0]['producer_methods']=['metrics']
  with self.assertRaises(p.ProtocolError):plan(attr=a,selected=['SO-MASS'])
 def test_unconfirmed_bug_rejected(self):
  a=copy.deepcopy(ATTR);a['criteria'][0]['classification']='UNKNOWN'
  with self.assertRaises(p.ProtocolError):plan(attr=a)
 def test_source_input_change_rejected(self):
  n=copy.deepcopy(NEW);n['input_hashes'][next(iter(n['input_hashes']))]='0'*64
  with self.assertRaises(p.ProtocolError):plan(new=n)
 def test_old_source_rejected(self):
  with self.assertRaises(p.ProtocolError):plan(new=OLD)
 def test_extra_producer_rejected(self):
  a=copy.deepcopy(ATTR);a['criteria'][0]['producer_methods'].append('assembly_tools')
  with self.assertRaises(p.ProtocolError):plan(attr=a)
 def test_wrong_scope_rejected(self):
  a,s=fixtures();s=copy.deepcopy(s);s['scope']=dict(SCOPE,experiment=208)
  with self.assertRaises(p.ProtocolError):plan(s=s)
 def test_no_execution_approval_rejected(self):
  a,s=fixtures();s['execution_authorized']=False
  with self.assertRaises(p.ProtocolError):plan(s=s)
 def test_final_approval_cannot_be_granted(self):
  a,s=fixtures();s['final_score_approval_allowed']=True
  with self.assertRaises(p.ProtocolError):plan(s=s)
 def test_false_diagnosis_rejected(self):
  a,s=fixtures();a['diagnosis_review_complete']=False
  with self.assertRaises(p.ProtocolError):plan(a=a)
 def test_changed_evidence_rejected(self):
  a=copy.deepcopy(ATTR);a['criteria'][0]['evidence_hashes'][str(E)]='0'*64
  with self.assertRaises(p.ProtocolError):plan(attr=a)
 def test_protected_admission_rejected(self):
  a,s=fixtures();a['error_type']='IntegrityFailure'
  with self.assertRaises(p.ProtocolError):plan(a=a)
 def test_jobs_only_assembly_state(self):
  compiled=read(V/'mass_preparation175/compiled_original_jobs.json')['jobs'];m=p.select_jobs(plan(),compiled,RAW);self.assertEqual(m['selected_jobs'],['assembly_state']);self.assertEqual(len(m['reused_jobs']),52)
 def test_changed_plan_hash_rejected(self):
  q=plan();q['producer_methods']=['assembly_tools']
  with self.assertRaises(p.ProtocolError):p.select_jobs(q,[],{})
 def test_merge_preserves_all16_criteria_and_projections(self):
  got,a=p.merge_reports(plan(),PRIOR,candidate(),PROFILE,project,RAW,RAW,artifact)
  for old,new in zip(PRIOR['criteria'],got['criteria']):
   if old['id']!='AS-01':self.assertEqual(old,new)
  for old,new in zip(PRIOR['score_projection']['criteria'],got['score_projection']['criteria']):
   if old['id']!='AS-01':self.assertEqual(old,new)
  self.assertEqual(got['score_projection']['unresolved_criteria'],['FR-02']);self.assertEqual(got['score'],PRIOR['score']);self.assertIsNone(got['accepted_final_score']);self.assertFalse(got['feedback_release_allowed'])
 def test_merge_keeps_historical_source_origins(self):
  got,_=p.merge_reports(plan(),PRIOR,candidate(),PROFILE,project,RAW,RAW,artifact)
  old=PRIOR['raw_evaluation']['selective_repair']['criterion_origins'];new=got['raw_evaluation']['selective_repair']['criterion_origins']
  for k in old:
   if k!='AS-01':self.assertEqual(old[k]['accepted_package_sha256'],new[k]['accepted_package_sha256'])
 def test_composite_projection_reproducible(self):
  got,_=p.merge_reports(plan(),PRIOR,candidate(),PROFILE,project,RAW,RAW,artifact);p._projection_equal(got,p.reproduce_projection(got,PROFILE,project,RAW))
 def test_missing_candidate_rejected(self):
  c=candidate();c['criteria']=[]
  with self.assertRaises(p.ProtocolError):p.merge_reports(plan(),PRIOR,c,PROFILE,project,RAW,RAW,artifact)
 def test_actual_old_objects_unchanged(self):
  old=copy.deepcopy((PRIOR,RAW,PROFILE));p.merge_reports(plan(),PRIOR,candidate(),PROFILE,project,RAW,RAW,artifact);self.assertEqual(old,(PRIOR,RAW,PROFILE))

if __name__=='__main__':unittest.main(verbosity=2)
