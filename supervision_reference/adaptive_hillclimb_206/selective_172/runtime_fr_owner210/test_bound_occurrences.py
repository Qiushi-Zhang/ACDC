"""Inert selective protocol tests using unchanged saved JSON, never native CAD or an accepted score."""
import copy,unittest,sys,json,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent;N=HERE.parents[1];W=N.parent
V=W.parents[1]/'outputs/mechascent_v2/zero_shot_supervisor_20261125/adaptive_hillclimb_206/reviews/210/D0'
sys.path.insert(0,str(HERE));sys.path.insert(0,str(W/'RSS-pre-exp-supervised-206-r210b-fr'))
import protocol_v5 as p
from mechascent.rss_scoring import project
read=lambda x:json.loads(Path(x).read_text())
class BoundMerge(unittest.TestCase):
 def setUp(self):
  self.prior=read(V/'reevaluation_assembly_q210_owner210/evaluation/result.json');self.oldeng=read(V/'reevaluation_assembly_q210_owner210/evaluation/engineering_report.json')
  self.neweng=copy.deepcopy(self.oldeng);self.old=next(r for r in self.prior['criteria'] if r['id']=='FR-02');self.new=copy.deepcopy(self.old)
  self.support=read(Path(read(V/'assembly_preparation179_owner210/plan.json')['submission'])/'rotational_support.json')
  job=next(r for r in self.neweng['results'] if r['id']=='bearing_support');job['inert_test_marker']='producer changed'
  self.new['partial_credit']['source_sha256']=p.digest(dict(population=self.support,bearing=job))
  binding=read(V/'assembly_preparation179_owner210/plan.json')['selective_plan']['new_binding']
  self.plan={'admission_audit':{'support_population':self.support,'support_population_sha256':p.digest(self.support)},'old_binding':binding,'new_binding':copy.deepcopy(binding)}
 def merge(self):return p.merge_bound_units(self.old,self.new,8.6,self.oldeng,self.neweng,self.plan)
 def reject(self):
  with self.assertRaises(p.ProtocolError):self.merge()
 def test_changed_producer_accepted(self):
  row,kept=self.merge();self.assertEqual(kept,['OUT']);self.assertEqual(row['partial_credit']['units'][3],self.old['partial_credit']['units'][3]);self.assertNotEqual(row['partial_credit']['source_sha256'],self.new['partial_credit']['source_sha256'])
 def test_no_mutation(self):
  old=copy.deepcopy(self.old);new=copy.deepcopy(self.new);self.merge();self.assertEqual(old,self.old);self.assertEqual(new,self.new)
 def test_changed_input_rejected(self):self.plan['new_binding']['input_hashes']['assembly.step']='a'*64;self.reject()
 def test_old_producer_hash_rejected(self):self.old=copy.deepcopy(self.old);self.old['partial_credit']['source_sha256']='a'*64;self.reject()
 def test_new_producer_hash_rejected(self):self.new['partial_credit']['source_sha256']='a'*64;self.reject()
 def test_duplicate_producer(self):self.neweng['results'].append(copy.deepcopy(next(r for r in self.neweng['results'] if r['id']=='bearing_support')));self.reject()
 def test_wrong_method(self):next(r for r in self.neweng['results'] if r['id']=='bearing_support')['method']='other';self.reject()
 def test_wrong_source_path(self):next(r for r in self.neweng['results'] if r['id']=='bearing_support')['source_path']='other';self.reject()
 def test_support_changed(self):self.plan['admission_audit']['support_population']=dict(self.support,grounded=[]);self.reject()
 def test_population_reordered(self):self.new['partial_credit']['expected_instances'].reverse();self.reject()
 def test_decided_contradiction(self):
  self.new['partial_credit']['units'][3]['verdict']=None;self.new['partial_credit'].update(failed=0,unresolved=8,points_bounds=[0,8.6]);self.new['points_bounds']=[0,8.6];self.reject()
 def test_unknown_to_decided_no(self):
  self.new['partial_credit']['units'][1]=dict(instance='SUN1',verdict='NO',evidence={'inert_test':True});self.new['partial_credit'].update(failed=2,unresolved=6,points_bounds=[0,8.6*6/8]);self.new['points_bounds']=[0,8.6*6/8]
  row,kept=self.merge();self.assertEqual(row['partial_credit']['failed'],2);self.assertEqual(row['partial_credit']['total'],8);self.assertEqual(kept,['OUT'])
 def test_protected_failure(self):next(r for r in self.neweng['results'] if r['id']=='bearing_support')['status']='INTEGRITY_HALT';self.reject()
 def test_original_v4_projection(self):
  profile=read(W/'RSS-pre-exp-supervised-206-r210b-fr/designer_packet/criteria.json');rebuilt=p.reproduce_projection(self.prior,profile,project,self.oldeng);self.assertEqual(rebuilt['score_projection'],self.prior['score_projection'])
if __name__=='__main__':unittest.main()
