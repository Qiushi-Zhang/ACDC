"""Inert whole-plan/merge checks with saved own-run JSON. No native execution or accepted score."""
import copy,json,sys,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
import protocol_v5 as p
N=HERE.parents[1];W=N.parent;T=W.parents[1]/'outputs/mechascent_v2/zero_shot_supervisor_20261125/adaptive_hillclimb_206';V=T/'reviews/210/D0';S=W/'RSS-pre-exp-supervised-206-r210b-fr'
sys.path.insert(0,str(S))
from mechascent.rss_scoring import project
from mechascent.files import sha
read=lambda x:json.loads(Path(x).read_text())
PRIOR=read(V/'reevaluation_assembly_q210_owner210/evaluation/result.json');RAW=read(V/'reevaluation_assembly_q210_owner210/evaluation/engineering_report.json');PROFILE=read(S/'designer_packet/criteria.json')
OLDPLAN=read(V/'assembly_preparation179_owner210/plan.json');OLD=OLDPLAN['selective_plan']['new_binding'];NEW=copy.deepcopy(OLD)
NEW['package_sha256']=read(N/'thread_split_179/contributions/210/revision_fr_b/candidate.json')['package_sha256'];lock=read(S/'release.lock.json');NEW['release']=dict(release_id=lock['release_id'],source_sha256=lock['source_sha256'],files=len(lock['files']),baseline_files=OLD['release']['baseline_files'])
SUP=Path(OLDPLAN['submission'])/'rotational_support.json';SUPPORT=read(SUP);E=V/'native_stop_inspection179_owner210/geometry.json';EVIDENCE={str(E):sha(E),str(SUP):sha(SUP)}
ATTR=dict(decisions=[171,172],criteria=[dict(id='FR-02',classification='CONFIRMED_EVALUATOR_BUG',reason='Inert admission test for isolated measured support-failure coverage; not an execution receipt.',evidence_hashes=EVIDENCE,producer_methods=['bearing_support'])])
REQ=read(T/'experiments/210/D0/review_request.json');SCOPE=dict(experiment=210,design='D0',total_attempts=5,feedback_released=False,configuration_identity=REQ['configuration_identity'],review_request_sha256=sha(T/'experiments/210/D0/review_request.json'))
def fixtures():
 a=dict(schema='unresolved-fr-admission182-v1',scope=SCOPE,prior_report_sha256=p.digest(PRIOR),criteria=['FR-02'],diagnosis_review_complete=True,confirmed_local_design_failure=True,confirmed_evaluator_coverage_gap=True,support_population=SUPPORT,support_population_sha256=p.digest(SUPPORT),support_population_path=str(SUP),evidence_hashes=EVIDENCE)
 s=dict(schema='explicit-unresolved-fr-scope182-v1',scope=SCOPE,prior_report_sha256=p.digest(PRIOR),admission_audit_sha256=p.digest(a),selected_criteria=['FR-02'],reviewer_role='DELEGATED_EXPERIMENT_SUPERVISOR',execution_scope='SELECTIVE_REEVALUATION_ONLY',execution_authorized=True,final_score_approval_allowed=False,feedback_release_allowed=False)
 return a,s
artifact=lambda path,h:sha(path)==h
def plan(a=None,s=None,attr=None,selected=None,new=None):
 aa,ss=fixtures();return p.select_plan(PRIOR,PROFILE,ATTR if attr is None else attr,OLD,NEW if new is None else new,aa if a is None else a,ss if s is None else s,artifact,['FR-02'] if selected is None else selected)
def candidate(decide=False):
 raw=copy.deepcopy(RAW);job=next(r for r in raw['results'] if r['id']=='bearing_support');job['inert_test_marker']=True
 row=copy.deepcopy(next(r for r in PRIOR['criteria'] if r['id']=='FR-02'));pc=row['partial_credit'];pc['source_sha256']=p.digest(dict(population=SUPPORT,bearing=job))
 if decide:
  pc['units']=[u if u['verdict'] in ('YES','NO') else dict(instance=u['instance'],verdict='NO',evidence={'inert_test_marker':True}) for u in pc['units']]
  pc.update(passed=0,failed=8,unresolved=0,points=0,points_bounds=[0,0]);row.update(score_status='DECIDED',points=0,points_bounds=[0,0],status='DECIDED',verdict='NO')
 return dict(criteria=[row],release=NEW['release'],input_hashes=NEW['input_hashes'],status='EVALUATOR_ERROR',score=None,elapsed_seconds=0),raw
class FullMerge(unittest.TestCase):
 def test_one_selected_16_retained(self):q=plan();self.assertEqual(q['selected_criteria'],['FR-02']);self.assertEqual(len(q['retained_criteria']),16)
 def test_mass_and_assembly_cannot_be_reopened(self):
  for key,method in [('SO-MASS','metrics'),('AS-01','assembly_state')]:
   a=copy.deepcopy(ATTR);a['criteria'][0].update(id=key,producer_methods=[method])
   with self.assertRaises(p.ProtocolError):plan(attr=a,selected=[key])
 def test_unconfirmed_attribution_rejected(self):
  a=copy.deepcopy(ATTR);a['criteria'][0]['classification']='UNKNOWN'
  with self.assertRaises(p.ProtocolError):plan(attr=a)
 def test_changed_inputs_rejected(self):
  n=copy.deepcopy(NEW);n['input_hashes']['assembly.step']='0'*64
  with self.assertRaises(p.ProtocolError):plan(new=n)
 def test_old_source_rejected(self):
  with self.assertRaises(p.ProtocolError):plan(new=OLD)
 def test_wrong_scope_rejected(self):
  a,s=fixtures();s=copy.deepcopy(s);s['scope']=dict(SCOPE,experiment=208)
  with self.assertRaises(p.ProtocolError):plan(s=s)
 def test_execution_and_final_flags(self):
  for key,value in [('execution_authorized',False),('final_score_approval_allowed',True),('feedback_release_allowed',True)]:
   a,s=fixtures();s[key]=value
   with self.assertRaises(p.ProtocolError):plan(s=s)
 def test_unreviewed_diagnosis_rejected(self):
  a,s=fixtures();a['diagnosis_review_complete']=False
  with self.assertRaises(p.ProtocolError):plan(a=a)
 def test_unbound_support_rejected(self):
  a,s=fixtures();a['support_population_path']='wrong'
  with self.assertRaises(p.ProtocolError):plan(a=a)
 def test_changed_evidence_rejected(self):
  a=copy.deepcopy(ATTR);a['criteria'][0]['evidence_hashes'][str(E)]='0'*64
  with self.assertRaises(p.ProtocolError):plan(attr=a)
 def test_protected_admission(self):
  a,s=fixtures();a['error_type']='IntegrityFailure'
  with self.assertRaises(p.ProtocolError):plan(a=a)
 def test_jobs_select_only_support(self):
  m=p.select_jobs(plan(),read(OLDPLAN['prior_compiled'])['jobs'],RAW);self.assertEqual(m['selected_jobs'],['bearing_support']);self.assertEqual(len(m['reused_jobs']),52)
 def merge(self,decide=False):
  c,raw=candidate(decide);return p.merge_reports(plan(),PRIOR,c,PROFILE,project,RAW,raw,artifact),raw
 def test_all16_criteria_projections_exact(self):
  (got,a),_=self.merge()
  for field,rows in [('criteria',PRIOR['criteria']),('projection',PRIOR['score_projection']['criteria'])]:
   changed=got['criteria'] if field=='criteria' else got['score_projection']['criteria']
   for left,right in zip(rows,changed):
    if left['id']!='FR-02':self.assertEqual(left,right)
  self.assertEqual(got['score'],PRIOR['score']);self.assertEqual(got['score_projection']['unresolved_criteria'],['FR-02']);self.assertFalse(got['feedback_release_allowed']);self.assertIsNone(got['accepted_final_score'])
 def test_historical_version_origins_preserved(self):
  (got,a),_=self.merge();old=PRIOR['raw_evaluation']['selective_repair']['criterion_origins'];new=got['raw_evaluation']['selective_repair']['criterion_origins']
  for k in old:
   if k!='FR-02':self.assertEqual(old[k]['accepted_package_sha256'],new[k]['accepted_package_sha256'])
 def test_full_inert_decision_still_no_final_approval(self):
  (got,a),raw=self.merge(True);self.assertEqual(got['score_projection']['unresolved_criteria'],[]);self.assertEqual(got['review_status'],'PROVISIONAL_AWAITING_ROOT_REVIEW');self.assertIsNone(got['accepted_final_score']);self.assertFalse(got['final_review_approved']);self.assertFalse(got['feedback_release_allowed'])
 def test_composite_reproduces(self):
  (got,a),raw=self.merge(True);p._projection_equal(got,p.reproduce_projection(got,PROFILE,project,raw))
 def test_missing_candidate_rejected(self):
  c,raw=candidate();c['criteria']=[]
  with self.assertRaises(p.ProtocolError):p.merge_reports(plan(),PRIOR,c,PROFILE,project,RAW,raw,artifact)
 def test_prior_immutable(self):
  before=copy.deepcopy((PRIOR,RAW,PROFILE));self.merge();self.assertEqual(before,(PRIOR,RAW,PROFILE))
if __name__=='__main__':unittest.main(verbosity=2)
