"""Read-only CAD predicates with explicit face bindings. No designer code."""
import math
import bootstrap
bootstrap.activate()
import FreeCAD as A
import Part
from bearing_nominal_cad import seat_pair,patch_pair,interval,cylinder
from outcomes import answer,unavailable
from nominal import nominal_receiver,fit_compatibility,EPS

def measured_seat(a,b,predicate):
    if any(type(f.Surface).__name__!='Cylinder' for f in (a,b)):
        return None,unavailable('PIPELINE_GAP',predicate,{'reason':'Noncylindrical seat needs another measured-interface adapter'})
    try:return seat_pair(a,b),None
    except ValueError as exc:
        # Only explicit, completed geometry measurements are physical witnesses.
        # Unknown kernel exceptions must propagate to the execution-error boundary.
        if str(exc) not in {'Mating cylindrical axes do not coincide','No positive axial seat engagement','Seat faces do not identify opposed male/female surfaces'}:raise
        return None,answer('NO',predicate,{'reason':str(exc)})

def face(shapes,ref):
    owner,index=ref.rsplit(':Face',1);index=int(index)
    if index<1:raise ValueError('One-based face index required')
    return owner,shapes[owner].Faces[index-1]

def contact_surface_centroid(shape):
    """Area centroid of every face in a measured contact intersection.

    OCCT may return a face, shell, or compound for the same surface operation.
    A compound has no CenterOfMass property. Integrate its actual face areas;
    do not use a bounding-box center, solid mass, or an unweighted face average.
    Edges/vertices have zero surface measure and supply no extra restraint.
    """
    weighted=[]
    for f in shape.Faces:
        area=float(f.Area)
        if not math.isfinite(area) or area<0:
            raise ValueError('Invalid measured contact face area')
        if area==0:continue
        center=list(f.CenterOfMass)
        if not all(math.isfinite(x) for x in center):
            raise ValueError('Invalid measured contact face centroid')
        weighted.append((area,center))
    total=math.fsum(a for a,_ in weighted)
    if total<=1e-6 or not math.isfinite(total):
        raise ValueError('No positive measured contact surface')
    if not math.isclose(total,float(shape.Area),rel_tol=1e-10,abs_tol=1e-8):
        raise ValueError('Measured contact surface area does not match its faces')
    return A.Vector(*(math.fsum(a*c[i] for a,c in weighted)/total for i in range(3)))

def fit(shapes,refs):
    _,a=face(shapes,refs[0]);_,b=face(shapes,refs[1]);m,error=measured_seat(a,b,'fit_compatibility')
    if error:return error
    r=fit_compatibility(m['hole_diameter_mm'],m['shaft_diameter_mm'],m['overlap_mm'])
    r['evidence']['face_refs']=refs
    return r

def receiver(shapes,record):
    """Declared nominal insert with measured local engagement geometry.

    The benchmark omits coil/STI manufacture. Remote hole termination is not a
    prerequisite for recognizing this logical feature. Actual installed screw
    penetration is checked separately; declaration cannot override collisions.
    """
    n,f=face(shapes,record['face']);c=cylinder(f)
    if f.Orientation!='Reversed':return answer('NO','nominal_receiver',{'reason':'Receiver surface is not an inward cylinder'})
    if abs(abs(f.ParameterRange[1]-f.ParameterRange[0])-2*math.pi)>1e-7:
        return unavailable('PIPELINE_GAP','nominal_receiver',{'reason':'Split receiver cylinder needs aggregate feature adapter'})
    axis=A.Vector(*record['insertion_axis']);axis.normalize()
    if axis.cross(A.Vector(*c['axis'])).Length>1e-7:
        return answer('NO','nominal_receiver',{'reason':'Receiver and insertion axes differ'})
    lo,hi=interval(f,list(axis));depth=hi-lo
    center=A.Vector(*c['center_mm']);start=center+axis*(lo-center.dot(axis))
    if shapes[n].isInside(start-axis*(10*EPS),EPS,False):
        return answer('NO','nominal_receiver',{'reason':'Declared insertion direction begins behind solid material'})
    r=nominal_receiver(record['thread'],2*c['radius_mm'],depth,record['insert_length_mm'],record['through'])
    r['evidence'].update(face=record['face'],axis=list(axis),
        model_policy='nominal-insert-feature-v1',
        termination={'status':'DECLARED_NOT_GEOMETRICALLY_CERTIFIED',
                     'declared_through':record['through'],
                     'scope':'Remote bore termination does not gate nominal insert recognition; installed screw interference is checked separately.'})
    return r

def receiver_legacy_termination(shapes,record):
    """Finite complete cylindrical hole; through/blind termination measured by ray.

    No shape edits. Split/partial cylinders are a declared adapter gap. Probe is
    only for termination at the centerline; arbitrary blind-bottom surface support
    needs a separately registered adapter.
    """
    n,f=face(shapes,record['face']);c=cylinder(f)
    if f.Orientation!='Reversed':return answer('NO','nominal_receiver',{'reason':'Receiver surface is not an inward cylinder'})
    if abs(abs(f.ParameterRange[1]-f.ParameterRange[0])-2*math.pi)>1e-7:
        return unavailable('PIPELINE_GAP','nominal_receiver',{'reason':'Split receiver cylinder needs aggregate feature adapter'})
    axis=A.Vector(*record['insertion_axis']);axis.normalize()
    if axis.cross(A.Vector(*c['axis'])).Length>1e-7:
        return answer('NO','nominal_receiver',{'reason':'Receiver and insertion axes differ'})
    lo,hi=interval(f,list(axis));depth=hi-lo
    center=A.Vector(*c['center_mm']);start=center+axis*(lo-center.dot(axis))
    if shapes[n].isInside(start-axis*(10*EPS),EPS,False):
        return answer('NO','nominal_receiver',{'reason':'Declared insertion direction begins behind solid material'})
    # End-point occupancy is measured; a blind feature must terminate in material.
    probe=start+axis*(depth+10*EPS)
    blocked=shapes[n].isInside(probe,EPS,False)
    declared_through=record['through']
    termination=dict(blocked_beyond_end=blocked)
    measured_through=not blocked
    if not blocked:
        # Empty just beyond the selected cylinder can be a conical/stepped end.
        # Check both declaration values; never accept a through declaration from
        # this single point alone.
        owner_hi=interval(shapes[n],list(axis))[1]
        tail_start=start+axis*(depth+10*EPS)
        tail_length=max(1.,owner_hi-tail_start.dot(axis)+1.)
        tail=Part.makeCylinder(c['radius_mm']*.5,tail_length,tail_start,axis)
        common=tail.common(shapes[n])
        termination.update(exit_probe_radius_mm=c['radius_mm']*.5,exit_probe_length_mm=tail_length,exit_probe_volume_mm3=common.Volume,owner_axis_max_mm=owner_hi)
        if common.Volume<=1e-7:
            termination['method']='measured_open_central_channel_to_exterior'
        else:
            from receiver_terminal import conical_terminal
            proof=conical_terminal(shapes[n],f,list(axis),c['center_mm'],hi,c['radius_mm'])
            if proof is None:
                return unavailable('PIPELINE_GAP','nominal_receiver',dict(reason='Receiver continues beyond the selected cylindrical face; terminal geometry remains unproved',face=record['face'],declared_through=declared_through,**termination))
            termination['continuation']=proof;measured_through=False
    if measured_through!=declared_through:
        return unavailable('SUBMISSION_ERROR','nominal_receiver',dict(reason='Blind/through declaration disagrees with measured CAD',face=record['face'],declared_through=declared_through,measured_through=measured_through,**termination))
    r=nominal_receiver(record['thread'],2*c['radius_mm'],depth,record['insert_length_mm'],declared_through)
    r['evidence'].update(face=record['face'],axis=list(axis),termination=termination,blocked_beyond_end=blocked)
    return r

def clamp_stack(shapes,record):
    """Verify an ordered local material-contact chain around a tension fastener.

    Chain starts at screw head, passes through each clamped member, and ends at
    the threaded receiver. Every adjacent patch is independently measured from
    CAD. No connection-graph edges, FIXED labels or claimant edges enter the proof.
    This is an ideal installed clamp, not friction/preload/strength calculation.
    """
    screw=record['screw'];receiver_id=record['receiver'];chain=record['members']
    if len(chain)<3 or chain[0]!=screw or chain[-1]!=receiver_id or len(chain)!=len(set(chain)):
        return unavailable('SUBMISSION_ERROR','local_clamp',{'reason':'Simple ordered screw/member/receiver chain required'})
    if record['target'] not in chain[1:]:
        return answer('NO','local_clamp',{'reason':'Claimed retained member absent from clamp stack'})
    if len(record['contact_faces'])!=len(chain)-1:
        return unavailable('SUBMISSION_ERROR','local_clamp',{'reason':'One independently bound contact per adjacent stack pair required'})
    for n in chain:
        if len(shapes[n].Solids)!=1:
            return unavailable('PIPELINE_GAP','local_clamp',{'reason':'This local material-chain adapter requires independently identified single-solid members','member':n})
    sn,sf=face(shapes,record['thread_faces'][0]);rn,rf=face(shapes,record['thread_faces'][1])
    if (sn,rn)!=(screw,receiver_id):return unavailable('SUBMISSION_ERROR','local_clamp',{'reason':'Thread-face endpoints differ from screw/receiver'})
    thread,error=measured_seat(sf,rf,'local_clamp')
    if error:return error
    # No false nominal thread from an oversized radial gap. Thread size and 1D
    # minima are evaluated separately by the nominal hardware certificate.
    if abs(thread['diametral_clearance_mm'])>EPS:
        return answer('NO','local_clamp',{'reason':'Thread envelope mismatch','thread':thread})
    ax=A.Vector(*record['axis']);ax.normalize()
    if ax.cross(A.Vector(*thread['axis'])).Length>1e-7:
        return answer('NO','local_clamp',{'reason':'Clamp axis and threaded engagement differ'})
    patches=[];stations=[]
    for i,pair in enumerate(record['contact_faces']):
        a,af=face(shapes,pair[0]);b,bf=face(shapes,pair[1])
        if (a,b)!=(chain[i],chain[i+1]):return unavailable('SUBMISSION_ERROR','local_clamp',{'reason':'Contact does not bind adjacent stack members'})
        try:m=patch_pair(af,bf)
        except ValueError as e:
            if str(e) not in {'No measured common mating patch','Mating patch normals do not oppose each other'}:raise
            if str(e)=='Mating patch normals do not oppose each other' and any(type(q.Surface).__name__!='Plane' for q in (af,bf)):
                return unavailable('PIPELINE_GAP','local_clamp',{'reason':'Varying curved-patch normals lack a complete opposition certificate','faces':pair,'sample_failure':str(e)})
            return answer('NO','local_clamp',{'reason':str(e),'faces':pair,
                'failure_kind':'DECLARED_CLAMP_CONTACT_INVALID',
                'measured_distance_mm':af.distToShape(bf)[0],
                'measured_common_area_mm2':af.common(bf).Area,
                'correction_requirement':'Bind adjacent clamp members to actual opposing contact faces. Same plane height does not identify the correct shoulder. No replacement face or tightened restraint is inferred.'})
        common=af.common(bf)
        # Require force-bearing normals toward the receiver, not a side contact.
        normals=[]
        for v in common.Vertexes:
            normals.append(af.normalAt(*af.Surface.parameter(v.Point)).dot(ax))
        from clamp_normal import constant_projection
        kind=type(af.Surface).__name__
        projection=constant_projection(kind,list(af.Surface.Axis) if kind in ('Cone','Cylinder') else None,list(ax),normals)
        if projection is None:
            return unavailable('PIPELINE_GAP','local_clamp',{'reason':'Varying curved contact needs a whole-patch compression certificate; sampled normals prove neither pass nor physical failure','faces':pair,'surface_type':kind,'sampled_axis_normals':normals})
        if projection<=1e-7:
            return answer('NO','local_clamp',{'reason':'Constant contact normal projection does not oppose compression along screw axis','faces':pair,'constant_axis_projection':projection})
        center=contact_surface_centroid(common)
        stations.append(center.dot(ax));patches.append(dict(faces=pair,area_mm2=common.Area,axis_normal_min=min(normals),patch_face_count=len(common.Faces),surface_centroid_mm=list(center)))
    # Contacts must progress from head to the receiver reaction surface.
    # A single connected receiver joins this surface to its threaded region.
    if any(b<a-EPS for a,b in zip(stations,stations[1:])):
        return answer('NO','local_clamp',{'reason':'Contact stack reverses direction','stations_mm':stations})
    tlo,thi=interval(rf,list(ax))
    slo,shi=interval(sf,list(ax))
    # A connected receiver may have a raised seat, lead-in, or counterbore.
    # Its threaded region need not begin exactly at the contact plane. Require
    # actual screw/receiver engagement beneath the head. The receiver may extend
    # around the bearing and put its reaction shoulder BELOW the threaded tip;
    # thread position relative to that shoulder does not determine closure.
    engaged_lo=max(tlo,slo,stations[0]);engaged_hi=min(thi,shi)
    if engaged_hi<=engaged_lo+EPS:
        return answer('NO','local_clamp',{'reason':'No installed threaded overlap beneath screw head','stations_mm':stations,'thread_interval_mm':[tlo,thi],'screw_interval_mm':[slo,shi],'engaged_beneath_head_mm':max(0.,engaged_hi-engaged_lo)})
    # Each intermediate member must actually span its incoming/outgoing contacts.
    for i,n in enumerate(chain[1:-1],1):
        lo,hi=interval(shapes[n],list(ax))
        if lo>stations[i-1]+EPS or hi<stations[i]-EPS:
            return answer('NO','local_clamp',{'reason':'Member does not span its load-bearing contacts','member':n})
    return answer('YES','local_clamp',dict(members=chain,patches=patches,thread=thread,stations_mm=stations,installed_thread_overlap_beneath_head_mm=engaged_hi-engaged_lo,
        independent_of_connection_graph=True,grants_full_rigid_constraint=False,
        limits='Axial compression-chain certificate only. Anti-rotation, radial location, screw identity/drive, lateral stability, and preload capacity are separate.'))
