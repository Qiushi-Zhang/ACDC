import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from mechascent.typed_evaluate import evaluate

class FakeHarness:
 raw_value={}
 def __init__(self,source,output,config,deadline,**kw):
  self.source=Path(source);self.output=Path(output);self.output.mkdir();self.raw={};self.calls=[];self.before={};self.binding={};self.criteria={};self.started=0
 def call(self,name,args):
  self.calls.append((name,args));self.raw={'status':'READY'} if name=='prepare_checks' else self.raw_value
 def integrity(self):pass
 def finish(self,summary,failure=None):return {'summary':summary,'failure':failure,'paid_calls':0,'status':self.raw.get('status'),'mechanical_agent_calls':0}

class Route(unittest.TestCase):
 def run_case(self,raw,sourcing):
  FakeHarness.raw_value=raw
  with tempfile.TemporaryDirectory() as t:
   s=Path(t)/'s';s.mkdir();(s/'submission_contract.json').write_text('{}')
   with patch('mechascent.harness.Harness',FakeHarness),patch('mechascent.sourcing_route.finish_if_ready',sourcing):
    return evaluate(s,Path(t)/'out',{'evaluator':{'seconds':5}},object(),{'openai':'unused'})
 def test_no_mechanical_fallback_on_error(self):
  def forbidden(*a):raise AssertionError('Agent attempted')
  r=self.run_case({'status':'EVALUATOR_ERROR','error_type':'CAD_KERNEL_FAILURE'},forbidden)
  self.assertEqual(r['status'],'EVALUATOR_ERROR');self.assertEqual(r['mechanical_agent_calls'],0)
 def test_only_sourcing_route_can_use_agent(self):
  calls=[]
  def source(h,usage):calls.append(h.raw);return {'status':'COMPLETE','paid_calls':2}
  r=self.run_case({'status':'AWAITING_AGENT','results':[{'id':'catalog','status':'PENDING_AGENT'}]},source)
  self.assertEqual(len(calls),1);self.assertEqual(r['paid_calls'],2);self.assertEqual(r['mechanical_agent_calls'],0)
 def test_complete_result_never_calls_agent(self):
  def forbidden(*a):raise AssertionError('Unnecessary sourcing')
  r=self.run_case({'status':'COMPLETE'},forbidden);self.assertEqual(r['paid_calls'],0)
