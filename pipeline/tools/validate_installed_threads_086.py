"""Native CAD regressions for material penetration versus thread-face endpoints."""
import sys,json,math
from pathlib import Path
from unittest.mock import patch
P=Path(__file__).resolve().parents[1];sys.path[:0]=[str(P/'vendor/release044/evaluator/engine'),str(P/'vendor/baseline')]
import FreeCAD as A,Part
from adapters import installed_thread
V=A.Vector
results=[]
def fixture(name,kind,length,expected,through=False,depth=3.,insert=3.,direction=(0,0,1),translation=(0,0,0),offset=0.):
 screw=Part.makeCylinder(1.5,length)
 receiver=Part.makeCylinder(4,6 if kind!='open' else depth).cut(Part.makeCylinder(1.5,depth))
 if kind=='step':receiver=receiver.cut(Part.makeCylinder(2,6-depth,V(0,0,depth)))
 if kind=='shoulder':receiver=receiver.cut(Part.makeCylinder(1,6-depth,V(0,0,depth)))
 sf=next(i for i,f in enumerate(screw.Faces,1) if type(f.Surface).__name__=='Cylinder' and abs(f.Surface.Radius-1.5)<1e-8)
 rf=next(i for i,f in enumerate(receiver.Faces,1) if type(f.Surface).__name__=='Cylinder' and abs(f.Surface.Radius-1.5)<1e-8)
 place=A.Placement(V(*translation),A.Rotation(V(0,0,1),V(*direction)))
 for s in [screw,receiver]:s.Placement=place
 args=dict(screw_face=f'screw:Face{sf}',receiver_face=f'receiver:Face{rf}',screw_thread='M3',receiver_thread='M3',insertion_axis=list(direction),through=through,insert_offset_mm=offset,insert_length_mm=insert)
 ctx={'shapes':dict(screw=screw,receiver=receiver)};r=installed_thread(ctx,args)
 assert r['verdict']==expected,(name,r)
 e=r['evidence'];assert 'blind receiver bottom' not in str(r)
 if kind in ['blind','shoulder'] and length>depth:assert e['intersection_volume_mm3']>1e-7 and e['reason']=='Actual screw intersects receiver material'
 elif 'intersection_volume_mm3' in e:assert e['intersection_volume_mm3']<=1e-7
 if expected=='YES':assert e['bottom_gap_mm'] is None and e['overlap_mm']>=3-1e-5
 results.append(dict(name=name,result=r))
 return ctx,args
fixture('open_exit_beyond_thread_face','open',4,'YES')
fixture('open_declared_through','open',4,'YES',through=True)
fixture('stepped_cavity_not_bottom','step',4,'YES')
fixture('blind_real_material_collision','blind',4,'NO')
fixture('through_flag_cannot_waive_material','blind',4,'NO',through=True)
fixture('stepped_internal_shoulder_collision','shoulder',4,'NO')
fixture('blind_zero_gap_touching','blind',3,'YES')
fixture('blind_positive_gap','blind',3,'YES',depth=4)
fixture('insufficient_screw_engagement','open',2.2,'NO')
fixture('receiver_shorter_than_declared_insert','open',3,'NO',depth=2.2)
fixture('insert_offset_outside_receiver','open',4,'NO',offset=1)
fixture('open_negative_axis','open',4,'YES',direction=(0,0,-1),translation=(5,-3,8))
fixture('stepped_oblique_axis','step',4,'YES',direction=(1,2,3),translation=(17,-9,4))
ctx,args=fixture('blind_oblique_collision','blind',4,'NO',direction=(1,2,3),translation=(17,-9,4))
# Kernel failures and invalid measurements must remain errors, never fake zeros.
class Broken:
 def common(self,other):raise RuntimeError('kernel failure witness')
class Invalid:
 def common(self,other):return type('Intersection',(),{'Volume':float('nan')})()
import cad_predicates as cad
realface=cad.face
for proxy,expected in [(Broken(),RuntimeError),(Invalid(),ValueError)]:
 original=dict(ctx['shapes']);bad={'shapes':dict(original,screw=proxy)}
 with patch('adapters.cad.face',side_effect=lambda sh,ref:realface(original,ref)):
  try:installed_thread(bad,args)
  except expected:results.append(dict(name=type(proxy).__name__,status='EXPECTED_VISIBLE_ERROR'))
  else:raise AssertionError('Error swallowed')
print(json.dumps(results,indent=2));print('PASS 14 native geometry fixtures and 2 visible-error cases')
