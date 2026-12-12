import copy,json,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from mechascent.agent_sourcing import POLICY,decision,apply,pending
from mechascent.harness_protocol import validate_call, BY_NAME
from mechascent.source_reader import Reader
from mechascent.release import imports
imports()
from registry import CRITERIA

class AgentSourcingTests(unittest.TestCase):
    def setUp(self):
        self.pop=[dict(id='u1',item_id='bearing',kind='bearing',members=['inner','outer']),dict(id='u2',item_id='screw',kind='screw',members=['screw'])]
        self.sources={'page':dict(status='FETCHED',source_url='https://example.org/p',text='3mm (I.D.) x 6mm (O.D.). Single-Row, Double Shielded. Deep-Groove Ball Bearings.')}
        self.rows=[dict(unit='u1',outcome='MATCH',reason='Astra confirms the selected item and its specifications from the page.',evidence_ids=['page']),dict(unit='u2',outcome='UNVERIFIED',reason='Selected screw could not be verified.',evidence_ids=[])]
    def decide(self,rows=None):
        return decision(self.pop,rows if rows is not None else self.rows,self.sources,{'model':'gpt-6-astra','reasoning':'high'},{'a':'hash'},5)
    def test_semantics_belong_to_agent_without_sku_or_label_regex(self):
        r=self.decide();self.assertEqual(r['points'],2.5);self.assertEqual(r['sourcing_credit']['total_units'],2)
        self.assertEqual(r['decision_basis'],'EVALUATOR_AGENT')
    def test_each_unit_once_bearing_rings_count_once(self):
        for rows in [self.rows[:1],self.rows+[self.rows[0]],[self.rows[0],self.rows[0]]]:
            with self.assertRaises(ValueError):self.decide(rows)
    def test_match_and_mismatch_require_actual_source_receipt(self):
        for outcome in ['MATCH','MISMATCH']:
            rows=copy.deepcopy(self.rows);rows[0].update(outcome=outcome,evidence_ids=[])
            with self.assertRaises(ValueError):self.decide(rows)
    def test_unknown_source_and_empty_reason_rejected(self):
        for change in [dict(evidence_ids=['invented']),dict(reason=' ')]:
            rows=copy.deepcopy(self.rows);rows[0].update(change)
            with self.assertRaises(ValueError):self.decide(rows)
    def test_partial_credit_not_entire_batch_failure(self):
        rows=copy.deepcopy(self.rows);rows[1].update(outcome='MISMATCH',evidence_ids=['page'],reason='Different selected screw length.')
        self.assertEqual(self.decide(rows)['points'],2.5)
    def raw(self):
        rows=[]
        for k,v in CRITERIA.items():
            rows.append(dict(id=k,status='DECIDED',verdict='YES',points=v['weight'],evidence={'sentinel':k}))
        rows[[r['id'] for r in rows].index('SRC-01')].update(status='EVALUATOR_ERROR',verdict=None,points=None)
        return dict(status='EVALUATOR_ERROR',expected_obligations=['catalog'],checked_obligations=['catalog'],results=[dict(id='catalog',method='catalog',status='PENDING_AGENT',verdict=None,evidence={})],benchmark_report=dict(status='EVALUATOR_ERROR',score=None,feasible=None,criteria=rows,errors=[dict(criterion='SRC-01',reason='pending')]))
    def test_only_source_row_changes_arithmetic_exact(self):
        old=self.raw();new=apply(old,self.decide(),CRITERIA)
        self.assertEqual([r for r in old['benchmark_report']['criteria'] if r['id']!='SRC-01'],[r for r in new['benchmark_report']['criteria'] if r['id']!='SRC-01'])
        self.assertEqual(new['benchmark_report']['score'],96.55);self.assertFalse(new['benchmark_report']['feasible'])
        self.assertEqual(old['status'],'EVALUATOR_ERROR')
    def test_other_error_remains_error(self):
        raw=self.raw();raw['benchmark_report']['criteria'][0]['status']='EVALUATOR_ERROR'
        new=apply(raw,self.decide(),CRITERIA)
        self.assertEqual(new['status'],'EVALUATOR_ERROR');self.assertIsNone(new['benchmark_report']['score'])
        self.assertFalse(new['benchmark_report']['complete_coverage'])
    def test_coverage_recomputed_after_completed_source_policy_zero(self):
        raw=self.raw();raw['benchmark_report']['complete_coverage']=False
        raw['evaluator_errors']=['catalog']
        got=apply(raw,self.decide(),CRITERIA)
        self.assertTrue(got['complete_coverage']);self.assertTrue(got['benchmark_report']['complete_coverage'])
        self.assertEqual(got['evaluator_errors'],[])
        self.assertFalse(got['benchmark_report']['feasible'])
        self.assertFalse(raw['benchmark_report']['complete_coverage'])
    def test_source_cannot_hide_missing_duplicate_or_errored_obligations(self):
        for kind in ('missing','duplicate','order','undecided','error','capability','aggregate_error'):
            with self.subTest(kind=kind):
                raw=self.raw()
                if kind=='missing':raw['expected_obligations'].append('missing')
                elif kind=='duplicate':raw['results'].append(copy.deepcopy(raw['results'][0]))
                elif kind=='order':raw['checked_obligations']=['another']
                elif kind=='capability':raw['capability_errors']=[{'reason':'unsupported surface'}]
                elif kind=='aggregate_error':raw['evaluator_errors']=['catalog','other']
                else:
                    j=dict(id='other',status='DECIDED',verdict='YES')
                    if kind=='undecided':j.update(status='EVALUATOR_ERROR',verdict=None)
                    else:j['error']='implementation error'
                    raw['results'].append(j);raw['expected_obligations'].append('other');raw['checked_obligations'].append('other')
                got=apply(raw,self.decide(),CRITERIA)
                self.assertFalse(got['complete_coverage']);self.assertEqual(got['status'],'EVALUATOR_ERROR')
                self.assertIsNone(got['benchmark_report']['score'])
    def test_cannot_override_other_criterion(self):
        row=self.decide();row['id']='HC-05'
        with self.assertRaises(ValueError):apply(self.raw(),row,CRITERIA)
    def test_native_schema_no_legacy_fact_tool(self):
        self.assertNotIn('submit_catalog_facts',BY_NAME)
        self.assertEqual(validate_call('submit_sourcing_result',{'units':self.rows})['units'],self.rows)
        with self.assertRaises(ValueError):validate_call('submit_sourcing_result',{'units':self.rows,'score':100})
    def test_reader_caches_and_returns_text_without_product_judgment(self):
        calls=[]
        def fetch(url,deadline):
            calls.append(url);return dict(source_url=url,final_url=url,http_status=200,text='A page without SKU or structured dimensions')
        with tempfile.TemporaryDirectory() as t:
            r=Reader(Path(t),time.monotonic()+5,fetch)
            a=r.page('https://example.org/p',0,5);b=r.page('https://example.org/p',5,500)
            self.assertEqual(len(calls),1);self.assertEqual(a['source_id'],b['source_id']);self.assertEqual(a['text'],'A pag')
            self.assertNotIn('verdict',a)
    def test_reader_binding_fault_is_not_unverified(self):
        with tempfile.TemporaryDirectory() as t:
            r=Reader(t,time.monotonic()+5,lambda *a:dict(source_url='https://wrong.example',final_url='https://wrong.example',text='bad'))
            with self.assertRaises(RuntimeError):r.page('https://example.org/p',0,100)
    def test_empty_purchased_population_vacuously_sourced(self):
        r=decision([],[],{}, {},{},5)
        self.assertEqual(r['points'],5);self.assertEqual(r['verdict'],'YES')
    def test_source_receipt_tampering_is_integrity_error(self):
        with tempfile.TemporaryDirectory() as t:
            r=Reader(t,time.monotonic()+5,lambda u,d:dict(source_url=u,final_url=u,text='original'))
            a=r.page('https://example.org/p',0,50)
            (Path(t)/(a['source_id']+'.json')).write_text('{}')
            with self.assertRaises(RuntimeError):r.integrity()
    def test_pending_agent_is_expected_handoff_not_error(self):
        from mechascent.agent_sourcing import mark_pending
        raw=self.raw();before=copy.deepcopy(raw['benchmark_report']['criteria'])
        marked=mark_pending(raw)
        self.assertEqual(marked['status'],'AWAITING_AGENT')
        self.assertEqual([r for r in before if r['id']!='SRC-01'],[r for r in marked['benchmark_report']['criteria'] if r['id']!='SRC-01'])
        joined=apply(marked,self.decide(),CRITERIA)
        self.assertNotIn('pending_criteria',joined['benchmark_report'])
    def test_pending_does_not_mask_other_error(self):
        from mechascent.agent_sourcing import mark_pending
        raw=self.raw();raw['benchmark_report']['errors'].append(dict(criterion='HC-05',reason='genuine failure'))
        self.assertEqual(mark_pending(raw)['status'],'EVALUATOR_ERROR')
