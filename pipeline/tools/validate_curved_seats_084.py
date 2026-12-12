import sys,json,math
from pathlib import Path
P=Path(__file__).resolve().parents[1];sys.path[:0]=[str(P/'vendor/release044/evaluator/engine'),str(P/'vendor/baseline')]
import FreeCAD as A,Part
from split_seat import certificate,SplitSeatGap
from cad_predicates import measured_seat
V=A.Vector
results=[]
def fixture(angle,rotation=0,translation=(0,0,0),direction=(0,0,1)):
 a=Part.makeCylinder(4,1,V(),V(0,0,1),angle).cut(Part.makeCylinder(3,2,V(0,0,-.5)))
 b=Part.makeCylinder(5,1).cut(Part.makeCylinder(4,2,V(0,0,-.5)))
 transform=A.Placement(V(*translation),A.Rotation(V(0,0,1),V(*direction)))
 for s in (a,b):s.rotate(V(),V(0,0,1),rotation);s.Placement=transform.multiply(s.Placement)
 shapes={'clip':a,'owner':b};refs=[]
 for n,s in shapes.items():
  f=next((i,f) for i,f in enumerate(s.Faces,1) if type(f.Surface).__name__=='Cylinder' and abs(f.Surface.Radius-4)<1e-7)
  refs.append(n+':Face'+str(f[0]))
 fa=[shapes[n].Faces[int(i)-1] for n,i in (r.rsplit(':Face',1) for r in refs)];m,error=measured_seat(*fa,'test');assert error is None
 try:
  out=certificate(shapes,refs,m);assert angle>180,angle
  assert out['geometric_locks']==['tx','ty','rx','ry'];assert all(x['available'] for t in out['preserved_freedoms'].values() for x in t.values())
  results.append(dict(angle=angle,rotation=rotation,translation=translation,direction=direction,status='PASS',rows=out['necessary_sample_rows']))
 except SplitSeatGap as exc:
  assert angle<=180,(angle,str(exc));assert exc.evidence['query']['verdict']=='NO' and exc.evidence['patches']
  results.append(dict(angle=angle,status='EXPECTED_GAP',reason=str(exc)))
for angle in [90,179,180,181,270,353,359]:fixture(angle)
fixture(353,113,(15,-7,23),(1,2,3))
fixture(270,57,(-9,12,3),(0,1,0))
# Real saved STEP in unchanged full replay is the separate integration test.
print(json.dumps(results,indent=2));print('PASS curved closing/open contacts and arbitrary axis/placement')
