"""Measured nominal screw/metal-insert engagement, head seat and tip clearance.

Smooth cylinders represent matched catalog threads under the fixed pilot rule.
This local final-pose certificate does not establish tightening/press installation,
receiver retention, clamp preload, joint capacity, or assembly holding.
"""
import math
from common import finding
from tool_access import vector


def source_values(procurement,identity,keys):
    items=[i for i in procurement.get('items',[]) if i.get('status')=='PASS'
           and [identity] in i.get('unit_groups',[])]
    if len(items)!=1:return None
    item=items[0];values=(item.get('interpretation') or {}).get('dimensions_mm',{})
    evidence={e.get('dimension') for e in item.get('retrieved_evidence',[])}
    if any(k not in evidence or not isinstance(values.get(k),(int,float)) or isinstance(values[k],bool)
           or not math.isfinite(values[k]) or values[k]<=0 for k in keys):return None
    return {k:values[k] for k in keys}


def engagement_interval(male,female,diameter):
    """Numerical roundoff allowance only; no physical tolerance on >=1D."""
    low=max(male[0],female[0]);high=min(male[1],female[1])
    allowance=32*max(math.ulp(x) for x in [*male,*female,diameter])
    length=max(0.,high-low)
    return dict(**finding(length>=diameter-allowance,'Actual nominal metal engagement >=1.0D' if length>=diameter-allowance else 'Actual nominal metal engagement is below 1.0D',True),
                engagement_mm=length,minimum_mm=diameter,interval_mm=[low,high],roundoff_allowance_mm=allowance)


def receiver_references(identity,operation,connections,metadata):
    """Reuse existing body/mating/hardware relationships; these are intent only."""
    candidates=set(operation.get('contacts',[]))
    for c in connections:
        members={c.get('a'),c.get('b'),*c.get('hardware',[])}
        if identity in members:candidates.update(members)
    return sorted(i for i in candidates if i in metadata and 'INSERT' in metadata[i].get('roles',[]))


def operations(plan,sequence,parts,metadata,connections,procurement):
    from assembly import shifted
    steps={s['operation']:s for s in sequence.get('steps',[])};checks=[]
    for op in plan.get('operations',[]):
        if op.get('action')!='fasten':continue
        ids=op.get('instances',[]);step=steps.get(op.get('id'),{});poses=step.get('after',{})
        if len(ids)!=1 or ids[0] not in metadata or 'FASTENER' not in metadata[ids[0]].get('roles',[]):
            result=finding(False,'Local screw-seating adapter requires one measured fastener occurrence')
        elif step.get('path_valid') is not True or any(i not in parts or offset is None for i,offset in poses.items()):
            result=finding(False,'Known continuous operation poses required for screw seating')
        else:
            candidates=receiver_references(ids[0],op,connections,metadata)
            if len(candidates)!=1 or candidates[0] not in poses:
                result=finding(False,'Unique present insert receiver is not identified by the existing mating/hardware relationships',screw=ids[0],candidate_inserts=candidates)
            else:
                result=audit({i:shifted(parts[i],offset) for i,offset in poses.items()},ids[0],candidates[0],op.get('tool_axis'),metadata,procurement)
        checks.append(dict(operation=op.get('id'),**result))
    return dict(operations=checks,
                scope='Local nominal fastener final-pose diagnostics only; multi-receiver groups and exempt motor mounting require separate mapping. Not full A4 or a new penalty on exempt motor engagement.')


def audit(parts,screw_id,insert_id,axis,metadata,procurement):
    import FreeCAD as A
    from translation_contacts import interval
    if screw_id==insert_id or any(i not in parts or i not in metadata for i in [screw_id,insert_id]):
        return finding(False,'Distinct measured screw and insert occurrences are required')
    context=dict(screw=screw_id,insert=insert_id)
    if not vector(axis) or math.hypot(*axis)<1e-12:return finding(False,'Finite nonzero screw axis required',**context)
    sm,im=metadata[screw_id],metadata[insert_id]
    if 'FASTENER' not in sm.get('roles',[]) or 'INSERT' not in im.get('roles',[]):
        return finding(False,'Adapter requires a screw and a separate metal helical insert',**context)
    if any(m.get('material') not in ['steel','aluminum','brass'] for m in [sm,im]):
        return finding(False,'Both threaded members require a fixed-rule metal material',**context)
    if sm.get('nominal_thread') not in ['M2','M3'] or im.get('nominal_thread')!=sm['nominal_thread']:
        return finding(False,'Matching allowed nominal M2/M3 thread intent is absent',**context)
    diameter=float(sm['nominal_thread'][1:])
    sd=source_values(procurement,screw_id,['diameter','thread_pitch','thread_length'])
    rd=source_values(procurement,insert_id,['diameter','thread_pitch','length'])
    if sd is None or rd is None:
        return finding(False,'Matched catalog diameter/pitch and screw threaded length/insert installed length evidence is missing',**context)
    if any(abs(d['diameter']-diameter)>1e-5 for d in [sd,rd]) or abs(sd['thread_pitch']-rd['thread_pitch'])>1e-7:
        return finding(False,'Retrieved screw/insert nominal diameters or pitches do not match',True,**context)
    axis=A.Vector(*axis);axis.normalize();screw,insert=parts[screw_id],parts[insert_id]
    def cylinders(shape,orientation):
        rows=[]
        for i,f in enumerate(shape.Faces,1):
            surf=f.Surface
            if type(surf).__name__!='Cylinder' or f.Orientation!=orientation:continue
            if abs(abs(surf.Axis.dot(axis))-1)>1e-7 or abs(2*surf.Radius-diameter)>1e-5:continue
            lo,hi=interval(f,axis)
            if hi-lo<=1e-7 or abs(f.Area-2*math.pi*surf.Radius*(hi-lo))>1e-6:continue
            rows.append((i,f,lo,hi))
        return rows
    males=cylinders(screw,'Forward');females=cylinders(insert,'Reversed')
    if len(males)!=1 or len(females)!=1:
        return finding(False,'Unique full nominal cylindrical screw shank and insert bore are required; split/noncanonical faces need another adapter',**context)
    mi,m,ml,mh=males[0];fi,f,fl,fh=females[0]
    if (m.Surface.Center-f.Surface.Center).cross(axis).Length>1e-7:
        return finding(False,'Measured screw and insert thread axes are not coincident',True,**context)
    if abs((fh-fl)-rd['length'])>.05:
        return finding(False,'Measured insert bore length differs from retrieved installed length',True,**context,
                       measured_mm=fh-fl,catalog_mm=rd['length'])
    if sd['thread_length']>mh-ml+.05:
        return finding(False,'Catalog threaded extent exceeds the measured nominal shank; thread coverage mapping unavailable',**context)
    male=(ml,min(mh,ml+sd['thread_length']))
    engaged=engagement_interval(male,(fl,fh),diameter)
    # Source thread_length is measured from the screw tip. It cannot make an
    # unthreaded shank section count toward metal engagement.
    result=dict(context,thread=engaged,screw_face=mi,insert_face=fi,
                male_thread_interval_mm=list(male),female_thread_interval_mm=[fl,fh])
    if engaged['status']!='PASS':return dict(**finding(False,engaged['reason'],True),**result)
    caps=[];heads=[]
    for index,face in enumerate(screw.Faces,1):
        lo,hi=interval(face,axis)
        if type(face.Surface).__name__=='Plane' and abs(lo-ml)<1e-7 and abs(hi-ml)<1e-7:
            normal=face.normalAt(*face.Surface.parameter(face.CenterOfMass))
            if normal.dot(axis)<-1+1e-7:caps.append((index,face))
        if type(face.Surface).__name__=='Cone' and face.Orientation=='Forward' and lo>=mh-1e-7 and hi>lo+1e-7:
            heads.append((index,face))
    if len(caps)!=1 or len(heads)!=1:
        return dict(**finding(False,'Unique measured distal tip and countersunk head surfaces are required'),**result)
    cap_id,cap=caps[0];head_id,head=heads[0];seats=[];bottoms=[];overlap=[];unsupported_tip=[]
    for identity,shape in sorted(parts.items()):
        if identity==screw_id:continue
        volume=screw.common(shape).Volume
        if volume>1e-6:overlap.append(dict(body=identity,volume_mm3=volume))
        # A full distal cap represents the nominal screw tip. Rim contact with
        # a through-bore is expected and does not prove axial bottoming.
        for face_id,face in enumerate(shape.Faces,1):
            if type(face.Surface).__name__=='Plane':
                common=cap.common(face)
                if common.Area>1e-7:bottoms.append(dict(body=identity,face=face_id,area_mm2=common.Area))
            elif type(face.Surface).__name__!='Cylinder' and cap.distToShape(face)[0]<1e-7:
                unsupported_tip.append(dict(body=identity,face=face_id,surface=type(face.Surface).__name__))
            if type(face.Surface).__name__!='Cone':continue
            common=head.common(face)
            if common.Area<=1e-7 or not common.Faces:continue
            # A clearance bore may truncate the inner edge of the head seat.
            # Require a complete positive-width conical annulus, not contact
            # across the entire head face (which would reject ordinary bores).
            lo,hi=interval(common,axis);surface=head.Surface
            if abs(abs(surface.Axis.dot(axis))-1)>1e-7 or hi-lo<=1e-7:continue
            apex=surface.Apex.dot(axis);r0=abs((lo-apex)*math.tan(surface.SemiAngle));r1=abs((hi-apex)*math.tan(surface.SemiAngle))
            expected=math.pi*(r0+r1)*math.hypot(hi-lo,r1-r0)
            if abs(common.Area-expected)>1e-6:continue
            # Opposing normals on a common surface are required; mere overlap
            # of duplicate outward-facing shapes is not a seated joint.
            witness=common.Faces[0];u0,u1,v0,v1=witness.ParameterRange
            point=witness.valueAt((u0+u1)/2,(v0+v1)/2)
            n=head.normalAt(*head.Surface.parameter(point));other=face.normalAt(*face.Surface.parameter(point))
            if n.dot(other)<-1+1e-7:seats.append(dict(body=identity,face=face_id,area_mm2=common.Area))
    result.update(head_face=head_id,tip_face=cap_id,head_seats=seats,tip_contacts=bottoms,interferences=overlap,unsupported_tip_contacts=unsupported_tip)
    if overlap:return dict(**finding(False,'Screw has unintended final-pose solid interference',True),**result)
    if bottoms:return dict(**finding(False,'Screw distal tip contacts a bottom surface at the head-seated pose',True),**result)
    if unsupported_tip:return dict(**finding(False,'Curved tip contact requires a separate bottoming certificate'),**result)
    if len(seats)!=1:return dict(**finding(False,'Exactly one complete measured opposing conical annular head seat is required'),**result)
    return dict(**finding(True,'Measured >=1D metal engagement, countersunk seating and no tip bottoming'),**result,
                scope='Nominal final-pose smooth-thread screen only; thread installation, receiver retention, tightening/clamp forces, tool access and A5 remain separate')
