import copy,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from mechascent.config import ROOT,read
from mechascent.files import write,tree
from mechascent.release import verify,imports
from mechascent.continuation import bind,verify_seed
from mechascent.sequence import prepare,Sequence
from mechascent.experiment import Experiment

class ContinuationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.old=self.root/'old'
        self.spec=__import__('test_sequence').spec();first=self.spec['experiments'][0]
        source=self.old/'runs/fable_medium/submissions/D0/original';source.mkdir(parents=True)
        (source/'design.txt').write_text('exact original design')
        report=self.old/'runs/fable_medium/evaluations/D0/result.json'
        write(report,dict(status='EVALUATOR_ERROR',score=None,input_hashes=tree(source),release={'source_sha256':'old'}))
        write(self.old/'plan.json',dict(sequence=self.spec))
        write(self.old/'status.json',dict(status='STOPPED_EVALUATOR_OR_INFRASTRUCTURE'))
        write(self.old/'runs/fable_medium/status.json',dict(stages={'D0':dict(status='SUBMITTED',model=first['config']['designer']['model'])},records=[dict(design='D0',status='EVALUATOR_ERROR',submission=str(source),report=str(report))]))
        self.source=source;self.seed=bind(self.old,first)
    def test_exact_source_and_failed_evidence_bound(self):
        self.assertEqual(verify_seed(self.seed),self.source)
        (self.source/'design.txt').write_text('changed')
        with self.assertRaisesRegex(ValueError,'submission changed'):verify_seed(self.seed)
    def test_old_report_change_rejected(self):
        write(self.old/'status.json',{'status':'COMPLETE'})
        with self.assertRaisesRegex(ValueError,'evidence changed'):verify_seed(self.seed)
    def test_model_effort_budget_changes_rejected(self):
        first=copy.deepcopy(self.spec['experiments'][0]);first['config']['designer']['reasoning']='high'
        with self.assertRaisesRegex(ValueError,'Only the declared evaluator'):bind(self.old,first)
    def test_only_unscored_terminal_D0_is_eligible(self):
        p=self.old/'runs/fable_medium/status.json';v=read(p);v['records'][0]['status']='COMPLETE';write(p,v)
        with self.assertRaisesRegex(ValueError,'sole submitted'):bind(self.old,self.spec['experiments'][0])
    def test_D0_re_evaluated_then_D1_D3_and_second_model_fresh(self):
        imports();from supervisor.budget import BudgetLedger
        ledger=self.root/'ledger.sqlite';BudgetLedger(ledger,{'openai':50,'anthropic':50})
        manifest=self.root/'manifest.json';write(manifest,self.spec)
        def rd(p):return {'files':{}} if Path(p)==ROOT/'runtime.lock.json' else read(p)
        with patch('mechascent.sequence.runtime.doctor',return_value=dict(release=verify(),runtime={})),patch('mechascent.sequence.read',side_effect=rd):
            planned=prepare(manifest,self.root/'runtime.json',self.root/'new',ledger,self.old)
            seq=Sequence(self.root/'new',planned['plan_sha256']);stages=[];evaluations=[]
            def stage(e,name,role,prior):
                stages.append((e.root.name,name,len(prior)))
                _,inp,_=e.inputs(name,role,prior=prior)
                if name=='D0':self.assertFalse((inp/'previous').exists())
                source=inp.parent/'design';source.mkdir();(source/'design.txt').write_text(name)
                return source,dict(status='SUBMITTED')
            def evaluate(source,out,*args):
                evaluations.append((out.parent.parent.name,out.name))
                if len(evaluations)==1:self.assertEqual(tree(source),self.seed['files'])
                return dict(status='COMPLETE',score=50,feasible=False,criteria=[],coverage={},release=verify(),elapsed_seconds=1,paid_calls=0)
            with patch.object(Experiment,'stage',stage),patch('mechascent.experiment.evaluate_via_runtime',side_effect=evaluate):
                result=seq.run({'anthropic':'test','openai':'test'})
        self.assertEqual(result['status'],'COMPLETE')
        self.assertEqual(stages[0],('fable_medium','D1',1));self.assertEqual(len(stages),7)
        self.assertEqual(stages[3],('haiku_medium','D0',0));self.assertEqual(len(evaluations),8)
        self.assertEqual(tree(self.source),self.seed['files'])
        self.assertEqual(read(self.old/'status.json')['status'],'STOPPED_EVALUATOR_OR_INFRASTRUCTURE')

if __name__=='__main__':unittest.main()
