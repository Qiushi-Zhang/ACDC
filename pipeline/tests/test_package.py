import copy
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from mechascent.config import ROOT, load, select, validate, read
from mechascent.files import write, digest
from mechascent.release import verify, imports
from mechascent.api import BudgetedAPI, SelectedEvidenceTransport, ceiling, cost
from mechascent.agent.providers import Adapter
from mechascent.experiment import Experiment, select_best

def config():
    c=load(ROOT/'config/experiment.example.json');c['evaluation_mode']='typed_programmatic'
    c['agent_harness']=read(ROOT/'config/typed-astra-low-129.json')['agent_harness'];return c

class ConfigTests(unittest.TestCase):
    def test_exact_release(self):
        self.assertEqual(verify()['source_sha256'],read(ROOT/'release.lock.json')['source_sha256'])
        self.assertEqual(verify()['release_id'],'contact-integration-149')
    def test_six_designs(self): self.assertEqual(config()['revisions']+1,6)
    def test_roles_select_independently(self):
        original=config(); c=select(original,'designer','gpt-6-astra','max')
        self.assertEqual(c['designer']['provider'],'openai')
        self.assertEqual(c['evaluator'],original['evaluator'])
        c=select(c,'evaluator','claude-fable-5-2','low')
        self.assertEqual(c['evaluator']['provider'],'anthropic')
        self.assertEqual(original['designer']['reasoning'],'medium')
    def test_invalid_effort_rejected(self):
        with self.assertRaises(ValueError):select(config(),'evaluator',reasoning='none')
    def test_unknown_model_rejected(self):
        with self.assertRaises(ValueError):select(config(),'designer',model='invented')
    def test_bool_count_rejected(self):
        c=config();c['revisions']=True
        with self.assertRaises(ValueError):validate(c)
    def test_release_switch_rejected(self):
        c=config();c['release_sha256']='0'*64
        with self.assertRaises(ValueError):validate(c)
    def test_duplicate_json_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'c.json';p.write_text('{"revisions":1,"revisions":5}')
            with self.assertRaises(ValueError):read(p)
    def test_actual_designer_payloads(self):
        for provider,model in [('openai','gpt-6-astra'),('claude','claude-fable-5-2')]:
            for effort in ['low','medium','high','xhigh','max']:
                path,b=Adapter(provider,model,'unused','system','task',[],effort).payload(4096)
                self.assertEqual(b['model'],model)
                self.assertEqual(b['reasoning' if provider=='openai' else 'output_config']['effort'],effort)
                self.assertNotIn('unused',json.dumps(b))

class TransportTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.calls=[]; self.mode='ok'
        def fake(provider,key,path,body,deadline,cancel,stream=True,tick=lambda:None):
            self.calls.append((provider,path,copy.deepcopy(body)))
            if path.endswith('input_tokens') or path.endswith('count_tokens'):
                if self.mode=='count_failure':raise TimeoutError()
                return {'input_tokens':100}
            if self.mode=='timeout':raise TimeoutError()
            model='wrong' if self.mode=='wrong_model' else body['model']
            if provider=='openai':
                return dict(model=model,reasoning=body['reasoning'],status='completed',usage={'input_tokens':100,'output_tokens':20},
                    output=[dict(type='message',content=[dict(type='output_text',text='{"candidate_id":"a"}')])])
            return dict(model=model,stop_reason='end_turn',usage={'input_tokens':100,'output_tokens':20},
                content=[dict(type='text',text='{"candidate_id":"a"}')])
        self.api=BudgetedAPI(self.root/'ledger.sqlite',{'openai':50,'anthropic':50},self.root/'calls',fake)
    def tearDown(self):self.temp.cleanup()
    def invoke(self,provider='openai',kind='choose_action',problem=None):
        c=config();spec=c['evaluator'] if provider=='openai' else c['designer']
        t=SelectedEvidenceTransport(spec,self.api,{provider:'private-test-placeholder'})
        return t.call(kind,spec['model'],problem or {'candidates':[{'id':'a'}]},'id',time.monotonic()+10,effort='medium')
    def test_high_reaches_native_request_and_frozen_decoder(self):
        x=self.invoke()['exchange'];imports()
        from catalog_transcript import decode
        self.assertEqual(x['request']['reasoning']['effort'],'high')
        self.assertEqual(x['receipt']['requested_effort'],'high')
        self.assertEqual(decode(x['request'],x['response'],x['receipt'])[2],{'candidate_id':'a'})
        self.assertEqual(len(self.calls),2)
        self.assertNotIn('private-test-placeholder',''.join(p.read_text() for p in self.root.rglob('*.json')))
    def test_anthropic_selected_medium_decoder(self):
        x=self.invoke('anthropic')['exchange'];imports()
        from catalog_transcript import decode
        self.assertEqual(x['request']['output_config']['effort'],'medium')
        self.assertEqual(decode(x['request'],x['response'],x['receipt'])[2]['candidate_id'],'a')
    def test_catalog_prompt_exact(self):
        x=self.invoke(kind='catalog_extract',problem={'request':{'sku':'test'}})['exchange'];imports()
        from catalog_transcript import decode
        from catalog_context_binding import PROMPT_SHA256
        import hashlib
        system,problem,_=decode(x['request'],x['response'],x['receipt'])
        self.assertEqual(hashlib.sha256(system.encode()).hexdigest(),PROMPT_SHA256)
    def test_design_information_uses_selected_high_and_bound_prompt(self):
        from mechascent.information import SYSTEM
        x=self.invoke(kind='design_information',problem={'gap':'finite retention'})['exchange'];imports()
        from catalog_transcript import decode
        system,problem,_=decode(x['request'],x['response'],x['receipt'])
        self.assertEqual(system,SYSTEM);self.assertEqual(problem,{'gap':'finite retention'})
        self.assertEqual(x['request']['reasoning']['effort'],'high')
    def test_timeout_keeps_uncertain_reserve(self):
        self.mode='timeout'
        with self.assertRaises(TimeoutError):self.invoke()
        snap=self.api.ledger.snapshot()
        self.assertGreater(snap['providers']['openai']['reserved_or_uncertain_usd'],0)
    def test_wrong_model_never_accepted(self):
        self.mode='wrong_model'
        with self.assertRaises(ValueError):self.invoke()
    def test_count_failure_no_inference(self):
        self.mode='count_failure'
        with self.assertRaises(TimeoutError):self.invoke()
        self.assertEqual(len(self.calls),1)
        self.assertFalse((self.root/'calls').exists())
    def test_caps_cannot_reset(self):
        with self.assertRaises(RuntimeError):
            BudgetedAPI(self.root/'ledger.sqlite',{'openai':51,'anthropic':50},self.root/'other')
    def test_shared_spend_before_dispatch(self):
        self.api.ledger.reserve('existing','openai','gpt-6-astra',50)
        imports()
        from supervisor.budget import SpendLimit
        with self.assertRaises(SpendLimit):self.invoke()
        self.assertEqual(len(self.calls),1)
    def test_unknown_retry_not_dispatched(self):
        self.mode='timeout'
        with self.assertRaises(TimeoutError):self.invoke()
        self.assertEqual(len(self.calls),2)
    def test_price_ceiling_covers_cache_and_region(self):
        for model in ['gpt-6-astra','claude-fable-5-2']:
            for n in [100,300000]:
                self.assertGreaterEqual(ceiling(model,n,4096),cost(model,{'input':n,'output':4096,'cache_write_input':n}))

class ExperimentTests(unittest.TestCase):
    def test_best_so_far_retains_regressions_and_ties(self):
        rows=[dict(design='D0',score=70,status='COMPLETE'),dict(design='D1',score=60,status='COMPLETE'),
              dict(design='D2',score=70,status='COMPLETE'),dict(design='D3',score=99,status='ERROR')]
        self.assertEqual(select_best(rows),'D0')
    def test_six_iteration_chain_and_no_external_seed(self):
        with tempfile.TemporaryDirectory() as d:
            e=Experiment(config(),{},Path(d)/'run',Path(d)/'spend.sqlite',{})
            seen=[]
            def stage(name,role,prior):
                stage,inp,_=e.inputs(name,role,prior=prior)
                seen.append((name,len(prior),json.loads((inp/'contract.json').read_text())['best_design']))
                if name=='D0':self.assertFalse((inp/'previous').exists())
                design=stage/'design';design.mkdir();(design/'new.txt').write_text(name)
                return design,{'status':'SUBMITTED'}
            def eval_fake(source,out,c,runtime,ledger,keys):
                score=[10,20,15,30,25,40][int(out.name[1:])]
                return dict(status='COMPLETE',score=score,feasible=False,criteria=[],coverage={},release=e.release,elapsed_seconds=1,paid_calls=0)
            with patch.object(e,'stage',side_effect=stage),patch('mechascent.experiment.evaluate_via_runtime',side_effect=eval_fake):e.run()
            self.assertEqual(len(seen),6);self.assertEqual(seen[3],('D3',3,'D1'))
            self.assertEqual(e.state['best_design'],'D5');self.assertEqual(e.state['status'],'COMPLETE')
    def test_evaluator_error_stops_without_score_fabrication(self):
        with tempfile.TemporaryDirectory() as d:
            e=Experiment(config(),{},Path(d)/'run',Path(d)/'spend.sqlite',{})
            r=dict(status='EVALUATOR_ERROR',score=None,feasible=None,elapsed_seconds=1)
            with patch.object(e,'stage',return_value=(Path(d),{'status':'SUBMITTED'})) as st,patch('mechascent.experiment.evaluate_via_runtime',return_value=r):e.run()
            self.assertEqual(st.call_count,1);self.assertIsNone(e.state['records'][0]['score'])
            self.assertEqual(e.state['status'],'STOPPED_EVALUATOR_EVALUATOR_ERROR')
    def test_duplicate_run_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(FileExistsError):Experiment(config(),{},d,Path(d)/'ledger.sqlite',{})
    def test_mid_evaluation_code_change_never_accepted(self):
        with tempfile.TemporaryDirectory() as d:
            c=config();c['revisions']=0
            e=Experiment(c,{},Path(d)/'run',Path(d)/'ledger.sqlite',{})
            r=dict(status='COMPLETE',score=90,feasible=True,elapsed_seconds=1)
            with patch.object(e,'stage',return_value=(Path(d),{'status':'SUBMITTED'})),patch('mechascent.experiment.evaluate_via_runtime',return_value=r),patch('mechascent.experiment.controller_hashes',side_effect=[e.controller_hashes,{'changed':'yes'}]):
                with self.assertRaises(RuntimeError):e.run()
            self.assertEqual(e.state['records'],[]);self.assertEqual(e.state['status'],'ERROR')

if __name__=='__main__':unittest.main()
