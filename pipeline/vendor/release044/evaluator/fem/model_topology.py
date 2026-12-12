"""One source of FEM coupling topology for rigid screening and elastic assembly.

Published laws and the eight anchor identities are unchanged. Missing bearing
ports are compiled from measured ring surfaces; coverage is checked before the
rigid screen. The screen adds no restraints and returns no strength verdict.
"""
import numpy as np

def refpatch(ref):
    name,n=ref.rsplit(':Face',1);return dict(body=name,faces=[int(n)])

def measured_topology(data,shoulders,sign):
    parts=data['parts'];docs=data['documents'];man=docs['design_manifest'];struct=docs['structural_interfaces']
    motors=[n for n,p in parts.items() if any(r in p['roles'] for r in ('MOTOR_STATOR','MOTOR_ROTOR'))]
    if len(motors)!=2:raise ValueError('Exactly one supplied motor rotor/stator pair required')
    couplings=[]
    def add(identity,patches,point,directions,kind):
        if len(patches)!=2:raise ValueError('Two-sided coupling required')
        couplings.append(dict(id=identity,patches=patches,point_mm=list(point),directions=np.asarray(directions).tolist(),kind=kind))
    from gear_interfaces import bindings
    gear_bindings=bindings(data,sign)
    I=np.eye(6)
    for c in struct['connections']:
        mechanism=c['mechanism'];point=c['frame']['origin_mm'];axis=np.array(c['frame']['axis'])
        if abs(abs(axis[2])-1)>1e-8:raise ValueError('Current adapter requires common-Z-axis joints')
        if mechanism=='supplied_motor':
            if set(data.get('validated_motor_pair') or [])!={c['a'],c['b']} or c.get('free_dofs')!=['rz']:raise ValueError('Unverified motor joint')
            continue # Exactly one ideal internal pair is added below.
        if mechanism=='gear_mesh':
            if c['id'] not in gear_bindings:raise ValueError('Unbound measured gear connection')
            continue # Existing signed finite-flank route below emits it exactly once.
        if mechanism in ('surface_contact','thread_engagement'):continue # measured shoulders / installed screw rows; audited in coverage
        if mechanism=='bolted':continue # Resolve actual screws/backing faces below.
        if mechanism in ('keyed_snap_fit','split_ring_groove'):
            contacts=[r for r in data.get('seated_retainer_contacts',[]) if r['connection']==c['id']]
            if not contacts:raise ValueError('Missing measured seated retainer contacts')
            for r in contacts:add(r['id'],r['patches'],r['point_mm'],r['directions'],r['kind'])
            continue
        if mechanism=='interference_fit':directions=I[[0,1,3,4,5]];kind='seated_no_creep_sliding_cylinder'
        elif mechanism in ('purchased_deep_groove_ball_bearing_internal','rolling_bearing'):
            typed=man.get('submission_version')=='mechascent-typed-170-v1'
            directions=I[:5] if typed else I[:3];kind='ideal_ball_bearing_revolute' if typed else 'ideal_deep_groove_internal_translation'
            if not c['patches']:
                from bearing_interfaces import finite_pair
                patches,center=finite_pair(data,c)
                add(c['id']+'_0',patches,center,directions,kind)
                continue
        else:raise ValueError('No FEM joint adapter: '+mechanism)
        # Compare both surface spans in the SAME global axis, independent of
        # OCC's arbitrary positive/negative cylinder parameter direction.
        for j in range(0,len(c['patches']),2):
            patches=[dict(p) for p in c['patches'][j:j+2]]
            fs=[parts[p['body']]['faces'][p['faces'][0]-1] for p in patches]
            lo=max(f['bbox_mm'][0][2] for f in fs);hi=min(f['bbox_mm'][1][2] for f in fs)
            if hi<=lo:raise ValueError('No measured cylinder span')
            for p in patches:p.update(axial_range_mm=[lo,hi],axis=[0,0,1])
            add(c['id']+'_'+str(j//2),patches,point,directions,kind)
    for s in struct['installed_screws']:
        h=s['head'];t=s['thread'];thread=[refpatch(t['screw_face']),refpatch(t['receiver_face'])]
        a,b=[parts[p['body']]['faces'][p['faces'][0]-1] for p in thread]
        axis=np.array([0.,0.,1.]);low=max(a['bbox_mm'][0][2],b['bbox_mm'][0][2]);hi=min(a['bbox_mm'][1][2],b['bbox_mm'][1][2])
        if hi<=low:raise ValueError('No screw/receiver engagement')
        for p in thread:p.update(axial_range_mm=[low,hi],axis=axis.tolist())
        point=np.asarray(a['Center']);point+=(.5*(low+hi)-point@axis)*axis
        add('thread_'+s['id'],thread,point,I,'nominal_bonded_thread_engagement')
        patches=[refpatch(h['head_face']),refpatch(h['seat_face'])]
        face=parts[patches[0]['body']]['faces'][patches[0]['faces'][0]-1]
        add('head_'+s['id'],patches,face['center_mm'],I[[0,1,2,3,4]],'seated_countersink_no_spin_constraint')
    # Backing contacts provide normal support, with no tangential bond/friction.
    seen=set()
    for stack in struct['clamp_stacks']:
        for pair in stack['contact_faces'][1:]:
            key=tuple(sorted(pair))
            if key in seen:continue
            seen.add(key);patches=list(map(refpatch,pair));p=patches[0];f=parts[p['body']]['faces'][p['faces'][0]-1]
            if f['type']!='Plane' or abs(abs(f['Axis'][2])-1)>1e-8:raise ValueError('Backing contact must be common-Z plane')
            add('backing_'+'_'.join(pair),patches,f['center_mm'],I[[2,3,4]],'seated_bilateral_backing_plane')
    declared_pairs={frozenset((p['body'],p['faces'][0]) for p in c['patches']) for c in data.get('declared_surface_contacts',[])}
    for s in shoulders:
        if frozenset((p['body'],p['faces'][0]) for p in s['patches']) not in declared_pairs:add(s['id'],s['patches'],s['point_mm'],I[[2]],'seated_bilateral_axial_stop')
    for c in data.get('declared_surface_contacts',[]):add(c['id'],c['patches'],c['point_mm'],c['directions'],c['kind'])
    for g in data['gear_contacts'][str(sign)]:
        add(g['id'],g['patches'],g['point_mm'],[np.r_[g['normal'],[0,0,0]]],'finite_flank_pitch_normal')
    # Internal motor bearings constrain five relative DOFs and permit spin.
    rotor=next(n for n in motors if 'MOTOR_ROTOR' in parts[n]['roles']);stator=next(n for n in motors if 'MOTOR_STATOR' in parts[n]['roles'])
    add('motor_internal',[dict(body=rotor,faces=[]),dict(body=stator,faces=[])],man['axis']['origin_mm'],I[:5],'supplied_motor_revolute')
    inserts={x['id']:x for x in struct['nominal_inserts']}
    fixedrefs=[inserts[x]['face'] for x in man['ground_interface']['inserts']]+list(man['output_insert_seat_ids'])
    if len(man['ground_interface']['inserts'])!=4 or len(man['output_insert_seat_ids'])!=4 or len(fixedrefs)!=8 or len(set(fixedrefs))!=8:raise ValueError('Four base and four output anchor holes required')
    from bearing_interfaces import coverage
    coverage(data,couplings,sign)  # Refuse incomplete topology before any readiness verdict.
    return couplings,fixedrefs,rotor,stator


def topology(data,shoulders,sign,proposal=None):
    from general_model import for_experiment
    _,model,rotor,stator=for_experiment(data,shoulders,sign,proposal)
    return model["couplings"],model["anchors"],rotor,stator
