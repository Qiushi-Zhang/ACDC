"""Control-flow tests, explicitly separate from native CAD certification."""
import copy,unittest
from unittest.mock import patch
from test_relations136 import sample
from typed_relations import compile_relations
class ReviewedObligations(unittest.TestCase):
 def test_each_connection_requires_its_screw_participant(self):
  d=sample();d['structural_interfaces.json']['connections'].append(dict(id='thread',a='s',b='q',mechanism='thread_engagement',hardware=['s']))
  op=d['assembly_plan.json']['operations'][0];op['establishes_connections']=['thread']
  other=copy.deepcopy(op);other.update(id='indirect',instances=['p'],process_type='place',establishes_connections=['clamp']);d['assembly_plan.json']['operations'].append(other)
  self.assertTrue(compile_relations(d)['errors'])
  other.update(instances=['s'],process_type='fasten');self.assertFalse(compile_relations(d)['errors'])
  other.update(instances=['p'],process_type='remove',establishes_connections=[],removes_connections=['clamp']);self.assertTrue(compile_relations(d)['errors'])
