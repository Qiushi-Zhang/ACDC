import sys,json,unittest,copy,math,time
from pathlib import Path
sys.dont_write_bytecode=True
P=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P/'vendor/release044/evaluator/engine'))
sys.path.insert(0,'/home/qiushi/Desktop/kimi test/.runtime/squashfs-root/usr/lib')
import bootstrap
bootstrap.activate()
import FreeCAD as A,Part
from bearing_axial_rule import evaluate
from bearing_support import ring_geometry

def ann(ro,ri,z0,z1):
 return Part.makeCylinder(ro,z1-z0,A.Vector(0,0,z0)).cut(Part.makeCylinder(ri,z1-z0,A.Vector(0,0,z0)))
def fixture(mode='bridge',scale=1.,rotation=None):
 sh={'inner':ann(1.86,1.5,0,2.5),'outer':ann(3,2.64,0,2.5)}
 if mode=='bridge': sh['retainer']=ann(4,1,-1,0)
 if mode=='split':sh.update(inner_stop=ann(1.95,1.4,-1,0),outer_stop=ann(3.2,2.5,-1,0))
 if mode=='clearance':sh['retainer']=ann(4,1,-1,-.001)
 if mode=='inner_only':sh['retainer']=ann(1.95,1.4,-1,0)
 if mode=='outer_only':sh['retainer']=ann(3.2,2.5,-1,0)
 if mode=='edge_only':sh['retainer']=ann(2.64,1.86,-1,0)
 if mode=='staggered':sh.update(inner_stop=ann(1.95,1.4,-1,0),outer_stop=ann(3.2,2.5,2.5,3.5))
 rot=rotation or A.Rotation();axis=rot.multVec(A.Vector(0,0,1));origin=A.Vector(7,-3,5)
 for shape in sh.values():
  shape.scale(scale);shape.Placement=A.Placement(origin,rot)
 cfg=dict(bearing_id='opaque-bearing',inner_ring={'instance':'inner'},outer_ring={'instance':'outer'},axis={'direction':list(axis),'origin_mm':list(origin)})
 m=ring_geometry(sh,cfg)
 return sh,[m]

class NativeTests(unittest.TestCase):
 def test_shared_shoulders_scaled_and_rotated(self):
  for scale in [.5,1.,3.]:
   for rot in [A.Rotation(),A.Rotation(A.Vector(1,0,0),90),A.Rotation(A.Vector(1,2,3),47)]:
    with self.subTest(scale=scale):
     sh,m=fixture(scale=scale,rotation=rot);r=evaluate(sh,m)
     self.assertEqual(len(r['violations']),1)
     self.assertTrue(all(p['area_mm2']>0 for pp in r['violations'][0]['contacts'].values() for p in pp))
 def test_separate_retention_components_valid(self):
  sh,m=fixture('split');self.assertFalse(evaluate(sh,m)['violations'])
 def test_opposite_sides_separate_components_valid(self):
  sh,m=fixture('staggered');self.assertFalse(evaluate(sh,m)['violations'])
 def test_inner_ring_only_valid(self):
  sh,m=fixture('inner_only');r=evaluate(sh,m);self.assertFalse(r['violations']);self.assertEqual(len(r['measured_axial_contacts']),1)
 def test_outer_ring_only_valid(self):
  sh,m=fixture('outer_only');self.assertFalse(evaluate(sh,m)['violations'])
 def test_clearance_not_filled(self):
  sh,m=fixture('clearance');self.assertFalse(evaluate(sh,m)['measured_axial_contacts'])
 def test_edge_only_not_promoted_to_area_or_pass(self):
  sh,m=fixture('edge_only');r=evaluate(sh,m);self.assertFalse(r['violations']);self.assertIn('not an all-contact',r['limitation'])
 def test_names_and_ring_order_irrelevant(self):
  sh,m=fixture();rename={'inner':'HOUSING','outer':'banana','retainer':'bearing_inner'}
  sh={rename[k]:v for k,v in reversed(list(sh.items()))};m=copy.deepcopy(m)
  for r in m[0]['rings']:r['instance']=rename[r['instance']]
  m[0]['rings'].reverse();r=evaluate(sh,m)
  self.assertEqual(r['violations'][0]['body'],'bearing_inner')
 def test_different_bearings_not_mixed(self):
  sh,m=fixture('split');extra={k+'2':v.copy() for k,v in sh.items()}
  for s in extra.values():s.translate(A.Vector(20,0,0))
  m2=copy.deepcopy(m[0]);m2['bearing_id']='other';m2['point_mm'][0]+=20
  for x in m2['rings']:x['instance']+='2'
  sh.update(extra);self.assertFalse(evaluate(sh,m+[m2])['violations'])


if __name__ == "__main__": unittest.main()
