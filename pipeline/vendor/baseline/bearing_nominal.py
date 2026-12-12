"""Relationship-first nominal bearing-support verdict from measured evidence.

User convention 2026-11-21: fitted/clamped ring connections are ideal kinematic
attachments after geometric/reference verification. Manufacturing fit capacity,
installation and full-cycle clearance are separate criteria, never prerequisites.
"""
from collections import Counter
from bearing_nominal_network import DOFS,BEARING_LOCKS,analyze,basis

def evaluate(manifest,rotation,interfaces,geometry):
    errors=[];unresolved=[];failures=[]
    def problem(kind,reason,**extra):kind.append(dict(reason=reason,**extra))
    parts=geometry['parts'];groups=rotation.get('rigid_groups',{})
    if not groups or any(not ns for ns in groups.values()):problem(errors,'Nonempty body groups required')
    members=[n for ns in groups.values() for n in ns]
    if len(members)!=len(set(members)):problem(errors,'Duplicate rigid-group membership')
    owner={n:g for g,ns in groups.items() for n in ns}
    bearings=rotation.get('bearings',[]);bc=Counter(b['bearing_id'] for b in bearings)
    if any(n!=1 for n in bc.values()):problem(errors,'Duplicate bearing identity')
    ring_list=[b[k]['instance'] for b in bearings for k in ['inner_ring','outer_ring']]
    if len(ring_list)!=len(set(ring_list)):problem(errors,'A physical ring is reused by multiple bearings')
    rings=set(ring_list);proxies={b['internal_proxy'] for b in bearings if b.get('internal_proxy')}
    if len(proxies)!=len([b for b in bearings if b.get('internal_proxy')]):problem(errors,'A protected proxy is reused by multiple bearings')
    if rings&proxies:problem(errors,'A protected core cannot also be a ring')
    if set(owner)|proxies!=set(parts) or set(owner)&proxies:problem(errors,'Group/proxy coverage differs from actual geometry')
    if set(parts)!={p['instance_id'] for p in manifest['instances']}:problem(errors,'Manifest and geometry inventories differ')
    declared=interfaces.get('connections',[]);cc=Counter(c['id'] for c in declared)
    if any(n!=1 for n in cc.values()):problem(errors,'Duplicate connection identity')
    con={c['id']:c for c in declared};measured={c['id']:c for c in geometry['connections']}
    bm={b['bearing_id']:b for b in geometry['bearings']}
    attachments=interfaces.get('bearing_attachments',[])
    ac=Counter(a['instance'] for a in attachments)
    if set(ac)!=rings or any(v!=1 for v in ac.values()):problem(errors,'One attachment record for every distinct ring is required')
    if errors:return dict(status='UNRESOLVED',finding_code='invalid_input',errors=errors,agent_requests=[],method='nominal-bearing-support-v2')
    # Registered abstract joints have fixed semantics. GENERAL is available for
    # named local freedoms; unsupported mechanisms require checked interpretation.
    signatures={'FIXED':set(),'REVOLUTE':{'rz'},'CYLINDRICAL':{'tz','rz'},'PRISMATIC':{'tz'}}
    edges=[];used_rolling=set();attachment_results=[]
    for c in declared:
        if c['mechanism'] in ['rolling_bearing','supplied_motor'] and (c.get('type')!='REVOLUTE' or c.get('free_dofs')!=['rz']):
            problem(errors,'Internal bearing/motor declaration must preserve its intended revolution',connection_id=c['id'])
        if c['mechanism'] in ['gear_mesh','rolling_bearing','supplied_motor']:continue
        try:
            free=c['free_dofs']
            if len(free)!=len(set(free)) or not set(free)<=set(DOFS):raise ValueError('Invalid local freedom set')
            if c['type'] in signatures and set(free)!=signatures[c['type']]:raise ValueError('Joint type/free DOFs disagree')
            if c['type'] not in signatures and c['type']!='GENERAL':raise ValueError('Unknown mechanical joint type')
            basis(c['frame']['axis'],c['frame'].get('x_axis'))
            m=measured.get(c['id'],{})
            if m.get('status')!='PASS':raise ValueError(m.get('reason','No geometry evidence'))
            locked=m.get('measured_locked_dofs',[d for d in DOFS if d not in free])
            edges.append(dict(id=c['id'],a=c['a'],b=c['b'],point_mm=c['frame']['origin_mm'],axis=c['frame']['axis'],x_axis=c['frame'].get('x_axis'),locked_dofs=locked))
        except (ValueError,KeyError,TypeError) as e:
            target=errors if str(e) in ['Invalid local freedom set','Joint type/free DOFs disagree','Finite 3-vector required','Unit axis required','Orthogonal unit x_axis required'] else unresolved
            problem(target,str(e),connection_id=c['id'],endpoints=[c['a'],c['b']])
    edgeids={e['id'] for e in edges}
    for a in attachments:
        n=a['instance'];record=dict(instance=n,owner_group=a['owner_group'],seat_connections=a.get('seat_connections',[]))
        if owner.get(n)!=a['owner_group']:problem(errors,'Ring owner and group membership disagree',ring=n)
        expected_bearing=next(b for b in bearings if n in [b['inner_ring']['instance'],b['outer_ring']['instance']])
        if a.get('ring') not in ['inner_ring','outer_ring'] or expected_bearing.get(a.get('ring'),{}).get('instance')!=n:problem(errors,'Attachment ring-side mismatch',ring=n)
        if a.get('bearing_id')!=expected_bearing['bearing_id']:problem(errors,'Attachment bearing identity mismatch',ring=n)
        for field in ['seat_connections','anti_creep_connections','axial_positive_connections','axial_negative_connections','retainer_connections']:
            if any(k not in con for k in a.get(field,[])):problem(errors,'Unknown ring attachment connection reference',ring=n,field=field)
        # A clearance pilot can identify a valid seat without itself supplying
        # restraint. Independent clamps/retainers may locate the ring instead.
        seat=[con[k] for k in a.get('seat_connections',[]) if k in con and
              (k in edgeids or measured.get(k,{}).get('mating_geometry_verified') and
               any(m.get('kind')=='coaxial_seat' for m in measured.get(k,{}).get('measurements',[])))]
        valid=[c for c in seat if n in [c['a'],c['b']] and owner.get(c['b'] if c['a']==n else c['a'])==a['owner_group']]
        if not valid:problem(unresolved,'No verified ring seat connects to its named owner',ring=n)
        record['status']='PASS' if valid else 'UNRESOLVED';attachment_results.append(record)
    for b in bearings:
        identity=b['bearing_id'];m=bm.get(identity,{})
        a,c=b['inner_ring']['instance'],b['outer_ring']['instance']
        matching=[x for x in declared if x['mechanism']=='rolling_bearing' and {x['a'],x['b']}=={a,c}]
        if len(matching)!=1:problem(errors,'Bearing requires exactly one internal rolling connection',bearing_id=identity);continue
        used_rolling.add(matching[0]['id'])
        if m.get('status')!='PASS':problem(unresolved,m.get('reason','No measured bearing geometry'),bearing_id=identity);continue
        if m.get('protected_intrusions'):problem(failures,'Foreign solid penetrates the protected bearing interior',bearing_id=identity,witnesses=m['protected_intrusions'])
        a,c=b['inner_ring']['instance'],b['outer_ring']['instance']
        for k in ['inner_ring','outer_ring']:
            if owner.get(b[k]['instance'])!=b[k]['owner_group']:problem(errors,'Ring owner record mismatch',bearing_id=identity)
        kind=b['type']
        if kind not in BEARING_LOCKS:problem(unresolved,'Bearing type needs a validated directional constraint adapter',bearing_id=identity,bearing_type=kind);continue
        edges.append(dict(id='bearing:'+identity,a=a,b=c,point_mm=m['point_mm'],axis=m['axis'],locked_dofs=list(BEARING_LOCKS[kind])))
    if used_rolling!={c['id'] for c in declared if c['mechanism']=='rolling_bearing'}:problem(errors,'Unaccounted rolling-bearing connections')
    meta={p['instance_id']:p for p in manifest['instances']};grounded=set(geometry['fixture_instances']);motor_ids=set()
    for c in declared:
        if c['mechanism']!='supplied_motor':continue
        ends=[meta.get(n,{}) for n in [c['a'],c['b']]]
        cases=[p['instance_id'] for p in ends if p.get('material')=='supplied_motor' and 'MOTOR_FIXED' in p.get('roles',[])]
        rotors=[p['instance_id'] for p in ends if p.get('material')=='supplied_motor' and 'MOTOR_ROTOR' in p.get('roles',[])]
        if len(cases)!=1 or len(rotors)!=1:problem(errors,'Invalid supplied-motor exemption',connection_id=c['id']);continue
        grounded.add(cases[0]);motor_ids.add(c['id'])
        edges.append(dict(id=c['id'],a=c['a'],b=c['b'],point_mm=c['frame']['origin_mm'],axis=c['frame']['axis'],locked_dofs=list(BEARING_LOCKS['motor_internal'])))
    # A ring may float relative to its owner. Non-ring structural members of a
    # declared body must nevertheless move rigidly together in the actual graph.
    structural={g:[n for n in ns if n not in rings] for g,ns in groups.items()}
    reps={g:(ns or groups[g])[0] for g,ns in structural.items()}
    queries=[];used_bearings=[];participating=set()
    for j in rotation.get('joints',[]):
        try:
            a,c=j['body_a'],j['body_b'];a0,c0=reps[a],reps[c]
            if j.get('free_dofs')!=['rz']:raise ValueError('This bearing gate requires an intended revolute joint; other task motions need a registered task adapter')
            ids=j.get('bearing_ids',[])
            if not ids and j.get('connection_id') not in motor_ids:problem(failures,'Intended rotating joint has no declared rolling bearing',joint_id=j['id'])
            for bid in ids:
                if bid not in bc:raise ValueError('Unknown bearing in intended joint')
                b=next(b for b in bearings if b['bearing_id']==bid)
                if {b['inner_ring']['owner_group'],b['outer_ring']['owner_group']}!={a,c}:raise ValueError('Bearing does not connect intended joint bodies')
                used_bearings.append(bid)
                m=bm.get(bid,{})
                if m.get('status')=='PASS':
                    import numpy as np
                    axis=np.array(j['axis_direction']);basis(axis);delta=np.array(m['point_mm'])-j['axis_origin_mm']
                    if np.linalg.norm(np.cross(axis,m['axis']))>1e-7 or np.linalg.norm(delta-axis*(delta@axis))>1e-5:raise ValueError('Intended joint axis differs from measured bearing axis')
            queries.append(dict(id=j['id'],a=a0,b=c0,point_mm=j['axis_origin_mm'],axis=j['axis_direction']))
            participating|={a,c}
        except (KeyError,ValueError,TypeError) as e:problem(errors,str(e),joint_id=j.get('id'))
    if Counter(used_bearings)!=Counter({bid:1 for bid in bc}):problem(errors,'Each bearing must occur in exactly one intended support joint')
    groundgroups={owner[n] for n in grounded if n in owner}
    if set(groups)-participating-groundgroups:problem(unresolved,'Body groups lack intended motion/support classification',groups=sorted(set(groups)-participating-groundgroups))
    requests=[dict(kind='interpret_connection',connection_id=u['connection_id'],reason=u['reason'],allowed_action='Propose an existing attachment mechanism with the same endpoints, exact face references and declared freedoms; numerical/CAD verification remains mandatory') for u in unresolved if 'connection_id'in u]
    result=dict(reason='Measured nominal ring attachments and global bearing support; fit capacity, assembly and whole-cycle clearance remain separate',method='nominal-bearing-support-v2',status='UNRESOLVED',finding_code='missing_evidence',
        errors=errors,missing_evidence=unresolved,demonstrated_failures=failures,agent_requests=requests,
        ring_attachment_results=attachment_results,selected_body_groups=list(groups),selected_bearings=list(bc),
        constraint_specs=edges,joint_specs=queries,
        scope='Nominal bearing arrangement, attachments and permitted motion. No fit strength, printer calibration, installation or whole-revolution clearance gate.',
        assumptions=['Verified declared fitted/clamped connections are ideal kinematic attachments; their stated free DOFs are preserved.',
                     'Bearing internal constraints follow explicit ideal type definitions; ordinary deep-groove rings transmit radial/axial location but no single-point tilt restraint.',
                     'Gear meshes never supply bearing support. A floating ring is allowed if the complete body arrangement still removes unwanted axial motion.',
                     'Foreign penetration of the measured inter-ring annulus is checked at the installed pose; full-cycle interference is separate.'])
    if errors:result['finding_code']='invalid_input';return result
    try:
        ring_queries=[]
        for b in bearings:
            m=bm.get(b['bearing_id'],{})
            if m.get('status')!='PASS':continue
            for side in ['inner_ring','outer_ring']:
                n=b[side]['instance'];a=next(a for a in attachments if a['instance']==n)
                floating=any('tz' in con[k].get('free_dofs',[]) for k in a.get('seat_connections',[]) if k in con)
                ring_queries.append(dict(a=n,b=reps[b[side]['owner_group']],point_mm=m['point_mm'],axis=m['axis'],allowed_free_dofs=['tz'] if floating else []))
        network=analyze({n:p['center_mm'] for n,p in parts.items() if n not in proxies},grounded,edges,queries,{g:ns for g,ns in structural.items() if ns},ring_queries)
        result['network']=network
    except (ValueError,KeyError) as e:problem(unresolved,str(e));return result
    # An unproven extra contact cannot change support or lock rotation when both
    # endpoints already belong to the SAME independently verified fixed body.
    # Retain the diagnostic; never promote that interface itself to PASS.
    fixed_owner={n:k for k,ns in network['fixed_components'].items() for n in ns}
    redundant=[u for u in unresolved if len(u.get('endpoints',[]))==2
               and all(n in fixed_owner for n in u['endpoints'])
               and fixed_owner[u['endpoints'][0]]==fixed_owner[u['endpoints'][1]]]
    result['nonblocking_interface_diagnostics']=redundant
    unresolved[:]=[u for u in unresolved if u not in redundant]
    result['agent_requests']=[r for r in requests if any(u.get('connection_id')==r['connection_id'] for u in unresolved)]
    result['agent_requests'] += [dict(kind='review_support_evidence',issue=u,
        allowed_action='Identify existing submitted evidence or propose a separately tested reusable adapter. Never change CAD, ownership, intended freedoms or numeric verdicts.') for u in unresolved if 'connection_id' not in u]
    if failures:result.update(status='FAIL',finding_code='demonstrated_failure')
    elif unresolved:pass
    elif network['status']=='PASS':result.update(status='PASS',finding_code='verified_pass')
    else:result.update(status='FAIL',finding_code='demonstrated_failure')
    return result
