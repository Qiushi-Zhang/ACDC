import base64,json,tempfile,time,unittest
from pathlib import Path
from mechascent.release import imports
imports()
from supervisor.batch_source import Batch
from supervisor.source_retrieval import Collector,RetrievalUnavailable
from supervisor.source_product import verify_product
from sourcing_policy import apply
from sourcing_credit import certificate
class BatchTests(unittest.TestCase):
 def setup_batch(self,tmp,fetch=None):
  entries=[dict(request=dict(item_id=x,sku=x,source_url='https://www.mcmaster.com/'+x+'/',variant=''),fields=['length','selected_variant'],context={},unit_ids=[x+'u']) for x in ('123A1','123A2')]
  def native(url,deadline):
   sku=url.rstrip('/').split('/')[-1];text='SKU '+sku+': length 6 mm; material: steel'
   return dict(source_url=url,final_url=url,http_status=200,content_type='text/plain',body_base64=base64.b64encode(text.encode()).decode(),fetched_at='2026-11-26',redirects=[],transport='TEST fixture')
  b=Batch(entries,Collector(Path(tmp)/'cache',fetch or native),Path(tmp)/'catalog',time.monotonic()+30);b.collect();return b
 def proposals(self,b):
  return [dict(id=k,facts=dict(identity_verified=True,selected_variant=p['request']['sku'],facts=[dict(dimension='selected_variant',value=None,quote=p['snapshots'][0]['text'],snapshot_id=p['snapshots'][0]['snapshot_id']),dict(dimension='length',value=6,quote=p['snapshots'][0]['text'],snapshot_id=p['snapshots'][0]['snapshot_id'])],notes='Explicit source facts')) for k,p in b.problems.items()]
 def test_entire_batch_without_model(self):
  with tempfile.TemporaryDirectory() as t:
   b=self.setup_batch(t);rows=self.proposals(b);result=b.publish(rows)
   self.assertEqual(result['nested_agent_calls'],0);self.assertEqual(result['products'],2)
   for e,p in zip(b.entries,json.loads((b.root/'catalog.json').read_text())['products']):self.assertEqual(verify_product(e['request'],p,b.root,b.receipts)[0]['length'],6)
   with self.assertRaises(ValueError):b.publish(rows)
 def test_partial_and_duplicate_batch_rejected(self):
  with tempfile.TemporaryDirectory() as t:
   b=self.setup_batch(t);r=self.proposals(b)
   for rows in [r[:1],[r[0],r[0]]]:
    with self.assertRaises(ValueError):b.publish(rows)
   self.assertFalse((b.root/'complete.json').exists())
 def test_fabricated_numeric_or_quote_rejected(self):
  for field,value in [('value',7),('quote','SKU 123A1: length 7 mm')]:
   with self.subTest(field=field),tempfile.TemporaryDirectory() as t:
    b=self.setup_batch(t);r=self.proposals(b);r[0]['facts']['facts'][1][field]=value
    with self.assertRaises(ValueError):b.publish(r)
    self.assertFalse((b.root/'complete.json').exists())
 def test_tampered_source_replay_rejected(self):
  with tempfile.TemporaryDirectory() as t:
   b=self.setup_batch(t);b.publish(self.proposals(b));p=json.loads((b.root/'catalog.json').read_text())['products'][0]
   proof=json.loads((b.root/p['certificate_file']).read_text());(b.root/proof['problem']['snapshots'][0]['file']).write_text('altered')
   with self.assertRaises(ValueError):verify_product(b.entries[0]['request'],p,b.root,b.receipts)
 def test_integrity_error_is_not_unverified(self):
  with tempfile.TemporaryDirectory() as t:
   def broken(*args):raise ValueError('Integrity mismatch')
   with self.assertRaises(ValueError):self.setup_batch(t,broken)
 def test_unavailable_zero_is_not_verified_mismatch(self):
  with tempfile.TemporaryDirectory() as t:
   def unavailable(*args):raise RetrievalUnavailable('HTTP 404')
   b=self.setup_batch(t,unavailable);rows=[dict(id=k,facts=dict(identity_verified=False,selected_variant='',facts=[],notes='No source')) for k in b.ids];b.publish(rows)
   policy=json.loads((b.root/'batch_policy.json').read_text());pop=[dict(id=e['unit_ids'][0],item_id=e['request']['item_id'],members=[e['request']['sku']],kind='screw') for e in b.entries]
   ev=dict(units={},gaps=[dict(unit=u['id'],reason='No evidence') for u in pop],failures=[],input_errors=[]);v=apply(ev,policy,b.entries);c=certificate(pop,v)
   self.assertEqual(c['points'],0);self.assertEqual(c['unresolved_units'],0);self.assertEqual(v['failures'],[]);self.assertEqual({u['outcome'] for u in c['units']},{'UNVERIFIED_POLICY_ZERO'});self.assertEqual(v['gaps'],ev['gaps'])
 def test_policy_requires_every_original_selection(self):
  with tempfile.TemporaryDirectory() as t:
   b=self.setup_batch(t);b.publish(self.proposals(b));policy=json.loads((b.root/'batch_policy.json').read_text());policy['attempts'].pop()
   with self.assertRaises(ValueError):apply(dict(gaps=[],input_errors=[]),policy,b.entries)
 def test_policy_does_not_swallow_input_errors(self):
  with tempfile.TemporaryDirectory() as t:
   b=self.setup_batch(t);b.publish(self.proposals(b));policy=json.loads((b.root/'batch_policy.json').read_text());out=apply(dict(input_errors=[{'reason':'bad'}]),policy,b.entries)
   self.assertEqual(out['input_errors'],[{'reason':'bad'}]);self.assertEqual(out['source_policy_zeros'],[])

class SingleSessionTests(unittest.TestCase):
 def test_harness_research_dispatches_no_nested_model(self):
  from mechascent.harness import Harness
  from unittest.mock import patch,Mock
  from mechascent.agent_sourcing import POLICY
  h=object.__new__(Harness);h.raw={'results':[{'id':'catalog','status':'PENDING_AGENT','evidence':{'policy_id':POLICY,'sourcing_population':[]}}]}
  h.api=Mock();h.keys=None
  with patch('supervisor.catalog_pipeline.requests',side_effect=AssertionError('Legacy pipeline must not run')),patch('supervisor.batch_source.Batch',side_effect=AssertionError('Legacy validator must not run')):
   first=h.research();second=h.research()
  h.api.assert_not_called();self.assertEqual(first,second);self.assertEqual(first['status'],'AGENT_SOURCING_REVIEW')
 def test_native_schema_checks_fact_objects(self):
  from supervisor.catalog_evidence import validate_fact_shape
  for proposal in [dict(identity_verified='true',selected_variant='x',facts=[],notes='x'),dict(identity_verified=True,selected_variant='x',facts=[dict(dimension='length',value=True,quote='x',snapshot_id='x')],notes='x'),dict(identity_verified=False,selected_variant='',facts=[],notes='x',extra=1)]:
   with self.assertRaises(ValueError):validate_fact_shape(proposal)
