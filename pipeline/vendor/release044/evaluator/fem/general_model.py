"""Rule-bound FEM model IR and provider-neutral agent completion boundary.

The trusted measurement compiler owns bodies, patches, supports and loads.
An agent selects a certified law/frame for each connection; it never supplies
executable code, solver tolerances, invented fixtures or material allowables.
New geometry can use these laws in arbitrary right-handed local frames.
"""
import copy,hashlib,json
from pathlib import Path
import numpy as np
from config import MATERIALS,PROFILE,TORQUE_NMM,STRESS_SCORING_POLICY

SCHEMA='seated-fem-model-v1'
POLICY=dict(profile=PROFILE,nominal_mesh_mm=.6,element='C3D4',materials=MATERIALS,
    equilibrium_tolerance=1e-5,mesh_volume_tolerance=.04,patch_area_tolerance=.08,
    max_body_rotation_rad=.1,max_elastic_displacement_fraction=.05,
    stress_scoring_policy=STRESS_SCORING_POLICY,deformation_limits_are_diagnostic_only=True,
    max_nodes_per_solid=360000,max_elements_per_solid=1800000,
    free_modes='unloaded_quotient_no_artificial_supports')
RULES={
 'seated_no_creep_sliding_cylinder':(0,1,3,4,5),
 'ideal_deep_groove_internal_translation':(0,1,2),
 'ideal_ball_bearing_revolute':(0,1,2,3,4),
 'seated_frictionless_cone':(0,1,2,3,4),
 'nominal_bonded_thread_engagement':(0,1,2,3,4,5),
 'seated_countersink_no_spin_constraint':(0,1,2,3,4),
 'seated_bilateral_backing_plane':(2,3,4),
 'seated_bilateral_axial_stop':(2,),
 'finite_flank_pitch_normal':(2,),
 'supplied_motor_revolute':(0,1,2,3,4),
 'seated_frictionless_planar_retainer':(2,3,4),
 'seated_frictionless_cylindrical_retainer':(0,1,3,4),
}

def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(value):return hashlib.sha256(canonical(value).encode()).hexdigest()
def exact_keys(value,keys):
    if not isinstance(value,dict) or set(value)!=set(keys):raise ValueError('Unexpected or missing object attributes')

def frame_from_axis(axis):
    z=np.asarray(axis,float)
    if z.shape!=(3,) or not np.isfinite(z).all() or abs(np.linalg.norm(z)-1)>1e-8:raise ValueError('Invalid unit axis')
    seed=np.eye(3)[np.argmin(abs(z))];x=np.cross(seed,z);x/=np.linalg.norm(x);y=np.cross(z,x)
    return np.column_stack((x,y,z)).tolist()

def directions(rule,frame):
    if rule not in RULES:raise ValueError('Unsupported FEM law: '+str(rule))
    R=np.asarray(frame,float)
    if R.shape!=(3,3) or not np.isfinite(R).all() or not np.allclose(R.T@R,np.eye(3),rtol=0,atol=1e-9) or abs(np.linalg.det(R)-1)>1e-9:
        raise ValueError('Frame must be orthonormal and right handed')
    B=np.zeros((6,6));B[:3,:3]=R.T;B[3:,3:]=R.T
    return B[list(RULES[rule])]

def same_rows(A,B):
    A=np.asarray(A,float);B=np.asarray(B,float)
    if A.ndim!=2 or A.shape[1]!=6 or not np.isfinite(A).all():return False
    if np.linalg.matrix_rank(A,tol=1e-10)!=len(B):return False
    return np.allclose(np.linalg.pinv(A)@A,np.linalg.pinv(B)@B,rtol=0,atol=1e-9)

def measured_problem(parts,couplings,anchors,loads,rigid_bodies,source_binding,sign):
    """INTERNAL compiler API, never an agent/designer certificate admission API.

    The caller has independently measured/authorized these finite interfaces.
    Validation of a proposal is always against this locally rebuilt problem.
    """
    if sign not in (-1,1) or isinstance(sign,bool):raise ValueError('Invalid case sign')
    if not parts or len(parts)>1000:raise ValueError('Invalid body count')
    rigid_bodies=set(rigid_bodies)
    if not rigid_bodies<=set(parts):raise ValueError('Unknown rigid body')
    bodies=[]
    for name,p in sorted(parts.items()):
        if not name or any(x in name for x in ('/','\\','..')):raise ValueError('Unsafe body identity')
        behavior='rigid' if name in rigid_bodies else 'deformable'
        if behavior=='deformable' and p['material'] not in MATERIALS:raise ValueError('Unsupported material')
        center=np.asarray(p['center_mm'],float)
        if center.shape!=(3,) or not np.isfinite(center).all():raise ValueError('Invalid body center')
        bodies.append(dict(id=name,behavior=behavior,material=p.get('material'),center_mm=center.tolist()))
    def patch(p):
        if p['body'] not in parts:raise ValueError('Unknown patch body')
        fs=p['faces']
        if not fs and p['body'] not in rigid_bodies:raise ValueError('Empty deformable patch')
        if len(set(fs))!=len(fs):raise ValueError('Duplicate face')
        for n in fs:
            if not isinstance(n,int) or isinstance(n,bool) or not 1<=n<=len(parts[p['body']]['faces']):raise ValueError('Invalid face reference')
            if parts[p['body']]['faces'][n-1]['cad_face']['area_mm2']<=1e-8:raise ValueError('Nonpositive patch area')
        canonical(p)
    slots=[]
    for c in couplings:
        rule=c['kind']
        if rule not in RULES:raise ValueError('Unsupported FEM law: '+rule)
        if len(c['patches'])!=2 or c['patches'][0]['body']==c['patches'][1]['body']:raise ValueError('Expected two different bodies')
        for p in c['patches']:patch(p)
        point=np.asarray(c['point_mm'],float)
        if point.shape!=(3,) or not np.isfinite(point).all():raise ValueError('Invalid interface point')
        frame=c.get('frame')
        if frame is None:
            frame=frame_from_axis(c['directions'][0][:3]) if rule in ('finite_flank_pitch_normal','seated_frictionless_planar_retainer') else np.eye(3).tolist()
        rows=directions(rule,frame)
        if not same_rows(c['directions'],rows):raise ValueError('Measured directions disagree with rule/frame')
        # For a compressive one-row contact, the orientation is physical: a
        # sign flip would invert the unilateral reaction acceptance check.
        if rule=='finite_flank_pitch_normal' and not np.allclose(c['directions'],rows,rtol=0,atol=1e-9):raise ValueError('Flank force orientation differs')
        evidence=dict(patches=c['patches'],point_mm=point.tolist(),directions=np.asarray(c['directions']).tolist(),kind=rule)
        slots.append(dict(id=c['id'],patches=copy.deepcopy(c['patches']),point_mm=point.tolist(),
            candidates=[dict(rule=rule,frame=frame)],evidence_sha256=digest(evidence),
            measured_directions=np.asarray(c['directions']).tolist(),
            provenance=dict(geometry='independently measured CAD/declarations',law='published nominal seating rule',assumed=True)))
    if len({s['id'] for s in slots})!=len(slots):raise ValueError('Duplicate connection identity')
    if len(set(anchors))!=len(anchors):raise ValueError('Duplicate support')
    for ref in anchors:
        n,k=ref.rsplit(':Face',1);patch(dict(body=n,faces=[int(k)]))
        # A fixed positive-area patch also fixes all six coordinates of a rigid body.
    for n,f in loads.items():
        if n not in rigid_bodies or np.asarray(f).shape!=(6,) or not np.isfinite(f).all():raise ValueError('Loads require a measured rigid driver and finite generalized wrench')
    p=dict(schema='measured-fem-problem-v1',policy=copy.deepcopy(POLICY),bodies=bodies,
        anchors=list(anchors),loads=copy.deepcopy(loads),sign=sign,slots=slots,source_binding=copy.deepcopy(source_binding))
    canonical(p);return p

def proposal_schema(problem):
    matrix=dict(type='array',minItems=3,maxItems=3,items=dict(type='array',minItems=3,maxItems=3,items=dict(type='number')))
    variants=[]
    for slot in problem['slots']:
        variants.append(dict(type='object',additionalProperties=False,
            required=['id','rule','frame','evidence_sha256'],properties=dict(
                id=dict(type='string',const=slot['id']),
                rule=dict(type='string',enum=sorted({c['rule'] for c in slot['candidates']})),
                frame=matrix,evidence_sha256=dict(type='string',const=slot['evidence_sha256']))))
    items=dict(anyOf=variants) if variants else False
    return dict(type='object',additionalProperties=False,required=['schema','problem_sha256','selections'],
        properties=dict(schema=dict(type='string',const='fem-model-proposal-v1'),
            problem_sha256=dict(type='string',const=digest(problem)),
            selections=dict(type='array',minItems=len(variants),maxItems=len(variants),items=items)))


def request(problem):
    return copy.deepcopy(dict(schema='fem-completion-request-v1',problem_sha256=digest(problem),
        instructions='Fill one selection per connection. Use only certified candidates. Preserve identity, evidence hash and fixed policy. Return JSON only; no code or new restraints.',
        fixed=dict(policy=problem['policy'],bodies=problem['bodies'],anchors=problem['anchors'],loads=problem['loads']),
        connections=[{k:s[k] for k in ('id','candidates','evidence_sha256','provenance')} for s in problem['slots']],
        response_schema=proposal_schema(problem)))


def default_proposal(problem):
    selections=[]
    for s in problem['slots']:
        if len(s['candidates'])!=1:raise ValueError('Agent proposal required for unresolved model choice')
        selections.append(dict(id=s['id'],evidence_sha256=s['evidence_sha256'],**copy.deepcopy(s['candidates'][0])))
    return dict(schema='fem-model-proposal-v1',problem_sha256=digest(problem),selections=selections)

def validate_proposal(problem,proposal):
    if problem.get('policy')!=POLICY:raise ValueError('Trusted benchmark policy changed')
    exact_keys(proposal,('schema','problem_sha256','selections'))
    if proposal['schema']!='fem-model-proposal-v1' or proposal['problem_sha256']!=digest(problem):raise ValueError('Stale or wrong model proposal binding')
    selections=proposal['selections']
    if not isinstance(selections,list) or len(selections)!=len(problem['slots']):raise ValueError('Incomplete connection coverage')
    for s in selections:exact_keys(s,('id','rule','frame','evidence_sha256'))
    selected={s['id']:s for s in selections}
    if len(selected)!=len(selections) or set(selected)!={s['id'] for s in problem['slots']}:raise ValueError('Connection identity mismatch')
    connections=[]
    for slot in problem['slots']:
        s=selected[slot['id']]
        if s['evidence_sha256']!=slot['evidence_sha256']:raise ValueError('Wrong evidence binding')
        if s['rule'] not in {x['rule'] for x in slot['candidates']}:raise ValueError('Uncertified law selection')
        rows=directions(s['rule'],s['frame'])
        if not same_rows(slot['measured_directions'],rows):raise ValueError('Proposal changes measured allowed motion')
        if s['rule']=='finite_flank_pitch_normal' and not np.allclose(rows,slot['measured_directions'],rtol=0,atol=1e-9):raise ValueError('Proposal flips compressive contact')
        connections.append(dict(id=s['id'],kind=s['rule'],frame=copy.deepcopy(s['frame']),directions=rows.tolist(),
            patches=copy.deepcopy(slot['patches']),point_mm=copy.deepcopy(slot['point_mm']),
            evidence_sha256=s['evidence_sha256'],provenance=copy.deepcopy(slot['provenance'])))
    return dict(schema=SCHEMA,problem_sha256=digest(problem),proposal_sha256=digest(proposal),
        policy=copy.deepcopy(problem['policy']),bodies=copy.deepcopy(problem['bodies']),
        couplings=connections,anchors=copy.deepcopy(problem['anchors']),loads=copy.deepcopy(problem['loads']),
        source_binding=copy.deepcopy(problem['source_binding']),sign=problem['sign'])

def parse_proposal(raw):
    if not isinstance(raw,str) or len(raw.encode())>2_000_000:raise ValueError('Proposal size/type limit')
    def pairs(items):
        d={}
        for k,v in items:
            if k in d:raise ValueError('Duplicate JSON attribute')
            d[k]=v
        return d
    def constant(x):raise ValueError('Nonfinite JSON value')
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=constant)

def complete(problem,transport,output):
    """One bounded provider-neutral call; transport(request) returns JSON text.

    Provider model/effort/token limits belong to the caller's authorized budget.
    All raw evidence is saved, including rejected proposals. No automatic paid
    retries, credentials, network access or arbitrary execution in this module.
    """
    problem=copy.deepcopy(problem)  # Freeze trusted evidence before exposing a request.
    out=Path(output);out.mkdir(parents=True,exist_ok=False);req=request(problem)
    (out/'request.json').write_text(json.dumps(req,indent=2,allow_nan=False)+'\n')
    try:
        raw=transport(req)
        if not isinstance(raw,str) or len(raw.encode())>2_000_000:raise ValueError('Proposal size/type limit')
        (out/'response.txt').write_text(raw)
        proposal=parse_proposal(raw);model=validate_proposal(problem,proposal)
        (out/'model.json').write_text(json.dumps(model,indent=2,allow_nan=False)+'\n')
        return model
    except Exception as e:
        (out/'error.json').write_text(json.dumps(dict(status='MODEL_PROPOSAL_REJECTED',physical_strength_verdict=None,score=None,reason=str(e)))+'\n')
        raise

def for_experiment(data,shoulders,sign,proposal=None):
    from model_topology import measured_topology
    from fem import L
    couplings,anchors,rotor,stator=measured_topology(data,shoulders,sign)
    axis=np.asarray(data['documents']['design_manifest']['axis']['direction'],float)
    if axis.shape!=(3,) or abs(np.linalg.norm(axis)-1)>1e-8:raise ValueError('Invalid torque axis')
    loads={n:np.r_[np.zeros(3),factor*sign*TORQUE_NMM*axis/L].tolist() for n,factor in ((rotor,1),(stator,-1))}
    from body_scope import rigid_bodies
    problem=measured_problem(data['parts'],couplings,anchors,loads,rigid_bodies(data),
        dict(extraction_sha256=digest(data),shoulders_sha256=digest(shoulders)),sign)
    from bearing_interfaces import coverage
    problem['connection_coverage']=coverage(data,couplings,sign)
    model=validate_proposal(problem,proposal if proposal is not None else default_proposal(problem))
    model['connection_coverage']=copy.deepcopy(problem['connection_coverage'])
    return problem,model,rotor,stator
