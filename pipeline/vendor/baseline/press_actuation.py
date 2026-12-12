"""Direct single-body press actuation with the existing bounded ideal gripper.

Only evaluator-measured annular press certificates enter this adapter. The tool
must contact the inserted body itself; another bearing ring or a nominal rigid
group cannot stand in for it. This is not complete installation or holding.
"""
import math
import numpy as np
from common import ROOT,read,finding
from tool_access import vector


def operations(plan,sequence,certificates,parts,materials,environment,environment_record,
               fixtures=None,fixture_steps=None):
    from gripper_sequence import handling
    from gripper import geometry,capacity
    from load_reactions import wrench
    steps={s['operation']:s for s in sequence.get('steps',[])}
    proposals={p['id']:p for p in plan.get('operations',[])}
    fixtures=fixtures or {};fixture_steps=fixture_steps or {};checks=[]
    for certificate in certificates.get('operations',[]):
        oid=certificate.get('operation');male=certificate.get('male');receiver=certificate.get('receiver')
        context=dict(operation=oid,male=male,receiver=receiver,interface_id=certificate.get('interface_id'))
        op=proposals.get(oid,{});step=steps.get(oid,{})
        if certificate.get('status')!='PASS':
            result=finding(False,'Independent press geometry and force-envelope certificate is unavailable')
        elif op.get('instances')!=[male] or op.get('grasped_instance',male)!=male or male not in parts:
            result=finding(False,'Press gripper must act directly on the single measured inserted body; other rings or retained groups cannot substitute')
        elif environment_record.get('status')!='PASS' or not environment:
            result=finding(False,'Measured benchmark environment and gravity frame required for press actuation')
        else:
            result=_audit(op,step,certificate,parts,materials,environment,environment_record,fixtures,fixture_steps.get(oid,{}),
                          handling,geometry,capacity,wrench)
        checks.append(dict(context,**result))
    return dict(operations=checks,
                scope='Direct single-body actuation using the existing ideal gripper. Receiver support, pickup/release retention, workpiece global stress and complete A4/A5 remain separate.')


def _audit(op,step,certificate,parts,materials,environment,environment_record,fixtures,fixture_step,handling,geometry,capacity,wrench):
    male=certificate['male'];axis=certificate.get('entry_axis');point=certificate.get('force_line_point_mm')
    maximum=certificate.get('force_screen',{}).get('force_upper_N');path=op.get('translation_path',[])
    if (not vector(axis) or abs(math.hypot(*axis)-1)>1e-7 or not vector(point)
        or isinstance(maximum,bool) or not isinstance(maximum,(int,float)) or not math.isfinite(maximum) or maximum<0
        or len(path)<2 or not all(vector(p) for p in path)):
        return finding(False,'Finite measured unit press axis, force line, force bound and stroke are required')
    axis=np.asarray(axis);point=np.asarray(point)
    start=certificate.get('press_start_index',0)
    if isinstance(start,bool) or not isinstance(start,int) or not 0<=start<len(path)-1:
        return finding(False,'Measured press-phase boundary is invalid')
    if any(np.linalg.norm(np.cross(np.asarray(p)-path[-1],axis))>1e-7 for p in path[start:]):
        return finding(False,'Fixed local press wrench requires the independently measured axial translation stroke')
    boundary={i:[0,0,0] for i in environment}
    before=dict(step.get('before',{}),**fixture_step.get('before',{}),**boundary)
    after=dict(step.get('after',{}),**fixture_step.get('after',{}),**boundary)
    receiver=certificate['receiver']
    if receiver not in before or not vector(before[receiver]) or math.dist(before[receiver],path[-1])>1e-7:
        return finding(False,'Press force line must bind to the measured stationary receiver and final inserted-body pose')
    lifecycle=handling(op,step,dict(parts,**fixtures,**environment),materials,environment_record['gravity_direction'],before,after)
    if lifecycle.get('status')!='PASS' or lifecycle.get('handling_grasp_certified') is not True:
        return dict(**finding(False,'Complete direct-body gripper lifecycle is not established',lifecycle.get('finding_code')=='demonstrated_failure'),
                    handling_grasps=lifecycle,direct_press_actuation_certified=False)
    local=lifecycle['local_grasp'];center=np.asarray(local['center_of_mass_mm'])
    gravity=np.asarray(environment_record['gravity_direction']);gravity=gravity/np.linalg.norm(gravity)
    acceleration=read(ROOT/'rules/load_reactions_v2_draft.json')['gravity_m_s2']
    weight=wrench(gravity*local['mass_g']*acceleration/1000,center,center)
    shapes,measured=geometry(parts[male],{k:op['grasp'][k] for k in ['frame','width_mm']})
    if measured['status']!='PASS':return measured
    properties=read(ROOT/'rules/materials.json')[materials[male]]
    pressure=properties.get('compression_MPa',properties.get('von_mises_MPa'))
    shear=properties.get('shear_MPa',properties.get('von_mises_MPa',0)/np.sqrt(3))
    cases=[]
    for magnitude in [0.,maximum]:
        # Receiver reaction on the inserted body opposes its inward motion.
        # Preserve the local moment at its actual force line. Along the verified
        # axis-only stroke a shift of the force point parallel to the force does
        # not change this wrench, so no time/pose sampling is needed.
        press=wrench(axis*magnitude,point,center)
        held=capacity(shapes['cells'],center,weight+press,pressure,shear)
        cases.append(dict(press_force_N=magnitude,press_wrench_N_Nmm=press.tolist(),
                          total_wrench_N_Nmm=(weight+press).tolist(),**held))
    passed=all(r['status']=='PASS' for r in cases)
    return dict(**finding(passed,'Measured direct-body grip supports gravity and the complete nominal press-force interval' if passed else 'Bounded direct-body grip does not certify the required insertion wrench'),
                direct_press_actuation_certified=passed,handling_grasps=lifecycle,load_cases=cases,
                force_interval_N=[0.,maximum],force_line_point_mm=point.tolist(),reference_mm=center.tolist(),press_start_index=start,
                full_installation_certified=False,
                scope='Convex endpoint capacity with unchanged contact geometry during the measured axial stroke. Same existing tool force/friction/stress assumptions; no new capacity claim, bearing-ring transfer or complete holding certificate.')
