"""Explicit ring attachment intent bound to independently measured certificates.

References never create constraints. Existing measured form closure, screened
interference and independently connected stops remain the engineering adapters.
"""
from common import finding

FIELDS=('seat_connections','anti_creep_connections','axial_positive_connections',
        'axial_negative_connections','retainer_connections')

def validate(doc,rotation,required=False):
    rows=doc.get('bearing_attachments')
    if rows is None:return ['bearing_attachments: one record per inner/outer ring required'] if required else []
    if not isinstance(rows,list):return ['bearing_attachments: list required']
    connections={c['id']:c for c in doc.get('connections',[])}
    raw=rotation.get('bearings',[])
    if not isinstance(raw,list):return ['rotational_support.bearings: list required']
    if any(not isinstance(b,dict) or not isinstance(b.get('bearing_id'),str) or not b['bearing_id'] for b in raw):return ['rotational_support.bearings: every record requires a nonempty bearing_id']
    if len({b['bearing_id'] for b in raw})!=len(raw):return ['rotational_support.bearings: duplicate bearing_id']
    bearings={b['bearing_id']:b for b in raw}
    errors=[];seen=set()
    for n,row in enumerate(rows):
        p='bearing_attachments['+str(n)+']: '
        if not isinstance(row,dict):errors.append(p+'object required');continue
        bid,side=row.get('bearing_id'),row.get('ring')
        if not isinstance(bid,str) or bid not in bearings or side not in ['inner_ring','outer_ring']:
            errors.append(p+'known bearing_id and inner_ring/outer_ring required');continue
        key=(bid,side)
        if key in seen:errors.append(p+'duplicate bearing/ring')
        seen.add(key);ring=bearings[bid].get(side,{})
        if not isinstance(ring,dict) or not isinstance(ring.get('instance'),str) or not isinstance(ring.get('owner_group'),str):
            errors.append(p+'rotational_support ring requires canonical instance and owner_group fields');continue
        if row.get('instance')!=ring['instance'] or row.get('owner_group')!=ring['owner_group']:
            errors.append(p+'ring identity/owner differs from rotational_support.json')
        if not isinstance(row.get('method'),str) or not row['method'].strip():errors.append(p+'attachment method required')
        for field in FIELDS:
            refs=row.get(field)
            if not isinstance(refs,list) or any(not isinstance(k,str) or k not in connections for k in refs):
                errors.append(p+field+': known connection IDs required');continue
            if len(refs)!=len(set(refs)):errors.append(p+field+': duplicate references')
        for field in ['seat_connections','anti_creep_connections','axial_positive_connections','axial_negative_connections']:
            # Honest floating/unsupported intent is representable, but never passes.
            if row.get(field)==[] and not row.get('missing_evidence'):
                errors.append(p+field+': identify connections or explain missing_evidence')
        for cid in (row.get('seat_connections',[]) if isinstance(row.get('seat_connections',[]),list) else []):
            if isinstance(cid,str) and cid in connections and ring['instance'] not in [connections[cid]['a'],connections[cid]['b']]:
                errors.append(p+'seat connection does not touch the specified ring')
    expected={(bid,side) for bid in bearings for side in ['inner_ring','outer_ring']}
    if seen!=expected:errors.append('bearing_attachments: missing ring records '+str(sorted(expected-seen)))
    return errors

def evaluate(doc,rotation,rigid,attachments,planar):
    errors=validate(doc,rotation,required=True)
    if errors:return finding(False,'Per-ring attachment evidence is incomplete',missing_evidence=[dict(reason=e) for e in errors])
    connections={c['id']:c for c in doc['connections']}
    fits={r['interface_id']:r for r in attachments.get('interfaces',[]) if r.get('status')=='PASS'}
    planes={r['id']:r for r in planar.get('connections',[]) if r.get('status')=='FORM_CLOSED'}
    groups={r['group_id']:r for r in rigid.get('groups',[])}
    proven_connection_ids={p.get('connection_id') for p in rigid.get('proofs',[])}
    proven_connection_ids.update(cid for p in rigid.get('proofs',[]) for cid in p.get('connection_ids',[]))
    rows=[]
    for row in doc['bearing_attachments']:
        ring=row['instance'];owner=row['owner_group'];missing=[]
        if row.get('missing_evidence'):missing.append(dict(reason=str(row['missing_evidence'])))
        for cid in row['anti_creep_connections']:
            c=connections[cid]
            measured=(cid in planes and set(planes[cid].get('locked_dofs',[]))=={'tx','ty','tz','rx','ry','rz'})
            measured|=any(fid in fits and {fits[fid]['a'],fits[fid]['b']}=={c['a'],c['b']} for fid in c.get('fit_ids',[]))
            measured|=cid in proven_connection_ids
            if not measured:missing.append(dict(interface_id=cid,reason='Anti-creep attachment lacks measured form closure or a passing interference-fit certificate; a fixed/bolted label alone supplies no proof'))
        group=groups.get(owner,{})
        if group.get('status')!='PASS':
            missing.append(dict(reason='Ring and retainers are not independently connected to their claimed owner',
                                owner_group=owner,unconnected_components=group.get('components',[])))
        # Full measured group proof already includes both signs of axial
        # retention; submitted stop lists only locate intended evidence.
        rows.append(dict(bearing_id=row['bearing_id'],ring=row['ring'],instance_id=ring,
                         owner_group=owner,method=row['method'],**finding(not missing,
                         'Measured ring attachment and securing chain verified' if not missing else 'Ring attachment not established',
                         missing_evidence=missing)))
    return finding(all(r['status']=='PASS' for r in rows),'Per-ring attachment references checked against measured rigid ownership',
                   interfaces=rows,scope='Nominal kinematics only; no inferred preload, friction capacity or strength')
