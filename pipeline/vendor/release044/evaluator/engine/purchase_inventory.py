"""Single source for purchased coverage and optional supplied-unit annotations.

Native-thread declarations never become purchased inserts merely because an
upstream motor adapter is unresolved. Such identities remain dependency gaps.
An optional supplied-unit grouping cannot exempt an ordinary purchased item.
"""
def classify(docs, external_ids=()):
    parts={r['instance_id']:r for r in docs['design_manifest.json']['instances']}
    inserts={r['id']:r for r in docs['structural_interfaces.json'].get('nominal_inserts',[])}
    interpreted=docs.get('_nominal_extensions',{})
    native={r['id'] for r in interpreted.get('native_threads',[])}
    declared_native={n for n,r in inserts.items() if r.get('receiver_kind')=='native_thread'}
    unresolved=declared_native-native
    motor_ids=set(docs['design_manifest.json'].get('motor',{}).get('instances',[]))
    supplied={n for n in motor_ids if n in parts and {'SUPPLIED','MOTOR'}<=set(parts[n].get('roles',[]))}
    # Identity resolution, roles and owner checks remain separate prerequisites.
    pending_native={n for n in unresolved if inserts[n]['face'].rsplit(':Face',1)[0] in supplied}
    optional=supplied|native|pending_native
    rowmap={r['item_id']:r for r in docs.get('purchase_bom.csv',[])}
    units=[];annotations=[];problems=[];seen=[];unit_ids=[]
    for u in docs['purchase_unit_groups.json'].get('units',[]):
        members=u.get('members',[]);row=rowmap.get(u.get('item_id'),{})
        unit_ids.append(u.get('id'))
        seen.extend(members)
        annotation=(u.get('kind')=='motor' and row.get('supplier')=='supplied'
                    and members and set(members)<=optional)
        if annotation:
            if row.get('quantity')!='1':
                problems.append({'unit':u['id'],'reason':'Supplied motor annotation quantity must be one'})
            annotations.append({'unit':u['id'],'item_id':u['item_id'],'members':list(members),
                                'identity_resolved':not bool(set(members)&pending_native),
                                'meaning':'Optional supplied motor/native-feature annotation; not purchased inventory'})
        else:
            units.append(u)
            if row.get('supplier')=='supplied':
                problems.append({'unit':u.get('id'),'reason':'Only verified supplied motor members/native features may use a supplied row'})
    if len(seen)!=len(set(seen)):
        problems.append({'reason':'Members must occur at most once, including supplied annotations'})
    if len(unit_ids)!=len(set(unit_ids)):
        problems.append({'reason':'Duplicate unit identities'})
    required={n for n,p in parts.items() if 'SUPPLIED' not in p['roles'] and 'CUSTOM_PRINTED' not in p['roles']}|(set(inserts)-native-declared_native)|set(external_ids)
    coverage=[n for u in units for n in u.get('members',[])]
    missing=sorted(required-set(coverage));extra=sorted(set(coverage)-required)
    # Do not prescribe purchase mappings for a native-thread identity whose
    # supplied-unit interpretation has not yet succeeded.
    if missing or extra or len(coverage)!=len(set(coverage)):
        problems.append({'reason':'Physical/logical purchased units and external screws must be mapped exactly once',
                         'missing':missing,'extra':extra})
    used={u['item_id'] for u in units}
    for row in docs.get('purchase_bom.csv',[]):
        if row.get('supplier')=='supplied' and row['item_id'] in used and not unresolved:
            problems.append({'item_id':row['item_id'],'reason':'Purchased items cannot inherit the supplied motor exemption'})
    return dict(units=units,annotations=annotations,required=sorted(required),coverage=coverage,
                unresolved_native=sorted(unresolved),problems=problems)
