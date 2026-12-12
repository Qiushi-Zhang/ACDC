"""Explicit operating joints, independent of CAD-contact inference.

Coordinates are right handed, mm/rad. Frames are coordinate choices bound to the
unchanged world-placed STEP, not instructions to reposition geometry. A complete
tree supplies coordinates; extra joints and measured gear equations close loops.
This module grants declared ideal kinematics, never physical attachment credit.
"""
import numpy as np
from joint_contract170 import MODEL,KINDS,TOL,POSE_MM,validate
from joint_contract170 import frame as _frame, movement as _movement, poses as _poses

def frame(record):return np.asarray(_frame(record),float)
def movement(joint,value=None):return np.asarray(_movement(joint,value),float)
def poses(record,coordinates=None):return {n:np.asarray(t,float) for n,t in _poses(record,coordinates).items()}


def build(record, centers, verified_joints=None):
    from support_network import Network
    from bearing_nominal_network import DOFS
    net = Network(centers)
    worlds = poses(record)
    root = record['root_body']
    net.joint(root, None, [0,0,1], worlds[root][:3,3], DOFS, 'declared_root170:'+root)
    descriptions = []
    for j in record['joints'] + record['closure_joints']:
        if verified_joints is not None and j['id'] not in verified_joints:
            continue
        w = worlds[j['parent']] @ frame(j['origin_parent'])
        axis = w[:3,:3] @ np.asarray(j['axis'] if j['axis'] is not None else [0,0,1], float)
        point = w[:3,3]
        locks = {'fixed':list(DOFS), 'revolute':list(DOFS[:5]), 'prismatic':['tx','ty','rx','ry','rz']}[j['type']]
        label = 'declared_joint170:'+j['id']
        net.joint(j['child'], j['parent'], axis, point, locks, label)
        if j['limits'] is not None:
            coordinate = net.row(j['child'], j['parent'], axis, point, j['type']=='revolute')
            q = j['reference_position']
            if q <= j['limits']['lower'] + TOL: net.ub.append(-coordinate)
            if q >= j['limits']['upper'] - TOL: net.ub.append(coordinate)
        descriptions.append(dict(id=j['id'], parent=j['parent'], child=j['child'], type=j['type'],
            point_world_mm=point.tolist(), axis_world=axis.tolist(), connections=j['connections'],
            limits=j['limits'], reference_position=j['reference_position']))
    # Force explicit rank diagnosis now, not a later accidental least-squares choice.
    null = net.null()
    return net, descriptions, null.shape[1]


def export(net):
    return dict(bodies=net.names, length_scale_mm=net.scale,
        equalities=[x.tolist() for x in net.eq], equality_labels=list(net.labels),
        unilateral_rows=[x.tolist() for x in net.ub], model=MODEL,
        provenance='DECLARED_IDEAL_JOINTS_NOT_PHYSICAL_ATTACHMENT_CERTIFICATE')


def evaluate(ctx, args):
    from outcomes import answer
    record = ctx['documents']['operating_kinematics.json']
    net, joints, freedom = build(record, {b['body']:list(ctx['shapes'][b['body']].CenterOfMass) for b in record['bodies']})
    support = ctx['documents']['rotational_support.json']
    queries = [net.query('stationary:'+n, n, record['root_body'], [0,0,1], net.centers[n]) for n in support['stationary']]
    queries += [net.query(q['id'], q['instance'], q['reference'], q['axis']['direction'], q['axis']['origin_mm'], ['rz'], True) for q in support['rotating']]
    evidence = dict(model=MODEL, matrix=export(net), joints=joints, queries=queries,
        body_frames_world={n:t.tolist() for n,t in poses(record).items()},
        independent_coordinates_before_gears=freedom, input_body=record['input_body'], output_body=record['output_body'],
        reference_configuration_only=True, physical_realization='SEPARATE_MANDATORY_CHECK',
        limits='Declared ideal rigid-body motion at the submitted configuration; gear equations are added by transmission; no collision, retention, preload or stress certification')
    # Compilation success, not an engineering claim that the declared motion is correct.
    return answer('YES', 'operating_kinematics', evidence)


def from_result(ctx):
    r = ctx['job_results'].get('operating_kinematics', {})
    if r.get('status') != 'DECIDED' or r.get('evidence',{}).get('model') != MODEL:
        raise ValueError('Complete explicit operating-joint calculation unavailable')
    return r['evidence']
