"""One representation contract for new submissions and evaluator normalization.

These checks establish syntax only. They never infer a physical constraint.
"""
VERSION='canonical-submission-v1'

def strings(value):
    return isinstance(value,list) and all(isinstance(x,str) and bool(x) for x in value)

def metadata_errors(man,rs,fits):
    errors=[]
    if not all(isinstance(x,dict) for x in (man,rs,fits)):
        return ['design_manifest, rotational_support and fit_table must be JSON objects']
    groups=rs.get('rigid_groups')
    if not isinstance(groups,dict) or any(not isinstance(k,str) or not k or not strings(v) for k,v in groups.items()):
        errors.append('rotational_support.json rigid_groups: use {"group_id":["occurrence_id",...]} (not a list of group records)')
    stages=man.get('stages')
    if not isinstance(stages,list) or any(not isinstance(s,dict) or not isinstance(s.get('carrier'),str) or not s['carrier'] for s in stages):
        errors.append('design_manifest.json stages: list of objects; each carrier is one occurrence ID string, with companion bodies in rigid_groups')
    errors.extend(bearing_errors(rs))
    rows=fits.get('records')
    if not isinstance(rows,list):errors.append('fit_table.json: use records: [...] (not interfaces)')
    else:
        for n,r in enumerate(rows):
            if not isinstance(r,dict):errors.append(f'fit_table.json records[{n}]: object required');continue
            if not r.get('interpretation_error') and any(not isinstance(r.get(k),str) or not r[k] for k in ('hole_occurrence','shaft_occurrence')):
                errors.append(f'fit_table.json records[{n}]: hole_occurrence and shaft_occurrence strings required; if genuinely unknown explain interpretation_error instead of inventing a mapping')
    return errors

def bearing_errors(rs):
    rows=rs.get('bearings') if isinstance(rs,dict) else None
    if not isinstance(rows,list):return ['rotational_support.json bearings: list required']
    errors=[]
    for n,b in enumerate(rows):
        if not isinstance(b,dict) or not strings(b.get('solids')):
            errors.append(f'rotational_support.json bearings[{n}]: solids must list occurrence IDs (not instances)');continue
        for side in ('inner_ring','outer_ring'):
            ring=b.get(side)
            if not isinstance(ring,dict) or any(not isinstance(ring.get(k),str) or not ring[k] for k in ('instance','owner_group')):
                errors.append(f'rotational_support.json bearings[{n}].{side}: use {{"instance":"ring occurrence ID","owner_group":"group ID"}}')
    return errors

def bearing_owner_errors(rs):
    """Resolve group IDs literally; occurrence IDs and similar names are not aliases."""
    if not isinstance(rs,dict) or not isinstance(rs.get('rigid_groups'),dict):return []
    groups=rs['rigid_groups'];errors=[]
    for n,b in enumerate(rs.get('bearings',[]) if isinstance(rs.get('bearings'),list) else []):
        if not isinstance(b,dict):continue
        for side in ('inner_ring','outer_ring'):
            ring=b.get(side)
            if not isinstance(ring,dict):continue
            owner=ring.get('owner_group')
            if isinstance(owner,str) and owner not in groups:
                errors.append(f'rotational_support.json bearings[{n}].{side}.owner_group: unknown rigid-group ID {owner!r}; use an exact key from rigid_groups, not an occurrence ID or inferred alias')
    return errors
