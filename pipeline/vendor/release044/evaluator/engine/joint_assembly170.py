"""Connection-activated joint checks for submitted translation-only paths.

No operating world anchor is applied during assembly. Complete path segments,
not sampled poses, are tested against linear fixed-orientation joint freedoms.
Whole-body/tool collision checks are separate and are never waived here.
"""
import numpy as np
from operating_kinematics170 import poses, frame

def declarations(record):
    worlds = poses(record); result=[]
    for j in record['joints']+record['closure_joints']:
        w=worlds[j['parent']]@frame(j['origin_parent'])
        axis=w[:3,:3]@np.asarray(j['axis'] if j['axis'] is not None else [0,0,1],float)
        result.append(dict(j,axis_world=axis.tolist()))
    return result

def path_check(joint, moving, path, offsets):
    """Exact joint compatibility for every point of each straight segment."""
    a,b=joint['parent'],joint['child'];moving=set(moving)
    if a not in offsets or b not in offsets:
        return dict(verdict='NO',joint=joint['id'],reason='Active joint endpoint is absent')
    delta0=np.asarray(offsets[b],float)-offsets[a]
    deltas=[]
    for point in path:
        pa=np.asarray(point if a in moving else offsets[a],float)
        pb=np.asarray(point if b in moving else offsets[b],float)
        deltas.append(pb-pa)
    if joint['type'] in ('fixed','revolute'):
        ok=all(np.linalg.norm(d-delta0)<=1e-6 for d in deltas)
        reason='Fixed orientation prohibits relative translation through a fixed/revolute joint'
    else:
        axis=np.asarray(joint['axis_world']);lim=joint['limits']
        values=[joint['reference_position']+float(d@axis) for d in deltas]
        ok=all(np.linalg.norm(d-axis*(d@axis))<=1e-6 for d in deltas)
        ok=ok and all(lim['lower']-1e-7<=q<=lim['upper']+1e-7 for q in values)
        reason='Every segment stays on the declared sliding axis and within limits'
    return dict(verdict='YES' if ok else 'NO',joint=joint['id'],reason=reason,
        certificate='Affine segment constraints attain extrema at segment endpoints; no sampled collision claim')

def active_checks(joints, active, moving, path, offsets):
    return [path_check(j,moving,path,offsets) for j in joints
            if set(j['connections'])<=set(active) and {j['parent'],j['child']}&set(moving)]

def covers_connection(connection, joints, active):
    """Only a direct endpoint joint can replace a legacy relative-motion gap."""
    pair={connection['a'],connection['b']}
    return any({j['parent'],j['child']}==pair and connection['id'] in j['connections']
               and set(j['connections'])<=set(active) for j in joints)
