"""Conservative cached face AABBs followed by exact BRep distances.

Closed connected solids with disjoint boundaries can still contain one
another. Both containment directions are checked; a broad phase must never
silently discard nested material interference.
"""
from brep_bounds import bounds as brep_bounds
import numpy as np

class ContactIndex:
 def __init__(self,shapes,eps=1e-5):
  self.shapes=shapes;self.eps=eps;self.faces={};self.bounds={};self.cache={}
  self.statistics=dict(pair_queries=0,cache_hits=0,exact_face_distances=0,containment_checks=0)
  for n,s in shapes.items():
   self.faces[n]=s.Faces;rows=[]
   for f in self.faces[n]:
    b=brep_bounds(f);rows.append([[b.XMin,b.YMin,b.ZMin],[b.XMax,b.YMax,b.ZMax]])
   arr=np.asarray(rows)
   if not len(rows) or not np.isfinite(arr).all():raise ArithmeticError('Missing/nonfinite BRep face bounds')
   self.bounds[n]=arr

 def intersects_or_touches(self,a,b):
  key=tuple(sorted((a,b)));self.statistics['pair_queries']+=1
  if key in self.cache:self.statistics['cache_hits']+=1;return self.cache[key]
  x,y=self.bounds[a],self.bounds[b]
  for offset in range(0,len(x),128):
   q=x[offset:offset+128]
   mask=np.all(q[:,None,0,:]<=y[None,:,1,:]+self.eps,axis=2)&np.all(y[None,:,0,:]<=q[:,None,1,:]+self.eps,axis=2)
   for i,j in np.argwhere(mask):
    self.statistics['exact_face_distances']+=1
    d=self.faces[a][i+offset].distToShape(self.faces[b][j])[0]
    if not np.isfinite(d):raise ArithmeticError('Nonfinite BRep face distance')
    if d<=self.eps:self.cache[key]=True;return True
  # No boundary contact: for valid connected single solids, intersections
  # can only be containment. One boundary point in each direction suffices.
  for first,second in [(a,b),(b,a)]:
   self.statistics['containment_checks']+=1
   if self.shapes[first].Solids[0].isInside(self.shapes[second].Vertexes[0].Point,1e-7,True):
    self.cache[key]=True;return True
  self.cache[key]=False;return False
