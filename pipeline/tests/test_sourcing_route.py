import copy,tempfile,time,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from mechascent.config import ROOT,load,validate
from mechascent.sourcing_route import ready,finish_if_ready
from mechascent.files import write
from mechascent.release import imports
imports()
from registry import CRITERIA

def fixture():
 c=load(ROOT/'config/fable-medium-067.json')
 rows=[dict(id=k,status='PENDING_AGENT' if k=='SRC-01' else 'DECIDED',verdict=None if k=='SRC-01' else 'NO',points=None if k=='SRC-01' else 0) for k in CRITERIA]
 return SimpleNamespace(config=c,criteria=CRITERIA,raw=dict(status='AWAITING_AGENT',benchmark_report=dict(criteria=rows),results=[dict(id='catalog',status='PENDING_AGENT')]))

class RouteTests(unittest.TestCase):
 def test_cli_default_uses_validated_focused_profile(self):
  from mechascent.cli import parser
  args=parser().parse_args(['configure','--output','unused.json'])
  self.assertEqual(load(args.base)['sourcing_mode'],'focused-public-web-v1')

 def test_only_source_pending_routes(self):
  h=fixture();self.assertTrue(ready(h))
  for status in ('REJECTED_INPUT','EVALUATOR_ERROR','PARTIAL'):
   q=copy.deepcopy(h);q.raw['status']=status;self.assertFalse(ready(q))
  for item in h.raw['benchmark_report']['criteria']:
   if item['id']=='SRC-01':continue
   q=copy.deepcopy(h);next(r for r in q.raw['benchmark_report']['criteria'] if r['id']==item['id'])['status']='UNRESOLVED';self.assertFalse(ready(q))
  q=copy.deepcopy(h);q.raw['results'].append(dict(error='coding failure'));self.assertFalse(ready(q))
 def test_explicit_config_and_provider_no_silent_substitution(self):
  c=fixture().config
  for patcher in ({'sourcing_mode':'typo'},{'evaluation_mode':'programmatic'},{'evaluator':dict(c['evaluator'],provider='anthropic',model='claude-sonnet-5-5')}):
   with self.assertRaises(ValueError):validate(dict(c,**patcher))
 def test_source_failure_visible_and_shared_budget_not_reset(self):
  with tempfile.TemporaryDirectory() as d:
   h=fixture();h.output=Path(d);h.source=Path(d)/'source';h.api=object();h.keys={'openai':'test-placeholder'};h.deadline=time.monotonic()+30
   h.agent_calls=3;h.tool_calls=7;h.research_calls=0;h.integrity=lambda:None
   h.finish=lambda summary,failure=None:dict(status='EVALUATOR_ERROR' if failure else 'COMPLETE',failure=failure,score=None)
   usage=dict(input=100,cached_input=20,output=10)
   def fake(source,raw,target,spec,limits,api,key,deadline,check):
    self.assertEqual(limits['api_calls'],29);self.assertEqual(limits['actions'],121)
    self.assertEqual(limits['gross_tokens'],999890);self.assertEqual(limits['effective_tokens'],249910)
    self.assertEqual(deadline,h.deadline)
    r=dict(status='EVALUATOR_ERROR',failure={'reason':'transport failed'},api_attempts=1,actions=0,hosted_actions=0,usage=dict(input=5,output=2))
    write(target/'result.json',r);return r
   with patch('mechascent.sourcing_session.evaluate',fake):r=finish_if_ready(h,usage)
   self.assertIsNone(r['score']);self.assertEqual(r['status'],'EVALUATOR_ERROR');self.assertEqual(h.agent_calls,4)
   self.assertEqual(usage['input'],105);self.assertEqual(usage['output'],12)
 def test_no_source_call_for_other_unresolved_or_rejection(self):
  h=fixture();h.raw['status']='REJECTED_INPUT'
  with patch('mechascent.sourcing_session.evaluate') as call:self.assertIsNone(finish_if_ready(h,{}));call.assert_not_called()
 def test_no_paid_call_without_remaining_budget(self):
  h=fixture();h.agent_calls=32;h.tool_calls=7;h.integrity=lambda:None
  with patch('mechascent.sourcing_session.evaluate') as call:
   with self.assertRaises(TimeoutError):finish_if_ready(h,dict(input=0,cached_input=0,output=0))
   call.assert_not_called()
