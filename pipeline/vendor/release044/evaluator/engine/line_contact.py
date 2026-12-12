"""Exact straight contact generators for internally or externally tangent parallel cylinders.

This adapter never grants friction or bilateral retention. Other contact
geometries remain explicit capability gaps. End rows describe the entire
straight line because rigid-body normal velocity is affine along it.
"""
import math
import numpy as np
import FreeCAD as A,Part
from bearing_nominal_cad import cylinder,interval
EPS=1e-5
class ContactGap(Exception):pass

def vec(x):return np.array(list(x),float)
def on_segment(point,ends):
 p=vec(point);a,b=map(vec,ends);d=b-a;t=float((p-a)@d/(d@d))
 return -EPS<=t<=1+EPS and np.linalg.norm(p-(a+np.clip(t,0,1)*d))<=EPS

def certificate(a,b):
 if type(a.Surface).__name__!='Cylinder' or type(b.Surface).__name__!='Cylinder':return None
 ca,cb=cylinder(a),cylinder(b);axis=np.array(ca['axis']);axis/=np.linalg.norm(axis)
 if np.linalg.norm(np.cross(axis,cb['axis']))>1e-8:return None
 pa,pb=map(np.array,(ca['center_mm'],cb['center_mm']));delta=pb-pa;delta-=axis*(delta@axis);dist=np.linalg.norm(delta)
 if dist<EPS:return None
 unit=delta/dist;ra,rb=ca['radius_mm'],cb['radius_mm']
 if abs(dist-ra-rb)<=1e-7:
  kind='external';normal=unit;origin=pa+unit*ra
 elif abs(dist-abs(ra-rb))<=1e-7:
  kind='internal';normal=-unit;origin=pa+unit*ra*(1 if ra>rb else -1)
 else:return None
 ia,ib=interval(a,axis.tolist()),interval(b,axis.tolist());lo,hi=max(ia[0],ib[0]),min(ia[1],ib[1])
 if hi-lo<=EPS:return None
 ends=[origin+axis*(z-origin@axis) for z in (lo,hi)];line=Part.makeLine(*[A.Vector(*p) for p in ends]);length=hi-lo
 for f,expected in ((a,normal),(b,-normal)):
  # A complete trimmed BRep generator, not a few sampled points.
  if abs(f.common(line).Length-length)>1e-6:return None
  mid=A.Vector(*((ends[0]+ends[1])/2));uv=f.Surface.parameter(mid)
  if np.linalg.norm(vec(f.normalAt(*uv))-expected)>1e-7:return None
 return dict(model='parallel-'+kind+'-cylinder-line-v1',axis=axis.tolist(),normal=normal.tolist(),endpoints_mm=[p.tolist() for p in ends],length_mm=length,radii_mm=[ca['radius_mm'],cb['radius_mm']],axis_distance_mm=float(dist),rule='Nonpenetration normal velocity <=0 at both endpoints; no friction, axial or torsional lock')

def measure(a,b,separate):
 touching=[];proofs=[]
 for i,af in enumerate(a.Faces,1):
  for j,bf in enumerate(b.Faces,1):
   if separate(af,bf):continue
   distance,points,_=af.distToShape(bf)
   if distance>EPS:continue
   touching.append((i,j,af,bf,points))
   proof=certificate(af,bf)
   if proof:proofs.append(dict(proof,face_indices=[i,j]))
 if not proofs:raise ContactGap('No supported tangent cylinder generator')
 for i,j,af,bf,points in touching:
  if any(p['face_indices']==[i,j] for p in proofs):continue
  covered=False
  # Incident planar end caps touch a smooth cylindrical generator only at
  # its ends; they do not introduce an independent opposing normal.
  for proof in proofs:
   ci,cj=proof['face_indices'];axis=np.array(proof['axis'])
   if i==ci and type(bf.Surface).__name__=='Plane':plane=bf
   elif j==cj and type(af.Surface).__name__=='Plane':plane=af
   else:continue
   if abs(abs(vec(plane.normalAt(0,0))@axis)-1)>1e-7:continue
   if not points or not all(on_segment(p,proof['endpoints_mm']) and on_segment(q,proof['endpoints_mm']) for p,q in points):continue
   z=float(vec(plane.CenterOfMass)@axis)
   if not any(abs(vec(p)@axis-z)<=EPS for p in proof['endpoints_mm']):continue
   covered=True;break
  if not covered:raise ContactGap('Additional contact outside certified tangent generators at faces '+str([i,j]))
 return proofs
