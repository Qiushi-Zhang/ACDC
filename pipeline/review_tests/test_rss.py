"""RSS score, attribution and N-slot failure protocols; no CAD fixtures or API."""
import unittest,sys,json,copy,tempfile,math
from pathlib import Path
from unittest.mock import patch
P=Path(__file__).resolve().parents[1];sys.path.insert(0,str(P))
from mechascent.rss_scoring import project,feedback,POLICY,rankable
from mechascent.feedback import make,render
from mechascent.files import write,tree
from mechascent.attempt_outcomes import IntegrityFailure
from mechascent.release import imports
imports()
from partial_credit import certificate
from check_continuation import Driver,E
PROFILE=json.loads((P/'designer_packet/criteria.json').read_text())

def report():
 return dict(status='EVALUATOR_ERROR',score=None,feasible=False,criteria=[dict(id=k,status='DECIDED',verdict='NO',points=0,evidence={'reason':'abstract verified result'}) for k in PROFILE['criteria']],coverage={},release={},elapsed_seconds=1,paid_calls=0)
def partial(key='FR-02'):
 units=[{'instance':n,'verdict':v,'evidence':{'abstract_protocol':True}} for n,v in [('a','YES'),('b','NO'),('c',None),('d','YES')]];cert=certificate(key,units,'a'*64)
 return dict(id=key,status='DECIDED',verdict='NO',points=cert['points'],points_bounds=cert['points_bounds'],partial_credit=cert,score_status='UNRESOLVED',evidence={'obligations':['bearing_support']})
class Checks(unittest.TestCase):
 def test_verified_occurrence_credit_is_retained(self):
  r=report();r['criteria'][0]=partial();before=copy.deepcopy(r);o=project(r,PROFILE);self.assertEqual(o['score'],4.3);self.assertEqual(r,before);row=o['score_projection']['criteria'][0];self.assertAlmostEqual(row['occurrence_credit']['unresolved_weight'],2.15);self.assertIn('FR-02',o['score_projection']['unresolved_criteria']);self.assertEqual(o['criteria'][0]['points'],None)
 def test_manufacturing_credit_and_no_denominator_shrink(self):
  r=report();i=next(i for i,c in enumerate(r['criteria']) if c['id']=='MF-01');r['criteria'][i]=partial('MF-01');self.assertEqual(project(r,PROFILE)['score'],9.45/2)
 def test_bad_partial_certificate_loses_only_its_own_credit(self):
  r=report();r['criteria'][0]=partial();r['criteria'][1].update(points=7.65,verdict='YES');r['criteria'][0]['partial_credit']['passed']=99;o=project(r,PROFILE);self.assertEqual(o['score'],7.65);self.assertIn('Occurrence counts differ',str(o['score_projection']))
 def test_mutated_population_denominator_binding_and_bounds_rejected(self):
  for variant in ['duplicate','missing','binding','bounds','rule']:
   r=report();r['criteria'][0]=partial();c=r['criteria'][0];p=c['partial_credit']
   if variant=='duplicate':p['units'][1]['instance']='a'
   if variant=='missing':p['units'].pop()
   if variant=='binding':p['source_sha256']=''
   if variant=='bounds':p['points_bounds'][0]=8.6
   if variant=='rule':p['rule']='claimed'
   with self.subTest(variant=variant):self.assertEqual(project(r,PROFILE)['score'],0)
 def test_resolved_credit_survives_unrelated_missing_rows(self):
  r=report();r['criteria']=[dict(id='HC-03',status='DECIDED',verdict='YES',points=5.27,evidence={'measure':True})];o=project(r,PROFILE);self.assertEqual(o['score'],5.27);self.assertEqual(len(o['score_projection']['criteria']),17)
 def test_typed_submission_violation_attributed_only_to_related_criterion(self):
  r=report();r['criteria'][0].update(status='EVALUATOR_ERROR',points=None,evidence={'obligations':['driver:x']});r['criteria'][1].update(status='EVALUATOR_ERROR',points=None,evidence={'obligations':['unrelated']})
  raw={'results':[dict(id='driver:x',status='SUBMISSION_ERROR',evidence={'category':'SUBMISSION_NAMING_ERROR','evidence':{'reason':'identifier outside registry','field':'drive_id'}})]};o=project(r,PROFILE,raw)
  self.assertIn('DESIGNER_SUBMISSION_VIOLATION',str(o['score_projection']['criteria'][0]['causes']));self.assertNotIn('DESIGNER_SUBMISSION_VIOLATION',str(o['score_projection']['criteria'][1]['causes']))
 def test_checker_wording_does_not_establish_designer_fault(self):
  r=report();r['criteria'][0].update(status='EVALUATOR_ERROR',points=None,evidence={'error':'bad designer names maybe','error_type':'KernelError'});o=project(r,PROFILE);self.assertNotIn('DESIGNER_SUBMISSION_VIOLATION',str(o['score_projection']['criteria'][0]['causes']))
 def test_mixed_root_causes_remain_distinct(self):
  r=report();r['criteria'][0].update(status='EVALUATOR_ERROR',points=None,evidence={'checks':[{'category':'PIPELINE_GAP','reason':'unsupported'},{'category':'SUBMISSION_ERROR','reason':'missing required record'},{'category':'EXECUTION_ERROR','reason':'kernel'}]});o=project(r,PROFILE);a={c['attribution'] for c in o['score_projection']['criteria'][0]['causes']};self.assertTrue({'EVALUATOR_CAPABILITY_GAP','DESIGNER_SUBMISSION_VIOLATION','CHECKER_PROCESSING_FAILURE'}<=a)
 def test_rejection_does_not_erase_independent_verified_credit(self):
  r=report();r.update(status='REJECTED_INPUT',score=0,submission_rejection={'issues':['bad metadata']});r['criteria'][2].update(points=3,verdict='YES');o=project(r,PROFILE);self.assertEqual(o['score'],3);self.assertFalse(o['feasible'])
 def test_empty_rejected_submission_zero_with_reason(self):
  r=report();r.update(status='REJECTED_INPUT',criteria=[],submission_rejection={'issues':['missing native file']});o=project(r,PROFILE);self.assertEqual(o['score'],0);self.assertIn('missing native file',render(feedback(o)))
 def test_bad_rows_are_isolated_and_finite(self):
  variants=[None,[],{}, {'id':[]},{'id':'OTHER'}, {'id':'FR-02','points':float('nan')},{'id':'FR-02','status':'DECIDED','verdict':'YES','points':999}, {'id':'FR-02','partial_credit':[]}, {'id':'FR-02','evidence':[]}, {'id':'FR-02','evidence':{'obligations':[[1]]}}]
  for bad in variants:
   r=report();r['criteria']=[dict(id='HC-03',status='DECIDED',verdict='YES',points=5.27),bad]
   with self.subTest(bad=bad):
    o=project(r,PROFILE);self.assertEqual(o['score'],5.27);json.dumps(o,allow_nan=False);render(feedback(o))
 def test_duplicate_row_only_invalidates_duplicate_criterion(self):
  r=report();r['criteria'][1].update(points=7.65,verdict='YES');r['criteria'].append(copy.deepcopy(r['criteria'][0]));self.assertEqual(project(r,PROFILE)['score'],7.65)
 def test_full_feedback_includes_errors_and_next_revision_guidance(self):
  r=report();r['criteria'][0]=partial();raw={'results':[{'id':'x','status':'EVALUATOR_ERROR','error':'mesh timeout'},{'id':'y','status':'PENDING_AGENT','reason':'missing sourcing result'}]};o=project(r,PROFILE,raw);s=make(o,raw);t=render(s);self.assertIn('mesh timeout',t);self.assertIn('missing sourcing result',t);self.assertIn('avoid',t);self.assertIn('Do not omit required evidence',t);self.assertEqual(s['criteria'][0]['points'],4.3)
 def test_unsubmitted_work_never_becomes_best(self):
  r=project(report(),PROFILE);r.update(design='D0',submitted=False);self.assertFalse(rankable(r));self.assertIsNone(E.select_best([r]))
 def test_all_zero_attempts_finish_for_N_and_provider_metadata(self):
  for n in [1,3,5,12,101]:
   for provider in ['anthropic','openai']:
    with self.subTest(n=n,provider=provider),tempfile.TemporaryDirectory() as temp:
     d=Driver(temp,['ERROR']*n,[]);d.original.update(report_score_policy=POLICY,designer={'provider':provider});d.execute();self.assertEqual(len(d.state['records']),n);self.assertTrue(d.state['schedule_complete']);self.assertTrue(d.state['reported_scores_complete']);self.assertTrue(all(r['score']==0 for r in d.state['records']));self.assertEqual(d.state['status'],'COMPLETE_WITH_ERRORS')
 def test_mixed_five_attempts_preserve_scores_and_feedback(self):
  with tempfile.TemporaryDirectory() as temp:
   r=report();r['criteria'][0]=partial();d=Driver(temp,['SUBMITTED','ERROR','SUBMITTED','SUBMITTED','SUBMITTED'],[r,TimeoutError('ordinary processing timeout'),report(),report()]);d.original['report_score_policy']=POLICY;d.execute();self.assertEqual([r['score'] for r in d.state['records']],[4.3,0,0,0,0]);self.assertEqual(d.state['best_design'],'D0');rec=d.state['records'][2];v=json.loads(Path(rec['report']).read_text());d.release={'source_sha256':'abstract'};_,inp,_=d.inputs('proof','design',prior=[('D2',Path(rec['work_snapshot']),v)]);t=(inp/'previous/D2/feedback.txt').read_text();self.assertIn('ordinary processing timeout',t);self.assertIn('Next revision:',t)
 def test_malformed_envelope_salvages_bound_rows(self):
  with tempfile.TemporaryDirectory() as temp:
   d=Driver(temp,['SUBMITTED']*2,[report()]);d.original['report_score_policy']=POLICY
   def evaluate(design,output,*args):
    if output.name=='D1':return report()
    output.mkdir(parents=True);r={'release':{},'input_hashes':tree(design),'criteria':[dict(id='HC-03',status='DECIDED',verdict='YES',points=5.27),{'id':[]} ]};write(output/'result.json',r);return r
   with patch.object(E,'verify',return_value={}),patch.object(E,'controller_hashes',return_value={}),patch.object(E,'evaluate_via_runtime',side_effect=evaluate):d.run()
   self.assertEqual(len(d.state['records']),2);self.assertEqual(d.state['records'][0]['score'],5.27)
 def test_bound_partial_checkpoint_survives_bad_other_row(self):
  with tempfile.TemporaryDirectory() as temp:
   d=Driver(temp,['SUBMITTED'],[]);d.original['report_score_policy']=POLICY
   def bad(design,output,*args):
    output.mkdir(parents=True);write(output/'engineering_report.json',dict(binding={'inputs':tree(design),'release':{}},benchmark_report={'criteria':[partial(),{'id':None}],'feasible':False},results=[]));raise TimeoutError('late stage timeout')
   with patch.object(E,'verify',return_value={}),patch.object(E,'controller_hashes',return_value={}),patch.object(E,'evaluate_via_runtime',side_effect=bad):d.run()
   self.assertEqual(d.state['records'][0]['score'],4.3)
 def test_protected_failures_and_changed_bindings_still_halt(self):
  for error in ['AccountingFault','SpendLimit','IntegrityFailure','Cancelled']:
   r=report();r['error_type']=error
   with self.subTest(error=error),self.assertRaises(IntegrityFailure):project(r,PROFILE)
  with tempfile.TemporaryDirectory() as temp:
   r=report();r['release']={'changed':True};d=Driver(temp,['SUBMITTED']*2,[r]);d.original['report_score_policy']=POLICY
   with self.assertRaises(IntegrityFailure):d.execute()
   self.assertEqual(len(d.seen),1)
 def test_finalization_failure_recovers_saved_checked_rows(self):
  with tempfile.TemporaryDirectory() as temp:
   d=Driver(temp,['SUBMITTED']*2,[report()]);d.original['report_score_policy']=POLICY
   def bad(design,output,*args):
    output.mkdir(parents=True);write(output/'engineering_report.json',dict(binding={'inputs':tree(design),'release':{}},benchmark_report={'criteria':[partial()],'feasible':False},results=[]))
    r=report();r.update(criteria=[],failure={'error_type':'KeyError','reason':'feedback finalization failed'});write(output/'result.json',r);return r
   with patch.object(E,'verify',return_value={}),patch.object(E,'controller_hashes',return_value={}),patch.object(E,'evaluate_via_runtime',side_effect=bad):d.run()
   self.assertEqual([r['score'] for r in d.state['records']],[4.3,4.3]);v=json.loads(Path(d.state['records'][0]['report']).read_text());self.assertIn('feedback finalization failed',render(v['diagnostics']));self.assertEqual(v['checkpoint_recovery']['criteria'],['FR-02'])
 def test_unbound_checkpoint_never_earns_credit(self):
  from mechascent.rss_scoring import recover
  r=report();r['criteria']=[];out,errors=recover(r,{'benchmark_report':{'criteria':[partial()]}},PROFILE,{},{});self.assertEqual(out,r);self.assertTrue(errors)
 def test_configuration_cannot_silently_disable_rss_policy(self):
  from mechascent.config import load
  base=json.loads((P.parents[2]/'outputs/mechascent_v2/zero_shot_supervisor_20261125/sonnet_preparation_191/config.json').read_text());base.pop('report_score_policy');base['release_sha256']=json.loads((P/'release.lock.json').read_text())['source_sha256']
  with tempfile.TemporaryDirectory() as temp:
   p=Path(temp)/'config.json';write(p,base);self.assertEqual(load(p)['report_score_policy'],POLICY);base['report_score_policy']='unresolved-criterion-zero190-v1';write(p,base)
   with self.assertRaises(ValueError):load(p)
 def test_malformed_nested_error_receipts_do_not_stop_scoring(self):
  for bad in [None,[],{},17,{'nested':'invalid'}]:
   r=report();r['criteria'][0].update(status='EVALUATOR_ERROR',points=None,evidence={'category':bad,'error_type':bad})
   raw={'results':[{'id':bad,'status':'EVALUATOR_ERROR','category':bad,'error':'typed receipt malformed'}]}
   with self.subTest(bad=bad):
    o=project(r,PROFILE,raw);json.dumps(o,allow_nan=False);self.assertEqual(o['score'],0);self.assertIn('typed receipt malformed',render(feedback(o,raw)))
 def test_unknown_occurrence_reason_and_violation_reach_feedback(self):
  r=report();c=partial();c['partial_credit']['units'][2]['evidence']={'category':'SUBMISSION_ERROR','reason':'missing mandatory declaration'};r['criteria'][0]=c
  o=project(r,PROFILE);self.assertEqual(o['score'],4.3);t=render(feedback(o));self.assertIn('missing mandatory declaration',t);self.assertIn('Occurrence c:',t);self.assertIn('DESIGNER_SUBMISSION_VIOLATION',t)
 def test_fixed_weight_profile_cannot_change(self):
  p=copy.deepcopy(PROFILE);p['criteria']['HC-03']['weight']=50
  with self.assertRaises(IntegrityFailure):project(report(),p)

 def test_malformed_envelope_keeps_final_rows_and_recovers_disjoint_checkpoint(self):
  with tempfile.TemporaryDirectory() as temp:
   d=Driver(temp,['SUBMITTED']*3,[]);d.original['report_score_policy']=POLICY
   def evaluated(design,output,*args):
    output.mkdir(parents=True)
    final=report();final.update(input_hashes=tree(design),release={});final.pop('paid_calls')
    final['criteria']=[dict(id='HC-03',status='DECIDED',verdict='YES',points=5.27,evidence={'final':True}),partial()]
    checkpoint=dict(status='EVALUATOR_ERROR',binding={'inputs':tree(design),'release':{}},benchmark_report={'criteria':[dict(id='HC-04',status='DECIDED',verdict='YES',points=5.27,evidence={'checkpoint':True})],'feasible':False},results=[])
    write(output/'engineering_report.json',checkpoint);write(output/'result.json',final);return final
   with patch.object(E,'verify',return_value={}),patch.object(E,'controller_hashes',return_value={}),patch.object(E,'evaluate_via_runtime',side_effect=evaluated):d.run()
   self.assertEqual(len(d.state['records']),3)
   for row in d.state['records']:
    self.assertAlmostEqual(row['score'],5.27+5.27+4.3)
    result=json.loads(Path(row['report']).read_text());self.assertIn('FR-02',result['score_projection']['unresolved_criteria'])
    self.assertIn('Incomplete evaluator report envelope',render(result['diagnostics']))
   self.assertTrue(d.state['schedule_complete']);self.assertTrue(d.state['reported_scores_complete'])

if __name__=='__main__':unittest.main(verbosity=2)
