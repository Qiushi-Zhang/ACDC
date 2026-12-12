import copy,unittest
from mechascent.release import imports
imports()
from typed_relations import compile_relations

def sample():
 op=dict(id='event',instances=['s'],process_type='fasten',establishes_connections=['clamp'],removes_connections=[],tool_axis=[0,0,1],tool_tip_path=[[0,0,2],[0,0,1]],tool_withdrawal_tip_path=[[0,0,0],[0,0,2]])
 return {'structural_interfaces.json':dict(connections=[dict(id='clamp',a='p',b='q',mechanism='bolted',hardware=['s'])],installed_screws=[dict(id='s',insert_id='i')],nominal_inserts=[dict(id='i')],clamp_stacks=[dict(id='stack',connection_id='clamp',screw='s',members=['s','p','q'])]),'assembly_plan.json':dict(operations=[op]),'design_manifest.json':dict(instances=[dict(instance_id=n) for n in ('s','p','q')]),'rotational_support.json':dict(bearings=[])}
class RelationBindings(unittest.TestCase):
 def test_valid_population_and_label_bypass(self):
  d=sample();r=compile_relations(d);self.assertEqual(r['errors'],[]);self.assertEqual(r['required_tool_operations'],['event'])
  d['assembly_plan.json']['operations'][0]['process_type']='place'
  self.assertTrue(compile_relations(d)['errors']);self.assertEqual(compile_relations(d)['required_tool_operations'],['event'])
 def test_actual_hardware_required(self):
  for value in ([],['unknown'],['p']):
   d=sample();d['structural_interfaces.json']['connections'][0]['hardware']=value;self.assertTrue(compile_relations(d)['errors'])
 def test_preliminary_placement_and_reassembly(self):
  d=sample();op=d['assembly_plan.json']['operations'][0];place=copy.deepcopy(op);place.update(id='pre',process_type='place',establishes_connections=[])
  remove=copy.deepcopy(op);remove.update(id='out',process_type='remove',establishes_connections=[],removes_connections=['clamp'])
  again=copy.deepcopy(op);again['id']='again';d['assembly_plan.json']['operations']=[place,op,remove,again]
  r=compile_relations(d);self.assertEqual(r['errors'],[]);self.assertEqual(r['required_tool_operations'],['again','event','out'])
  remove['process_type']='translate';self.assertTrue(compile_relations(d)['errors'])
 def test_missing_event_and_missing_tool(self):
  d=sample();d['assembly_plan.json']['operations']=[];self.assertTrue(compile_relations(d)['errors'])
  d=sample();del d['assembly_plan.json']['operations'][0]['tool_axis'];self.assertTrue(compile_relations(d)['errors'])
 def test_arbitrary_identifiers(self):
  import json
  d=sample();original=compile_relations(d)
  raw=json.dumps(d)
  for i,n in enumerate(('s','p','q','i','clamp','stack','event')):raw=raw.replace('"'+n+'"','"opaque_'+str(i)+'"')
  self.assertEqual(compile_relations(json.loads(raw))['errors'],original['errors'])
