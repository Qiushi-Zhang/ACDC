"""Offline HTTP/accounting tests; no CAD/submission fixtures or real API."""
import ast, copy, json, sqlite3, tempfile, threading, time, unittest
from decimal import Decimal
from pathlib import Path
from mechascent.api import BudgetedAPI, cost
from mechascent.config import ROOT, models
from mechascent.agent.providers import ProviderError
from mechascent.budget import SpendLimit

class NoPrecountTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.paths=[]
  self.body=dict(model='gpt-6-astra',reasoning={'effort':'high'},input=[{'role':'user','content':'Protocol test only.'}],tools=[{'type':'web_search'}],max_tool_calls=8,max_output_tokens=16384,store=False,stream=True)
  self.response=dict(id='protocol-response',stop='completed',metadata={'model':'gpt-6-astra','reasoning':{'effort':'high'}},usage={'input':400,'cached_input':200,'cache_write_input':100,'output':20,'reasoning':10},native=[{'id':'protocol-web','type':'web_search_call','status':'completed','action':{'type':'search','query':'example'}}],calls=[],text='')
 def tearDown(self):self.tmp.cleanup()
 def rows(self):
  with sqlite3.connect(self.root/'ledger.sqlite') as db:return db.execute('SELECT reserved,actual,status FROM calls').fetchall()
 def fake(self,provider,key,path,body,deadline,cancel,stream=True,**kwargs):
  self.paths.append(path)
  if path.endswith('input_tokens'):raise ProviderError(404,'Simulated count endpoint failure')
  self.assertEqual(path,'/responses');self.assertEqual(body,self.body);self.assertFalse(cancel.is_set());self.assertLess(time.monotonic(),deadline)
  row=self.rows()[0];self.assertEqual(row[2],'RESERVED');self.assertIsNone(row[1]);self.assertGreater(row[0],0)
  return copy.deepcopy(self.response)
 def start(self,transport=None,caps=None):self.api=BudgetedAPI(self.root/'ledger.sqlite',caps or {'openai':None,'anthropic':None},self.root/'calls',transport or self.fake)
 def call(self,mode='context_ceiling'):return self.api.request('openai','not-a-credential','/responses',self.body,time.monotonic()+10,threading.Event(),True,input_count_mode=mode)
 def saved(self,name):return json.loads(next((self.root/'calls').glob('*/'+name)).read_text())
 def test_original_failure_reproduced_without_inference(self):
  self.start()
  with self.assertRaises(ProviderError):self.call('native')
  self.assertEqual(self.paths,['/responses/input_tokens']);self.assertEqual(self.rows(),[])
 def test_count_outage_cannot_block_source_dispatch_or_change_accounting(self):
  self.start();before=copy.deepcopy(self.body);self.assertEqual(self.call(),self.response);self.assertEqual(self.body,before);self.assertEqual(self.paths,['/responses'])
  a=self.saved('reservation.json');self.assertEqual(a['input_count_mode'],'context_ceiling');self.assertFalse(a['input_tokens_measured_before_dispatch']);self.assertEqual(a['input_token_ceiling']+a['output_token_ceiling'],models()['gpt-6-astra']['context'])
  c=self.saved('accounting.json');expected=cost('gpt-6-astra',self.response['usage'])+Decimal('.011');self.assertEqual(Decimal(c['estimated_usd']),expected);self.assertEqual(c['usage'],self.response['usage']);self.assertLess(expected,Decimal(a['reserved_usd']));self.assertEqual(self.rows()[0][2],'SETTLED')
 def test_opaque_history_is_not_removed_or_rewritten(self):
  self.body['input'] += [{'type':'reasoning','id':'opaque','summary':[],'encrypted_content':'synthetic-protocol-value'},{'id':'web-item','type':'web_search_call','status':'completed'}]
  self.start();self.call();self.assertEqual(self.paths,['/responses'])
 def test_dollar_cap_blocks_before_any_dispatch(self):
  self.start(caps={'openai':1,'anthropic':1})
  with self.assertRaises(SpendLimit):self.call()
  self.assertEqual(self.paths,[]);self.assertEqual(self.rows(),[])
 def test_unpriced_hosted_item_retains_uncertainty_and_reserve(self):
  del self.response['native'][0]['action'];self.start();self.call();row=self.rows()[0];self.assertIsNone(row[1]);self.assertEqual(row[2],'UNCERTAIN');self.assertFalse(list((self.root/'calls').glob('*/accounting.json')));a=self.saved('accounting_uncertain.json');self.assertIsNone(a['estimated_usd']);self.assertGreater(Decimal(a['known_token_usd']),0)
 def test_inference_404_not_retried_and_endpoint_is_recorded(self):
  def fail(*a,**k):self.fake(*a,**k);raise ProviderError(404,'opaque detail not written')
  self.start(fail)
  with self.assertRaises(ProviderError):self.call()
  self.assertEqual(self.paths,['/responses']);self.assertEqual(self.rows()[0][2],'UNCERTAIN');f=self.saved('failure.json');self.assertEqual(f['http_status'],404);self.assertEqual(f['endpoint'],'/responses');self.assertEqual(f['phase'],'inference_or_receipt_validation');self.assertNotIn('opaque detail',json.dumps(f));self.assertFalse(list((self.root/'calls').glob('*/accounting.json')))
 def test_response_integrity_still_enforced(self):
  for fault in ('model','effort','usage','toolcap'):
   with self.subTest(fault=fault),tempfile.TemporaryDirectory() as tmp:
    self.root=Path(tmp);self.paths=[];bad=copy.deepcopy(self.response)
    if fault=='model':bad['metadata']['model']='different-model'
    elif fault=='effort':bad['metadata']['reasoning']['effort']='low'
    elif fault=='usage':bad['usage']['input']=-1
    else:bad['native']*=9
    def transport(*a,**k):self.fake(*a,**k);return bad
    self.start(transport)
    with self.assertRaises(ValueError):self.call()
    self.assertEqual(self.paths,['/responses']);self.assertEqual(self.rows()[0][2],'UNCERTAIN');self.assertFalse(list((self.root/'calls').glob('*/accounting.json')))
 def test_invalid_modes_output_and_tool_limits_block_dispatch(self):
  self.start()
  for mode in ('typo',None,True):
   with self.subTest(mode=mode),self.assertRaises(ValueError):self.call(mode)
  for output in (True,0,128001):
   self.body['max_output_tokens']=output
   with self.subTest(output=output),self.assertRaises(ValueError):self.call()
  self.body['max_output_tokens']=16384;self.body['max_tool_calls']=17
  with self.assertRaises(ValueError):self.call()
  self.assertEqual(self.paths,[]);self.assertEqual(self.rows(),[])
 def test_source_call_site_selects_no_precount_mode(self):
  code=ast.parse((ROOT/'mechascent/sourcing_session.py').read_text());calls=[n for n in ast.walk(code) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name) and n.func.value.id=='api' and n.func.attr=='request'];self.assertEqual(len(calls),1);m=[k.value for k in calls[0].keywords if k.arg=='input_count_mode'];self.assertEqual(len(m),1);self.assertEqual(ast.literal_eval(m[0]),'context_ceiling')
 def test_native_path_retains_prior_formula(self):
  def transport(provider,key,path,body,*a,**k):
   if path.endswith('input_tokens'):self.paths.append(path);return {'input_tokens':1000}
   return self.fake(provider,key,path,body,*a,**k)
  self.start(transport);self.call('native');self.assertEqual(self.paths,['/responses/input_tokens','/responses']);a=self.saved('reservation.json');self.assertEqual(a['input_token_ceiling'],1000+128+128000);self.assertTrue(a['input_tokens_measured_before_dispatch'])

if __name__=='__main__':unittest.main(verbosity=2)
