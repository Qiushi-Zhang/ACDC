"""Controller/protocol failure injection only: no CAD or submitted design fixtures."""
import sys,json,tempfile,threading,unittest,copy
from pathlib import Path
from unittest.mock import patch
sys.dont_write_bytecode=True
V=Path(__file__).resolve().parent;P=V.parent;sys.path.insert(0,str(P))
from mechascent import experiment as E
from mechascent.attempt_outcomes import *
from mechascent.feedback import make,render
from mechascent.files import write,tree
from mechascent.release import imports,verify
imports()
from partial_credit import bearing_units,certificate
CRITERIA=json.loads((P/'designer_packet/criteria.json').read_text())['criteria']

def complete(score=10):
 return dict(status='COMPLETE',score=score,feasible=False,criteria=[dict(id=k,status='DECIDED',verdict='NO',points=0) for k in CRITERIA],coverage={},release={},elapsed_seconds=1,paid_calls=0)

def error():
 r=complete();r.update(status='EVALUATOR_ERROR',score=None);r['criteria'][0].update(score_status='UNRESOLVED',points=None);return r

class Driver(E.Experiment):
 def __init__(self,path,stages,evals,cancel_at=None):
  self.root=Path(path);self.original={'revisions':len(stages)-1};self.keys={};self.release={};self.controller_hashes={};self.runtime={};self.ledger=self.root/'unused';self.cancel=threading.Event()
  self.api=type('API',(),{'ledger':type('Ledger',(),{'snapshot':lambda s:{}})()})()
  self.state=dict(status='PREPARED',stages={},events=[],records=[],best_design=None,designs_total=len(stages));self.stages=stages;self.evals=iter(evals);self.seen=[];self.cancel_at=cancel_at;self.evaluated=[]
 def stage(self,label,role,prior=None):
  i=int(label[1:]);self.seen.append([x[0] for x in prior]);s=self.stages[i]
  # Only empty work directories and inert protocol metadata, never CAD geometry.
  folder=self.root/'private'/label/'workspace/submission';folder.mkdir(parents=True);write(folder/'protocol_note.json',{'attempt':label})
  if i==self.cancel_at:self.cancel.set()
  if isinstance(s,Exception):raise s
  st={'status':s,'elapsed_seconds':1};self.state['stages'][label]=st
  return (folder if s=='SUBMITTED' else None),st
 def evaluate(self,design,output,*args):
  self.evaluated.append(output.name);r=next(self.evals)
  if isinstance(r,Exception):raise r
  output.mkdir(parents=True);write(output/'result.json',r);return r
 def execute(self):
  with patch.object(E,'verify',return_value={}),patch.object(E,'controller_hashes',return_value={}),patch.object(E,'evaluate_via_runtime',side_effect=self.evaluate):self.run()

class Checks(unittest.TestCase):
 def driver(self,stages,evals,**kw):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);return Driver(tmp.name,stages,evals,**kw)
 def test_five_slots_continue_mixed_errors(self):
  d=self.driver(['ERROR','SUBMITTED','SUBMITTED','BUDGET_EXCEEDED','SUBMITTED'],[error(),TimeoutError('timed out'),complete(9)])
  d.execute();self.assertEqual(d.state['status'],'COMPLETE_WITH_ERRORS');self.assertEqual(len(d.state['records']),5)
  self.assertEqual(d.evaluated,['D1','D2','D4']);self.assertEqual(d.state['best_design'],'D4');self.assertEqual(d.seen,[[],['D0'],['D0','D1'],['D0','D1','D2'],['D0','D1','D2','D3']])
  self.assertEqual([r['score'] for r in d.state['records']],[None,None,None,None,9])
 def test_admission_rejection_zero_continues(self):
  from mechascent.submission_policy import apply
  r=complete();r['status']='REJECTED_INPUT';r=apply(r,{'status':'REJECTED_INPUT','issues':['protocol-only invalid hand-in']})
  d=self.driver(['SUBMITTED']*2,[r,complete(5)]);d.execute();self.assertEqual(len(d.state['records']),2);self.assertEqual(d.state['records'][0]['score'],0);self.assertEqual(d.state['status'],'COMPLETE')
 def test_evaluator_binding_change_halts(self):
  r=complete();r['release']={'changed':True};d=self.driver(['SUBMITTED']*2,[r]);self.assertRaises(IntegrityFailure,d.execute);self.assertEqual(len(d.seen),1)
 def test_raised_designer_error_consumes_slot(self):
  d=self.driver([ValueError('bad stage'),'SUBMITTED'],[complete()]);d.execute();self.assertEqual(len(d.state['records']),2)
 def test_malformed_evaluator_no_retry_original_preserved(self):
  d=self.driver(['SUBMITTED','SUBMITTED'],[{'status':'COMPLETE'},complete()]);d.execute()
  self.assertEqual(d.state['records'][0]['score'],None);self.assertEqual(json.loads((d.root/'evaluations/D0/result.json').read_text()),{'status':'COMPLETE'})
 def test_error_not_ranked_as_zero(self):
  self.assertIsNone(E.select_best([dict(design='D0',status='EVALUATOR_ERROR',score=None)]))
 def test_best_scored_design_survives_error_and_regression(self):
  d=self.driver(['SUBMITTED']*3,[complete(30),error(),complete(20)]);d.execute();self.assertEqual(d.state['best_design'],'D0')
 def test_all_errors_still_finish_scheduled_slots(self):
  d=self.driver(['ERROR']*5,[]);d.execute();self.assertEqual(len(d.state['records']),5);self.assertIsNone(d.state['best_design']);self.assertEqual(d.state['status'],'COMPLETE_WITH_ERRORS')
 def test_all_complete_status(self):
  d=self.driver(['SUBMITTED']*2,[complete(),complete()]);d.execute();self.assertEqual(d.state['status'],'COMPLETE')
 def test_cancellation_no_later_dispatch(self):
  d=self.driver(['SUBMITTED']*3,[],cancel_at=0);d.execute();self.assertEqual(d.evaluated,[]);self.assertEqual(d.state['status'],'CANCELLED')
 def test_integrity_exception_not_swallowed(self):
  d=self.driver([IntegrityFailure('changed'),'SUBMITTED'],[])
  self.assertRaises(IntegrityFailure,d.execute);self.assertEqual(len(d.seen),1)
 def test_code_hash_mutation_not_swallowed(self):
  d=self.driver(['SUBMITTED'],[complete()])
  with patch.object(E,'verify',return_value={'changed':True}),patch.object(E,'controller_hashes',return_value={}):self.assertRaises(IntegrityFailure,d.run)
 def test_input_mutation_not_swallowed(self):
  d=self.driver(['SUBMITTED']*2,[complete()])
  def bad(design,output,*args):write(design/'bad.json',{'mutation':True});return complete()
  with patch.object(E,'verify',return_value={}),patch.object(E,'controller_hashes',return_value={}),patch.object(E,'evaluate_via_runtime',side_effect=bad):self.assertRaises(IntegrityFailure,d.run)
 def test_aggregate_fault_protected(self):
  self.assertTrue(protected({'failure':{'type':'AccountingFault'}}));self.assertTrue(protected({'error_type':'SpendLimit'}));self.assertFalse(protected({'error_type':'TimeoutError'}))
 def test_protected_child_error_halts(self):
  d=self.driver(['SUBMITTED']*2,[])
  def bad(design,output,*args):output.mkdir(parents=True);write(output/'failure.json',{'error_type':'AccountingFault'});raise RuntimeError('child failed')
  with patch.object(E,'verify',return_value={}),patch.object(E,'controller_hashes',return_value={}),patch.object(E,'evaluate_via_runtime',side_effect=bad):d.run()
  self.assertEqual(len(d.seen),1);self.assertEqual(d.state['status'],'STOPPED_PROTECTED_AccountingFault')
 def test_partial_credit_unknown_stays_unknown_in_feedback(self):
  r=error();r['criteria']=[dict(id='FR-02',status='DECIDED',verdict='NO',points=None,score_status='UNRESOLVED',points_bounds=[0,8.6])]
  f=make(r);self.assertIsNone(f['criteria'][0]['points']);self.assertEqual(f['criteria'][0]['outcome_kind'],'EVALUATOR_ERROR');self.assertIn('points=None',render(f))
 def test_failed_stage_feedback_can_be_next_input(self):
  d=self.driver(['ERROR'],[]);d.execute();d.state['designs_total']=2
  rec=d.state['records'][0];r=json.loads(Path(rec['report']).read_text())
  d.release=verify();_,inp,_=d.inputs('D1','design',prior=[('D0',Path(rec['work_snapshot']),r)])
  self.assertTrue((inp/'previous/D0/feedback.txt').is_file());self.assertIsNone(json.loads((inp/'previous/D0/evaluation.json').read_text())['score'])
 def test_false_complete_rejected(self):
  r=complete();r['criteria']=[];self.assertRaises(ValueError,validate_report,r)
 def test_nonfinite_score_rejected(self):
  self.assertRaises(ValueError,validate_report,complete(float('nan')))
 def test_incomplete_error_cannot_rank(self):
  r=error();r['score']=15;self.assertRaises(ValueError,validate_report,r)
 def test_bound_checkpoint_preserved_on_exception(self):
  d=self.driver(['SUBMITTED'],[])
  def bad(design,output,*args):
   output.mkdir(parents=True);write(output/'engineering_report.json',dict(status='EVALUATOR_ERROR',binding={'inputs':tree(design),'release':{}},benchmark_report={'criteria':error()['criteria'],'feasible':False},results=[]));raise TimeoutError('deadline')
  with patch.object(E,'verify',return_value={}),patch.object(E,'controller_hashes',return_value={}),patch.object(E,'evaluate_via_runtime',side_effect=bad):d.run()
  r=json.loads(Path(d.state['records'][0]['report']).read_text());self.assertEqual(len(r['criteria']),17);self.assertIsNone(r['score']);self.assertIn('diagnostics',r)

class OccurrenceChecks(unittest.TestCase):
 def data(self):
  s={'rotating':[{'instance':'x','id':'qx','reference':'base'},{'instance':'y','id':'qy','reference':'base'}],
     'bearings':[{'bearing_id':'b','inner_ring':{'instance':'ri','owner':'x'},'outer_ring':{'instance':'ro','owner':'base'}}]}
  ev={'declared_kinematics':{'joints':[{'id':'j','parent':'x','child':'ri'},{'id':'other','parent':'base','child':'cover'}]},'joint_realization':{'status':'DECIDED','evidence':{'checks':[{'kind':'joint_realization','joint':'j','verdict':'NO'}]}}}
  return s,dict(status='DECIDED',verdict='NO',evidence=ev)
 def test_only_incident_failure_zero(self):
  s,j=self.data();u=bearing_units(s,j);self.assertEqual([x['verdict'] for x in u],['NO',None]);c=certificate('FR-02',u,'x');self.assertIsNone(c['points']);self.assertEqual(c['points_bounds'],[0,4.3])
 def test_unrelated_failure_not_zero(self):
  s,j=self.data();j['evidence']['joint_realization']['evidence']['checks'][0]['joint']='other';self.assertEqual([x['verdict'] for x in bearing_units(s,j)],[None,None])
 def test_unknown_realization_not_zero(self):
  s,j=self.data();j['evidence']['joint_realization']['evidence']['checks'][0]['verdict']=None;self.assertEqual([x['verdict'] for x in bearing_units(s,j)],[None,None])
 def test_no_global_fallback_zero(self):
  s,j=self.data();j['evidence']['joint_realization']['evidence']['checks']=[];self.assertEqual([x['verdict'] for x in bearing_units(s,j)],[None,None])
 def test_renaming_invariance(self):
  s,j=self.data();u=bearing_units(s,j);rename=lambda obj:json.loads(json.dumps(obj).replace('"x"','"anonymous_937"'))
  v=bearing_units(rename(s),rename(j));self.assertEqual([a['verdict'] for a in u],[a['verdict'] for a in v])
 def test_owned_bearing_failure(self):
  s,j=self.data();j['evidence']['joint_realization']['evidence']['checks']=[dict(kind='bearing_geometry',bearing='b',verdict='NO')];self.assertEqual([x['verdict'] for x in bearing_units(s,j)],['NO',None])

if __name__=='__main__':
 suite=unittest.defaultTestLoader.loadTestsFromTestCase(Checks);result=unittest.TextTestRunner(verbosity=2).run(suite)
 write(V/'protocol_checks.json',dict(status='PASS' if result.wasSuccessful() else 'FAIL',methods=result.testsRun,failures=len(result.failures),errors=len(result.errors),CAD_fixtures=0,API_calls=0,scope='protocol fault injection and per-occurrence evidence routing, not CAD acceptance'))
 sys.exit(0 if result.wasSuccessful() else 1)
