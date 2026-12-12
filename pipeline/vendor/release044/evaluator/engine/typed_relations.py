"""Cross-record semantic invariants, independent of object/operation names.

No CAD inference or physical restraints are granted here. This single binding
record is used by admission and mandatory tool-obligation dispatch.
"""
def compile_relations(docs):
    si=docs['structural_interfaces.json'];plan=docs['assembly_plan.json']
    connections={c['id']:c for c in si['connections']}
    screws={s['id']:s for s in si.get('installed_screws',[])}
    inserts={s['id']:s for s in si.get('nominal_inserts',[])}
    bodies={b['instance_id']:b for b in docs['design_manifest.json']['instances']}
    errors=[];bindings={};required=[];screw_events={s:[] for s in screws}
    def err(path,reason):errors.append(dict(path=path,reason=reason))
    for c in connections.values():
        if c['mechanism']!='bolted':continue
        stacks=[s for s in si.get('clamp_stacks',[]) if s['connection_id']==c['id']]
        expected={s['screw'] for s in stacks}
        allowed={n for s in stacks for n in s['members']}
        allowed.update(screws[n]['insert_id'] for n in expected if n in screws)
        hardware=set(c['hardware'])
        if not expected or not expected<=hardware or hardware-allowed:
            err('structural_interfaces.json/connections/'+c['id']+'/hardware',
                'Hardware must include every associated clamp screw and only members/receivers of its actual clamp stacks')
        actual_screws={n for n in hardware if n in screws}
        if actual_screws!=expected:
            err('structural_interfaces.json/connections/'+c['id']+'/hardware','Connection screws differ from associated clamp-stack screws')
        bindings[c['id']]=dict(screws=sorted(expected),stacks=[s['id'] for s in stacks])
    for op in plan['operations']:
        acting=set(op['instances']);established=[connections[k] for k in op['establishes_connections'] if k in connections]
        participating=set()
        for c in established:
            candidates=(set(bindings[c['id']]['screws']) if c['mechanism']=='bolted' else
                        {c['a'],c['b']} & set(screws) if c['mechanism']=='thread_engagement' else None)
            if candidates is not None:
                if not acting & candidates:
                    err('assembly_plan.json/operations/'+op['id'],'Establishing screw relation '+c['id']+' requires its actual screw as the acting participant')
                participating.update(acting & candidates)
        if participating:
            required.append(op['id'])
            if op['process_type']!='fasten' or len(acting)!=1:
                err('assembly_plan.json/operations/'+op['id'],'Establishing a screw/thread/clamp relation requires a singleton fasten operation and complete tool procedure')
            for n in participating:screw_events[n].append(op['id'])
        released=[connections[k] for k in op.get('removes_connections',[]) if k in connections]
        removing=set()
        for c in released:
            candidates=(set(bindings[c['id']]['screws']) if c['mechanism']=='bolted' else
                        {c['a'],c['b']} & set(screws) if c['mechanism']=='thread_engagement' else None)
            if candidates is not None:
                if not acting & candidates:
                    err('assembly_plan.json/operations/'+op['id'],'Releasing screw relation '+c['id']+' requires its actual screw as the acting participant')
                removing.update(acting & candidates)
        if removing:
            required.append(op['id'])
            if op['process_type']!='remove' or len(acting)!=1:
                err('assembly_plan.json/operations/'+op['id'],'Releasing an installed screw requires a singleton remove operation and complete tool procedure')
        if op['process_type']=='fasten' and (len(acting)!=1 or not acting<=set(screws) or not participating):
            err('assembly_plan.json/operations/'+op['id'],'Fasten must operate one installed screw and establish its actual thread or clamp relation')
        logical=acting & set(inserts)
        if logical and op['process_type'] not in ('insert_install','insert_remove'):
            err('assembly_plan.json/operations/'+op['id'],'Logical insert operations must use insert_install or insert_remove')
        if logical or op['process_type'] in ('insert_install','insert_remove'):
            required.append(op['id'])
        if participating or removing or logical or op['process_type']=='fasten':
            if not all(k in op for k in ('tool_axis','tool_tip_path','tool_withdrawal_tip_path')):
                err('assembly_plan.json/operations/'+op['id'],'Mandatory hardware operation lacks tool axis, approach or withdrawal')
    for n,events in screw_events.items():
        if not events:err('structural_interfaces.json/installed_screws/'+n,'Installed screw lacks an explicit fastening/connection-establishment operation')
    for b in docs['rotational_support.json']['bearings']:
        for key in ('inner_ring','outer_ring'):
            ring=b[key]
            for sign,ids in ring['retention_connections'].items():
                direct=[connections[i] for i in ids if i in connections and ring['instance'] in (connections[i]['a'],connections[i]['b'])]
                # A fitted cylindrical seat has no axial stop. Internal bearing,
                # motor and gear laws cannot certify independent ring retention.
                if not any(c['mechanism'] in ('surface_contact','bolted','thread_engagement') for c in direct):
                    err('rotational_support.json/bearings/'+b['bearing_id']+'/'+key+'/retention_connections/'+sign,
                        'Signed ring retention needs a declared direct physical stop, clamp or thread; a sliding seat/internal bearing is insufficient')
    return dict(schema='typed-relation-bindings-v1',bolted=bindings,screw_operations=screw_events,
                required_tool_operations=sorted(set(required)),errors=errors)
