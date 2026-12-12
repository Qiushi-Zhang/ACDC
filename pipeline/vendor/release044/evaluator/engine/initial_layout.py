"""Pipeline168: verify submitted initial poses, never infer exterior arrival.

Purchased-unit identity and assembly chronology remain checked. Starts inside
assembly bounds are allowed; actual material overlap is still a design failure.
"""
from cad_copy import clone
from brep_bounds import bounds as brep_bounds
import copy
import FreeCAD as A,Part
from outcomes import answer,unavailable
from assembly_contract import vec,equal
from typed_registry import BALL_TYPES

def certify(ctx):
 docs=ctx['documents'];plan=docs['assembly_plan.json'];states=plan['initial_states']
 present={n for n,s in states.items() if s['presence']=='present'}
 def gap(reason,**kw):return unavailable('PIPELINE_GAP','initial_layout',dict(reason=reason,**kw))
 def bad(reason,**kw):return unavailable('SUBMISSION_ERROR','initial_layout',dict(reason=reason,**kw))
 if any(not vec(s['offset_mm']) for s in states.values()):return bad('Invalid initial offset')
 if not present<=set(ctx['shapes']):return bad('Initial CAD occurrence absent')
 support=docs.get('rotational_support.json',{});normalized=docs.get('_nominal_extensions',{})
 groups=[];assigned=set();verified_units=[]
 for unit in plan['assembly_units']:
  members=set(unit['members']);here=members&present
  if not members or len(members)!=len(unit['members']) or not members<=set(states) or not members<=set(ctx['shapes']):return bad('Invalid initial unit membership',unit=unit['id'])
  if here and here!=members:return bad('Initial unit is only partly present',unit=unit['id'])
  if assigned&members:return bad('Overlapping initial unit membership',unit=unit['id'])
  if len(members)>1 and (here or unit['kind']=='purchased'):
   if unit['kind']!='purchased':return gap('Custom multi-part initial unit needs independent assembly certificate',unit=unit['id'])
   motor=[m for m in normalized.get('motor_supports',[]) if m['unit']==unit['id'] and {m['rotor'],m['stator']}==members]
   bearing=[b for b in support.get('bearings',[]) if b['type'] in BALL_TYPES and {b['inner_ring']['instance'],b['outer_ring']['instance']}==members]
   if len(motor)+len(bearing)!=1:return gap('Purchased initial unit lacks recognized motor/bearing identity',unit=unit['id'])
   # Nominal unit geometry is separately checked by bearing support. Never
   # use this grouping to waive external seat or rigid-motion checks.
   verified_units.append(unit['id'])
   offsets=[states[n]['offset_mm'] for n in sorted(members)]
   if any(not equal(offsets[0],p) for p in offsets[1:]):return bad('Purchased unit members have different initial offsets',unit=unit['id'])
  if here:groups.append(sorted(members));assigned|=members
 if not present:return answer('YES','initial_layout',dict(present=[],initial_states=copy.deepcopy(states),peeling=[],verified_purchased_units=verified_units,scope='No initially present bodies'))
 groups.extend([[n] for n in sorted(present-assigned)])
 placed=[]
 for members in groups:
  shapes=[]
  for n in members:
   s=clone(ctx['shapes'][n]);s.translate(A.Vector(*states[n]['offset_mm']));shapes.append(s)
  placed.append((members,Part.makeCompound(shapes)))
 checks=[]
 for i,(members,shape) in enumerate(placed):
  obstacles={','.join(ms):other for ms,other in placed[i+1:]}
  checks.append(submitted_pose(shape,[0.,0.,0.],obstacles))
 evidence=dict(present=sorted(present),initial_states=copy.deepcopy(states),verified_purchased_units=verified_units,
  checks=checks,free_space_reachability_checked=False,
  scope='Submitted initial poses only. No arrival path, exterior location or accessibility is assumed proven. Purchased internal geometry, later paths and tools remain separate checks.')
 return answer('NO' if any(c['verdict']=='NO' for c in checks) else 'YES','initial_layout',evidence)


def incoming(shapes,op,before):
 """Check the submitted start of newly introduced bodies; do not plan arrival."""
 from sweep import shifted
 names=sorted(set(op['instances'])-set(before))
 if not names:return answer('YES','incoming_staging',{'reason':'All moving bodies already present','free_space_reachability_checked':False})
 from assembly_geometry import broad,posed,verify_cached,working
 from prismatic_cover import material
 from sweep import VOLUME_EPS
 start=op['translation_path'][0];checks=[]
 for n in names:
  for other,offset in sorted(before.items()):
   if other in op['instances']:continue
   exclusion=broad(shapes[n],shapes[other],start,start,offset)
   volume=0. if exclusion else material(working(posed(shapes[n],start)).common(working(posed(shapes[other],offset))))
   checks.append(dict(member=n,obstacle=other,intersection_volume_mm3=volume,bounds_exclusion=exclusion))
 verify_cached()
 # Each body's positive overlap is a valid failure; for acceptance also bound
 # the group sum by the original per-obstacle compound-volume threshold.
 totals={other:sum(c['intersection_volume_mm3'] for c in checks if c['obstacle']==other) for other in before}
 for other,total in list(totals.items()):
  if total>VOLUME_EPS:
   group=Part.makeCompound([working(posed(shapes[n],start)) for n in names])
   totals[other]=material(group.common(working(posed(shapes[other],before[other]))))
 verify_cached()
 return answer('NO' if any(v>VOLUME_EPS for v in totals.values()) else 'YES','incoming_staging',dict(
  introduced=names,point_mm=list(start),checks=checks,group_overlap_mm3=totals,volume_tolerance_mm3=VOLUME_EPS,
  free_space_reachability_checked=False,scope='Submitted start only; conservative sum of introduced-body intersections'))

def submitted_pose(moving,start,obstacles):
 """Exact nominal endpoint overlap check; boundary touching is permitted.

 This is not proof that the endpoint is reachable from exterior space. That
 unsubmitted history is outside the168 assembly metric by explicit policy.
 """
 import math
 from sweep import shifted,VOLUME_EPS,separated_bounds
 posed=shifted(moving,start);checks=[]
 for n,other in sorted(obstacles.items()):
  if separated_bounds(moving,other,start,start):volume=0.
  else:volume=abs(float(posed.common(other).Volume))
  if not math.isfinite(volume):raise ArithmeticError('Nonfinite submitted-position overlap')
  checks.append(dict(obstacle=n,intersection_volume_mm3=volume))
 return answer('NO' if any(c['intersection_volume_mm3']>VOLUME_EPS for c in checks) else 'YES',
  'submitted_position',dict(point_mm=list(start),checks=checks,volume_tolerance_mm3=VOLUME_EPS,
   free_space_reachability_checked=False,scope='Actual submitted endpoint only; no invented approach or withdrawal'))
