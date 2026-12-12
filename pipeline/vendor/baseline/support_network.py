"""Six-DOF rigid-body support network under explicit ideal-bearing assumptions.

This is a numerical certificate, not a CAD/ownership certificate. Callers must
independently establish rigid groups, ring attachments, axes, type, retention and
grounding. No gear-mesh stiffness or artificial suppression of global Z rotation
is used. Bearing points may be off-axis and axes need not be world Z.
"""
import numpy as np

TYPES = {'radial', 'single_row_deep_groove', 'angular_contact',
         'double_row_angular_contact', 'four_point_contact', 'crossed_roller',
         'motor_internal'}
MOMENT_TYPES = {'double_row_angular_contact', 'four_point_contact',
                'crossed_roller', 'motor_internal'}


def vector(value):
    a = np.asarray(value, dtype=float)
    if a.shape != (3,) or not np.isfinite(a).all():
        raise ValueError('Finite 3-vector required')
    return a


def basis(axis):
    z = vector(axis)
    if abs(np.linalg.norm(z) - 1) > 1e-7:
        raise ValueError('Unit joint axis required')
    z = z / np.linalg.norm(z)
    x = np.cross(z, np.eye(3)[np.argmin(np.abs(z))]); x /= np.linalg.norm(x)
    return x, np.cross(z, x), z


def analyze(group_origins, grounded, joints):
    if not group_origins or not joints:
        raise ValueError('Nonempty body and joint inventories required')
    names = sorted(group_origins); origins = {k: vector(v) for k, v in group_origins.items()}
    grounded = set(grounded)
    if not grounded <= set(names):raise ValueError('Unknown grounded body')
    indices = {name: 6*i for i, name in enumerate(names)}; size = 6*len(names)
    points = [vector(j['origin_mm']) for j in joints]
    points.extend(vector(s['point_mm']) for j in joints for s in j['supports'])
    reference = points[0]
    scale = max(1., *(np.linalg.norm(p-reference) for p in points),
                *(np.linalg.norm(p-reference) for p in origins.values()))
    def row(a, b, direction, point, angular=False):
        r = np.zeros(size)
        for name, sign in ((a, 1), (b, -1)):
            offset = indices[name]
            if angular:r[offset+3:offset+6] += sign*direction
            else:
                r[offset:offset+3] += sign*direction
                r[offset+3:offset+6] += sign*np.cross((point-origins[name])/scale, direction)
        return r
    rows=[]; checks=[]; bearing_ids=set(); joint_ids=set(); graph={g:set() for g in names}; network_planes=[]
    for j in joints:
        jid = j['joint_id']; a, b = j['groups']
        if jid in joint_ids or a == b or a not in origins or b not in origins:
            raise ValueError('Unique joint with two existing distinct bodies required')
        joint_ids.add(jid); graph[a].add(b); graph[b].add(a)
        point = vector(j['origin_mm']); x, y, z = basis(j['axis'])
        if not j['supports']:raise ValueError('Joint has no measured supports')
        planes=[]
        for s in j['supports']:
            sid=s['bearing_id']; kind=s['type']; p=vector(s['point_mm'])
            if sid in bearing_ids or not sid or kind not in TYPES:
                raise ValueError('Unique bearing ID and supported type required')
            bearing_ids.add(sid)
            _, _, direction = basis(s['axis'])
            if np.linalg.norm(np.cross(direction,z)) > 1e-7:
                raise ValueError('Bearing/joint axes differ')
            delta=p-point; position=float(delta@z)
            if np.linalg.norm(delta-position*z) > 1e-5:
                raise ValueError('Bearing support plane is off the joint axis')
            # Numerically coincident planes cannot manufacture tilt restraint.
            position=next((v for v in planes if abs(v-position)<=1e-5),position)
            planes.append(position); p=point+position*z
            # The same moving body can use bearings attached to different fixed
            # groups. Coincident support planes must not gain artificial tilt
            # restraint merely because those supports have different joint IDs.
            for prior_point,prior_axis in network_planes:
                if (np.linalg.norm(np.cross(prior_axis,z))<=1e-7
                    and np.linalg.norm(np.cross(p-prior_point,z))<=1e-9
                    and abs((p-prior_point)@z)<=1e-5):
                    p=prior_point;break
            network_planes.append((p,z))
            axial=s['bilateral_axial_location']
            if not isinstance(axial,bool):raise ValueError('Explicit axial location boolean required')
            if kind=='double_row_angular_contact':
                spacing=s.get('row_spacing_mm',0); width=s.get('width_mm',0)
                if not np.isfinite([spacing,width]).all() or not 1e-5<spacing<width:
                    raise ValueError('Row spacing must fit bearing width')
            rows.extend([row(a,b,x,p),row(a,b,y,p)])
            if axial:rows.append(row(a,b,z,p))
            if kind in MOMENT_TYPES:rows.extend([row(a,b,x,p,True),row(a,b,y,p,True)])
        forbidden=np.array([row(a,b,d,point) for d in (x,y,z)]+
                           [row(a,b,d,point,True) for d in (x,y)])
        checks.append((jid,a,b,forbidden,row(a,b,z,point,True)))
    for name in sorted(grounded):
        for k in range(6):
            r=np.zeros(size); r[indices[name]+k]=1; rows.append(r)
    matrix=np.array(rows).reshape((-1,size))
    _,singular,vh=np.linalg.svd(matrix,full_matrices=True)
    rank=int(np.count_nonzero(singular>1e-9)); null=vh[rank:].T
    reachable=set(grounded); pending=list(grounded)
    while pending:
        for other in graph[pending.pop()]-reachable:reachable.add(other);pending.append(other)
    results=[]
    for jid,a,b,forbidden,spin in checks:
        residual=forbidden@null
        unintended=int(np.linalg.matrix_rank(residual,tol=1e-8)) if null.shape[1] else 0
        spin_available=bool(np.linalg.norm(spin@null)>1e-8)
        results.append({'joint_id':jid,'groups':[a,b],'unwanted_relative_dof':unintended,
                        'intended_rotation_available':spin_available,
                        'status':'PASS' if unintended==0 and spin_available and a in reachable and b in reachable else 'FAIL',
                        'forbidden_motion_residual_norm':float(np.linalg.norm(residual)),
                        'forbidden_rows':forbidden.tolist()})
    return {'method':'six-dof-point-constraint-network-v1',
            'status':'PASS' if all(r['status']=='PASS' for r in results) and len(reachable)==len(names) else 'FAIL',
            'group_order':names,'grounded':sorted(grounded),'disconnected_groups':sorted(set(names)-reachable),
            'rank':rank,'free_dof':size-rank,'joint_results':results,
            'matrix':matrix.tolist(),'nullspace':null.tolist(),'singular_values':singular.tolist(),
            'position_scale_mm':float(scale),
            'scope':'Conditional ideal-constraint calculation only; CAD seats, rigid coupling, ownership, bearing type and grounding must be independently verified.'}
