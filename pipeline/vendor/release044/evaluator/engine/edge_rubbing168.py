"""Keep material-slip findings honest when the motion set is nonconvex."""
import numpy as np
from edge_mode_oracle168 import MODEL,extremum as edge_extremum
from planar_patch_oracle import extremum as ordinary_extremum

def vector(net,witness):
 x=np.zeros(net.size)
 for name,i in net.idx.items():
  body=witness['body_twists'][name];x[i:i+3]=body['translation'];x[i+3:i+6]=np.asarray(body['rotation_per_mm'])*net.scale
 return x

def checked(net,x):
 if net.eq and np.max(np.abs(np.asarray(net.eq)@x))>1e-7:return False
 if net.ub and np.max(np.asarray(net.ub)@x)>1e-7:return False
 return all((edge_extremum if p.get('model')==MODEL else ordinary_extremum)(p,x)[0]<=1e-7 for p in net.planar_patches)

def combine(net,rotation,slip,r,s):
 a,b=vector(net,rotation),vector(net,slip)
 for weight in (1.,2.):
  x=a+weight*b
  if abs(r@x)>1e-7 and abs(s@x)>1e-7 and checked(net,x):return dict(method='Actual combined witness rechecked against all ordinary and disjunctive complete contacts',weight=weight,state=x.tolist())
 return None

def inspect(net,contacts):
 failures=[];unknown=[]
 for contact in contacts:
  a,b=contact['instances'];found=False
  for p in contact['patches']:
   if p['kind']!='circle':continue
   axis=np.asarray(p['axis']);point=np.asarray(p['center_mm'])
   # Pure relative coaxial spin preserves every point of a full circular
   # contact locus. Restrict other relative components only for this witness.
   from bearing_nominal_network import basis
   dirs=basis(axis);hold=[net.row(a,b,d,point) for d in dirs]+[net.row(a,b,d,point,True) for d in dirs[:2]]
   for sign in (-1,1):
    witness=net.motion(net.row(a,b,axis,point,True),sign,hold)
    if witness['available']:
     failures.append(dict(instances=[a,b],reason='Actual circular material edge permits coaxial spin and tangential slip under complete contact constraints',witness=witness,physical_friction_or_pressure_claim=False));found=True;break
   if found:break
  if found:continue
  point=(net.centers[a]+net.centers[b])/2
  angular_possible=any(net.motion(net.row(a,b,d,point,True),sign)['available'] for d in np.eye(3) for sign in (-1,1))
  if angular_possible:unknown.append(dict(instances=[a,b],reason='Non-coaxial/straight/point edge rotation requires a maintained-contact slip certificate; no false rubbing pass'))
 return failures,unknown
