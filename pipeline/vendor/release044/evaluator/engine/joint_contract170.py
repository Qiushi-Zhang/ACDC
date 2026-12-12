"""Dependency-free strict joint contract; no CAD or solver imports at admission."""
import math
MODEL='explicit-operating-joints-170-v1'
KINDS=('fixed','revolute','prismatic')
TOL=1e-7
POSE_MM=1e-5

def identity():return [[float(i==j) for j in range(4)] for i in range(4)]
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def frame(record):
    x=record['x_axis'];z=record['z_axis'];p=record['origin_mm']
    if not all(math.isfinite(v) for v in x+z+p) or abs(dot(x,x)-1)>TOL or abs(dot(z,z)-1)>TOL or abs(dot(x,z))>TOL:
        raise ValueError('Frame axes must be finite orthonormal unit vectors')
    y=[z[1]*x[2]-z[2]*x[1],z[2]*x[0]-z[0]*x[2],z[0]*x[1]-z[1]*x[0]]
    return [[x[i],y[i],z[i],p[i]] for i in range(3)]+[[0.,0.,0.,1.]]
def compose(*items):
    a=identity()
    for b in items:a=[[sum(a[i][k]*b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
    return a
def movement(joint,value=None):
    out=identity()
    if joint['type']=='fixed':return out
    a=joint['axis'];q=joint['reference_position'] if value is None else value
    if not all(math.isfinite(v) for v in a+[q]) or abs(dot(a,a)-1)>TOL:raise ValueError('Finite coordinate and unit joint axis required')
    if joint['type']=='prismatic':
        for i in range(3):out[i][3]=a[i]*q
    else:
        x,y,z=a;k=[[0,-z,y],[z,0,-x],[-y,x,0]]
        for i in range(3):
            for j in range(3):out[i][j]=(1. if i==j else 0.)+math.sin(q)*k[i][j]+(1-math.cos(q))*sum(k[i][v]*k[v][j] for v in range(3))
    return out
def pose_error(a,b):
    return any(abs(a[i][3]-b[i][3])>POSE_MM for i in range(3)) or any(abs(a[i][j]-b[i][j])>TOL for i in range(3) for j in range(3))
def poses(record,coordinates=None):
    coordinates=coordinates or {};declared={b['body']:frame(b['frame_world']) for b in record['bodies']}
    result={record['root_body']:declared[record['root_body']]};pending=list(record['joints'])
    while pending:
        ready=[j for j in pending if j['parent'] in result]
        if not ready:raise ValueError('Tree is disconnected or cyclic')
        for j in ready:
            if j['child'] in result:raise ValueError('Duplicate tree parent or root as child')
            result[j['child']]=compose(result[j['parent']],frame(j['origin_parent']),movement(j,coordinates.get(j['id'])),frame(j['child_frame_at_zero']))
            pending.remove(j)
    return result

def validate(docs, hashes):
    """Semantic checks after the closed JSON schema, before any CAD evaluation."""
    r = docs['operating_kinematics.json']
    man = docs['design_manifest.json']
    si = docs['structural_interfaces.json']
    support = docs['rotational_support.json']
    con = {c['id']: c for c in si['connections']}
    ids = {b['instance_id'] for b in man['instances']}
    errors = []
    def err(path, reason):
        errors.append(dict(path='operating_kinematics.json/'+path, reason=reason))
    if r['assembly_step_sha256'] != hashes['assembly.step']:
        err('assembly_step_sha256', 'Exact immutable STEP binding required')
    body_ids = [b['body'] for b in r['bodies']]
    if len(body_ids) != len(set(body_ids)) or set(body_ids) != ids:
        err('bodies', 'Exactly one frame per physical product body; logical receivers/tools are not product links')
    if r['root_body'] not in support['grounded']:
        err('root_body', 'Root must be an explicitly grounded product body; physical mounting is checked separately')
    motors = [b['instance_id'] for b in man['instances'] if b['body_class'] == 'motor_rotor']
    if motors != [r['input_body']] or r['output_body'] != man['output_instance_id']:
        err('input_body', 'Input/output must bind the supplied rotor and actual declared output')
    all_joints = r['joints'] + r['closure_joints']
    names = [j['id'] for j in all_joints]
    if len(names) != len(set(names)):
        err('joints', 'Joint IDs must be unique across tree and closure records')
    children = [j['child'] for j in r['joints']]
    if len(children) != len(set(children)) or set(children) != ids-{r['root_body']}:
        err('joints', 'Every non-root body needs exactly one tree parent; root has none')
    gear = {c['id'] for c in si['connections'] if c['mechanism'] == 'gear_mesh'}
    if len(r['gear_connections']) != len(set(r['gear_connections'])) or set(r['gear_connections']) != gear:
        err('gear_connections', 'List every existing gear-mesh connection exactly once; ratios are derived from measured teeth')
    contact_ids = r['contact_connections']
    if len(contact_ids) != len(set(contact_ids)) or any(k not in con or con[k]['mechanism'] != 'surface_contact' for k in contact_ids):
        err('contact_connections', 'Only existing surface-contact IDs, without duplicates')
    covered = set(r['gear_connections']) | set(contact_ids)
    for j in all_joints:
        path = 'joints/'+j['id']
        if j['parent'] not in ids or j['child'] not in ids or j['parent'] == j['child']:
            err(path, 'Distinct physical parent and child required')
        refs = j['connections']
        if not refs or len(refs) != len(set(refs)) or any(k not in con for k in refs):
            err(path+'/connections', 'Nonempty distinct existing realization connections required')
        covered.update(refs)
        if any(k in gear for k in refs):
            err(path, 'A gear mesh is a coupling equation, not a fixed or bearing joint')
        unrelated=[k for k in refs if k in con and
            not ({con[k]['a'],con[k]['b']} & {j['parent'],j['child']}) and
            not any(s['connection_id']==k and {j['parent'],j['child']}<=set(s['members']) for s in si['clamp_stacks'])]
        if unrelated:
            err(path+'/connections', 'Joint realization contains unrelated connections: '+str(unrelated))
        if j['type'] == 'fixed':
            if j['axis'] is not None or j['limits'] is not None or j['reference_position'] != 0:
                err(path, 'Fixed joints use null axis/limits and zero coordinate')
        else:
            if j['axis'] is None:
                err(path, 'Moving joint needs an axis')
                continue
            try: movement(j)
            except ValueError as ex: err(path, str(ex))
            lim = j['limits']
            if j['type'] == 'prismatic' and lim is None:
                err(path, 'Prismatic joints require finite limits; no hidden free translation')
            if lim is not None and not lim['lower'] <= j['reference_position'] <= lim['upper']:
                err(path, 'Reference coordinate outside ordered limits')
    if covered != set(con):
        err('connections', 'Every existing connection must have an explicit joint, gear or contact disposition; missing='+str(sorted(set(con)-covered)))
    if errors:
        return errors
    try:
        expected = {b['body']: frame(b['frame_world']) for b in r['bodies']}
        actual = poses(r)
        for n in expected:
            if (pose_error(actual[n],expected[n])):
                err('bodies/'+n, 'Composed reference pose disagrees with the body frame bound to the submitted STEP; no automatic repositioning')
        for j in r['closure_joints']:
            predicted = compose(expected[j['parent']],frame(j['origin_parent']),movement(j),frame(j['child_frame_at_zero']))
            target = expected[j['child']]
            if (pose_error(predicted,target)):
                err('closure_joints/'+j['id'], 'Closure reference transform is inconsistent')
    except (ValueError, KeyError) as ex:
        err('frames', str(ex))
    return errors

