import copy,json,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from mechascent.config import ROOT,read
from mechascent.files import write,tree
from mechascent.experiment import Experiment
from mechascent.final_handoff import bind_terminal,verify_terminal,bind_sequence,verify_sequence
from test_package import config

class FakeSandbox:
    def __init__(self,stage,*a,**kw):self.stage=stage
    def start(self):(self.stage/'workspace').mkdir(parents=True,exist_ok=True)
    def call(self,*a,**kw):return {}
    def close(self):pass

class FinalHandoffTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
    def experiment(self):return Experiment(config(),{},self.root/'new',self.root/'ledger',{'anthropic':'test','openai':'test'})
    def test_invalid_final_is_frozen_once_and_nonfinal_still_checks(self):
        e=self.experiment();stage=self.root/'design';source=stage/'workspace/submission';source.mkdir(parents=True);(source/'bad.json').write_text('{broken')
        sb=FakeSandbox(stage);before=tree(source)
        with self.assertRaisesRegex(ValueError,'Missing required files'):e.snapshot(stage,'D0','design',['assembly.step'],sb,time.monotonic()+30,False)
        with patch('mechascent.experiment.subprocess.run',side_effect=AssertionError('Final snapshot must not loop admission')):
            target=e.snapshot(stage,'D0','design',['assembly.step'],sb,time.monotonic()+30,True)
        self.assertEqual(tree(target),before);self.assertEqual(tree(source),before)
        manifest=read(target.parent/(target.name+'.json'));self.assertFalse(manifest['engineering_acceptance']);self.assertEqual(manifest['admission_status'],'PENDING_EVALUATOR')
    def test_unsafe_snapshot_and_runtime_error_not_design_zero(self):
        e=self.experiment();stage=self.root/'design';src=stage/'workspace/submission';src.mkdir(parents=True);(src/'link').symlink_to('/tmp')
        with self.assertRaisesRegex(ValueError,'Symlinks'):e.snapshot(stage,'D0','design',[],FakeSandbox(stage),time.monotonic()+30,True)
        (src/'link').unlink()
        with patch('mechascent.experiment.copy_tree',side_effect=RuntimeError('IO failure')):
            with self.assertRaisesRegex(RuntimeError,'IO failure'):e.snapshot(stage,'D0','design',[],FakeSandbox(stage),time.monotonic()+30,True)
    def test_explicit_and_ordinary_final_end_after_one_response(self):
        for explicit in (True,False):
            with self.subTest(explicit=explicit),tempfile.TemporaryDirectory() as tmp:
                e=Experiment(config(),{},Path(tmp)/'run',Path(tmp)/'ledger',{'anthropic':'test','openai':'test'})
                class Adapter:
                    def __init__(self,*a):self.history=[];self.last_compaction=None
                    def count(self,*a):return 10,'fake'
                    def payload(self,*a):return '/test',{}
                    def accept(self,*a):pass
                    def results(self,*a):pass
                calls=[]
                def request(*a,**kw):
                    calls.append(1);self.assertEqual(len(calls),1,'Final hand-in triggered extra paid response')
                    return dict(metadata={'model':e.cfg['designer']['model']},usage={'input':10,'output':2},native={},stop='tool_use' if explicit else 'end_turn',calls=[{'id':'end','name':'submit','arguments':'{"summary":"final","final":true}'}] if explicit else [])
                with patch('mechascent.agent.designer.EfficientAdapter',Adapter),patch('mechascent.agent.designer.Sandbox',FakeSandbox),patch('mechascent.agent.designer.Research'),patch.object(e.api,'request',side_effect=request):
                    source,st=e.stage('D0','design',prior=[])
                self.assertEqual(st['status'],'SUBMITTED',st);self.assertEqual(st['calls'],1);self.assertEqual(tree(source),{})
                self.assertFalse(any(x['kind']=='format_feedback' for x in e.state['events']))
    def test_stage_final_io_exception_stops_without_format_retry(self):
        e=self.experiment()
        class Adapter:
            def __init__(self,*a):self.history=[];self.last_compaction=None
            def count(self,*a):return 10,'fake'
            def payload(self,*a):return '/test',{}
            def accept(self,*a):pass
        r=dict(metadata={'model':e.cfg['designer']['model']},usage={'input':10,'output':2},native={},stop='end_turn',calls=[])
        with patch('mechascent.agent.designer.EfficientAdapter',Adapter),patch('mechascent.agent.designer.Sandbox',FakeSandbox),patch('mechascent.agent.designer.Research'),patch.object(e.api,'request',return_value=r) as api,patch.object(e,'snapshot',side_effect=ValueError('unsafe artifact')):
            source,st=e.stage('D0','design',prior=[])
        self.assertEqual(st['status'],'ERROR');self.assertIsNone(source);self.assertEqual(api.call_count,1)
        self.assertFalse(any(x['kind']=='format_feedback' for x in e.state['events']))

    def old_run(self):
        old=self.root/'old';cfg=config();cfg['revisions']=8
        stage={'status':'BUDGET_EXCEEDED','model':cfg['designer']['model'],'reasoning':cfg['designer']['reasoning'],'calls':1}
        write(old/'experiment.json',cfg);write(old/'status.json',dict(status='STOPPED_DESIGNER_BUDGET_EXCEEDED',current_stage='D0',records=[],stages={'D0':stage}));write(old/'freeze.json',dict(release={'old':True}))
        p=old/'private/D0';write(p/'workspace/submission/bad.json',{'original':True});write(p/'response-0001.json',dict(calls=[],stop='end_turn',metadata={'model':cfg['designer']['model']}));(old/'events.jsonl').write_text(json.dumps(dict(kind='format_feedback',stage='D0',message='Required field absent'))+'\n');return old,cfg
    def test_binding_prevents_mutation_and_budget_or_model_change(self):
        old,cfg=self.old_run();seed=bind_terminal(old,cfg);self.assertEqual(verify_terminal(seed),old/'private/D0/workspace/submission')
        for key,val in [('reasoning','high'),('seconds',1)]:
            changed=copy.deepcopy(cfg);changed['designer'][key]=val
            with self.assertRaisesRegex(ValueError,'cannot change'):bind_terminal(old,changed)
        (old/'private/D0/workspace/submission/new.txt').write_text('change')
        with self.assertRaisesRegex(ValueError,'submission changed'):verify_terminal(seed)
    def test_two_run_continuation_never_repeats_either_D0(self):
        import shutil
        from mechascent.sequence import prepare,Sequence
        from mechascent.release import verify,imports
        imports()
        from supervisor.budget import BudgetLedger
        old,cfg=self.old_run();previous=self.root/'sequence'
        spec=read(ROOT/'config/debug-sequence-052.json')
        for entry in spec['experiments']:
            shutil.copytree(old,previous/'runs'/entry['id'])
            entry['config']=copy.deepcopy(cfg)
        write(previous/'plan.json',{'sequence':spec});write(previous/'status.json',{'status':'FINISHED_WITH_STOPPED_RUNS'})
        ledger=self.root/'ledger';BudgetLedger(ledger,{'anthropic':50,'openai':50})
        manifest=self.root/'spec.json';write(manifest,spec)
        def rd(p):return {'files':{}} if Path(p)==ROOT/'runtime.lock.json' else read(p)
        calls=[];evaluated=[]
        def stage(e,name,role,prior):
            calls.append((e.root.name,name));folder,_,_=e.inputs(name,role,prior=prior);p=folder/'design';write(p/'a.json',{'design':name});return p,{'status':'SUBMITTED'}
        def evaluate(source,out,*args):
            from mechascent.submission_policy import apply
            evaluated.append((out.parent.parent.name,out.name))
            return apply(dict(status='REJECTED_INPUT',criteria=[],coverage={},release={},elapsed_seconds=0,paid_calls=0),dict(status='REJECTED_INPUT',issues=['Invalid final']))
        with patch('mechascent.sequence.runtime.doctor',return_value={'release':verify(),'runtime':{}}),patch('mechascent.sequence.read',side_effect=rd):
            plan=prepare(manifest,self.root/'runtime',self.root/'continued',ledger,terminal_handoffs=previous)
            seq=Sequence(self.root/'continued',plan['plan_sha256'])
            with patch.object(Experiment,'stage',stage),patch('mechascent.experiment.evaluate_via_runtime',side_effect=evaluate):result=seq.run({'anthropic':'test','openai':'test'})
        self.assertEqual(result['status'],'COMPLETE');self.assertEqual(len(calls),16);self.assertEqual(len(evaluated),18)
        self.assertTrue(all(label!='D0' for _,label in calls));self.assertEqual([x[1] for x in evaluated].count('D0'),2)
        self.assertEqual([r['evaluated_designs'] for r in result['records']],[9,9])

    def test_nonfinal_budget_stop_is_not_recoverable(self):
        old,cfg=self.old_run();p=old/'private/D0/response-0001.json';v=read(p);v['calls']=[{'name':'shell'}];write(p,v)
        with self.assertRaisesRegex(ValueError,'not a final answer'):bind_terminal(old,cfg)
    def test_continuation_evaluates_original_D0_then_exact_remaining_eight(self):
        old,cfg=self.old_run();seed=bind_terminal(old,cfg);e=Experiment(cfg,{},self.root/'continued',self.root/'ledger',{});stages=[];evaluations=[]
        def stage(name,role,prior):
            stages.append(name);folder,inp,_=e.inputs(name,role,prior=prior);p=folder/'design';write(p/'bad.json',{'name':name});return p,{'status':'SUBMITTED'}
        def evaluate(source,output,*a):
            from mechascent.submission_policy import apply
            evaluations.append(output.name)
            if output.name=='D0':self.assertEqual(tree(source),seed['files'])
            r=apply(dict(status='REJECTED_INPUT',criteria=[],coverage={},release={},elapsed_seconds=0,paid_calls=0),dict(status='REJECTED_INPUT',issues=['Required field absent']))
            write(output/'result.json',r);return r
        with patch.object(e,'stage',side_effect=stage),patch('mechascent.experiment.evaluate_via_runtime',side_effect=evaluate):e.run(seed)
        self.assertEqual(e.state['status'],'COMPLETE');self.assertEqual(stages,['D'+str(i) for i in range(1,9)]);self.assertEqual(evaluations,['D'+str(i) for i in range(9)])
        self.assertTrue(e.state['stages']['D0']['reused_prior_submission']);self.assertEqual(tree(seed['source']),seed['files'])

if __name__=='__main__':unittest.main()
