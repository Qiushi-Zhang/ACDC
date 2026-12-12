"""Sufficient installed form-closure certificates from actual opposing patches.

A finite subset of exact contact points can prove restraint: adding the rest of
an actual patch cannot create motion. Failure of that sufficient test is a gap,
not proof of an escape. No designer free_dofs or mechanism name grants locks.
"""
from brep_bounds import bounds as brep_bounds
import math
import numpy as np
import FreeCAD as A
import Part
from support_network import Network
from outcomes import answer,unavailable
EPS=1e-6

def patch_points(f):
 points=[v.Point for v in f.Vertexes]
 # Curved faces get verified interior parameter points; these are exact points
 # on the trimmed face, not a polygon approximation to its collision boundary.
 u0,u1,v0,v1=f.ParameterRange
 for u in np.linspace(u0,u1,9):
  for v in (v0,(v0+v1)/2,v1):
   p=f.valueAt(float(u),float(v))
   if f.distToShape(Part.Vertex(p))[0]<=EPS:points.append(p)
 return points

def certificate(sh,c):
 if c['mechanism']=='split_ring_groove':
  from reversible_installation import ring_connection,Unsupported
  try:c=ring_connection(sh,c)
  except Unsupported as exc:return unavailable('PIPELINE_GAP','installed_form_closure',dict(connection=c['id'],reason=str(exc)))
 a,b=c['a'],c['b'];sa,sb=sh[a],sh[b]
 if len(sa.Solids)!=1 or len(sb.Solids)!=1 or not sa.isValid() or not sb.isValid():
  return unavailable('PIPELINE_GAP','installed_form_closure',{'reason':'Valid single-solid occurrences required'})
 sa,sb=sa.Solids[0],sb.Solids[0]
 overlap=abs(sa.common(sb).Volume)
 if overlap>1e-7:return answer('NO','installed_form_closure',{'connection':c['id'],'overlap_mm3':overlap,'reason':'Installed material interference'})
 net=Network({a:list(sa.CenterOfMass),b:list(sb.CenterOfMass)});patches=[];rows=[]
 net.joint(b,None,[0,0,1],list(sb.CenterOfMass),['tx','ty','tz','rx','ry','rz'],'reference_gauge')
 for i,f in enumerate(sa.Faces,1):
  for j,g in enumerate(sb.Faces,1):
   if not brep_bounds(f).intersect(brep_bounds(g)):continue
   if type(f.Surface).__name__ not in ('Plane','Cylinder') or type(g.Surface).__name__!=type(f.Surface).__name__:continue
   patch=f.common(g)
   if patch.Area<=EPS:continue
   accepted=[]
   for pf in patch.Faces:
    for p in patch_points(pf):
     try:
      uf,vf=f.Surface.parameter(p);ug,vg=g.Surface.parameter(p)
      normal=np.array(list(f.normalAt(uf,vf)));other=np.array(list(g.normalAt(ug,vg)))
     except (ValueError,RuntimeError):continue
     if normal@other>-1+1e-7:continue
     row=net.row(a,b,normal,list(p));row[np.abs(row)<1e-14]=0;net.ub.append(row);accepted.append(dict(point_mm=list(p),normal=normal.tolist()))
   if accepted:patches.append(dict(faces=[a+':Face'+str(i),b+':Face'+str(j)],area_mm2=patch.Area,points=accepted))
 axis=c['frame']['axis'];point=c['frame']['origin_mm']
 allowed=['rz'] if c['mechanism']=='split_ring_groove' else []
 spin_envelope=None
 if allowed:
  from reversible_installation import split_ring,Unsupported
  try:ring=split_ring(sa,c['frame']);volume=abs(ring['envelope'](0).common(sb).Volume)
  except Unsupported as exc:return unavailable('PIPELINE_GAP','installed_form_closure',{'reason':str(exc)})
  spin_envelope=dict(full_annular_rotation_envelope_overlap_mm3=volume)
  if volume>1e-7:
   # The full annulus includes the removed slit: overlap can be a real key,
   # not installed material interference. Require actual all-six-DOF closure;
   # the mechanism declaration itself grants no new constraint.
   allowed=[]
   spin_envelope['mode']='keyed_or_non_axisymmetric_all_six_dof_query'
  else:spin_envelope['mode']='axisymmetric_free_spin_envelope'
 result=net.query(c['id'],a,b,axis,point,allowed)
 evidence=dict(connection=c['id'],spin_envelope=spin_envelope,patches=patches,query=result,rule='Sufficient exact-point unilateral form closure; no friction, force, torque or declared lock credit',locks=[d for d in ('tx','ty','tz','rx','ry','rz') if d not in allowed],axis=axis,point_mm=point)
 if result['verdict']!='YES':
  escape=translation_escape(sh,c,result)
  evidence['finite_motion_check']=escape
  if escape['category'] not in ('ENGINEERING','PIPELINE_GAP'):
   return unavailable(escape['category'],'installed_form_closure',dict(evidence,reason='Finite motion check failed; no design failure inferred'))
  if escape['verdict']=='YES':
   return answer('NO','installed_form_closure',dict(evidence,reason='Verified unwanted finite rigid translation; installed clip lacks hard restraint'))
  return unavailable('PIPELINE_GAP','installed_form_closure',dict(evidence,reason='Contact subset does not certify the requested installed restraint; no finite escape proved'))
 return answer('YES','installed_form_closure',evidence)


def translation_escape(sh,c,query):
 """Sufficient rejection witness only, checked against the entire assembly.

 An infinitesimal contact-subset witness alone never proves physical motion.
 Restrict this adapter to pure translation of this occurrence with its owner
 fixed, then verify a nonzero 0.01mm continuous whole-BRep path. This proves
 unwanted play, not complete removal. Rotating/coupled witnesses remain gaps.
 """
 from sweep import pair
 attempts=[];seen=set()
 for name,w in query.get('unwanted_motion_witnesses',{}).items():
  twists=w['body_twists'];a=twists[c['a']];b=twists[c['b']]
  if any(np.linalg.norm(t)>1e-10 for t in (a['rotation_per_mm'],b['rotation_per_mm'],b['translation'])):continue
  direction=np.asarray(a['translation'],float);length=np.linalg.norm(direction)
  if not np.isfinite(length):raise ArithmeticError('Nonfinite clip motion witness')
  if length<1e-10:continue
  delta=(direction/length*.01).tolist();key=tuple(round(x,12) for x in delta)
  if key in seen:continue
  seen.add(key);checks=[]
  for n,obstacle in sorted(sh.items()):
   if n==c['a']:continue
   proof=pair(sh[c['a']],obstacle,[[0.,0.,0.],delta]);checks.append(dict(obstacle=n,**proof))
   if proof['category'] not in ('ENGINEERING','PIPELINE_GAP'):
    return unavailable(proof['category'],'finite_clip_translation',dict(witness=name,path_mm=[[0,0,0],delta],checks=checks,attempts=attempts))
   if proof['verdict']!='YES':break
  attempt=dict(witness=name,path_mm=[[0,0,0],delta],checks=checks);attempts.append(attempt)
  if len(checks)==len(sh)-1 and all(x['verdict']=='YES' for x in checks):
   return answer('YES','finite_clip_translation',dict(attempt,checked_all_other_occurrences=True,scope='Nonzero unwanted rigid motion under nominal CAD; not a complete removal path'))
 return unavailable('PIPELINE_GAP','finite_clip_translation',dict(attempts=attempts,reason='No verified pure-translation escape; no physical failure inferred'))
