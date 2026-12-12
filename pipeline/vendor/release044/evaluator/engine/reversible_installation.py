"""Geometric reversible installation; no force/strain/strength calculation.
Supported split-ring family is measured as an annulus minus one straight slot.
Changing its two radii by the same delta, preserving positive thickness and an
open slot, defines a continuous homeomorphism. An enclosing full annular volume
certifies the entire deformation, not just sampled endpoint shapes.
"""
from cad_copy import clone
from brep_bounds import bounds as brep_bounds
import math
import numpy as np
import FreeCAD as A
import Part
from outcomes import answer,unavailable
from sweep import operation,shifted,pair,VOLUME_EPS
EPS=1e-5

class Unsupported(Exception):pass

def split_ring(shape,frame):
 axis=A.Vector(*frame['axis']);axis.normalize();place=A.Placement(A.Vector(*frame['origin_mm']),A.Rotation(A.Vector(0,0,1),axis))
 local=clone(shape);local.Placement=place.inverse().multiply(local.Placement)
 cs=[f for f in local.Faces if type(f.Surface).__name__=='Cylinder']
 if len(cs)!=2 or len(local.Solids)!=1:raise Unsupported('Split-ring adapter requires two coaxial cylindrical surfaces and a single solid')
 if any(f.Surface.Axis.cross(A.Vector(0,0,1)).Length>EPS or math.hypot(f.Surface.Center.x,f.Surface.Center.y)>EPS for f in cs):raise Unsupported('Split-ring frame differs from measured cylinder axis')
 ri,ro=sorted(f.Surface.Radius for f in cs);z=brep_bounds(local,include_shape_tolerance=False).ZMin;h=brep_bounds(local,include_shape_tolerance=False).ZLength
 sides=[f for f in local.Faces if type(f.Surface).__name__=='Plane' and abs(f.normalAt(0,0).z)<EPS]
 if len(sides)!=2:raise Unsupported('Split ring needs exactly two straight slot sides')
 n=sides[0].normalAt(0,0);q=(sides[0].CenterOfMass+sides[1].CenterOfMass)*.5;q.z=0
 radial=A.Vector(n.y,-n.x,0)
 if radial.dot(q)<0:radial=-radial
 angle=math.degrees(math.atan2(radial.y,radial.x));gap=abs((sides[0].CenterOfMass-sides[1].CenterOfMass).dot(n))
 if not 0<gap<2*ri or ro-ri<=EPS:raise Unsupported('Degenerate, closed, or disconnected ring geometry')
 def make(delta=0):
  if ri+delta<=gap/2+EPS:raise Unsupported('Ring deformation would close its topology or collapse its inner radius')
  s=Part.makeCylinder(ro+delta,h,A.Vector(0,0,z)).cut(Part.makeCylinder(ri+delta,h,A.Vector(0,0,z)))
  cut=Part.makeBox(ro+delta+1,gap,h+2,A.Vector(0,-gap/2,z-1));cut.rotate(A.Vector(),A.Vector(0,0,1),angle)
  s=s.cut(cut);s.Placement=place.multiply(s.Placement);return s
 ideal=make()
 if abs(shape.cut(ideal).Volume)+abs(ideal.cut(shape).Volume)>1e-6:raise Unsupported('Ring is not the exact measured slotted-annulus family')
 def envelope(delta):
  s=Part.makeCylinder(max(ro,ro+delta),h,A.Vector(0,0,z)).cut(Part.makeCylinder(min(ri,ri+delta),h,A.Vector(0,0,z)))
  s.Placement=place.multiply(s.Placement);return s
 return dict(inner_radius_mm=ri,outer_radius_mm=ro,slot_width_mm=gap,thickness_mm=h,axis=list(axis),origin_mm=list(place.Base),make=make,envelope=envelope)

def ring_connection(shapes,c):
 """Resolve an unordered connection by exact measured ring geometry.
 Neither endpoint names nor declaration order supply a physical role. Both or
 neither endpoints matching is unsupported; no constraints are added here.
 """
 candidates=[]
 for name in (c['a'],c['b']):
  try:split_ring(shapes[name],c['frame'])
  except Unsupported:continue
  candidates.append(name)
 if len(candidates)!=1:raise Unsupported('Split-ring connection requires exactly one measured slotted-annulus endpoint')
 ring=candidates[0];owner=c['b'] if ring==c['a'] else c['a']
 return dict(c,a=ring,b=owner)

def clear_envelope(envelope,offset,shapes,before,exclude):
 moving=shifted(envelope,offset);tests=[]
 for n,p in before.items():
  if n in exclude:continue
  obstacle=shifted(shapes[n],p)
  if not brep_bounds(moving).intersect(brep_bounds(obstacle)):continue
  volume=abs(moving.common(obstacle).Volume);tests.append(dict(obstacle=n,overlap_mm3=volume))
  if volume>VOLUME_EPS:return False,tests
 return True,tests

def install_split_ring(shapes,op,before,c):
 try:c=ring_connection(shapes,c)
 except Unsupported as e:return unavailable('PIPELINE_GAP','reversible_installation',dict(connection=c['id'],reason=str(e)))
 ring=c['a'];owner=c['b']
 if ring not in op['instances'] or owner in op['instances'] or len(op['instances'])!=1:
  return unavailable('PIPELINE_GAP','reversible_installation',{'reason':'Split-ring installation requires independent retainer motion into a present owner'})
 if owner not in before:return unavailable('PIPELINE_GAP','reversible_installation',{'reason':'Retainer owner absent from installation state'})
 try:
  model=split_ring(shapes[ring],c['frame'])
  # Radius candidates come from actual cylindrical features of all obstacles.
  radii=[];axis=A.Vector(*model['axis']);origin=A.Vector(*model['origin_mm'])
  end=op['translation_path'][-1]
  for n,off in before.items():
   if n==ring:continue
   for f in shapes[n].Faces:
    if type(f.Surface).__name__!='Cylinder':continue
    if f.Surface.Axis.cross(axis).Length>EPS:continue
    center=f.Surface.Center+A.Vector(*off)-A.Vector(*end)
    if (center-origin).cross(axis).Length>EPS:continue
    radii.append(f.Surface.Radius)
  ri,ro=model['inner_radius_mm'],model['outer_radius_mm']
  candidates={0.}
  for r in radii:
   candidates.update([r-ri+2*EPS,r-ro-2*EPS])
  attempts=[]
  for delta in sorted(candidates,key=abs):
   try:deformed=model['make'](delta);envelope=model['envelope'](delta)
   except Unsupported:continue
   if not deformed.isValid() or len(deformed.Solids)!=1:continue
   initial,ist=clear_envelope(envelope,op['translation_path'][0],shapes,before,{ring})
   final,fst=clear_envelope(envelope,end,shapes,before,{ring})
   record=dict(radial_displacement_mm=delta,initial_deformation_clear=initial,recovery_clear=final,initial_checks=ist,recovery_checks=fst)
   if initial and final:
    altered=dict(shapes);altered[ring]=deformed;motion=operation(altered,op,before)
    record['translation']=motion
    if motion['verdict']=='YES':
     return answer('YES','reversible_installation',dict(connection=c['id'],model='slotted-annulus-radial-offset-v1',measured_geometry={k:v for k,v in model.items() if not callable(v)},certificate=record,failed_candidates=attempts,scope='Continuous radial-offset deformation, exact rigid translation, continuous recovery. No force, torque, strain or fracture qualification.'))
   attempts.append(record)
  return unavailable('PIPELINE_GAP','reversible_installation',dict(connection=c['id'],reason='No certified path in the radial-offset family; alternatives were not proved impossible',attempts=attempts))
 except Unsupported as e:return unavailable('PIPELINE_GAP','reversible_installation',dict(connection=c['id'],reason=str(e)))

def snap_tabs(shapes,c):
 """Infer isolated, anchored cantilevers from opposing upper retention patches.
 No source-code dimensions, instance names, or claimed locks are used.
 """
 a,b=c['a'],c['b'];axis=A.Vector(*c['frame']['axis']);axis.normalize()
 place=A.Placement(A.Vector(*c['frame']['origin_mm']),A.Rotation(A.Vector(0,0,1),axis))
 owner=clone(shapes[a]);owner.Placement=place.inverse().multiply(owner.Placement)
 target=clone(shapes[b]);target.Placement=place.inverse().multiply(target.Placement)
 lips=[];levels=[]
 for i,f in enumerate(owner.Faces):
  if type(f.Surface).__name__!='Plane':continue
  normal=f.normalAt(0,0)
  if abs(abs(normal.z)-1)>EPS:continue
  z=f.CenterOfMass.z;levels.append(z)
  if normal.z>0:continue
  for g in target.Faces:
   if type(g.Surface).__name__!='Plane' or g.normalAt(0,0).z<1-EPS or not brep_bounds(f).intersect(brep_bounds(g)):continue
   patch=f.common(g)
   if patch.Area>1e-6:lips.append((z,f))
 if not lips:raise Unsupported('No measured upper retaining lip patches')
 lipz=max(z for z,f in lips);lips=[f for z,f in lips if abs(z-lipz)<EPS]
 box=brep_bounds(owner);span=max(box.XLength,box.YLength,box.ZLength)+10
 for root in sorted(set(z for z in levels if z<lipz-EPS),reverse=True):
  upper=owner.common(Part.makeBox(4*span,4*span,4*span,A.Vector(-2*span,-2*span,root)))
  if len(upper.Solids)<2:continue
  tabs=[]
  for solid in upper.Solids:
   if not any(f.common(solid).Area>1e-6 for f in lips):continue
   radial=A.Vector(solid.CenterOfMass.x,solid.CenterOfMass.y,0)
   if radial.Length<EPS:continue
   radial.normalize();tabs.append((solid,radial))
  if not tabs or not all(any(f.common(s).Area>=f.Area-1e-6 for s,v in tabs) for f in lips):continue
  rest=owner
  for s,v in tabs:rest=rest.cut(s)
  if len(rest.Solids)!=1 or not rest.isValid():continue
  # Each root must remain positively connected after the shear: the transform
  # is exactly identity at root and preserves z, with determinant one.
  if any(sum(f.Area for f in s.Faces if type(f.Surface).__name__=='Plane' and abs(f.CenterOfMass.z-root)<EPS and abs(f.normalAt(0,0).z)>1-EPS)<=EPS for s,v in tabs):continue
  return dict(owner=a,target=b,place=place,root_z_mm=root,lip_z_mm=lipz,tabs=tabs,rest=rest)
 raise Unsupported('Retaining lips are not isolated cantilevers with a common measured anchor plane')

def world(s,place):
 s=clone(s);s.Placement=place.multiply(s.Placement);return s

def install_snap(shapes,op,before,c):
 a,b=c['a'],c['b']
 if a not in before or a in op['instances'] or b not in op['instances']:
  return unavailable('PIPELINE_GAP','reversible_installation',{'reason':'Snap adapter requires fixed tab owner and incoming retained member'})
 try:
  m=snap_tabs(shapes,c);root=m['root_z_mm'];lip=m['lip_z_mm'];attempts=[]
  # Bounded search for a sufficient path. Exhaustion is never a physical NO.
  for delta in (.05,.1,.2,.4,.8,1.6):
   transformed=[];clear=True;checks=[]
   # Conservative swept AABBs prove the independently moving tabs cannot hit
   # one another throughout either simultaneous deformation direction.
   tab_bounds=[]
   for tab,radial in m['tabs']:
    shift=radial*(delta/(lip-root)*(brep_bounds(tab,include_shape_tolerance=False).ZMax-root));bb=brep_bounds(tab)
    ext=clone(tab);ext.translate(shift);bb.add(brep_bounds(ext));tab_bounds.append(bb)
   if any(x.intersect(y) for i,x in enumerate(tab_bounds) for y in tab_bounds[i+1:]):
    attempts.append(dict(lip_displacement_mm=delta,reason='Overlapping conservative tab deformation envelopes; joint proof required'));continue
   for tab,radial in m['tabs']:
    k=delta/(lip-root);matrix=A.Matrix();matrix.A13=k*radial.x;matrix.A23=k*radial.y;matrix.A14=-root*k*radial.x;matrix.A24=-root*k*radial.y
    bent=tab.transformGeometry(matrix)
    if not bent.isValid() or len(bent.Solids)!=1:raise Unsupported('Invalid affine tab deformation')
    transformed.append(bent)
    maxshift=k*(brep_bounds(tab,include_shape_tolerance=False).ZMax-root);direction=m['place'].Rotation.multVec(radial)*maxshift
    tabworld=world(tab,m['place']);tabworld.translate(A.Vector(*before[a]))
    restworld=world(m['rest'],m['place']);restworld.translate(A.Vector(*before[a]))
    obstacles=[('stationary_owner_remainder',restworld)]
    for state,pose in [('approach',op['translation_path'][0]),('recovery',op['translation_path'][-1])]:
     for n,offset in before.items():
      if n==a:continue
      obstacles.append((state+':'+n,shifted(shapes[n],pose if n in op['instances'] else offset)))
     for n in op['instances']:
      if n not in before:obstacles.append((state+':'+n,shifted(shapes[n],pose)))
    for label,obstacle in obstacles:
     cert=pair(tabworld,obstacle,[[0,0,0],list(direction)])
     if cert['verdict']!='YES':clear=False
     checks.append(dict(obstacle=label,certificate=cert))
     if not clear:break
    if not clear:break
   record=dict(lip_displacement_mm=delta,enclosing_translation_checks=checks)
   if clear:
    bent=m['rest']
    for t in transformed:bent=bent.fuse(t)
    if len(bent.Solids)!=1 or not bent.isValid():raise Unsupported('Sheared tabs did not remain attached to their owner')
    changed=dict(shapes);changed[a]=world(bent,m['place'])
    cert=operation(changed,op,before);record['translation']=cert
    if cert['verdict']=='YES':return answer('YES','reversible_installation',dict(connection=c['id'],model='anchored-affine-cantilever-v1',root_z_mm=root,lip_z_mm=lip,tab_count=len(m['tabs']),certificate=record,failed_candidates=attempts,scope='Unit-determinant anchored shear, conservative continuous deformation envelopes, exact translation, inverse shear. No force, torque, strain or cracking claim.'))
   attempts.append(record)
  return unavailable('PIPELINE_GAP','reversible_installation',dict(connection=c['id'],reason='No certified cantilever path in bounded search; alternatives not disproved',attempts=attempts))
 except Unsupported as e:return unavailable('PIPELINE_GAP','reversible_installation',dict(connection=c['id'],reason=str(e)))
