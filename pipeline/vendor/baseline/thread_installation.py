"""Continuous conservative screw-rotation clearance under the nominal thread rule.

Measured coaxial cylindrical/conical outer surfaces generate a full-revolution
envelope. Its exact axial sweep covers every rotation/advance phase without angle
sampling. Filled recesses make this sufficient only: an envelope conflict is not
automatically an actual screw collision. No clamp force or receiver retention is
inferred. This is not a detailed thread/contact simulation.
"""
import math
from common import finding


def swept_envelope(shape,axis,low,high):
    import FreeCAD as A
    import Part
    from translation_contacts import interval
    axis=A.Vector(*axis);axis.normalize();pieces=[];records=[];line=None
    for face in shape.Faces:
        s=face.Surface
        if face.Orientation!='Forward' or type(s).__name__ not in ['Cylinder','Cone']:continue
        if abs(abs(s.Axis.dot(axis))-1)>1e-7:continue
        if line is None:line=s.Center
        if (s.Center-line).cross(axis).Length>1e-7:continue
        lo,hi=interval(face,axis)
        if hi-lo<=1e-7:continue
        if type(s).__name__=='Cylinder':r0=r1=s.Radius
        else:
            apex=s.Apex.dot(axis)
            if (lo-apex)*(hi-apex)<-1e-12:continue
            r0=abs((lo-apex)*math.tan(s.SemiAngle));r1=abs((hi-apex)*math.tan(s.SemiAngle))
        if min(r0,r1)<0 or max(r0,r1)<=1e-7:continue
        def point(z):return line+axis*(z-line.dot(axis))
        if abs(r0-r1)<=1e-10:
            pieces.append(Part.makeCylinder(max(r0,r1),hi-lo+high-low,point(lo+low),axis))
        else:
            shift=low if r1>r0 else high
            pieces.append(Part.makeCone(r0,r1,hi-lo,point(lo+shift),axis))
            if high-low>1e-10:
                start=hi+low if r1>r0 else lo+low
                pieces.append(Part.makeCylinder(max(r0,r1),high-low,point(start),axis))
        records.append(dict(axial_interval_mm=[lo,hi],radii_mm=[r0,r1]))
    if not pieces:return None, finding(False,'No measured coaxial cylindrical/conical outer envelope is available')
    combined=pieces[0]
    for p in pieces[1:]:combined=combined.fuse(p)
    return combined,dict(**finding(True,'Analytic full-revolution axial sweep from measured outer surfaces'),profiles=records)


def audit(operation,step,parts,seating):
    import FreeCAD as A
    from assembly import shifted
    from assembly_sequence import vector
    ids=operation.get('instances',[]);path=operation.get('translation_path',[]);axis=operation.get('tool_axis')
    if (operation.get('action')!='fasten' or len(ids)!=1 or ids[0] not in parts
        or step.get('path_valid') is not True or len(path)<2 or not all(vector(v) for v in path)
        or not vector(axis) or math.hypot(*axis)<1e-12):
        return finding(False,'One known fastener, finite axis and validated continuous insertion path required')
    identity=ids[0];context=dict(screw=identity,insert=seating.get('insert'))
    if seating.get('status')!='PASS' or seating.get('screw')!=identity:
        return finding(False,'Independent nominal thread engagement, head seating and bottoming certificate required',**context)
    before=step.get('before',{});after=step.get('after',{})
    if seating.get('insert') not in before:
        return finding(False,'The measured threaded receiver must already be present before insertion',**context)
    if ({i:p for i,p in before.items() if i!=identity}!={i:p for i,p in after.items() if i!=identity}
        or any(i not in parts or not vector(p) for i,p in before.items())):
        return finding(False,'Foreign bodies must have known unchanged poses during nominal thread installation',**context)
    if identity not in after or not vector(after[identity]) or math.dist(after[identity],path[-1])>1e-7:
        return finding(False,'Final screw pose does not match the measured seated state',**context)
    n=A.Vector(*axis);n.normalize();end=A.Vector(*path[-1]);offsets=[]
    for p in path:
        delta=A.Vector(*p)-end
        if delta.cross(n).Length>1e-7:
            return finding(False,'Nominal thread installation requires a coaxial advance; lateral approach needs a separate operation',**context)
        offsets.append(delta.dot(n))
    if offsets[0]<=1e-7 or any(z<-1e-7 for z in offsets) or any(b>a+1e-7 for a,b in zip(offsets,offsets[1:])):
        return finding(False,'Supported thread advance is monotone from positive axial staging to the seated pose',**context)
    body=shifted(parts[identity],path[-1])
    envelope,measured=swept_envelope(body,list(n),0.,0.)
    if envelope is None:return dict(measured,**context)
    uncovered=body.cut(envelope).Volume
    if uncovered>1e-6:
        return finding(False,'Measured screw has geometry outside the supported axisymmetric rotation envelope',**context,uncovered_volume_mm3=uncovered)
    sweep,_=swept_envelope(body,list(n),0.,max(offsets))
    checks=[]
    for other,offset in sorted(before.items()):
        if other==identity:continue
        obstacle=shifted(parts[other],offset)
        overlap=sweep.common(obstacle).Volume
        checks.append(dict(obstacle=other,common_volume_mm3=overlap,
            **finding(overlap<=1e-6,'Analytic swept rotation envelope clears this measured body' if overlap<=1e-6 else
                      'Swept full-rotation envelope conflicts with this body; continuous installation clearance is not established')))
    return dict(**finding(all(c['status']=='PASS' for c in checks),'Continuous nominal rotating insertion clearance' if all(c['status']=='PASS' for c in checks) else 'Nominal rotating insertion clearance is not established'),
        **context,checks=checks,envelope=measured,advance_mm=offsets[0],uncovered_volume_mm3=uncovered,
        scope='Sufficient smooth-thread all-phase geometric screen. Source-matched engagement/seating is a prerequisite; driver access, receiver retention, tightening force/torque and holding remain separate.')


def operations(plan,sequence,parts,seating,boundaries=None,fixture_steps=None):
    steps={s['operation']:s for s in sequence.get('steps',[])}
    seats={s['operation']:s for s in seating.get('operations',[])};rows=[]
    boundaries=boundaries or {};fixture_steps=fixture_steps or {}
    for op in plan.get('operations',[]):
        if op.get('action')!='fasten':continue
        step=steps.get(op.get('id'),{})
        fixture=fixture_steps.get(op.get('id'),{})
        step=dict(step,before=dict(step.get('before',{}),**fixture.get('before',{}),**{i:[0,0,0] for i in boundaries}),
                  after=dict(step.get('after',{}),**fixture.get('after',{}),**{i:[0,0,0] for i in boundaries}))
        rows.append(dict(operation=op.get('id'),**audit(op,step,dict(parts,**boundaries),seats.get(op.get('id'),{}))))
    return dict(operations=rows,scope='Nominal thread rotational clearance only; not complete A4, clamp capacity or A5')
