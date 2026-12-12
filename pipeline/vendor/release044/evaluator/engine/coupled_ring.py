"""Bound coordinated radial-offset installation; never a material/strength claim."""
import math,re
MODEL='coupled-split-ring-installation-v1'
class UnsupportedBinding(ValueError):
    pass

LEGACY="Coordinated split-annulus radial contraction, rigid translation of a mating gear or carrier group, and inverse recovery under NOMINAL_DEFORMATION_5; no friction or welded retention."

def bind(extension,documents):
    """Validate structured operation bindings; prose dimensions grant no credit."""
    match=re.fullmatch(r'/operations/(0|[1-9][0-9]*)',extension['json_pointer'])
    ops=documents.get('assembly_plan.json',{}).get('operations',[])
    if extension['document']!='assembly_plan.json' or not match or int(match[1])>=len(ops):
        raise ValueError('Coordinated ring request must bind an existing operation')
    i=int(match[1]);op=ops[i];definition=extension['physical_definition']
    delta=definition.get('radial_contraction_mm')
    if isinstance(delta,bool) or not isinstance(delta,(int,float)) or not math.isfinite(delta) or delta<=0:
        raise ValueError('Positive finite radial contraction required')
    if definition.get('translation_operation')!=op['id']:
        raise ValueError('Translation identity differs from extension pointer')
    if i+1>=len(ops) or ops[i+1]['id']!=definition.get('recovery_operation'):
        raise UnsupportedBinding('Coordinated ring recovery must immediately follow translation')
    recovery=ops[i+1]
    matches=[c for c in documents['structural_interfaces.json']['connections']
             if c['mechanism']=='split_ring_groove' and c['id'] in recovery['establishes_connections']]
    if len(matches)!=1:raise ValueError('Exactly one groove connection must be established by recovery')
    c=matches[0]
    if len(recovery['instances'])!=1 or recovery['instances'][0] not in (c['a'],c['b']):
        raise ValueError('Recovery must bind exactly one connection endpoint')
    ring=recovery['instances'][0];owner=c['b'] if ring==c['a'] else c['a']
    if recovery['establishes_connections']!=[c['id']]:
        raise UnsupportedBinding('Recovery of additional connections needs a joint certificate')
    by_id={q['id']:q for q in documents['structural_interfaces.json']['connections']}
    if any(by_id.get(k,{}).get('mechanism') in ('keyed_snap_fit','split_ring_groove') for k in op.get('establishes_connections',[])):
        raise UnsupportedBinding('Translation establishing another compliant connection needs a joint certificate')
    if recovery['instances']!=[ring] or ring not in extension['instance_ids'] or owner not in extension['instance_ids']:
        raise ValueError('Ring and owner identities must bind recovery and extension')
    if any(v!=recovery['translation_path'][0] for v in recovery['translation_path']):
        raise UnsupportedBinding('Recovery operation must not introduce an unverified rigid stroke')
    if ring in op['instances'] and owner in op['instances'] or ring not in op['instances'] and owner not in op['instances']:
        raise UnsupportedBinding('Exactly one of ring and groove owner must move during coordinated insertion')
    if recovery['id'] not in c['assembly_operation_ids']:
        raise ValueError('Connection must bind its recovery operation')
    return dict(model=MODEL,operation=op['id'],recovery=recovery['id'],connection=c['id'],ring=ring,
                radial_offset_mm=-float(delta),source_path=extension['document']+extension['json_pointer'])

def install(shapes,op,before,c,binding):
    from reversible_installation import split_ring,clear_envelope,Unsupported,ring_connection
    from sweep import operation
    from outcomes import answer,unavailable
    try:c=ring_connection(shapes,c)
    except Unsupported as exc:return unavailable('PIPELINE_GAP',MODEL,dict(connection=c['id'],reason=str(exc)))
    if binding['ring']!=c['a']:return unavailable('PIPELINE_GAP',MODEL,dict(connection=c['id'],reason='Recovery endpoint is not the independently measured ring'))
    ring=c['a'];start=op['translation_path'][0];end=op['translation_path'][-1]
    initial=dict(before)
    for n in op['instances']:initial[n]=start
    if ring not in initial:return unavailable('PIPELINE_GAP',MODEL,dict(reason='Ring absent at contraction'))
    final=dict(initial)
    for n in op['instances']:final[n]=end
    try:
        model=split_ring(shapes[ring],c['frame']);delta=binding['radial_offset_mm']
        altered=dict(shapes);altered[ring]=model['make'](delta)
        if not altered[ring].isValid() or len(altered[ring].Solids)!=1:raise Unsupported('Invalid deformed ring')
        envelope=model['envelope'](delta)
        approach,checks0=clear_envelope(envelope,initial[ring],shapes,initial,{ring})
        recovery,checks1=clear_envelope(envelope,final[ring],shapes,final,{ring})
        proof=dict(connection=c['id'],operation=op['id'],recovery_operation=binding['recovery'],
            radial_offset_mm=delta,measured_geometry={k:v for k,v in model.items() if not callable(v)},
            contraction_clear=approach,recovery_clear=recovery,contraction_checks=checks0,recovery_checks=checks1,
            initial_ring_offset_mm=initial[ring],final_ring_offset_mm=final[ring])
        if not approach or not recovery:
            return unavailable('PIPELINE_GAP',MODEL,dict(proof,reason='Conservative deformation envelope not clear; no impossible-assembly claim'))
        motion=operation(altered,op,before);proof['translation']=motion
        # A blocked proposed deformation path does not disprove every compliant path.
        if motion['verdict']!='YES':
            return unavailable('PIPELINE_GAP',MODEL,dict(proof,reason='Requested coordinated path not certified; alternatives not disproved'))
        return answer('YES',MODEL,dict(proof,scope='Measured slotted-annulus continuous radial offset, held through exact rigid translation, inverse recovery to original CAD. No friction, strain survival or load capacity claim.'))
    except Unsupported as exc:
        return unavailable('PIPELINE_GAP',MODEL,dict(connection=c['id'],reason=str(exc)))
