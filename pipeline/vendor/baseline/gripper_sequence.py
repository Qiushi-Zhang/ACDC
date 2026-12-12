"""Continuous lifecycle of the prospective bounded two-jaw handling tool."""
import math
import numpy as np
from common import finding,read
from gripper import RULE,geometry,audit
from tool_access import vector


def handling(operation,step,parts,materials,gravity,before,after,retention_result=None):
    import Part
    from assembly import shifted,path_check
    ids=operation.get('instances',[]);path=operation.get('translation_path',[]);grasp=operation.get('grasp')
    if not ids or len(set(ids))!=len(ids) or not set(ids)<=set(parts) or step.get('path_valid') is not True or len(path)<2 or not all(vector(p) for p in path):
        return finding(False,'Known unique moving bodies and continuous validated translation required for the handling-grasp adapter')
    target=operation.get('grasped_instance',ids[0] if len(ids)==1 else None)
    if target not in ids:return finding(False,'One moved occurrence must be identified as the grasp target')
    if len(ids)>1 and (not isinstance(retention_result,dict) or retention_result.get('status')!='PASS'
        or retention_result.get('member_ids')!=sorted(ids) or retention_result.get('held_instance')!=target):
        return finding(False,'Independent pre-motion retention must cover exactly these moved members and grasp target')
    if operation.get('action') not in ['place','remove']:
        return finding(False,'Handling grasp alone does not include fastening or insert-installation loads',instance_id=target)
    if not isinstance(grasp,dict) or set(grasp)!={'frame','width_mm','entry_translation_path','withdrawal_translation_path'}:
        return finding(False,'Handling grasp requires frame, width and explicit entry/withdrawal translation paths',instance_id=target)
    entry=grasp['entry_translation_path'];withdrawal=grasp['withdrawal_translation_path']
    if any(not isinstance(p,list) or len(p)<2 or not all(vector(v) for v in p) for p in [entry,withdrawal]):
        return finding(False,'Gripper entry and withdrawal need at least two finite translation offsets')
    if math.dist(entry[-1],path[0])>1e-7 or math.dist(withdrawal[0],path[-1])>1e-7:
        return finding(False,'Gripper entry/withdrawal must connect to the initial/final body poses')
    if any(i not in parts or not vector(p) for states in [before,after] for i,p in states.items()):
        return finding(False,'All gripper obstacles need known actual occurrence poses')
    if {i: p for i,p in before.items() if i not in ids}!={i: p for i,p in after.items() if i not in ids}:
        return finding(False,'Other bodies/tooling change state during handling; interleaved motion needs its own synchronized certificate')
    proposal={k:grasp[k] for k in ['frame','width_mm']}
    local=audit(parts[target],proposal,materials.get(target),gravity,
                {i:parts[i] for i in ids},{i:materials.get(i) for i in ids})
    if local['status']!='PASS':return dict(local,instance_id=target)
    shapes,measured=geometry(parts[target],proposal);rule=read(RULE)
    for identity in ids:
        overlap=shapes['closed'].common(parts[identity]).Volume
        if overlap>1e-6:return finding(False,'Closed gripper intersects another retained moving body',True,instance_id=identity,common_volume_mm3=overlap)
    axis=np.asarray(shapes['closing_axis']);stroke=rule['opening_stroke_per_jaw_mm']
    open_shape=Part.makeCompound([shapes['bridge'],*[shifted(jaw,(sign*stroke*axis).tolist()) for sign,jaw in shapes['jaws'].items()]])
    initial=dict(before,**{i:path[0] for i in ids});final=dict(after,**{i:path[-1] for i in ids})
    def exterior(shape,offset,states):
        from translation_contacts import exterior_stage
        return exterior_stage(shape,offset,[shifted(parts[i],p) for i,p in states.items()])
    staging={'entry':exterior(open_shape,entry[0],initial),'withdrawal':exterior(open_shape,withdrawal[-1],final)}
    if not all(staging.values()):
        return finding(False,'Gripper paths do not establish exterior staging space',instance_id=target)
    checks=[]
    def check(phase,shape,travel,states,excluded=()):
        for identity,offset in sorted(states.items()):
            if identity in excluded:continue
            r=path_check(shape,shifted(parts[identity],offset),travel,max_nodes=96)
            checks.append(dict(phase=phase,obstacle=identity,**r))
    check('entry_open',open_shape,entry,initial)
    for sign,jaw in shapes['jaws'].items():
        check('jaw_closing_'+str(sign),jaw,[(np.asarray(path[0])+sign*stroke*axis).tolist(),path[0]],initial)
    check('loaded_translation',shapes['closed'],path,before,ids)
    for sign,jaw in shapes['jaws'].items():
        check('jaw_opening_'+str(sign),jaw,[path[-1],(np.asarray(path[-1])+sign*stroke*axis).tolist()],final)
    check('withdrawal_open',open_shape,withdrawal,final)
    passed=all(c['status']=='PASS' for c in checks)
    return dict(**finding(passed,'Measured nominal gravity grasp and complete continuous tool lifecycle' if passed else 'Gripper lifecycle clearance is not established',
                          any(c['finding_code']=='demonstrated_failure' for c in checks)),
        instance_id=target,local_grasp={k:v for k,v in local.items() if k!='pending'},checks=checks,handling_grasp_certified=passed,
        member_ids=sorted(ids),internal_retention=retention_result if len(ids)>1 else None,
        staging=staging,
        local_lifecycle_obligation_resolved_by='checks' if passed else None,
        scope='Quasistatic gravity handling with independently verified internal retention and total moving mass; initial/final rest, installation forces and general A5 remain separate')
