import sys,json,math
from pathlib import Path
import FreeCAD as A,Part
from cad import tooth_section,objects
from gear_axis_selection import PERIODICITY_LIMIT_MM
results=[]
def fixture(teeth,phase=0,broken=False):
 pts=[]
 for k in range(teeth):
  # Deliberately narrow roots exercise interpolation across a steep flank.
  for frac,r in [(-.5,6.4),(-.48,6.4),(-.475,7.3),(-.27,7.8),(.27,7.8),(.475,7.3),(.48,6.4)]:
   a=(k+frac)*2*math.pi/teeth+phase
   if broken and k==0:r+=.2
   pts.append(A.Vector(r*math.cos(a),r*math.sin(a),0))
 pts.append(pts[0]);return Part.Face(Part.makePolygon(pts)).extrude(A.Vector(0,0,2))
for teeth in [17,18,23,24,32,47]:
 for phase in [0,.137]:
  row=tooth_section(fixture(teeth,phase),[0,0],1,7.2,.6,False)
  assert row['teeth']==teeth and row['axis_periodicity_error_mm']<1e-8,row
  results.append({'case':'periodic','teeth':teeth,'phase':phase,'residual':row['axis_periodicity_error_mm']})
for name,shape,axis in [('offaxis',fixture(24),[.3,0]),('broken_tooth',fixture(24,broken=True),[0,0])]:
 row=tooth_section(shape,axis,1,7.2,.6,False);assert row['axis_periodicity_error_mm']>PERIODICITY_LIMIT_MM,row;results.append({'case':name,'residual':row['axis_periodicity_error_mm']})
try:tooth_section(fixture(24),[0,0],3,7.2,.6,False)
except ValueError:results.append({'case':'empty_section','error_preserved':True})
else:raise AssertionError('Empty section accepted')
source=Path(sys.argv[1]);ss=objects(source/'assembly.step');count=0
for name,shape in ss.items():
 if not(name.startswith('planet') and name.count('_')==1):continue
 b=shape.BoundBox;row=tooth_section(shape,[(b.XMin+b.XMax)/2,(b.YMin+b.YMax)/2],(b.ZMin+b.ZMax)/2,7.2,.6,False)
 assert row['teeth']==24 and row['axis_periodicity_error_mm']<5e-11;count+=1;results.append({'case':name,'residual':row['axis_periodicity_error_mm']})
assert count==6
Path(sys.argv[2]).write_text(json.dumps(results,indent=2));print('PASS',len(results),'native cases')
