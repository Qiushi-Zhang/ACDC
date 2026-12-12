"""CAD-bound material edge contacts with all separating modes.

Supported analytic loci: straight lines and circular arcs incident to planes,
coaxial cylinders/cones; isolated convex-polyhedral/smooth-planar points. Local
reentrant edge wedges are decomposed into their two material half-spaces. No
face-name inference, invented seat area, preload or friction. A gap is explicit.
"""
import itertools,math
import numpy as np
import FreeCAD as A,Part
from edge_mode_oracle168 import MODEL
EPS=1e-5
ANGLE=1e-7
class EdgeGap(ValueError):pass

def v(x):return np.asarray(list(x),float)
def unit(x):
 x=np.asarray(x,float);r=np.linalg.norm(x)
 if not math.isfinite(r) or r<1e-12:raise EdgeGap('Degenerate geometric direction')
 return x/r

def normal(f,p):
 uv=f.Surface.parameter(A.Vector(*p));return unit(v(f.normalAt(*uv)))

def separating_rays(left,right):
 """Extreme rays of cone(left) intersect -cone(right), via positive circuits.

 Extreme rays of {w>=0: [left,right]w=0} have minimal supports of at most
 rank+1 (four in3D). Project them to the common normal and retain all modes.
 """
 left=np.asarray(left,float);right=np.asarray(right,float);M=np.vstack([left,right]).T;na=len(left);out=[]
 for count in range(2,min(4,M.shape[1])+1):
  for inds in itertools.combinations(range(M.shape[1]),count):
   if not any(i<na for i in inds) or not any(i>=na for i in inds):continue
   block=M[:,inds];_,s,h=np.linalg.svd(block,full_matrices=True)
   rank=int(np.sum(s>1e-8))
   if any(1e-10<t<1e-8 for t in s):raise EdgeGap('Normal-cone rank ambiguous')
   if count-rank!=1:continue
   w=h[-1]
   if np.max(w)<1e-9:w=-w
   if np.min(w)<-1e-9 or np.max(w)<=1e-9:continue
   if np.linalg.norm(block@w)>1e-8:raise EdgeGap('Invalid common-normal circuit')
   n=sum((left[i]*weight for i,weight in zip(inds,w) if i<na),np.zeros(3))
   if np.linalg.norm(n)<1e-9:continue
   n=unit(n)
   if not any(np.linalg.norm(n-a)<1e-8 for a in out):out.append(n)
 if not out:raise EdgeGap('No complete common separating-normal cone')
 return sorted(out,key=lambda n:tuple(np.round(n,12)))

def incidents(shape,edge):
 result=[]
 for i,f in enumerate(shape.Faces,1):
  if f.distToShape(edge)[0]>EPS:continue
  common=f.common(edge)
  if common.Length>1e-7:
   if abs(common.Length-edge.Length)>max(1e-7,edge.Length*1e-7):
    raise EdgeGap('Contact curve crosses a trimmed face boundary; explicit subdivision required')
   result.append((i,f))
 if not result:raise EdgeGap('Contact curve lacks bound incident CAD faces')
 return result

def components(incident,p,tangent,length):
 """Material tangent-cone components at an open edge interior.

 The inward tangent of each exact ruled incident face is checked on that face,
 not inferred from part names. Its relation to the other oriented face decides
 convex intersection versus reentrant union. This is topology/orientation
 checking; no sampled motion is accepted by these queries.
 """
 entries=[]
 for i,f in incident:
  n=normal(f,p)
  if not any(np.linalg.norm(n-n0)<ANGLE for _,_,n0 in entries):entries.append((i,f,n))
 if len(entries)==1:return [[entries[0][2]]],dict(kind='smooth',faces=[i for i,_ in incident])
 if len(entries)!=2:raise EdgeGap('Open contact edge has unsupported nonmanifold incident fan')
 if np.linalg.norm(np.cross(entries[0][2],entries[1][2]))<ANGLE:raise EdgeGap('Degenerate opposing material faces')
 signs=[];checks=[]
 for k,(i,f,n) in enumerate(entries):
  direction=unit(np.cross(tangent,n));chosen=None
  for delta in (min(.01,max(32*EPS,length*.001)),16*EPS,8*EPS):
   plus=f.isInside(A.Vector(*(p+delta*direction)),1e-7,True)
   minus=f.isInside(A.Vector(*(p-delta*direction)),1e-7,True)
   if plus!=minus:chosen=direction if plus else -direction;break
  if chosen is None:raise EdgeGap('Cannot bind material-side face tangent')
  side=float(chosen@entries[1-k][2]);signs.append(side)
  checks.append(dict(face=i,inward_face_tangent=chosen.tolist(),other_normal_dot=side,orientation_probe_mm=delta))
 if all(x < -ANGLE for x in signs):return [[e[2] for e in entries]],dict(kind='convex',orientation=checks)
 if all(x > ANGLE for x in signs):return [[e[2]] for e in entries],dict(kind='reentrant',orientation=checks)
 raise EdgeGap('Incident edge orientation is ambiguous or inconsistent')

def curve(edge):
 c=edge.Curve;lo,hi=edge.ParameterRange;kind=type(c).__name__
 if kind=='Circle':
  center=v(c.Center);x=unit(v(c.value(0))-center);y=unit(v(c.value(math.pi/2))-center);axis=unit(np.cross(x,y));radius=float(c.Radius)
  if abs(x@y)>ANGLE or radius<=EPS or not 0<hi-lo<=2*math.pi+1e-8:raise EdgeGap('Invalid original circular contact')
  def point(t):return center+radius*(x*math.cos(t)+y*math.sin(t))
  def tangent(t):return -x*math.sin(t)+y*math.cos(t)
  if any(np.linalg.norm(point(t)-v(edge.valueAt(t)))>EPS for t in (lo,hi)):raise EdgeGap('Circle endpoints do not bind original CAD')
  return dict(kind='circle',parameters=[float(lo),float(hi)],center_mm=center.tolist(),x=x.tolist(),y=y.tolist(),axis=axis.tolist(),radius_mm=radius),point,tangent
 if kind in ('Line','LineSegment'):
  start=v(edge.valueAt(lo));end=v(edge.valueAt(hi));d=end-start
  if np.linalg.norm(d)<=EPS:raise EdgeGap('Degenerate straight edge')
  return dict(kind='line',parameters=[0.,1.],start_mm=start.tolist(),end_mm=end.tolist()),lambda t:start+t*d,lambda t:unit(d)
 raise EdgeGap('Unsupported exact edge curve: '+kind)

def face_family(f,locus,p):
 kind=type(f.Surface).__name__
 if locus['kind']=='line':
  if kind!='Plane':raise EdgeGap('Straight-edge mode currently requires planar incident faces; smooth tangent cylinders use the existing adapter')
  return
 axis=np.asarray(locus['axis']);origin=np.asarray(locus['center_mm'])
 if kind=='Plane':
  if abs(abs(normal(f,p)@axis)-1)>ANGLE:raise EdgeGap('Circle incident plane is not normal to its axis')
 elif kind in ('Cylinder','Cone'):
  other=unit(v(f.Surface.Axis));center=v(f.Surface.Center)
  if np.linalg.norm(np.cross(axis,other))>ANGLE or np.linalg.norm(np.cross(center-origin,axis))>EPS:raise EdgeGap('Circular incident surface is not coaxial')
 else:raise EdgeGap('Unsupported incident edge surface: '+kind)

def point_record(net,a,b,shapes,p):
 normals=[];refs=[]
 vertex=Part.Vertex(A.Vector(*p))
 for name in (a,b):
  incident=[(i,f) for i,f in enumerate(shapes[name].Faces,1) if f.distToShape(vertex)[0]<=EPS]
  unique=[]
  for i,f in incident:
   if type(f.Surface).__name__!='Plane':raise EdgeGap('Isolated/terminal point with curved incident surface needs a certified vertex fan')
   n=normal(f,p)
   if not any(np.linalg.norm(n-m)<ANGLE for m in unique):unique.append(n)
  if not unique:raise EdgeGap('Point has no incident material face')
  if len(unique)>1:
   # Complete planar polyhedron vertices prove each plane is a supporting plane.
   if any(type(f.Surface).__name__!='Plane' for f in shapes[name].Faces):raise EdgeGap('Nonplanar body vertex needs local material-fan certificate')
   vertices=np.asarray([v(q.Point) for q in shapes[name].Vertexes])
   if any(np.max((vertices-p)@n)>EPS for n in unique):raise EdgeGap('Nonconvex point fan requires decomposition')
  normals.append(unique);refs.append([name+':Face'+str(i) for i,_ in incident])
 modes=separating_rays(*normals)
 return dict(model=MODEL,kind='point',parameters=[0.,0.],point_mm=p.tolist(),instances=[a,b],faces=[r for group in refs for r in group],
  mode_coefficients=[[net.row(a,b,n,p).tolist()] for n in modes],normal_rays=[n.tolist() for n in modes],force_coverage='NOT_PROVIDED',scope='Complete convex-polyhedral/smooth-planar material normal cones')

def measure(net,a,b,shapes,covered_areas=()):
 sa,sb=shapes[a],shapes[b]
 if sa.distToShape(sb)[0]>EPS or abs(sa.common(sb).Volume)>1e-7:raise EdgeGap('Pair is not a nonpenetrating boundary contact')
 section=sa.section(sb);common=sa.common(sb)
 # Remove only actual positive-area patches already handled by the area
 # contact model. Their boundary is covered by that same complete patch.
 original_edges=len(section.Edges);original_vertices=len(section.Vertexes)
 if common.Area>1e-6 and not covered_areas:raise EdgeGap('Positive-area contact requires explicit area-model coverage')
 for patch in covered_areas:
  if patch.Area<=1e-6:raise EdgeGap('Invalid area-coverage certificate')
 if covered_areas:
  # Exact whole-edge common geometry, not endpoint sampling or a part-name case.
  # Sufficient only: partial coverage still uses the original Boolean partition.
  edges=list(section.Edges);vertices=list(section.Vertexes)
  covered=[any(abs(edge.common(patch).Length-edge.Length)<=max(1e-9,edge.Length*1e-9) for patch in covered_areas) for edge in edges]
  vertex_covered=[any(patch.distToShape(vertex)[0]<=1e-7 for patch in covered_areas) for vertex in vertices]
  if (edges or vertices) and all(covered) and all(vertex_covered):
   return [],dict(instances=[a,b],original_section_edges=original_edges,original_section_vertices=original_vertices,area_patches=len(covered_areas),complete_contact_locus=True,method='Every complete original section edge and vertex is covered by an existing measured area patch',whole_edge_common_certificate=True)
 for patch in covered_areas:
  if section.isNull() or not section.Edges and not section.Vertexes:break
  try:section=section.cut(patch)
  except (ValueError,RuntimeError) as exc:raise EdgeGap('CAD could not partition uncovered contact locus; no contact was discarded: '+str(exc))
 if covered_areas and not section.Edges and not section.Vertexes:
  return [],dict(instances=[a,b],original_section_edges=original_edges,original_section_vertices=original_vertices,area_patches=len(covered_areas),complete_contact_locus=True,method='Existing area patches cover complete section; no additional edge')
 records=[];coverage=[]
 for edge in section.Edges:
  if edge.Length<=EPS:raise EdgeGap('Contact edge too short for analytic classification')
  loc,point,tangent=curve(edge);lo,hi=loc['parameters'];mid=(lo+hi)/2;p=point(mid)
  ia,ib=incidents(sa,edge),incidents(sb,edge)
  for _,f in ia+ib:face_family(f,loc,p)
  ca,pa=components(ia,p,tangent(mid),edge.Length);cb,pb=components(ib,p,tangent(mid),edge.Length)
  for left,right in itertools.product(ca,cb):
   modes=separating_rays(left,right);coeff=[];descriptors=[]
   for n in modes:
    if loc['kind']=='line':
     start=net.row(a,b,n,point(0));coeff.append([start.tolist(),(net.row(a,b,n,point(1))-start).tolist()]);descriptors.append(n.tolist())
    else:
     axis=np.asarray(loc['axis']);radial=unit(p-np.asarray(loc['center_mm']));nr=float(n@radial);nz=float(n@axis)
     if np.linalg.norm(n-nr*radial-nz*axis)>ANGLE:raise EdgeGap('Circular contact normal has tangential component')
     x=np.asarray(loc['x']);y=np.asarray(loc['y'])
     def row(t):return net.row(a,b,nr*(x*math.cos(t)+y*math.sin(t))+nz*axis,point(t))
     r0=(row(0)+row(math.pi))/2;rc=(row(0)-row(math.pi))/2;rs=row(math.pi/2)-r0
     # Coaxial ruled geometry guarantees harmonic form; residual verifies arithmetic.
     if np.max(np.abs(row(mid)-(r0+rc*math.cos(mid)+rs*math.sin(mid))))>1e-9:raise EdgeGap('Nonharmonic circular velocity')
     coeff.append([r0.tolist(),rc.tolist(),rs.tolist()]);descriptors.append(dict(radial=nr,axial=nz))
   records.append(dict(loc,model=MODEL,instances=[a,b],faces=[a+':Face'+str(i) for i,_ in ia]+[b+':Face'+str(i) for i,_ in ib],
    material_components=[pa,pb],normal_rays=descriptors,mode_coefficients=coeff,force_coverage='NOT_PROVIDED',
    scope='Complete original locus, all material separating modes, infinitesimal frictionless nonpenetration; no finite travel or stress claim'))
  coverage.append(dict(length_mm=float(edge.Length),kind=loc['kind'],incident_faces=[[i for i,_ in ia],[i for i,_ in ib]]))
  # If an arc/line terminates on extra material faces, its closed-interval normal
  # modes alone are incomplete. Add a separately certified endpoint fan.
  if loc['kind']!='circle' or hi-lo<2*math.pi-1e-7:
   for t in (lo,hi):
    q=point(t);vertex=Part.Vertex(A.Vector(*q))
    extra=any(any(f.distToShape(vertex)[0]<=EPS and i not in {j for j,_ in incident} for i,f in enumerate(shape.Faces,1)) for shape,incident in ((sa,ia),(sb,ib)))
    if extra:records.append(point_record(net,a,b,shapes,q))
 # Isolated section vertices not already on an edge need their own contact fan.
 for vertex in section.Vertexes:
  if not any(edge.distToShape(vertex)[0]<=EPS for edge in section.Edges):records.append(point_record(net,a,b,shapes,v(vertex.Point)))
 if not records:
  distance,witnesses,_=sa.distToShape(sb)
  if distance>EPS or not witnesses:raise EdgeGap('No bound contact locus')
  # Only exact isolated topology may be represented by the point fallback.
  if not section.Vertexes:raise EdgeGap('CAD section omitted contact topology')
 if not records:raise EdgeGap('Empty complete contact set')
 return records,dict(instances=[a,b],section_edges=len(section.Edges),section_vertices=len(section.Vertexes),loci=coverage,area_patches=len(covered_areas),original_section_edges=original_edges,original_section_vertices=original_vertices,
  complete_contact_locus=True,method='material-edge-mode-cones168',force_coverage='NOT_PROVIDED')
