"""Certify contacts already harmless on the independently measured motion space.

No contact supplies a constraint to its own proof. Fixed pairs need no extra
contact row. A pure one-dimensional relative translation is redundant only if
both signs of a finite neighborhood are certified by continuous BRep sweeps.
"""
import numpy as np
from sweep import pair

def certificate(net,null,a,b,shapes):
 point=(net.centers[a]+net.centers[b])/2
 rows=np.array([net.row(a,b,np.eye(3)[i%3],point,i>=3) for i in range(6)])
 projected=rows@null
 u,s,vh=np.linalg.svd(projected,full_matrices=False)
 if any(1e-10<x<1e-7 for x in s):return None
 rank=int(sum(s>1e-8))
 evidence=dict(instances=[a,b],relative_motion_rank=rank,singular_values=s.tolist(),
               source='Measured bilateral constraints before contact rows; no contact used to prove redundancy')
 if rank==0:
  return dict(evidence,model='bilaterally-fixed-contact-v1',rule='All six relative rigid-body velocities vanish; no added support constraint or rubbing')
 if rank!=1 or np.linalg.norm(projected[3:])>1e-10:return None
 direction=u[:3,0];direction/=np.linalg.norm(direction)
 # Use the simpler moving boundary for identical relative-motion geometry.
 mover,obstacle=(a,b) if len(shapes[a].Faces)<=len(shapes[b].Faces) else (b,a)
 checks=[];travel=.01
 for sign in [-1,1]:
  r=pair(shapes[mover],shapes[obstacle],[[0,0,0],(sign*travel*direction).tolist()])
  if r['category']!='ENGINEERING' or r['verdict']!='YES':return None
  checks.append(dict(sign=sign,result=r))
 return dict(evidence,model='bilateral-one-translation-clear-neighborhood-v1',
             direction=direction.tolist(),travel_each_sign_mm=travel,moving=mover,obstacle=obstacle,
             checks=checks,rule='Every allowed relative velocity is a multiple of a translation with a continuously clear two-sided neighborhood; no added contact row or relative spin')
