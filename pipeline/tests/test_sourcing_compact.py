import json,tempfile,unittest,copy
from pathlib import Path
from mechascent.sourcing_compact import compact_page,compact_packet,expand_groups,reader,tools
from mechascent.files import write
from hashlib import sha256
class TestEfficiency(unittest.TestCase):
 def test_saved_pages_exact_text_without_metadata_bloat(self):
  events=[{'tool':'read_source','response':dict(source_id='snapshot',text='exact product text',links=[dict(url='https://example.com/'+str(i),text='link '*30) for i in range(200)])}]
  old=new=0
  for e in events:
   if e.get('tool')!='read_source':continue
   x=e['response'];y=compact_page(x);self.assertEqual(y.get('text'),x.get('text'));self.assertEqual(y.get('source_id'),x.get('source_id'));self.assertNotIn('links',y)
   old+=len(json.dumps(x));new+=len(json.dumps(y))
  self.assertLess(new,old*.3)
 def test_population_grouping_exhaustive(self):
  pop=[dict(id='a'),dict(id='b')];g=[dict(units=['a','b'],outcome='MATCH',reason='fact',evidence_ids=['s'])]
  self.assertEqual([r['unit'] for r in expand_groups(g,pop)],['a','b'])
  for units in [['a'],['a','a'],['a','b','c'],[]]:
   with self.assertRaises(ValueError):expand_groups([dict(g[0],units=units)],pop)
 def test_snapshot_integrity_and_demand_links(self):
  with tempfile.TemporaryDirectory() as tmp:
   r=reader(Path(tmp),1);url='https://example.com/product';k=sha256(url.encode()).hexdigest()
   x=dict(source_url=url,status='FETCHED',text='start\nhead diameter 6.0\nend',links=[dict(text=str(i),url='https://example.com/'+str(i)) for i in range(200)])
   r.records[k]=x;write(Path(tmp)/(k+'.json'),x)
   self.assertEqual(r.page(url,6,18)['text'],x['text'][6:24]);self.assertEqual(len(r.links(url,195,20)['links']),5)
   self.assertIn('diameter',r.find(url,'diameter',0)['text']);self.assertEqual(r.find(url,'absent',0)['match_at'],-1)
   write(Path(tmp)/(k+'.json'),dict(x,text='tampered'))
   with self.assertRaises(RuntimeError):r.page(url,0,5)
 def test_exact_profiles_preserved(self):
  x=dict(units=[1],input_hashes={'a':'b'},profiles=[{'raw':1.499999999999}],items=[{'sku':'x'}]);before=copy.deepcopy(x)
  y=compact_packet(x);self.assertEqual(y['profiles'],x['profiles']);self.assertEqual(x,before)
 def test_schema_preserves_group_and_public_tools(self):
  from jsonschema import validate,ValidationError
  specs={t['name']:t for t in tools()};self.assertIn('read_source',specs);self.assertIn('source_links',specs)
  with self.assertRaises(ValidationError):validate(dict(url='https://x.com',start=0,limit=20001),specs['read_source']['parameters'])
if __name__=='__main__':unittest.main()

class FinalizationTests(unittest.TestCase):
 def test_reserves_call_action_and_tokens(self):
  from mechascent.sourcing_session import needs_finalization
  limits=dict(api_calls=32,actions=128,gross_tokens=1000,effective_tokens=250)
  usage=dict(input=0,output=0,cached_input=0)
  self.assertFalse(needs_finalization(0,0,usage,limits))
  self.assertTrue(needs_finalization(31,0,usage,limits))
  self.assertTrue(needs_finalization(0,127,usage,limits))
  self.assertTrue(needs_finalization(0,0,dict(input=750,output=0,cached_input=700),limits))
  self.assertTrue(needs_finalization(0,0,dict(input=188,output=0,cached_input=0),limits))
