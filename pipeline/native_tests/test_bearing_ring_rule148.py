import unittest, copy
from test_bearing_axial_rule145 import fixture, ann, A, Part
from bearing_ring_rule148 import evaluate

class RingRuleTests(unittest.TestCase):
 def test_area_edge_and_pose_invariance(self):
  for mode in ['bridge','edge_only']:
   for scale in [.5,1.,3.]:
    for rotation in [A.Rotation(),A.Rotation(A.Vector(1,2,3),47)]:
     with self.subTest(mode=mode,scale=scale):
      sh,m=fixture(mode,scale,rotation);r=evaluate(sh,m)
      self.assertEqual(len(r['violations']),1)
      self.assertEqual(r['per_bearing_results'][0]['bearing_support_verdict'],'NO')
      self.assertFalse(r['physical_lock_or_friction_claim'])
 def test_separate_bodies_and_one_ring_only_not_failed(self):
  for mode in ['split','staggered','inner_only','outer_only','clearance']:
   with self.subTest(mode=mode):
    sh,m=fixture(mode);r=evaluate(sh,m)
    self.assertEqual(r['violations'],[])
    self.assertIsNone(r['per_bearing_results'][0]['bearing_support_verdict'])
 def test_complete_clearance_is_not_contact(self):
  sh,m=fixture('edge_only');sh['retainer'].translate(A.Vector(0,0,-.001))
  self.assertFalse(evaluate(sh,m)['violations'])
 def test_one_body_point_contacts_both_rings(self):
  sh,m=fixture('clearance');del sh['retainer']
  # Two tangent spheres connected below the ring planes: positive-volume
  # body, point-only contact on each ring, no material in rolling-element space.
  left=Part.makeSphere(.2,A.Vector(1.7,0,-.2))
  right=Part.makeSphere(.2,A.Vector(2.8,0,-.2))
  bridge=Part.makeBox(1.1,.1,.1,A.Vector(1.7,-.05,-.35))
  body=left.fuse(right).fuse(bridge);body.translate(A.Vector(7,-3,5))
  self.assertTrue(body.isValid());self.assertEqual(len(body.Solids),1)
  sh['opaque']=body;r=evaluate(sh,m)
  self.assertEqual(r['violations'][0]['body'],'opaque')
  for ring in ['inner','outer']:
   self.assertLess(sh['opaque'].common(sh[ring]).Volume,1e-8)
   self.assertLess(sh['opaque'].common(sh[ring]).Area,1e-8)
 def test_names_and_ring_order_do_not_matter(self):
  sh,m=fixture('edge_only');rename={'inner':'case','outer':'wheel','retainer':'arbitrary'}
  sh={rename[k]:v for k,v in sh.items()};m=copy.deepcopy(m)
  for ring in m[0]['rings']:ring['instance']=rename[ring['instance']]
  m[0]['rings'].reverse();r=evaluate(sh,m)
  self.assertEqual(r['violations'][0]['body'],'arbitrary')
 def test_per_bearing_failure_not_global_assignment(self):
  sh,m=fixture('bridge');extra,m2=fixture('split')
  for shape in extra.values():shape.translate(A.Vector(20,0,0))
  sh.update({k+'2':v for k,v in extra.items()})
  m2[0]['bearing_id']='clear-bearing'
  for ring in m2[0]['rings']:ring['instance']+='2'
  r=evaluate(sh,m+m2);rows={x['bearing_id']:x for x in r['per_bearing_results']}
  self.assertEqual(rows['opaque-bearing']['bearing_support_verdict'],'NO')
  self.assertIsNone(rows['clear-bearing']['bearing_support_verdict'])

if __name__=='__main__':unittest.main()
