import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mechascent.config import ROOT,read
from mechascent.continuation import bind_experiment,verify_seed
from mechascent.experiment import Experiment
from mechascent.files import tree,write
from mechascent.release import imports,verify
from test_submission_policy import rejected


class DesignContinuationTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  self.root=Path(self.temp.name);self.old=self.root/'old'
  self.config=read(ROOT/'config/agent-led-048.json');self.config['revisions']=3;self.config['evaluation_mode']='typed_programmatic'
  write(self.old/'experiment.json',dict(self.config,release_sha256='old'))
  write(self.old/'freeze.json',{'release':'old'})
  stages={};records=[]
  for i in range(2):
   label='D'+str(i);source=self.old/'submissions'/label/'original';source.mkdir(parents=True)
   (source/'design.txt').write_text('exact '+label)
   report=rejected() if i==0 else dict(status='EVALUATOR_ERROR',score=None,feasible=None,criteria=[],coverage={},release={'old':True},elapsed_seconds=1,paid_calls=0)
   report['input_hashes']=tree(source);path=self.old/'evaluations'/label/'result.json';write(path,report)
   stages[label]=dict(status='SUBMITTED',model=self.config['designer']['model'],reasoning=self.config['designer']['reasoning'])
   records.append(dict(design=label,status=report['status'],score=report['score'],submission=str(source),report=str(path)))
  write(self.old/'status.json',dict(status='STOPPED_EVALUATOR_EVALUATOR_ERROR',stages=stages,records=records))
  self.seed=bind_experiment(self.old,self.config)

 def test_D1_replays_once_then_D2_D3_receive_exact_feedback(self):
  imports();from supervisor.budget import BudgetLedger
  ledger=self.root/'ledger.sqlite';BudgetLedger(ledger,{'openai':50,'anthropic':50})
  e=Experiment(self.config,{},self.root/'new',ledger,{})
  calls=[];evaluations=[]
  def stage(name,role,prior):
   calls.append((name,[v[0] for v in prior]))
   _,inp,_=e.inputs(name,role,prior=prior)
   self.assertEqual(read(inp/'previous/D0/evaluation.json')['submission_rejection'],read(self.seed['prior_rejections'][0]['report'])['submission_rejection'])
   self.assertEqual(read(inp/'previous/D1/evaluation.json')['score'],55)
   source=self.root/name;source.mkdir();(source/'design.txt').write_text(name)
   return source,dict(status='SUBMITTED')
  def evaluate(source,out,*args):
   evaluations.append(out.name)
   if out.name=='D1':self.assertEqual(tree(source),self.seed['files'])
   return dict(status='COMPLETE',score=55,feasible=False,criteria=[],coverage={},release=verify(),elapsed_seconds=1,paid_calls=0)
  before=tree(self.old)
  with patch.object(e,'stage',side_effect=stage),patch('mechascent.experiment.evaluate_via_runtime',side_effect=evaluate):e.run(self.seed)
  self.assertEqual(evaluations,['D1','D2','D3']);self.assertEqual(calls,[('D2',['D0','D1']),('D3',['D0','D1','D2'])])
  self.assertEqual(e.state['status'],'COMPLETE');self.assertEqual(len(e.state['records']),4)
  self.assertTrue(e.state['records'][0]['carried_prior_admission_zero']);self.assertEqual(tree(self.old),before)

 def test_authorized_call_increase_runs_full_continuation_and_keeps_history(self):
  self.config['agent_harness']['max_agent_calls']+=1
  self.seed=bind_experiment(self.old,self.config,allow_evaluator_call_limit_increase=True)
  self.test_D1_replays_once_then_D2_D3_receive_exact_feedback()

 def test_authorized_call_increase_still_stops_on_error(self):
  self.config['agent_harness']['max_agent_calls']+=1
  self.seed=bind_experiment(self.old,self.config,allow_evaluator_call_limit_increase=True)
  self.test_evaluator_error_stops_without_new_designer()

 def test_evaluator_error_stops_without_new_designer(self):
  imports();from supervisor.budget import BudgetLedger
  ledger=self.root/'ledger.sqlite';BudgetLedger(ledger,{'openai':50,'anthropic':50})
  e=Experiment(self.config,{},self.root/'new',ledger,{})
  result=dict(status='EVALUATOR_ERROR',score=None,feasible=None,elapsed_seconds=1)
  with patch.object(e,'stage') as stage,patch('mechascent.experiment.evaluate_via_runtime',return_value=result):e.run(self.seed)
  stage.assert_not_called();self.assertEqual(e.state['status'],'STOPPED_EVALUATOR_EVALUATOR_ERROR')

 def test_changed_model_effort_count_or_cap_rejected(self):
  for key in ('effort','count','cap'):
   c=copy.deepcopy(self.config)
   if key=='effort':c['designer']['reasoning']='low'
   elif key=='count':c['revisions']=4
   else:c['provider_caps_usd']['openai']=51
   with self.assertRaisesRegex(ValueError,'revision'):bind_experiment(self.old,c)

 def test_explicit_call_limit_increase_preserves_seed_and_other_guards(self):
  c=copy.deepcopy(self.config);before=c['agent_harness']['max_agent_calls'];c['agent_harness']['max_agent_calls']=before+1
  with self.assertRaisesRegex(ValueError,'revision'):bind_experiment(self.old,c)
  seed=bind_experiment(self.old,c,allow_evaluator_call_limit_increase=True)
  self.assertEqual(seed['files'],self.seed['files']);self.assertEqual(seed['start_index'],1)
  self.assertEqual(seed['authorized_resource_change']['after'],before+1)
  self.assertEqual(c['agent_harness']['max_agent_calls'],before+1)
  for field in ('max_tool_calls','max_research_calls'):
   altered=copy.deepcopy(c);altered['agent_harness'][field]+=1
   with self.assertRaisesRegex(ValueError,'revision'):bind_experiment(self.old,altered,allow_evaluator_call_limit_increase=True)
  c['provider_caps_usd']['openai']=51
  with self.assertRaisesRegex(ValueError,'revision'):bind_experiment(self.old,c,allow_evaluator_call_limit_increase=True)

 def test_call_limit_increase_rejects_decrease_unchanged_or_overflow(self):
  for value in (1,self.config['agent_harness']['max_agent_calls'],65,True):
   c=copy.deepcopy(self.config);c['agent_harness']['max_agent_calls']=value
   with self.assertRaisesRegex(ValueError,'strictly increase'):bind_experiment(self.old,c,allow_evaluator_call_limit_increase=True)

 def test_changed_original_or_report_rejected(self):
  path=Path(self.seed['source'])/'design.txt';path.write_text('changed')
  with self.assertRaisesRegex(ValueError,'submission changed'):verify_seed(self.seed)
  with self.assertRaisesRegex(ValueError,'binding changed'):bind_experiment(self.old,self.config)

 def test_cannot_carry_measured_score_or_skip_a_design(self):
  path=self.old/'status.json';state=read(path);state['records'][0]['design']='D3';write(path,state)
  with self.assertRaisesRegex(ValueError,'Noncontiguous'):bind_experiment(self.old,self.config)
  state['records'][0]['design']='D0';state['records'][0].update(status='COMPLETE',score=12)
  report_path=Path(state['records'][0]['report']);report=read(report_path);report.update(status='COMPLETE',score=12)
  write(path,state);write(report_path,report)
  with self.assertRaisesRegex(ValueError,'Earlier measured'):bind_experiment(self.old,self.config)

 def test_stale_evidence_or_forged_index_rejected(self):
  seed=copy.deepcopy(self.seed);seed['start_index']=2
  imports();from supervisor.budget import BudgetLedger
  ledger=self.root/'ledger.sqlite';BudgetLedger(ledger,{'openai':50,'anthropic':50})
  e=Experiment(self.config,{},self.root/'new',ledger,{})
  with self.assertRaisesRegex(ValueError,'does not replay'):e.run(seed)
  write(self.old/'freeze.json',{'changed':True})
  with self.assertRaisesRegex(ValueError,'evidence changed'):verify_seed(self.seed)

if __name__=='__main__':unittest.main()
