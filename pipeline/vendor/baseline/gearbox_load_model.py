"""Prospective nominal rigid-body load model before component stress analysis.

Geometry must be measured. Ideal seated-joint behavior is explicitly conditional;
retention, bearing support and purchased capacity remain independently scored.
"""
import numpy as np
from common import read, write
from component_fem import expected_gear_loads
from rigid_statics import solve

def build(man,inventory,kin,interfaces,rotation,envelopes):
    parts={p['instance_id']:p for p in inventory['parts']};meta={p['instance_id']:p for p in man['instances']}
    origins={i:p['center_mm'] for i,p in parts.items()};external={i:np.zeros(6) for i in parts}
    def add(i,f,m,point):external[i][:3]+=f;external[i][3:]+=np.asarray(m)+np.cross(np.asarray(point)-origins[i],f)
    if not kin.get('valid'):raise ValueError('Verified serial fixed-ring planetary kinematics required')
    toothloads={}
    for i in parts:
        loads=expected_gear_loads(i,kin);toothloads[i]=loads
        for l in loads:add(i,l['force_N'],l['moment_Nmm'],l['moment_center_mm'])
    rotors=[i for i,p in meta.items() if 'MOTOR_ROTOR' in p.get('roles',[])];cases=[i for i,p in meta.items() if 'MOTOR_FIXED' in p.get('roles',[])]
    if len(rotors)!=1 or len(cases)!=1:raise ValueError('Unique supplied motor rotor and stator required')
    torque=1910/kin['ratio_float'];add(rotors[0],[0,0,0],[0,0,torque],[0,0,0]);add(cases[0],[0,0,0],[0,0,-torque],[0,0,0])
    add(man['output_instance_id'],[0,0,0],[0,0,-1910],[0,0,0])
    edges=[];unavailable=[];lookup={};exempt=[]
    protected={b['bearing_id']:b for b in envelopes['bearings']}
    proxy_members={i:set(b['solids']) for b in rotation['bearings'] if protected.get(b['bearing_id'],{}).get('status')=='PASS'
                   for i in protected[b['bearing_id']].get('kinematic_proxy_occurrences',[])}
    mount_bodies={ref.rsplit(':Face',1)[0] for ref in man.get('fixture_face_ids',[])}
    independently_grounded=mount_bodies|set(cases)
    for c in interfaces['connections']:
        if c['mechanism'] in ['gear_mesh','rolling_bearing','supplied_motor']:continue
        if any(i in proxy_members and {c['a'],c['b']}<=proxy_members[i] for i in [c['a'],c['b']]):
            exempt.append(dict(interface_id=c['id'],reason='Protected internal bearing proxy; force transfer represented between its measured inner/outer rings'));continue
        if {c['a'],c['b']}<=independently_grounded:
            exempt.append(dict(interface_id=c['id'],reason='Both endpoints independently grounded through actual mounts or supplied motor case; no connecting material inferred'));continue
        if not c['geometry_verified']:
            unavailable.append(dict(interface_id=c['id'],a=c['a'],b=c['b'],
                                    reason='Mating geometry unavailable: '+('; '.join(dict.fromkeys(e['reason'] for e in c['missing_evidence'])) or 'no face pairs supplied'),
                                    faces=[f for e in c['missing_evidence'] for f in e.get('faces',[])],details=c['missing_evidence']));continue
        nominal_insert=(c['mechanism']=='other' and any('INSERT' in meta[i].get('roles',[]) for i in [c['a'],c['b']])
                        and all(p['kind']=='cylindrical_seat' for p in c['patches']))
        if c['mechanism'] not in ['form_closure','bolted','interference_fit'] and not nominal_insert:
            unavailable.append(dict(interface_id=c['id'],a=c['a'],b=c['b'],reason='Connection mechanism requires an explicit nominal transfer adapter'));continue
        # Explicit ideal seated assembly assumption, not a verified physical
        # fixed joint. A bearing's internal rotation is never fixed here.
        patch=c['patches'][0]; point=patch.get('center_mm',patch.get('origin_mm'))
        edge=dict(id=c['id'],a=c['a'],b=c['b'],axis=c['frame']['axis'],point_mm=point,free_dofs=c['free_dofs'],
                  evidence=c['patches'],conditional_model='Intended assembled joint, after verified finite mating geometry; finite retention capacity excluded')
        if 'x_axis' in c['frame']:edge['x_axis']=c['frame']['x_axis']
        edges.append(edge);lookup[edge['id']]=c
    for b in rotation['bearings']:
        e=protected.get(b['bearing_id'],{})
        if e.get('status')!='PASS':
            unavailable.append(dict(bearing_id=b['bearing_id'],reason='Bearing internal geometry not verified'));continue
        a,d=b['inner_ring']['instance'],b['outer_ring']['instance'];point=((np.asarray(origins[a])+origins[d])/2).tolist()
        # Point radial + axial force transfer; two spaced bearings resist tilt.
        edge=dict(id='bearing:'+b['bearing_id'],a=a,b=d,axis=e['axis'],point_mm=point,free_dofs=['rx','ry','rz'])
        edges.append(edge)
    for ref in man.get('fixture_face_ids',[]):
        i,n=ref.rsplit(':Face',1);face=parts[i]['faces'][int(n)-1]
        if face['type']!='Plane' or face['area_mm2']<=1e-5:raise ValueError('External mount requires positive planar face '+ref)
        edges.append(dict(id='mount:'+ref,a=i,b=None,axis=[0,0,1],point_mm=face['center_mm'],free_dofs=[]))
    edges.append(dict(id='supplied_motor_case',a=cases[0],b=None,axis=[0,0,1],point_mm=origins[cases[0]],free_dofs=[]))
    # The provided motor's internal bearing leaves its axial rotation free.
    edges.append(dict(id='supplied_motor_internal',a=rotors[0],b=cases[0],axis=[0,0,1],point_mm=[0,0,0],free_dofs=['rz']))
    result=solve(origins,edges,{i:w.tolist() for i,w in external.items()})
    return dict(result,method='nominal-rigid-gearbox-static-v2',connections=edges,unavailable_interfaces=unavailable,
                mapping_complete=not unavailable,modeled_interface_exemptions=exempt,
                external_body_wrenches={i:w.tolist() for i,w in external.items()},gear_loads=toothloads,
                assumptions=['Fixed-ring serial sun-input carrier-output stages; equal planet sharing',
                             'Ideal seated declared joints only after actual finite mating geometry verification',
                             'Bearing rings transfer radial/axial force at measured center; no internal torsional coupling',
                             'Redundant reaction distribution is nominal equal scaled compliance, not measured stiffness',
                             'Separate RS/FIT/SRC gates establish actual attachment adequacy; this conditional model cannot pass those gates'])
