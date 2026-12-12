"""Conservative completeness checks over evaluator-produced support evidence.

This module does not turn designer declarations into mechanical certificates.
R2 combines independently measured protected regions and installation-screened
ring attachments with source-backed bearing types. Other attachment mechanisms
remain explicit coverage gaps. R1 still needs complete verified rigid groups.
"""
from collections import Counter


def missing(reason, **evidence):
    return dict(status='FAIL', finding_code='missing_evidence', reason=reason, **evidence)


def coverage(rot, man, support, rigid=None, verified_network=None):
    groups = rot.get('rigid_groups', {})
    if not isinstance(groups, dict) or not groups:
        return missing('Moving-group and joint coverage unavailable: no normalized rigid-group map')
    members = [part for group in groups.values() for part in group]
    duplicates = sorted(k for k, n in Counter(members).items() if n > 1)
    bearing_solids = {x['instance_id'] for x in man['instances'] if 'BEARING' in x.get('roles', [])}
    declared = [part for b in rot.get('bearings', []) for part in b.get('solids', [])]
    bearing_inventory_complete = bool(bearing_solids) and set(declared) == bearing_solids and len(declared) == len(set(declared))
    required = set(support.get('required_moving_parts', []))
    missing_members = sorted(required - set(members))
    graph = {g: set() for g in groups}
    invalid_joints = []
    for joint in support.get('joints', []):
        pair = joint.get('groups', [])
        if len(pair) != 2 or pair[0] == pair[1] or any(g not in graph for g in pair) or not joint.get('bearings'):
            invalid_joints.append(pair)
            continue
        graph[pair[0]].add(pair[1]); graph[pair[1]].add(pair[0])
    grounded = set(support.get('global_constraints', {}).get('grounded', [])) & set(graph)
    reachable = set(grounded)
    todo = list(grounded)
    while todo:
        for other in graph[todo.pop()] - reachable:
            reachable.add(other); todo.append(other)
    required_groups = {g for g, ids in groups.items() if required & set(ids)}
    disconnected = sorted(required_groups - reachable)
    topology_complete = (bool(required_groups) and bearing_inventory_complete and not duplicates
                         and not missing_members and not invalid_joints and not disconnected
                         and support.get('coverage_complete') is True
                         and support.get('geometry_complete') is True)
    evidence = dict(bearing_inventory_complete=bearing_inventory_complete,
                    duplicated_group_members=duplicates, missing_group_members=missing_members,
                    invalid_joints=invalid_joints, required_groups=sorted(required_groups),
                    grounded_groups=sorted(grounded), reachable_groups=sorted(reachable),
                    disconnected_groups=disconnected, nominal_topology_complete=bool(topology_complete))
    measured_groups={row['group_id']:row for row in (rigid or {}).get('groups',[])}
    unresolved_groups=[g for g in groups if measured_groups.get(g,{}).get('status')!='PASS']
    evidence['rigid_group_components']=[measured_groups[g] for g in sorted(measured_groups)]
    evidence['unverified_rigid_groups']=sorted(unresolved_groups)
    if verified_network is not None:
        evidence['verified_network_status']=verified_network.get('status')
        evidence['verified_network_missing_evidence']=verified_network.get('missing_evidence',[])
        evidence['grounded_groups']=verified_network.get('grounded_groups',[])
        if (verified_network.get('status')=='PASS' and bearing_inventory_complete
            and not duplicates and not missing_members and not unresolved_groups):
            return dict(evidence,status='PASS',finding_code='verified_pass',
                        reason='CAD occurrence inventory, measured rigid ring ownership and every supported joint reach verified fixed structure',
                        missing_certificates=[])
    # The present adapter does not independently establish every rigid attachment
    # underlying ring ownership. Nominal graph coverage is useful partial evidence,
    # but cannot meet the rule's requirement that unsupported joints fail R1.
    return missing('Nominal moving-group/joint coverage and support-to-ground graph checked; '
                   'complete verified ring-owner coupling and supported-joint coverage remain unavailable',
                   **evidence, missing_certificates=(['verified_rigid_group_couplings'] if unresolved_groups else [])+['all_supported_joint_certificates'])


def interfaces(support, protected=None, attachments=None, procurement=None, rotation=None, rigid=None):
    bearings = [b for j in support.get('joints', []) for b in j.get('bearings', [])]
    ids = [b.get('bearing_id') for b in bearings]
    unique = bool(ids) and None not in ids and len(ids) == len(set(ids))
    coaxial = bool(bearings) and all(b.get('coaxial') is True for b in bearings)
    seated = bool(bearings) and all(b.get('seats_present') is True for b in bearings)
    envelopes={b['bearing_id']:b for b in (protected or {}).get('bearings',[])}
    declarations={b['bearing_id']:b for b in (rotation or {}).get('bearings',[])}
    measured_attachments=(attachments or {}).get('interfaces',[])
    allowed_types={'radial','single_row_deep_groove','angular_contact','double_row_angular_contact','four_point_contact','crossed_roller'}
    rows=[];missing_set=set()
    for bearing in bearings:
        identity=bearing.get('bearing_id');d=declarations.get(identity,{});env=envelopes.get(identity,{})
        ring_rows=[]
        for side in ['inner_ring','outer_ring']:
            ring=bearing.get('ring_evidence',{}).get(side,{})
            occurrence=ring.get('instance');owners={s['owner_instance'] for s in ring.get('seat_contacts',[])}
            candidates=[a for a in measured_attachments if a.get('status')=='PASS'
                        and a.get('nominal_contact_area_mm2',0)>0
                        and ((a.get('a')==occurrence and a.get('b') in owners)
                             or (a.get('b')==occurrence and a.get('a') in owners))
                        and {'tx','ty','rx','ry','rz'}<=set(a.get('locked_local_dofs',[]))]
            if not candidates and owners:
                for group in (rigid or {}).get('groups',[]):
                    components=group.get('components',[])
                    if group.get('status')=='PASS' and len(components)==1 and occurrence in components[0] and owners & set(components[0]):
                        candidates.append(dict(interface_id='measured_rigid_group:'+group['group_id']))
            ring_rows.append({'side':side,'instance':occurrence,'attachment_verified':bool(candidates),
                              'interface_ids':[a['interface_id'] for a in candidates]})
            if not candidates:missing_set.update(['exact_ring_contact_patches','anti_creep_attachments'])
        type_verified=False
        for item in (procurement or {}).get('items',[]):
            if item.get('status')!='PASS' or not d.get('solids') or not any(set(unit)==set(d['solids']) for unit in item.get('unit_groups',[])):continue
            interpreted=item.get('interpretation') or {}
            type_verified=(interpreted.get('bearing_type') in allowed_types
                           and interpreted.get('bearing_type')==d.get('type')
                           and any(e.get('dimension')=='bearing_type' for e in item.get('retrieved_evidence',[])))
            if type_verified:break
        if not type_verified:missing_set.add('verified_rolling_bearing_arrangement')
        if env.get('status')!='PASS':missing_set.add('protected_internal_envelope_exclusion')
        rows.append({'bearing_id':identity,'rings':ring_rows,'catalog_type_verified':type_verified,
                     'protected_region':env,'status':'PASS' if type_verified and env.get('status')=='PASS' and all(r['attachment_verified'] for r in ring_rows) else 'FAIL'})
    if not bearings:missing_set.update(['exact_ring_contact_patches','anti_creep_attachments','protected_internal_envelope_exclusion','verified_rolling_bearing_arrangement'])
    if not unique:missing_set.add('unique_bearing_inventory')
    if not coaxial:missing_set.add('coaxial_ring_axes')
    if not seated:missing_set.add('nominal_ring_seat_coverage')
    complete=unique and coaxial and seated and all(r['status']=='PASS' for r in rows)
    result=dict(
                   bearing_ids=ids, unique_bearings=unique, nominal_coaxiality_verified=coaxial,
                   nominal_seat_candidates_present=seated,
                   missing_certificates=sorted(missing_set),bearing_interfaces=rows)
    if complete:
        return dict(result,status='PASS',finding_code='verified_pass',
                    reason='Measured ring interfaces, screened nominal anti-creep attachments, protected internal regions and source-backed rolling-bearing types verified',
                    scope='Nominal ring-interface certificate only; axial stops, support rank, load paths and installation remain separate checks')
    if any(r['protected_region'].get('finding_code')=='demonstrated_failure' for r in rows):
        return dict(result,status='FAIL',finding_code='demonstrated_failure',reason='Foreign geometry occupies a measured protected bearing region')
    return missing('Bearing interface certificate incomplete; see affected rings and precise missing measurements',**result)
