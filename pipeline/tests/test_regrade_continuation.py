import copy,unittest
from pathlib import Path
from unittest.mock import patch
import test_design_continuation as fixtures
from mechascent.files import write,tree
from mechascent.config import read
from mechascent.continuation import bind_experiment,verify_seed
from mechascent.experiment import Experiment
from mechascent.release import imports,verify

class RegradeTests(unittest.TestCase):
 def setUp(self):
  fixtures.DesignContinuationTests.setUp(self)
  state=read(self.old/'status.json');p=Path(state['records'][0]['report']);r=read(p)
  r.update(status='COMPLETE',score=44,feasible=False);write(p,r)
  state['records'][0].update(status='COMPLETE',score=44);write(self.old/'status.json',state)
  self.seed=bind_experiment(self.old,self.config,regrade_all_submitted=True)
 def experiment(self):
  imports();from supervisor.budget import BudgetLedger
  ledger=self.root/'ledger.sqlite';BudgetLedger(ledger,{'openai':50,'anthropic':50})
  return Experiment(self.config,{},self.root/'new',ledger,{})
 def test_all_saved_regraded_no_designer_repeat_feedback_new(self):
  e=self.experiment();calls=[];evaluations=[];before=tree(self.old)
  def stage(name,role,prior):
   calls.append(name);self.assertEqual([r[2]['score'] for r in prior],[60]*int(name[1:]))
   _,inp,_=e.inputs(name,role,prior=prior)
   self.assertEqual(read(inp/'previous/D0/evaluation.json')['score'],60)
   source=self.root/name;source.mkdir();(source/'design.txt').write_text(name)
   return source,{'status':'SUBMITTED'}
  def evaluate(source,out,*args):
   evaluations.append(out.name)
   if out.name in ('D0','D1'):
    self.assertEqual(tree(source),self.seed['submitted_designs'][int(out.name[1:])]['files'])
   return dict(status='COMPLETE',score=60,feasible=False,criteria=[],coverage={},release=verify(),elapsed_seconds=1,paid_calls=0)
  with patch.object(e,'stage',side_effect=stage),patch('mechascent.experiment.evaluate_via_runtime',side_effect=evaluate):e.run(self.seed)
  self.assertEqual(calls,['D2','D3']);self.assertEqual(evaluations,['D0','D1','D2','D3'])
  self.assertEqual(e.state['status'],'COMPLETE');self.assertEqual(tree(self.old),before)
 def test_stops_on_regrade_error_no_designer(self):
  e=self.experiment()
  with patch.object(e,'stage') as stage,patch('mechascent.experiment.evaluate_via_runtime',return_value=dict(status='EVALUATOR_ERROR',score=None,feasible=None,elapsed_seconds=1)):e.run(self.seed)
  stage.assert_not_called();self.assertEqual(e.state['status'],'STOPPED_EVALUATOR_EVALUATOR_ERROR')
 def test_forged_skipped_history_rejected(self):
  e=self.experiment();seed=copy.deepcopy(self.seed);seed['submitted_designs']=seed['submitted_designs'][1:]
  with self.assertRaisesRegex(ValueError,'does not replay'):e.run(seed)
 def test_opt_in_and_original_config_still_required(self):
  with self.assertRaisesRegex(ValueError,'Earlier measured'):bind_experiment(self.old,self.config)
  c=copy.deepcopy(self.config);c['designer']['reasoning']='low'
  with self.assertRaises(ValueError):bind_experiment(self.old,c,regrade_all_submitted=True)
 def test_all_original_files_and_reports_bound(self):
  p=Path(self.seed['submitted_designs'][0]['source'])/'design.txt';p.write_text('mutated')
  with self.assertRaisesRegex(ValueError,'submission changed'):verify_seed(self.seed)
