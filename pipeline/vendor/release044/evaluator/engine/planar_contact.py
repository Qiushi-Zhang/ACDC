"""Exact distributed planar contact when its area centroid cannot separate.

Normal rigid velocity is affine on a plane. Its area average is the velocity
at the true area centroid. If that average is zero and pointwise approach is
nonpositive, the affine function vanishes everywhere on a positive-area patch.
Two tangent derivatives must therefore vanish. No sampled polygon is used.
"""
import numpy as np
from bearing_nominal_network import basis

def resolve(net,contacts):
 pending=list(contacts);certificates=[];null=net.null()
 while pending:
  progressed=False;remaining=[]
  for contact in pending:
   a,b=[r.rsplit(':Face',1)[0] for r in contact['faces']]
   point=np.asarray(contact['point_mm']);normal=contact['normal'];row=net.row(a,b,normal,point)
   derivatives=[net.row(a,b,normal,point+v)-row for v in basis(normal)[:2]]
   if all(np.linalg.norm(r@null)<=1e-8 for r in derivatives):
    certificates.append(dict(faces=contact['faces'],model='uniform-normal-velocity',rule='Bilateral model makes normal velocity constant over the entire measured patch; centroid row is exact'))
    progressed=True;continue
   # All centroid inequalities have already been inserted. These are necessary
   # conditions for true distributed contact, so this proof is not circular.
   center=None
   if np.linalg.norm(row@null)<=1e-8:center=dict(source='bilateral-zero-centroid-motion')
   else:
    witnesses=[net.motion(row,sign) for sign in (-1,1)]
    if not any(w['available'] for w in witnesses):center=dict(source='all-necessary-contact-rows',queries=witnesses)
   if center is None:remaining.append(contact);continue
   for i,r in enumerate(derivatives):
    net.eq.append(r);net.labels.append('distributed_planar:'+':'.join(contact['faces'])+':derivative'+str(i))
   certificates.append(dict(faces=contact['faces'],model='zero-area-average-nonpenetration',centroid_certificate=center,
    rule='Positive measured area and true area centroid; nonpositive affine normal velocity with zero area average vanishes on the full patch',added_tangent_derivatives=2))
   null=net.null();progressed=True
  pending=remaining
  if not progressed:break
 return dict(certificates=certificates,unresolved=[c['faces'] for c in pending])
