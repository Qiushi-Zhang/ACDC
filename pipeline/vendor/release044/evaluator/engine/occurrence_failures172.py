"""Local necessary attachment failures; never propagate an unrelated global NO.

This consumes existing geometry-bound joint checks. It does not synthesize a
support network, turn missing evidence into failure, or certify any passing body.
"""
def failures(support, evidence):
    declared=evidence.get('declared_kinematics',{})
    realization=evidence.get('joint_realization',{})
    checks=realization.get('evidence',{}).get('checks',[]) if realization.get('status')=='DECIDED' else []
    joints={j['id']:j for j in declared.get('joints',[])}
    result={}
    for q in support['rotating']:
        name=q['instance']
        associated={name}|{b[k]['instance'] for b in support['bearings']
            for k in ('inner_ring','outer_ring') if b[k]['owner']==name}
        bearing_ids={b['bearing_id'] for b in support['bearings']
            if any(b[k]['owner']==name for k in ('inner_ring','outer_ring'))}
        proof=[]
        for index,row in enumerate(checks):
            if row.get('verdict')!='NO':continue
            j=joints.get(row.get('joint'),{})
            direct=(row.get('kind')=='joint_realization' and
                bool({j.get('parent'),j.get('child')}&associated))
            bearing=(row.get('kind')=='bearing_geometry' and row.get('bearing') in bearing_ids)
            if direct or bearing:
                proof.append(dict(check_index=index,check=row,
                    affected_instance=name,associated_bodies=sorted(associated),
                    binding='incident mandatory declared joint' if direct else 'owned bearing geometry'))
        # A measured ring-isolation violation is a necessary failure for an
        # occurrence owning that exact bearing. Preserve it even when another
        # contact prevents constructing the global support matrix. Do not
        # attribute the violation to unrelated bodies or infer a passing unit.
        isolation=evidence.get('bearing_ring_isolation',{})
        if isolation.get('policy_id')=='bearing-ring-isolation-v2':
            import math
            tol=isolation.get('contact_tolerance_mm')
            for index,row in enumerate(isolation.get('violations',[])):
                bearing=next((b for b in support['bearings']
                    if b['bearing_id']==row.get('bearing_id')),None)
                if bearing is None or bearing['bearing_id'] not in bearing_ids:continue
                rings={bearing[k]['instance'] for k in ('inner_ring','outer_ring')}
                if len(rings)!=2 or set(row.get('rings',[]))!=rings or row.get('body') in rings:continue
                if bearing['bearing_id'] not in isolation.get('checked_bearings',[]):continue
                if not isinstance(tol,(int,float)) or not math.isfinite(tol) or tol<0:continue
                contacts=row.get('contacts',{})
                valid=True
                for ring in rings:
                    c=contacts.get(ring,{})
                    distance=c.get('distance_mm')
                    valid=valid and c.get('bearing_id')==bearing['bearing_id'] and c.get('ring')==ring and c.get('body')==row.get('body')
                    valid=valid and isinstance(distance,(int,float)) and not isinstance(distance,bool) and math.isfinite(distance) and 0<=distance<=tol
                    valid=valid and bool(c.get('witness_points'))
                if valid:
                    proof.append(dict(check_index=index,check=row,affected_instance=name,
                        associated_bodies=sorted(associated),binding='owned bearing with measured both-ring contact',
                        policy_id=isolation['policy_id'],contact_tolerance_mm=tol))
        if proof:result[name]=proof
    return result
