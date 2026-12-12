"""Inert coupled-dispute contract tests, no CAD/API."""
import copy,unittest
import protocol_v3 as p
import test_runtime_v3 as t
class CoupledTests(t.ProtocolTests):
 def setUp(self):
  super().setUp()
  f=self.f;rows={r['id']:r for r in f.prior['criteria']};proj={r['id']:r for r in f.prior['score_projection']['criteria']}
  item=copy.deepcopy(f.audit['criteria'][0]);item.update(id='SO-INERTIA',old_criterion_sha256=p.digest(rows['SO-INERTIA']),old_projection_sha256=p.digest(proj['SO-INERTIA']))
  f.audit['criteria'].append(item)
  f.audit['unaffected_criterion_sha256']={k:p.digest(r) for k,r in rows.items() if k not in ['SO-MASS','SO-INERTIA']}
  f.attribution=f.f.attribution({'SO-MASS':['metrics'],'SO-INERTIA':['metrics']});self.reset_scope()
 def test_pair_admitted_but_no_feedback(self):
  plan=self.plan();self.assertEqual(plan['disputed_resolved_criteria'],['SO-MASS','SO-INERTIA']);self.assertEqual(plan['producer_methods'],['metrics']);self.assertFalse(plan['feedback_release_allowed'])
 def test_inertia_must_be_independently_invalidated(self):
  self.f.audit['criteria'][1]['personal_audit_complete']=False
  self.f.audit['criteria'][1]['old_criterion_sha256']='f'*64;self.reset_scope()
  with self.assertRaises(p.ProtocolError):self.plan()
 def test_unknown_inertia_cause_refuses(self):
  self.f.audit['criteria'][1]['classification']='UNKNOWN_CAUSE';self.reset_scope()
  with self.assertRaises(p.ProtocolError):self.plan()
 def test_only_one_shared_execution(self):
  plan=self.plan();jobs=[dict(id='inventory',method='inventory',source_path='x',arguments={}),dict(id='metrics',method='metrics',source_path='m',arguments={})];prior=dict(expected_obligations=[j['id'] for j in jobs],results=[dict(id=j['id'],method=j['method'],source_path=j['source_path']) for j in jobs])
  self.assertEqual(p.select_jobs(plan,jobs,prior)['selected_jobs'],['metrics'])
 def test_both_rows_merge_other15_exact(self):
  candidate=self.f.candidate();row=copy.deepcopy(next(r for r in self.f.f.raw['criteria'] if r['id']=='SO-INERTIA'));row['points']=1.;candidate['criteria'].append(row)
  result,audit=self.merge(candidate);self.assertEqual(audit['selected_criteria'],['SO-MASS','SO-INERTIA']);self.assertEqual(len(audit['retained_criteria']),15)
  for row in result['criteria']:
   if row['id'] not in ['SO-MASS','SO-INERTIA']:self.assertEqual(row,next(r for r in self.f.prior['criteria'] if r['id']==row['id']))
  self.assertIsNone(result['accepted_final_score']);self.assertFalse(result['feedback_release_allowed'])
# Run only the additional tests; inherited parent tests run separately unchanged.
for name in list(t.ProtocolTests.__dict__):
 if name.startswith('test_') and name not in CoupledTests.__dict__:setattr(CoupledTests,name,None)
if __name__=='__main__':unittest.main(verbosity=2)
