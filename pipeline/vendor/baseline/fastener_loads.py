"""Evaluator-derived nominal tightening wrenches; never a holding certificate."""
import math
import numpy as np
from common import ROOT,read,sha,finding
from load_reactions import wrench

RULE=ROOT/'rules/fastener_installation_v2_draft.json'


def torque_components(diameter,pitch,preload,thread_mu,head_mu,head_radius,cone_half_angle):
    values=[diameter,pitch,preload,thread_mu,head_mu,head_radius,cone_half_angle]
    if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in values):
        raise ValueError('Finite numeric dimensions and fixed benchmark load parameters required')
    if not (diameter>2*pitch>0 and preload>0 and thread_mu>=0 and head_mu>=0 and head_radius>0 and 0<cone_half_angle<math.pi/2):
        raise ValueError('Nominal metric thread and positive countersunk contact dimensions required')
    rule=read(RULE)
    mean=diameter-rule['pitch_diameter_reduction_per_pitch']*pitch
    tangent=pitch/(math.pi*mean);friction=thread_mu/math.cos(math.radians(rule['thread_half_angle_deg']))
    denominator=1-friction*tangent
    if denominator<=0:raise ValueError('Nominal tightening formula has no finite positive denominator')
    thread=preload*mean/2*(tangent+friction)/denominator
    head=preload*head_mu*head_radius/math.sin(cone_half_angle)
    return dict(thread_torque_Nmm=thread,head_torque_bound_Nmm=head,driver_torque_bound_Nmm=thread+head,
                nominal_pitch_diameter_mm=mean,helix_tangent=tangent)


def audit(parts,seating,axis,procurement):
    """Use a fresh evaluator seating result and measured face owners, not labels."""
    from fastener_seating import source_values
    from translation_contacts import interval
    from cad import volume_centroid
    import FreeCAD as A
    rule=read(RULE);materials=read(ROOT/'rules/materials.json')
    context={k:seating.get(k) for k in ['screw','insert']}
    if seating.get('status')!='PASS':return dict(**finding(False,'Measured screw seating is required before deriving tightening loads'),**context)
    try:
        screw,insert=context['screw'],context['insert'];seats=seating['head_seats']
        if len(seats)!=1:raise ValueError('Unique measured head-seat owner required')
        plate=seats[0]['body'];context['plate']=plate
        if len({screw,insert,plate})!=3 or any(i not in parts for i in [screw,insert,plate]):raise ValueError('Distinct measured screw, insert and head-seat bodies required')
        v=np.asarray(axis,float)
        if v.shape!=(3,) or not np.isfinite(v).all() or np.linalg.norm(v)<1e-12:raise ValueError('Finite nonzero measured screw axis required')
        v=v/np.linalg.norm(v);av=A.Vector(*v)
        source=source_values(procurement,screw,['diameter','thread_pitch'])
        if source is None:raise ValueError('Verified screw diameter and pitch source evidence required')
        diameter=source['diameter'];thread=next((k for k in ['M2','M3'] if abs(diameter-float(k[1:]))<1e-7),None)
        if thread is None:raise ValueError('Fixed benchmark preload exists only for M2/M3')
        preload=materials['joint_defaults'][thread+'_preload_N']
        head=parts[screw].Faces[seating['head_face']-1]
        mate=parts[plate].Faces[seats[0]['face']-1]
        shank=parts[screw].Faces[seating['screw_face']-1]
        if type(head.Surface).__name__!='Cone' or type(shank.Surface).__name__!='Cylinder':raise ValueError('Measured conical head and cylindrical shank required')
        if abs(2*shank.Surface.Radius-diameter)>1e-7:raise ValueError('Load diameter must match the measured nominal shank')
        if abs(abs(head.Surface.Axis.dot(av))-1)>1e-7 or abs(abs(shank.Surface.Axis.dot(av))-1)>1e-7:raise ValueError('Load axis must match the measured screw/head axes')
        contact=head.common(mate)
        if contact.Area<=1e-7:raise ValueError('Measured head contact area is absent')
        lo,hi=interval(contact,av);apex=head.Surface.Apex.dot(av);angle=abs(head.Surface.SemiAngle)
        if lo<interval(shank,av)[1]-1e-7:raise ValueError('Positive screw axis must point from tip toward head')
        radius=max(abs((z-apex)*math.tan(angle)) for z in [lo,hi])
        terms=torque_components(diameter,source['thread_pitch'],preload,
            materials['joint_defaults']['thread_friction'],materials['joint_defaults']['clamp_friction'],radius,angle)
        # Both application points lie on the actual screw axis, at the measured
        # contact intervals. Transport each local wrench before summing it.
        origin=np.array(list(shank.Surface.Center));transverse=origin-v*np.dot(origin,v)
        thread_point=transverse+v*sum(seating['thread']['interval_mm'])/2
        head_point=transverse+v*(lo+hi)/2
        driver_moment=-v*terms['driver_torque_bound_Nmm']
        actions={insert:[dict(force_N=(v*preload).tolist(),point_mm=thread_point.tolist(),moment_Nmm=(-v*terms['thread_torque_Nmm']).tolist())],
                 plate:[dict(force_N=(-v*preload).tolist(),point_mm=head_point.tolist(),moment_Nmm=(-v*terms['head_torque_bound_Nmm']).tolist())]}
        actions[screw]=[dict(force_N=(-np.array(row['force_N'])).tolist(),point_mm=row['point_mm'],moment_Nmm=(-np.array(row['moment_Nmm'])).tolist())
                        for owner in [insert,plate] for row in actions[owner]]
        driver=dict(force_N=[0.,0.,0.],point_mm=head_point.tolist(),moment_Nmm=driver_moment.tolist())
        actions[screw].append(driver)
        references={i:volume_centroid(parts[i]) for i in actions}
        local={i:sum((wrench(r['force_N'],r['point_mm'],references[i],r['moment_Nmm']) for r in rows),np.zeros(6)) for i,rows in actions.items()}
        total=sum((wrench(r['force_N'],r['point_mm'],[0,0,0],r['moment_Nmm']) for rows in actions.values() for r in rows),np.zeros(6))
        expected=wrench(driver['force_N'],driver['point_mm'],[0,0,0],driver['moment_Nmm'])
        residual=max(float(np.max(abs(total-expected))),float(np.max(abs(local[screw]))))
        if residual>1e-7*max(1.,terms['driver_torque_bound_Nmm']):raise ValueError('Independent screw and whole-system wrench accounting failed')
    except (ValueError,TypeError,KeyError,IndexError) as error:
        return dict(**finding(False,str(error)),**context)
    return dict(**finding(True,'Nominal tightening loads preserve each contact action/reaction and the driver wrench'),**context,**terms,
        preload_N=preload,head_contact_radius_bound_mm=radius,head_cone_half_angle_rad=angle,
        applied_loads=actions,reference_points_mm={i:list(p) for i,p in references.items()},
        local_wrenches_N_Nmm={i:w.tolist() for i,w in local.items()},maximum_accounting_residual=residual,
        holding_required_for=[insert,plate],installation_holding_certified=False,
        rule_version=rule['version'],rule_sha256=sha(RULE),materials_sha256=sha(ROOT/'rules/materials.json'),excluded=rule['excluded'])
