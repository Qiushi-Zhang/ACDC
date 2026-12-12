import copy,json,tempfile,threading,time,unittest,sqlite3
from pathlib import Path
from mechascent.api import BudgetedAPI
from mechascent.budget import SpendLimit
from mechascent.sourcing_web import enable,reader

class IncompleteBillingTests(unittest.TestCase):
 def response(self):
  return dict(id='response-test',metadata={'model':'gpt-6-astra','reasoning':{'effort':'high'}},usage={'input':200,'output':20,'cached_input':0},native=[{'id':'web1','type':'web_search_call','status':'completed'}],calls=[],text='usable result')
 def run_response(self,r,check):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)
   def fake(provider,key,path,*args,**kwargs):return {'input_tokens':100} if path.endswith('input_tokens') else copy.deepcopy(r)
   api=BudgetedAPI(root/'ledger.sqlite',{'openai':50,'anthropic':50},root/'calls',fake)
   body=enable({'model':'gpt-6-astra','reasoning':{'effort':'high'},'tools':[],'input':[],'max_output_tokens':256})
   call=lambda:api.request('openai','unused','/responses',body,time.monotonic()+5,threading.Event())
   check(call,api,root)
 def test_missing_or_future_action_preserves_response_and_full_reserve(self):
  for action in ['absent',None,{'type':'future_unpriced_action'}]:
   with self.subTest(action=action):
    r=self.response()
    if action!='absent':r['native'][0]['action']=action
    def check(call,api,root):
     self.assertEqual(call(),r);s=api.ledger.snapshot()['providers']['openai'];self.assertEqual(s['measured_usd'],0);self.assertGreater(s['reserved_or_uncertain_usd'],0)
     folder=next((root/'calls').iterdir());a=json.loads((folder/'accounting_uncertain.json').read_text());self.assertIsNone(a['estimated_usd']);self.assertFalse((folder/'failure.json').exists());self.assertFalse((folder/'accounting.json').exists())
     self.assertEqual(reader(root/'sources',time.monotonic()+5).accept(r),[])
     with self.assertRaises(SpendLimit):api.ledger.reserve('cannot-ignore-uncertainty','openai','gpt-6-astra',50)
    self.run_response(r,check)
 def test_integrity_and_limits_remain_errors(self):
  for fault in ['model','effort','usage','count','identity','unfinished']:
   with self.subTest(fault=fault):
    r=self.response()
    if fault=='model':r['metadata']['model']='wrong'
    if fault=='effort':r['metadata']['reasoning']['effort']='low'
    if fault=='usage':r['usage']['input']=-1
    if fault=='count':r['native']*=9
    if fault=='identity':del r['native'][0]['id']
    if fault=='unfinished':r['native'][0]['status']='incomplete'
    def check(call,api,root):
     with self.assertRaises(ValueError):call()
     self.assertTrue(next((root/'calls').glob('*/failure.json')).exists())
    self.run_response(r,check)
 def test_known_page_provenance_survives_unknown_sibling(self):
  r=self.response();r['native'].append({'type':'web_search_call','status':'completed','action':{'type':'open_page','url':'https://example.com/product'}})
  def check(call,api,root):
   result=call();rd=reader(root/'sources',time.monotonic()+5);self.assertEqual(rd.accept(result),['https://example.com/product']);rd.integrity()
  self.run_response(r,check)
