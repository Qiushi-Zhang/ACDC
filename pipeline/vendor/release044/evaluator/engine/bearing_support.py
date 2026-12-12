"""Geometry-derived nominal bearing support. Never trusts claimed FIXED groups.

Full annular bearing proxies, fitted cylindrical seats, actual planar stops and
verified nominal installed clamps. Physical strength, fit force and full-cycle
collision are deliberately separate predicates.
"""
from cad_copy import clone
from brep_bounds import bounds as brep_bounds
import math
import numpy as np
import FreeCAD as A,Part
from cad_predicates import face,measured_seat,clamp_stack,contact_surface_centroid
from bearing_nominal_cad import interval,cylinder,patch_pair
from bearing_nominal_network import BEARING_LOCKS,DOFS,basis
from support_network import MotionNumericalGap,Network
from outcomes import answer,unavailable
EPS=1e-5
class Gap(Exception):pass
class PhysicalNo(Exception):pass

def face_bounds_separate(a,b):
 x,y=brep_bounds(a),brep_bounds(b)
 return any(max(getattr(x,k+'Min')-getattr(y,k+'Max'),getattr(y,k+'Min')-getattr(x,k+'Max'))>EPS for k in ('X','Y','Z'))

def ring_geometry(shapes,b):
 from bearing_proxy import measure_pair
 measured,issues=measure_pair(shapes,b)
 if issues:raise PhysicalNo('Bearing representation violates plain_cylindrical_annuli: '+str(issues))
 axis=np.array(b['axis']['direction']);origin=np.array(b['axis']['origin_mm'])
 rows=measured['rings'];ri,ro=rows
 lo,hi=ri['interval_mm'];start=origin+axis*(lo-origin@axis)
 core=Part.makeCylinder(ro['inner_radius_mm'],hi-lo,A.Vector(*start),A.Vector(*axis)).cut(Part.makeCylinder(ri['outer_radius_mm'],hi-lo,A.Vector(*start),A.Vector(*axis)))
 intrusions=[dict(instance=n,volume_mm3=core.common(s).Volume) for n,s in shapes.items() if n not in {ri['instance'],ro['instance']} and brep_bounds(core).intersect(brep_bounds(s))]
 if any(x['volume_mm3']>1e-7 for x in intrusions):raise PhysicalNo('Foreign material occupies protected rolling-element space: '+str(intrusions))
 return dict(bearing_id=b['bearing_id'],rings=rows,point_mm=(origin+axis*((lo+hi)/2-origin@axis)).tolist(),axis=axis.tolist(),protected_intrusions=intrusions)

def axial_capture(sh,ring,owner,axis,seat_refs,retainers=None):
 """Finite axial travel limits on the same owner for a floating ring.

 Scan opposed planar end/shoulder faces after axial translation; require seat
 engagement to remain positive at both stops. Never credits a loose washer.
 """
 axis=np.array(axis,float);bounds={-1:[],1:[]}
 candidates={n:sh[n] for n in (retainers or [owner])}
 for i,rf in enumerate(sh[ring].Faces,1):
  if type(rf.Surface).__name__!='Plane':continue
  normal=np.array(list(rf.normalAt(0,0)))
  if abs(abs(normal@axis)-1)>1e-7:continue
  sign=1 if normal@axis>0 else -1
  for retainer,body in candidates.items():
   for j,of in enumerate(body.Faces,1):
    if type(of.Surface).__name__!='Plane' or np.array(list(of.normalAt(0,0)))@normal>-1+1e-7:continue
    shift=float((np.array(list(of.CenterOfMass))-list(rf.CenterOfMass))@axis)
    if shift*sign < -EPS:continue
    moved=clone(rf);moved.translate(A.Vector(*(axis*shift)));patch=moved.common(of)
    if patch.Area>1e-6:bounds[sign].append(dict(translation_mm=shift,faces=[ring+':Face'+str(i),retainer+':Face'+str(j)],area_mm2=patch.Area))
 if any(not rows for rows in bounds.values()):return dict(verdict='NO',reason='Floating ring has an open axial escape along its owner; no finite owner shoulder in both directions')
 stops=[min(rows,key=lambda x:abs(x['translation_mm'])) for rows in bounds.values()]
 refs={face(sh,ref)[0]:face(sh,ref)[1] for ref in seat_refs}
 ri=interval(refs[ring],axis.tolist());oi=interval(refs[owner],axis.tolist())
 for stop in stops:
  delta=stop['translation_mm'];stop['seat_overlap_mm']=min(ri[1]+delta,oi[1])-max(ri[0]+delta,oi[0])
 return dict(verdict='YES' if all(x['seat_overlap_mm']>EPS for x in stops) else 'NO',stops=stops,rule='Both finite axial limits retain positive measured cylindrical seat engagement')

def escape_certificate(sh,net,ring,owner,axis,point):
 """Only call an uncaptured float a physical failure with a continuous exit.
 Non-simple motion or a blocked candidate remains an adapter gap, not a NO.
 """
 from axial_escape import certify,restricted_witnesses
 axis=np.array(axis,float);row=net.row(ring,owner,axis,point)
 available=False
 for sign in [-1,1]:
  w=net.motion(row,sign)
  if not w['available']:continue
  available=True
  certificate=certify(sh,net,ring,owner,axis,point,w,sign)
  if certificate is not None:return certificate
  # One blocked LP witness does not exhaust possible relative escape paths.
  # Hold either endpoint only while searching for another feasible witness;
  # the original measured network remains unchanged and validates every path.
  for candidate in restricted_witnesses(net,ring,owner,axis,point,sign):
   certificate=certify(sh,net,ring,owner,axis,point,candidate,sign)
   if certificate is not None:return certificate
 if not available:return dict(verdict='YES',reason='Global measured network prevents ring axial motion relative to owner')
 raise Gap('Floating ring lacks a local stop certificate, but no complete continuous escape was proved; additional retention/motion adapter required')

def evaluate(ctx,args):
 r=args['support'];product_ids={p['instance_id'] for p in ctx['documents']['design_manifest.json']['instances']};sh={n:s for n,s in ctx['shapes'].items() if n in product_ids};si=ctx['documents']['structural_interfaces.json'];evidence=dict(model=r['nominal_model'],seats=[],bearings=[],clamps=[],contacts=[],queries=[],ring_ownership=[])
 realized_failure=False;unresolved_joint_checks=False
 try:
  net=Network({n:list(s.CenterOfMass) for n,s in sh.items()})
  if 'operating_kinematics.json' in ctx['documents']:
   from operating_kinematics170 import build,from_result
   evidence['declared_kinematics']=from_result(ctx)
   realization=ctx['job_results'].get('joint_realization',{})
   evidence['joint_realization']=realization
   if realization.get('status')!='DECIDED':raise Gap('Explicit joint realization could not be verified')
   verified=None
   if realization.get('verdict')=='NO':
    realized_failure=True
    checks=realization.get('evidence',{}).get('checks',[])
    unresolved_joint_checks=any(c.get('verdict') is None for c in checks)
    verified={c['joint'] for c in checks if c.get('kind')=='joint_realization' and c.get('verdict')=='YES'}
    if not verified:raise PhysicalNo('No declared joint has verified physical realization')
    evidence['omitted_declared_joints']=[j['id'] for j in evidence['declared_kinematics']['joints'] if j['id'] not in verified]
   net,_,_=build(ctx['documents']['operating_kinematics.json'],{n:list(s.CenterOfMass) for n,s in sh.items()},verified)
  for n,s in sh.items():
   if len(s.Solids)!=1 or not s.isValid():raise Gap('Each occurrence needs a valid single-solid body adapter: '+n)
  from load_seats168 import inspect as inspect_load_seats
  evidence['required_load_seats']=inspect_load_seats(sh,si)
  evidence['failed_load_seats']=[x for x in evidence['required_load_seats'] if x['verdict']=='NO']
  for n in r['grounded']:net.joint(n,None,[0,0,1],list(sh[n].CenterOfMass),DOFS,'fixture:'+n)
  evidence['supplied_units']=[]
  for unit in ctx['documents'].get('_nominal_extensions',{}).get('motor_supports',[]):
   # Purchased motor internals use the explicitly published ideal revolute
   # model; this grants nothing to a sun gear or external mounting attachment.
   a,b=unit['rotor'],unit['stator'];axis=unit['axis']['direction'];point=unit['axis']['origin_mm']
   for n in [a,b]:
    cylinders=[cylinder(f) for f in sh[n].Faces if type(f.Surface).__name__=='Cylinder']
    if not cylinders:raise Gap('Supplied motor proxy needs a coaxial cylindrical envelope: '+n)
    major=max(cylinders,key=lambda x:x['radius_mm'])
    if np.linalg.norm(np.cross(axis,major['axis']))>1e-7 or np.linalg.norm(np.cross(np.array(point)-major['center_mm'],axis))>EPS:
     raise PhysicalNo('Supplied motor declared axis differs from its measured envelope: '+n)
   net.joint(a,b,axis,point,['tx','ty','tz','rx','ry'],'supplied_motor:'+unit['unit'])
   evidence['supplied_units'].append(dict(unit,model='supplied-motor-revolute-v1',meaning='Ideal purchased motor internal support; no external attachment or internal seat-capacity claim'))
  # Seat locks come only from actual complete coaxial geometry. Fitted surfaces
  # prevent radial motion/tilt and creep under the published ideal nominal rule;
  # they NEVER supply axial retention. Floating cylindrical seats remain possible.
  seat_pairs=set();seat_volumes={};certified_face_pairs=set();unresolved_seat_connections=set()
  for c in si['connections']:
   if c['mechanism']!='interference_fit':continue
   for refs in c['mating_faces']:
    an,af=face(sh,refs[0]);bn,bf=face(sh,refs[1]);m,error=measured_seat(af,bf,'bearing_support')
    if error:
     if error['category']=='ENGINEERING':raise PhysicalNo(error['evidence']['reason'])
     raise Gap(error['evidence']['reason'])
    aggregate=None
    if any(abs(abs(f.ParameterRange[1]-f.ParameterRange[0])-2*math.pi)>1e-7 for f in (af,bf)):
     from split_seat import certificate as split_certificate,SplitSeatGap
     try:aggregate=split_certificate(sh,refs,m)
     except SplitSeatGap as exc:
      unresolved_seat_connections.add(c['id'])
      evidence.setdefault('unresolved_seats',[]).append(dict(connection=c['id'],faces=refs,
        measurements=m,reason=str(exc),certificate_attempt=exc.evidence,granted_constraints=[]))
      continue
     certified_face_pairs.update(frozenset(p['faces']) for p in aggregate['patches'])
    if m['diametral_clearance_mm']>EPS:raise PhysicalNo('Radially loose bearing/retainer seat: '+str(dict(connection=c['id'],**m)))
    from seat_frame import reconcile as reconcile_seat_frame
    try:frame_receipt=reconcile_seat_frame(c,refs,m,EPS)
    except ValueError as exc:
     if str(exc)=='Declared seat direction differs from measured cylinder':raise PhysicalNo('Declared seat frame differs from measured cylinder')
     raise Gap(str(exc))
    if frame_receipt is not None:evidence.setdefault('frame_reconciliations',[]).append(frame_receipt)
    net.joint(an,bn,m['axis'],m['axis_point_mm'],['tx','ty','rx','ry','rz'],'seat:'+c['id'])
    seat_pairs.add(frozenset([an,bn]));certified_face_pairs.add(frozenset(refs))
    if m['diametral_clearance_mm'] < -EPS:
     ia=interval(af,m['axis']);ib=interval(bf,m['axis']);lo=max(ia[0],ib[0]);hi=min(ia[1],ib[1]);av=np.array(m['axis']);origin=np.array(m['axis_point_mm']);start=origin+av*(lo-origin@av)
     allowed=Part.makeCylinder(m['shaft_diameter_mm']/2,hi-lo,A.Vector(*start),A.Vector(*av)).cut(Part.makeCylinder(m['hole_diameter_mm']/2,hi-lo,A.Vector(*start),A.Vector(*av)))
     seat_volumes.setdefault(frozenset([an,bn]),[]).append(allowed)
    evidence['seats'].append(dict(connection=c['id'],faces=refs,measurements=m,aggregate_certificate=aggregate,axial_lock_granted=False))
  for b in r['bearings']:
   if any(b[key]['seat_connection'] in unresolved_seat_connections for key in ('inner_ring','outer_ring')):
    evidence.setdefault('deferred_bearings',[]).append(b['bearing_id'])
    continue
   m=ring_geometry(sh,b);evidence['bearings'].append(m)
   # Validate each seat actually uses the functional bore or outside diameter.
   for key,radialkey in [('inner_ring','inner_radius_mm'),('outer_ring','outer_radius_mm')]:
    attachment=b[key];c=next(c for c in si['connections'] if c['id']==attachment['seat_connection'])
    rf=next(ref for ref in c['mating_faces'][0] if ref.rsplit(':Face',1)[0]==attachment['instance'])
    measured=cylinder(face(sh,rf)[1]);ring=next(x for x in m['rings'] if x['instance']==attachment['instance'])
    if abs(measured['radius_mm']-ring[radialkey])>EPS:raise PhysicalNo('Bearing seat is not on its functional ring surface: '+rf)
   net.joint(b['inner_ring']['instance'],b['outer_ring']['instance'],m['axis'],m['point_mm'],__import__('typed_registry').bearing_locks(b,'submission_contract.json' in ctx['documents']),'bearing:'+b['bearing_id'])
  # An explicit necessary design rule can be disproved before unrelated
  # contact capabilities finish. Keep that witness AND any later gap; do not
  # silently skip the normal contact/motion analysis or add frictional locks.
  from bearing_axial_rule import evaluate as evaluate_axial_isolation
  evidence['bearing_axial_isolation']=evaluate_axial_isolation(sh,evidence['bearings'])
  from bearing_ring_rule148 import evaluate as evaluate_ring_isolation
  evidence['bearing_ring_isolation']=evaluate_ring_isolation(sh,evidence['bearings'])
  # Installed screws are rigid to their receiver only after local head/thread
  # and chain certificates. Clamped members gain axial restraint, never all DOFs.
  from adapters import screw_head,installed_thread,nominal_receiver
  screws={x['id']:x for x in si.get('installed_screws',[])};inserts={x['id']:x for x in si.get('nominal_inserts',[])}
  secured=set();conical_pairs=[];failed_hardware=set();clamp_failures=[]
  for stack in si.get('clamp_stacks',[]):
   screw=screws[stack['screw']];insert=inserts[screw['insert_id']]
   checks=[clamp_stack(sh,stack),screw_head(ctx,screw['head']),nominal_receiver(ctx,insert),installed_thread(ctx,dict(screw['thread'],insert_offset_mm=insert['installed_offset_mm'],insert_length_mm=insert['insert_length_mm']))]
   evidence['clamps'].append(dict(id=stack['id'],certificates=checks))
   for check in checks:
    if check['category']!='ENGINEERING':raise Gap(str(check))
   failed=[check for check in checks if check['verdict']=='NO']
   if failed:
    failed_hardware.add(stack['screw'])
    clamp_failures.append(dict(id=stack['id'],failed_checks=failed,granted_constraints=[]))
    evidence['failed_clamps']=clamp_failures
    # A failed tightening certificate grants no screw/clamp restraint. Continue
    # measuring the actual remaining contacts, retaining the engineering NO.
    continue
   certified_face_pairs.update(frozenset(pair) for pair in stack['contact_faces'])
   certified_face_pairs.add(frozenset(stack['thread_faces']))
   axis=np.array(stack['axis'],float);axis/=np.linalg.norm(axis);point=cylinder(face(sh,stack['thread_faces'][0])[1])['center_mm']
   net.joint(stack['screw'],stack['receiver'],axis,point,DOFS,'installed_screw:'+stack['screw']);secured.add(stack['screw'])
   for n in stack['members'][1:-1]:net.joint(n,stack['receiver'],axis,point,['tz'],'clamp:'+stack['id'])
   for pair in stack['contact_faces']:
    a,af=face(sh,pair[0]);b,bf=face(sh,pair[1])
    if 'Cone' in (type(af.Surface).__name__,type(bf.Surface).__name__):conical_pairs.append((pair,a,b,af,bf))
  if set(r['hardware'])-secured-failed_hardware:raise Gap('Hardware without independently certified local retention stack')
  # Certified cone faces must not be silently skipped by the later contact
  # scan: axial clamp restraint plus a full conical annulus prevents lateral
  # translation and tilt without granting frictional torque capacity.
  from conical_contact import certificate as cone_certificate,ConicalGap
  cone_null=net.null();evidence['conical_contacts']=[];seen_cones=set()
  for pair,a,b,af,bf in conical_pairs:
   if frozenset(pair) in seen_cones:continue
   seen_cones.add(frozenset(pair))
   try:proof=cone_certificate(net,cone_null,a,b,af,bf)
   except ConicalGap as exc:raise Gap(str(exc))
   evidence['conical_contacts'].append(dict(faces=pair,**proof))
   net.joint(a,b,proof['axis'],proof['point_mm'],proof['locks'],'measured_conical_contact:'+str(pair))
  from stationary_certificate import optional_certificate as stationary_certificate
  evidence['stationary_certificate']=stationary_certificate(net,r['stationary'],r['grounded'][0])
  if unresolved_seat_connections:
   raise Gap('One or more fitted seats lack a complete radial/tilt certificate')
  evidence['form_closure']=[];form_pairs=set()
  from form_closure import certificate
  for c in si['connections']:
   if c['id'] not in {x['connection'] for x in ctx['documents'].get('_nominal_extensions',{}).get('compliant_connections',[])}:continue
   proof=certificate(sh,c);evidence['form_closure'].append(proof)
   if proof['category']=='ENGINEERING' and proof['verdict']=='YES':
    m=proof['evidence'];net.joint(c['a'],c['b'],m['axis'],m['point_mm'],m['locks'],'measured_form_closure:'+c['id'])
    form_pairs.add(frozenset([c['a'],c['b']]))
  # Collect every clip outcome before deciding. A supported failed mandatory
  # connection suffices to reject support; retain any other capability gaps.
  # Actual execution/integrity errors still take precedence over design failure.
  errors=[p for p in evidence['form_closure'] if p['category'] not in ('ENGINEERING','PIPELINE_GAP')]
  if errors:return unavailable('EXECUTION_ERROR','bearing_support',dict(evidence,reason='Clip certificate execution failed'))
  failures=[p for p in evidence['form_closure'] if p['verdict']=='NO']
  if failures:raise PhysicalNo('Installed compliant connection has verified interference or unwanted finite motion: '+', '.join(p['evidence']['connection'] for p in failures))
  gaps=[p for p in evidence['form_closure'] if p['category']!='ENGINEERING']
  if gaps:raise Gap('Installed clip restraint unresolved for one or more connections; see form_closure evidence')
  # Geometry, not hardware role or clamp validity, determines ordinary
  # frictionless cylindrical contact. Discover complete bands before computing
  # either nullspace; the retention proof must still exclude bearing ties.
  # Gear contacts and compliant form-closure pairs retain their own models.
  from cylindrical_contact import measure as cylinder_contact,CylindricalGap
  gear_contact_pairs={frozenset([c['a'],c['b']]) for c in si['connections'] if c['mechanism']=='gear_mesh'}
  if failed_hardware:evidence['cylindrical_contacts']=[]  # preserve prior empty evidence
  for i,a in enumerate(sorted(sh)):
   for b in sorted(sh)[i+1:]:
    if frozenset([a,b]) in gear_contact_pairs|form_pairs or face_bounds_separate(sh[a],sh[b]):continue
    for ai,af in enumerate(sh[a].Faces,1):
     if type(af.Surface).__name__!='Cylinder':continue
     for bi,bf in enumerate(sh[b].Faces,1):
      if type(bf.Surface).__name__!='Cylinder' or face_bounds_separate(af,bf):continue
      refs=[a+':Face'+str(ai),b+':Face'+str(bi)]
      if frozenset(refs) in certified_face_pairs or af.common(bf).Area<=1e-6:continue
      try:proof=cylinder_contact(af,bf)
      except CylindricalGap:
       # A failed sufficient certificate grants nothing. The complete contact
       # audit below still checks redundancy or reports an unsupported patch.
       continue
      net.joint(a,b,proof['axis'],proof['point_mm'],proof['locks'],'measured_cylindrical_contact:'+str(refs))
      certified_face_pairs.add(frozenset(refs));evidence.setdefault('cylindrical_contacts',[]).append(dict(faces=refs,**proof))
  independent=Network({n:list(s.CenterOfMass) for n,s in sh.items()})
  independent_ring_joints=set()
  if 'operating_kinematics.json' in ctx['documents']:
   ring_ids={b[k]['instance'] for b in r['bearings'] for k in ('inner_ring','outer_ring')}
   operating=ctx['documents']['operating_kinematics.json']
   independent_ring_joints={j['id'] for j in operating['joints']+operating['closure_joints'] if {j['parent'],j['child']}&ring_ids}
  independent.eq=[row for row,label in zip(net.eq,net.labels) if not label.startswith('bearing:')
    and not any(label.startswith('declared_joint170:'+k+':') for k in independent_ring_joints)]
  retention_null=independent.null()
  # Scan actual planar contact patches, including undeclared integral shoulders.
  # The patch centroid is an EXACT axial-contact row only when all pointwise
  # variations vanish on the verified bilateral motion space; otherwise stop.
  from contact_index import ContactIndex
  contact_index=ContactIndex(sh,EPS)
  null=net.null();names=sorted(sh);evidence['unilateral_conical_contacts']=[];evidence['line_contacts']=[];evidence['circular_contacts']=[];evidence['edge_contacts168']=[];evidence['redundant_contacts']=[];redundant_pairs=set()
  gear_pairs={frozenset([c['a'],c['b']]) for c in si['connections'] if c['mechanism']=='gear_mesh'}
  for i,a in enumerate(names):
   for b in names[i+1:]:
    if face_bounds_separate(sh[a],sh[b]) or not contact_index.intersects_or_touches(a,b):continue
    key=frozenset([a,b])
    if key in gear_pairs:continue  # gear contact is not credited as a support bearing
    overlap=sh[a].common(sh[b])
    for allowed in seat_volumes.get(key,[]):overlap=overlap.cut(allowed)
    if overlap.Volume>1e-7:raise PhysicalNo('Material interference outside a verified fitted seat: '+a+'/'+b)
    if key in form_pairs:continue
    from redundant_contact import certificate as redundant_certificate
    redundant=redundant_certificate(net,null,a,b,sh)
    if redundant:
     evidence['redundant_contacts'].append(redundant);redundant_pairs.add(key);continue
    recognized=False;covered_areas=[]
    for ai,af in enumerate(contact_index.faces[a],1):
     for bi,bf in enumerate(contact_index.faces[b],1):
      if face_bounds_separate(af,bf):continue
      refs=frozenset([a+':Face'+str(ai),b+':Face'+str(bi)])
      patch=af.common(bf)
      if patch.Area>1e-6:covered_areas.append(patch)
      if refs in certified_face_pairs:recognized=True;continue
      if patch.Area<=1e-6:continue
      if type(af.Surface).__name__=='Cylinder' and type(bf.Surface).__name__=='Cylinder':
       from cylinder_patch_oracle import measure as measure_cylinder_patch
       try:proof=measure_cylinder_patch(net,a,b,af,bf,sorted(refs))
       except ValueError as exc:
        evidence.setdefault('unresolved_contact_patches',[]).append(dict(
          adapter='cylinder_patch_oracle',faces=sorted(refs),
          surface_types=[type(f.Surface).__name__ for f in (af,bf)],
          measured_common_area_mm2=float(patch.Area),
          boundary_curve_types=sorted(type(edge.Curve).__name__ for edge in patch.Edges),
          reason=str(exc),granted_constraints=[],physical_geometry_changed=False))
        raise Gap('Unilateral cylindrical contact: '+str(sorted(refs))+': '+str(exc))
       net.planar_patches.append(proof);evidence.setdefault('unilateral_cylindrical_contacts',[]).append(proof);recognized=True;continue
      if type(af.Surface).__name__=='Cone' and type(bf.Surface).__name__=='Cone':
       from cone_patch_oracle import measure as measure_cone
       try:proof=measure_cone(net,a,b,af,bf,sorted(refs))
       except ValueError as exc:
        evidence.setdefault('unresolved_contact_patches',[]).append(dict(
          adapter='cone_patch_oracle',faces=sorted(refs),
          surface_types=[type(f.Surface).__name__ for f in (af,bf)],
          measured_common_area_mm2=float(patch.Area),
          boundary_curve_types=sorted(type(edge.Curve).__name__ for edge in patch.Edges),
          reason=str(exc),granted_constraints=[],physical_geometry_changed=False))
        raise Gap('Unilateral conical contact: '+str(sorted(refs))+': '+str(exc))
       net.planar_patches.append(proof);evidence['unilateral_conical_contacts'].append(proof);recognized=True;continue
      if type(af.Surface).__name__!='Plane' or type(bf.Surface).__name__!='Plane':raise Gap('Undeclared/nonplanar support contact needs an adapter: '+str(sorted(refs)))
      recognized=True
    # A recognized face does not waive a separate edge elsewhere on this pair.
    # Interference-fit volume uses its existing dedicated nominal law.
    if recognized and key not in seat_volumes:
     from material_edge168 import measure as measure_edge,EdgeGap
     try:
      patches,record=measure_edge(net,a,b,sh,covered_areas)
      evidence.setdefault('contact_locus_coverage168',[]).append(record)
      if patches:
       net.planar_patches.extend(patches);evidence['edge_contacts168'].append(dict(record,patches=patches))
     except EdgeGap as exc:raise Gap('Area/edge contact partition: '+a+'/'+b+': '+str(exc))
    if not recognized and key not in seat_pairs:
     from line_contact import measure,ContactGap
     try:proofs=measure(sh[a],sh[b],face_bounds_separate)
     except ContactGap as exc:
      from material_edge168 import measure as measure_edge,EdgeGap
      try:
       patches,record=measure_edge(net,a,b,sh)
       net.planar_patches.extend(patches);evidence['edge_contacts168'].append(dict(record,patches=patches))
      except EdgeGap as edge_error:
       from rotational_contact149 import certificate as rotational_certificate
       rotational=rotational_certificate(net,null,a,b,sh)
       if rotational is None:raise Gap('Edge/point contact outside complete certified scope: '+a+'/'+b+': '+str(edge_error))
       evidence['circular_contacts'].append(rotational)
      proofs=[]
     for proof in proofs:
      proof.update(instances=[a,b],faces=[a+':Face'+str(proof['face_indices'][0]),b+':Face'+str(proof['face_indices'][1])])
      for point in proof['endpoints_mm']:net.ub.append(net.row(a,b,proof['normal'],point))
      evidence['line_contacts'].append(proof)

  for i,a in enumerate(names):
   for b in names[i+1:]:
    if face_bounds_separate(sh[a],sh[b]) or not contact_index.intersects_or_touches(a,b):continue
    if frozenset([a,b]) in form_pairs|redundant_pairs:continue
    for ai,af in enumerate(contact_index.faces[a],1):
     if type(af.Surface).__name__!='Plane':continue
     for bi,bf in enumerate(contact_index.faces[b],1):
      if type(bf.Surface).__name__!='Plane' or face_bounds_separate(af,bf):continue
      patch=af.common(bf)
      if patch.Area<=1e-6:continue
      point=np.array(list(contact_surface_centroid(patch)));normal=np.array(list(af.normalAt(0,0)));other=np.array(list(bf.normalAt(0,0)))
      if normal@other>-1+1e-7:continue
      tangent=basis(normal)[:2];row=net.row(a,b,normal,point)
      net.ub.append(row);evidence['contacts'].append(dict(faces=[a+':Face'+str(ai),b+':Face'+str(bi)],point_mm=point.tolist(),normal=normal.tolist(),area_mm2=patch.Area,rule='relative approach <= 0'))
  from planar_contact import resolve as resolve_planar
  evidence['distributed_planar_contacts']=resolve_planar(net,evidence['contacts'])
  if evidence['distributed_planar_contacts']['unresolved']:
   from planar_patch_oracle import measure as measure_planar_patch
   pending={tuple(refs) for refs in evidence['distributed_planar_contacts']['unresolved']}
   try:net.planar_patches.extend([measure_planar_patch(net,sh,c) for c in evidence['contacts'] if tuple(c['faces']) in pending])
   except ValueError as exc:raise Gap('Complete distributed planar boundary unavailable: '+str(exc))
   evidence['distributed_planar_contacts']['boundary_oracles']=net.planar_patches
   evidence['distributed_planar_contacts']['unresolved']=[]
  if 'submission_contract.json' in ctx['documents']:
   from retention_claims import evaluate as evaluate_claims
   try:evidence['declared_retention_checks']=evaluate_claims(net,sh,ctx['documents'],r,evidence['bearings'])
   except ValueError as exc:raise Gap('Declared retention claim: '+str(exc))
  ground=r['grounded'][0]
  def support_query(identity,a,b,axis,point,allowed=(),require_spin=False):
   try:return net.query(identity,a,b,axis,point,allowed,require_spin)
   except MotionNumericalGap as exc:
    return dict(id=identity,a=a,b=b,verdict=None,reason=str(exc))
  for n in r['stationary']:
   evidence['queries'].append(support_query('stationary:'+n,n,ground,[0,0,1],list(sh[n].CenterOfMass)))
  for q in r['rotating']:
   evidence['queries'].append(support_query(q['id'],q['instance'],q['reference'],q['axis']['direction'],q['axis']['origin_mm'],['rz'],True))
  for b,m in zip(r['bearings'],evidence['bearings']):
   for key in ['inner_ring','outer_ring']:
    a=b[key];allowed=['tz'] if a['axial_mode']=='floating' else []
    result=support_query('ring:'+a['instance'],a['instance'],a['owner'],m['axis'],m['point_mm'],allowed)
    if result['verdict'] is None:
     evidence['ring_ownership'].append(result)
     continue
    if a['axial_mode']=='floating':
     c=next(c for c in si['connections'] if c['id']==a['seat_connection'])
     owner=a['owner'];retainers=[]
     for n in sh:
      if n==a['instance']:continue
      if all(np.linalg.norm(independent.row(n,owner,np.eye(3)[i%3],np.array(m['point_mm']),i>=3)@retention_null)<=1e-8 for i in range(6)):retainers.append(n)
     result['finite_axial_capture']=axial_capture(sh,a['instance'],owner,m['axis'],c['mating_faces'][0],retainers)
     result['finite_axial_capture']['independently_secured_retainers']=retainers
     if result['finite_axial_capture']['verdict']=='NO':
      try:
       exit_result=escape_certificate(sh,net,a['instance'],owner,m['axis'],m['point_mm']);result['axial_exit']=exit_result
       if exit_result['verdict']=='NO':result['verdict']='NO'
      except Gap as exc:
       # A finite-path search gap does not erase the independently completed
       # instantaneous network or a different measured failure of this ring.
       result['axial_exit']=dict(verdict=None,category='PIPELINE_GAP',reason=str(exc))
       result['unresolved_subchecks']=['finite_axial_retention']
       if result['verdict']!='NO':result['verdict']=None
    result['declared_axial_mode']=a['axial_mode']
    result['finding_scope']='Instantaneous nominal ownership; not a finite escape proof'
    if a['axial_mode']=='located' and any(k.startswith('tz') for k in result['unwanted_motion_witnesses']):
     c=next(c for c in si['connections'] if c['id']==a['seat_connection'])
     owner=a['owner'];retainers=[]
     for n in sh:
      if n==a['instance']:continue
      if all(np.linalg.norm(independent.row(n,owner,np.eye(3)[i%3],np.array(m['point_mm']),i>=3)@retention_null)<=1e-8 for i in range(6)):retainers.append(n)
     travel=axial_capture(sh,a['instance'],owner,m['axis'],c['mating_faces'][0],retainers)
     result['axial_travel_audit']=dict(classification='BOUNDED_AXIAL_CLEARANCE' if travel['verdict']=='YES' else 'FINITE_CAPTURE_NOT_ESTABLISHED',
       geometry=travel,independently_secured_retainers=retainers,
       limitation='No geometry is moved or contact activated for FEM; declared located-mode verdict is unchanged')
    evidence['ring_ownership'].append(result)
  # A bearing support claim cannot substitute rubbing thrust faces for a
  # rolling interface. Seats are already no-creep; test the measured planar
  # contacts for relative spin after applying the entire support network.
  rubbing=[]
  for contact in evidence['contacts']:
   a,b=[ref.rsplit(':Face',1)[0] for ref in contact['faces']]
   row=net.row(a,b,contact['normal'],contact['point_mm'],True)
   for sign in [-1,1]:
    witness=net.motion(row,sign)
    if witness['available']:
     rubbing.append(dict(faces=contact['faces'],reason='Relative spin at material contact bypasses rolling support',witness=witness));break
  # A line contact is rubbing only with feasible relative rotation AND
  # tangential slip while normal contact is maintained. Any proposed combined
  # witness is rechecked because edge-contact modes need not form a convex set.
  for contact in evidence['line_contacts']:
   a,b=contact['instances'];normal=contact['normal'];ends=contact['endpoints_mm'];point=(np.array(ends[0])+ends[1])/2
   hold=[net.row(a,b,normal,p) for p in ends]
   rotation=None;slip=None
   for direction in np.eye(3):
    for sign in (-1,1):
     w=net.motion(net.row(a,b,direction,point,True),sign,hold)
     if w['available']:rotation=dict(direction=direction.tolist(),sign=sign,witness=w);break
    if rotation:break
   if rotation:
    for direction in basis(normal)[:2]:
     for endpoint in ends:
      for sign in (-1,1):
       w=net.motion(net.row(a,b,direction,endpoint),sign,hold)
       if w['available']:slip=dict(direction=direction.tolist(),point_mm=endpoint,sign=sign,witness=w);break
      if slip:break
     if slip:break
   if rotation and slip:
    from edge_rubbing168 import combine
    combination=combine(net,rotation['witness'],slip['witness'],net.row(a,b,rotation['direction'],point,True),net.row(a,b,slip['direction'],slip['point_mm']))
    if combination is None:evidence.setdefault('unresolved_rubbing',[]).append(dict(faces=contact['faces'],reason='Separate rotation/slip witnesses do not prove coexistence across contact modes'))
    else:rubbing.append(dict(faces=contact['faces'],reason='Measured line contact permits simultaneous rotation and tangential slip without separation; bypasses rolling support',rotation=rotation,slip=slip,coexistence=combination))
  # Full conical contact with zero normal velocity at every angle can still
  # permit axial spin. Report the resulting material slip, never a bearing.
  for contact in evidence['unilateral_conical_contacts']:
   a,b=contact['instances'];g=contact['geometry']
   hold=[np.asarray(row) for station in contact['stations'] for row in station['rows']]
   row=net.row(a,b,g['axis'],g['point_mm'],True)
   for sign in (-1,1):
    witness=net.motion(row,sign,hold)
    if witness['available']:
     rubbing.append(dict(faces=contact['faces'],reason='Full conical material contact permits axial spin and tangential slip without separation; bypasses rolling support',witness=witness));break
  for contact in evidence.get('unilateral_cylindrical_contacts',[]):
   a,b=contact['instances']
   hold=[np.asarray(row) for band in contact['bands'] for station in band['stations'] for row in station['rows']]
   row=net.row(a,b,contact['axis'],contact['point_mm'],True)
   for sign in (-1,1):
    witness=net.motion(row,sign,hold)
    if witness['available']:
     rubbing.append(dict(faces=contact['faces'],reason='Measured cylindrical material contact permits axial spin without separation; bypasses rolling support',witness=witness));break
  # Coaxial edge certificates do not exempt nominal material slip. Hold
  # axial translation at zero; obtain a globally feasible spin witness after
  # every other contact is included. A complete measured circle persists.
  for contact in evidence['circular_contacts']:
   a,b=contact['instances'];axis=contact['axis'];point=contact['point_mm']
   hold=[net.row(a,b,axis,point)]
   for sign in (-1,1):
    witness=net.motion(net.row(a,b,axis,point,True),sign,hold)
    if witness['available']:
     rubbing.append(dict(instances=[a,b],circles=contact['circles'],reason='Complete circular material contact permits coaxial spin and tangential slip without axial separation; bypasses rolling support',witness=witness,physical_friction_or_pressure_claim=False));break
  from edge_rubbing168 import inspect as inspect_edge_rubbing
  edge_rubbing,edge_unknown=inspect_edge_rubbing(net,evidence['edge_contacts168'])
  rubbing.extend(edge_rubbing);evidence.setdefault('unresolved_rubbing',[]).extend(edge_unknown)
  evidence['contact_index_statistics']=contact_index.statistics
  evidence['rubbing_contacts']=rubbing
  evidence['matrix']=dict(bodies=net.names,length_scale_mm=net.scale,equalities=[x.tolist() for x in net.eq],unilateral_rows=[x.tolist() for x in net.ub],equality_labels=net.labels)
  if 'operating_kinematics.json' in ctx['documents']:
   evidence['matrix']['model']='realized-joints-plus-measured-contact170'
   evidence['matrix']['provenance']='Declared ideal joints after local realization checks, plus measured contact restrictions; not a geometry-only inference'
  if net.planar_patches:evidence['matrix']['planar_patches']=net.planar_patches
  evidence['limits']='Infinitesimal nominal support, ideal fitted ring anti-creep and ideal installed screw retention. No fit/preload capacity, life, assembly feasibility, gear-driven kinematics or full-cycle collision claim.'
  failed=realized_failure or evidence.get('failed_load_seats') or evidence['bearing_ring_isolation']['violations'] or evidence['bearing_axial_isolation']['violations'] or clamp_failures or rubbing or any(q['verdict']=='NO' for q in evidence['queries']+evidence['ring_ownership']+evidence.get('declared_retention_checks',[]))
  if realized_failure and (evidence.get('unresolved_rubbing') or unresolved_joint_checks):
   evidence.pop('matrix',None)
   evidence['incomplete_network_reason']='Unclassified contact or joint realization prevents complete occurrence credit'
  if not failed and evidence.get('unresolved_rubbing'):
   return unavailable('PIPELINE_GAP','bearing_support',dict(evidence,reason='Additional edge rubbing mode is not fully classified; measured motion matrix retained'))
  if not failed and any(q['verdict'] is None for q in evidence['queries']+evidence['ring_ownership']+evidence.get('declared_retention_checks',[])):
   return unavailable('PIPELINE_GAP','bearing_support',dict(evidence,reason='A measured support, finite retention or declared signed check remains unresolved; completed evidence retained'))
  return answer('NO' if failed else 'YES','bearing_support',evidence)
 except PhysicalNo as exc:
  evidence['reason']=str(exc);return answer('NO','bearing_support',evidence)
 except Gap as exc:
  evidence['reason']=str(exc)
  # A valid subset can prove stationary bodies even when an unrelated contact
  # lacks support. Never use this to grant spin, strength or a complete matrix.
  if 'stationary_certificate' not in evidence:
   from stationary_certificate import optional_certificate
   evidence['stationary_certificate']=optional_certificate(net,r['stationary'],r['grounded'][0])
  if evidence.get('bearing_ring_isolation',{}).get('violations') or evidence.get('bearing_axial_isolation',{}).get('violations'):
   evidence['incomplete_network_reason']=str(exc)
   evidence['decisive_failure']=evidence.get('bearing_ring_isolation',{}).get('policy_id','bearing-axial-ring-isolation-v1')
   evidence['measurement_coverage_complete']=False
   return answer('NO','bearing_support',evidence)
  if realized_failure or evidence.get('failed_load_seats') or (evidence.get('failed_clamps') and not evidence.get('unresolved_seats')):
   evidence['incomplete_network_reason']=str(exc)
   return answer('NO','bearing_support',evidence)
  return unavailable('PIPELINE_GAP','bearing_support',evidence)
