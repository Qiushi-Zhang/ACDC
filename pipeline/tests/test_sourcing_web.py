import copy,json,tempfile,threading,time,unittest
from pathlib import Path
from decimal import Decimal
from mechascent.sourcing_web import enable,reader
from mechascent.agent_sourcing import decision
from mechascent.api import BudgetedAPI,cost

class WebTests(unittest.TestCase):
    def test_native_broad_access_and_existing_function_preserved(self):
        body=enable({'tools':[{'type':'function','name':'submit_sourcing_result'}]})
        self.assertEqual(body['tools'][0]['name'],'submit_sourcing_result')
        self.assertEqual(body['tools'][1],{'type':'web_search','external_web_access':True})
        self.assertEqual(body['max_tool_calls'],8)

    def test_evidence_requires_native_tool_provenance_and_is_immutable(self):
        with tempfile.TemporaryDirectory() as d:
            r=reader(Path(d),time.monotonic()+5)
            url='https://example.com/product'
            # Model text alone is not a provider tool receipt.
            self.assertEqual(r.accept({'native':[{'type':'message','content':[{'text':url}]}]}),[])
            response={'id':'test','native':[{'type':'web_search_call','status':'completed','action':{'type':'open_page','url':url}}]}
            self.assertEqual(r.accept(response),[url]);r.integrity()
            row=decision([{'id':'u','item_id':'i','members':['part']}],
                [{'unit':'u','outcome':'MATCH','reason':'agent interpretation','evidence_ids':[url]}],r.records,{}, {},5)
            self.assertEqual(row['points'],5)
            with self.assertRaises(ValueError):
                decision([{'id':'u','item_id':'i','members':['part']}],[{'unit':'u','outcome':'MATCH','reason':'x','evidence_ids':['https://invented.example/']}],r.records,{}, {},5)
            next(Path(d).glob('web_*.json')).write_text('{}')
            with self.assertRaises(RuntimeError):r.integrity()

    def test_incomplete_web_action_cannot_create_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            r=reader(Path(d),time.monotonic()+5)
            self.assertEqual(r.accept({'native':[{'type':'web_search_call','status':'failed','action':{'type':'open_page','url':'https://example.com'}}]}),[])

    def test_search_cost_reserved_and_settled_without_changing_plain_requests(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);usage={'input':200,'output':20,'cached_input':0}
            def fake(provider,key,path,body,deadline,cancel,stream=True,tick=lambda:None):
                if path.endswith('input_tokens'):return {'input_tokens':100}
                return {'metadata':{'model':'gpt-6-astra','reasoning':{'effort':'high'}},'usage':usage,
                    'native':[{'type':'web_search_call','status':'completed','action':{'type':x}} for x in ['search','open_page','find_in_page']]}
            api=BudgetedAPI(root/'ledger.sqlite',{'openai':50,'anthropic':50},root/'calls',fake)
            body=enable({'model':'gpt-6-astra','reasoning':{'effort':'high'},'tools':[],'input':[],'max_output_tokens':256})
            api.request('openai','unused','/responses',body,time.monotonic()+5,threading.Event())
            account=json.loads(next((root/'calls').glob('*/accounting.json')).read_text())
            reservation=json.loads(next((root/'calls').glob('*/reservation.json')).read_text())
            self.assertEqual(Decimal(account['estimated_usd']),cost('gpt-6-astra',usage)+Decimal('.011'))
            self.assertEqual(reservation['input_token_ceiling'],128228)
            self.assertEqual(account['hosted_search_actions'],1)

    def test_no_unbounded_native_tools(self):
        with tempfile.TemporaryDirectory() as d:
            def fake(*args,**kwargs):return {'input_tokens':100}
            api=BudgetedAPI(Path(d)/'ledger.sqlite',{'openai':50,'anthropic':50},Path(d)/'calls',fake)
            body=enable({'model':'gpt-6-astra','reasoning':{'effort':'high'},'tools':[],'input':[],'max_output_tokens':256})
            del body['max_tool_calls']
            with self.assertRaises(ValueError):api.request('openai','unused','/responses',body,time.monotonic()+5,threading.Event())
            self.assertFalse((Path(d)/'calls').exists())

    def test_incomplete_function_never_replayed_but_completed_research_retained(self):
        from mechascent.sourcing_session import complete_history
        r={'stop':'incomplete','native':[{'type':'web_search_call','status':'completed'},{'type':'function_call','status':'incomplete','arguments':'{'}],'calls':[{'name':'submit_sourcing_result'}]}
        result=complete_history(r)
        self.assertEqual(result['native'],[{'type':'web_search_call','status':'completed'}])
        self.assertEqual(r['calls'],[])
        self.assertEqual(len(r['native']),2) # original evidence untouched

    def test_dynamic_dom_snapshot_does_not_require_global_text_stability(self):
        from mechascent.source_reader import snapshot_ready,Reader
        doc={'state':'complete','url':'https://example.com/product','text':'Stock count changes every second'}
        self.assertTrue(snapshot_ready(doc,3.1))
        self.assertFalse(snapshot_ready(doc,1))
        self.assertFalse(snapshot_ready(dict(doc,state='loading'),4))
        with tempfile.TemporaryDirectory() as d:
            def fetcher(url,deadline):return dict(source_url=url,final_url=url,text=doc['text'],snapshot_notice='May be partial')
            r=Reader(d,time.monotonic()+10,fetcher)
            answer=r.page(doc['url'],0,100)
            self.assertEqual(answer['status'],'FETCHED')
            self.assertIn('warning',answer);self.assertIn('snapshot_notice',answer)
