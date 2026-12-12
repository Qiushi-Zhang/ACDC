import copy
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from mechascent.config import ROOT, read, select
from mechascent.files import write, digest
from mechascent.release import imports, verify
from mechascent.experiment import Experiment
from mechascent.sequence import prepare, Sequence, validate_sequence
from mechascent.api import cost, ceiling
from mechascent.agent.providers import Adapter


def spec():
    s=read(ROOT/'config/sequence.fable-haiku.json')
    for e in s['experiments']:
        e['config']['evaluation_mode']='typed_programmatic'
        e['config']['agent_harness']=read(ROOT/'config/typed-astra-low-129.json')['agent_harness']
    return s


class SequenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.manifest=self.root/'sequence.json'; write(self.manifest,spec())
        self.ledger=self.root/'ledger.sqlite'; imports()
        from supervisor.budget import BudgetLedger
        self.budget=BudgetLedger(self.ledger,{'openai':50,'anthropic':50})
        self.out=self.root/'prospective'
        self.doctor=patch('mechascent.sequence.runtime.doctor',return_value=dict(release=verify(),runtime={}))
        self.doctor.start(); self.addCleanup(self.doctor.stop)
        # Real pinned runtime is checked separately; these tests exercise sequencing.
        self.pin=patch('mechascent.sequence.read',side_effect=self.read)
        self.pin.start(); self.addCleanup(self.pin.stop)

    @staticmethod
    def read(path):
        return {'files':{}} if Path(path)==ROOT/'runtime.lock.json' else read(path)

    def prepared(self):
        p=prepare(self.manifest,self.root/'runtime.json',self.out,self.ledger)
        return Sequence(self.out,p['plan_sha256'])

    def test_two_fresh_four_design_experiments_share_frozen_settings_and_ledger(self):
        sequence=self.prepared(); seen=[]
        def stage(e,name,role,prior):
            _,inp,_=e.inputs(name,role,prior=prior)
            seen.append((e.root.name,name,len(prior)))
            if name=='D0':self.assertFalse((inp/'previous').exists())
            else:
                self.assertEqual({p.name for p in (inp/'previous').iterdir()},{'D'+str(i) for i in range(int(name[1:]))})
            self.assertEqual(e.ledger,self.ledger)
            design=inp.parent/'design';design.mkdir();(design/'identity.txt').write_text(e.root.name+name)
            return design,{'status':'SUBMITTED'}
        def evaluate(source,out,c,r,l,k):
            return dict(status='COMPLETE',score=50+int(out.name[1:]),feasible=False,
                        criteria=[],coverage={},release=verify(),elapsed_seconds=1,paid_calls=0)
        with patch.object(Experiment,'stage',stage),patch('mechascent.experiment.evaluate_via_runtime',side_effect=evaluate):
            state=sequence.run({'anthropic':'test-only','openai':'test-only'})
        self.assertEqual(state['status'],'COMPLETE');self.assertEqual(len(seen),8)
        self.assertEqual(seen[4],('haiku_medium','D0',0))
        self.assertEqual([r['evaluated_designs'] for r in state['records']],[4,4])
        self.assertEqual([r['best_design'] for r in state['records']],['D3','D3'])

    def test_stopped_designer_retained_and_next_model_starts_without_retry(self):
        sequence=self.prepared()
        with patch.object(Experiment,'stage',return_value=(None,{'status':'BUDGET_EXCEEDED'})) as stage:
            state=sequence.run({'anthropic':'test','openai':'test'})
        self.assertEqual(stage.call_count,2)
        self.assertEqual(state['status'],'FINISHED_WITH_STOPPED_RUNS')
        self.assertEqual([r['evaluated_designs'] for r in state['records']],[0,0])

    def test_evaluator_error_stops_entire_sequence_without_zero_or_next_model(self):
        sequence=self.prepared()
        with patch.object(Experiment,'stage',return_value=(self.root,{'status':'SUBMITTED'})),patch(
            'mechascent.experiment.evaluate_via_runtime',return_value=dict(status='EVALUATOR_ERROR',score=None,feasible=None,elapsed_seconds=1)):
            state=sequence.run({'anthropic':'test','openai':'test'})
        self.assertEqual(state['status'],'STOPPED_EVALUATOR_OR_INFRASTRUCTURE')
        self.assertFalse((self.out/'runs/haiku_medium').exists())
        result=read(self.out/'runs/fable_medium/status.json')
        self.assertIsNone(result['records'][0]['score'])

    def test_prepared_code_change_prevents_first_dispatch(self):
        sequence=self.prepared()
        with patch('mechascent.sequence.controller_hashes',return_value={'changed':'yes'}),patch.object(Experiment,'run') as run:
            with self.assertRaisesRegex(RuntimeError,'changed'):
                sequence.run({'anthropic':'test','openai':'test'})
        run.assert_not_called();self.assertEqual(read(self.out/'status.json')['status'],'ERROR')

    def test_plan_tampering_and_duplicate_execution_rejected(self):
        sequence=self.prepared(); plan=read(self.out/'plan.json')
        plan['sequence']['experiments'][1]['config']['revisions']=4;write(self.out/'plan.json',plan)
        with self.assertRaisesRegex(ValueError,'identity mismatch'):Sequence(self.out,sequence.expected)
        write(self.out/'plan.json',sequence.plan)
        with patch.object(Experiment,'stage',return_value=(None,{'status':'BUDGET_EXCEEDED'})):
            sequence.run({'anthropic':'test','openai':'test'})
            with self.assertRaises(FileExistsError):sequence.run({'anthropic':'test','openai':'test'})
        with self.assertRaisesRegex(RuntimeError,'already started'):Sequence(self.out,sequence.expected)

    def test_caps_and_rules_cannot_differ_between_models(self):
        for field,value in [('revisions',2),('provider_caps_usd',{'openai':51,'anthropic':50})]:
            s=spec();s['experiments'][1]['config'][field]=value
            with self.assertRaisesRegex(ValueError,'share'):validate_sequence(s)
        s=spec();s['experiments'][1]['config']['evaluator']['reasoning']='medium'
        with self.assertRaisesRegex(ValueError,'share'):validate_sequence(s)

    def test_shared_existing_reservations_are_preserved(self):
        self.budget.reserve('prior-uncertain','openai','gpt-6-astra',9)
        self.budget.mark_uncertain('prior-uncertain')
        sequence=self.prepared()
        self.assertEqual(sequence.plan['initial_budget'],self.budget.snapshot())
        self.assertEqual(float(sequence.plan['initial_budget']['providers']['openai']['reserved_or_uncertain_usd']),9)
        with self.assertRaises(FileExistsError):prepare(self.manifest,self.root/'runtime.json',self.out,self.ledger)

    def test_invalid_names_and_protocol_cannot_escape_or_seed_runs(self):
        for name in ['../prior','/tmp/run','fable_medium']:
            s=spec();s['experiments'][1]['id']=name
            with self.assertRaises(ValueError):validate_sequence(s)
        s=spec();s['fresh_start_per_experiment']=False
        with self.assertRaises(ValueError):validate_sequence(s)

    def test_designer_transport_error_stops_without_substituting_next_model(self):
        sequence=self.prepared()
        with patch.object(Experiment,'stage',return_value=(None,{'status':'ERROR'})) as stage:
            state=sequence.run({'anthropic':'test','openai':'test'})
        self.assertEqual(stage.call_count,1)
        self.assertEqual(state['status'],'STOPPED_EVALUATOR_OR_INFRASTRUCTURE')
        self.assertFalse((self.out/'runs/haiku_medium').exists())


class HaikuTests(unittest.TestCase):
    def test_native_medium_and_all_registered_efforts(self):
        c=spec()['experiments'][0]['config']
        for effort in ['low','medium','high','xhigh','max']:
            chosen=select(c,'designer','claude-haiku-5-5',effort)
            _,body=Adapter('claude',chosen['designer']['model'],'test','system','task',[],effort).payload(32768)
            self.assertEqual(body['thinking'],{'type':'adaptive'})
            self.assertEqual(body['output_config'],{'effort':effort})
            self.assertEqual(body['model'],'claude-haiku-5-5')

    def test_prices_at_both_sides_of_100k_boundary_include_all_cache_tokens(self):
        model='claude-haiku-5-5'
        for tokens,factor in [(100000,1),(100001,5)]:
            usage=dict(input=tokens,output=1000,cached_input=20000,cache_write_input=10000)
            expected=(Decimal(tokens-30000)*Decimal('.10')+Decimal(20000)*Decimal('.01')+
                      Decimal(10000)*Decimal('.20')+Decimal(1000)*Decimal('.50'))*factor/1000000
            self.assertEqual(cost(model,usage),expected)
            self.assertGreater(ceiling(model,tokens,1000),expected)

    def test_designer_usage_summary_matches_durable_ledger_price(self):
        from mechascent.agent.designer import Usage
        c=spec()['experiments'][1]['config']['designer']
        usage=Usage('claude',c)
        rows=[dict(input=100000,output=1000,cached_input=20000,cache_write_input=10000),
              dict(input=100001,output=2000,cached_input=20000,cache_write_input=10000)]
        for row in rows:usage.add(row)
        self.assertAlmostEqual(usage.data['estimated_usd'],float(sum(cost(c['model'],r) for r in rows)))


if __name__=='__main__':unittest.main()
