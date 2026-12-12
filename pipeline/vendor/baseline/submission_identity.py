"""Identity/shape checks for new final packages, before consumer indexing.

These validate declared references only, never physical attachment or feasibility.
Legacy interpretation is a separate explicitly retained path.
"""
import math
from collections import Counter

def text(x): return isinstance(x,str) and bool(x)
def finite(x): return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)
def strings(x): return isinstance(x,list) and all(text(v) for v in x)

def errors(man,rs,fits):
    out=[]
    for name,value in [('design_manifest',man),('rotational_support',rs),('fit_table',fits)]:
        if not isinstance(value,dict):out.append(name+': object required')
    if out:return out
    rows=man.get('instances')
    if not isinstance(rows,list) or any(not isinstance(r,dict) or not text(r.get('instance_id')) for r in rows):
        return ['design_manifest.instances: list of objects with nonempty instance_id required']
    ids={r['instance_id'] for r in rows}
    stages=man.get('stages')
    if not isinstance(stages,list) or len(stages)!=2:out.append('design_manifest.stages: exactly two stage objects required')
    else:
        for n,s in enumerate(stages):
            p=f'design_manifest.stages[{n}]'
            if not isinstance(s,dict):out.append(p+': object required');continue
            for key in ['sun','ring','carrier']:
                if not text(s.get(key)) or s[key] not in ids:out.append(p+'.'+key+': exact existing occurrence ID required')
            planets=s.get('planets')
            if not strings(planets) or not planets or len(set(planets))!=len(planets) or any(v not in ids for v in planets):
                out.append(p+'.planets: nonempty list of unique existing occurrence IDs required')
            if not finite(s.get('module_mm')) or s['module_mm']<=0:out.append(p+'.module_mm: positive finite number required')
            teeth=s.get('teeth',{k:s.get(k+'_teeth') for k in ['sun','planet','ring']})
            if not isinstance(teeth,dict) or any(not isinstance(teeth.get(k),int) or isinstance(teeth.get(k),bool) or teeth[k]<=0 for k in ['sun','planet','ring']):
                out.append(p+': positive integer sun/planet/ring tooth counts required in teeth or *_teeth fields')
            if 'pressure_angle_deg' in s and (not finite(s['pressure_angle_deg']) or not 0<s['pressure_angle_deg']<90):out.append(p+'.pressure_angle_deg: finite angle between 0 and 90 degrees required')
    for key in ['output_instance_id']:
        if not text(man.get(key)) or man[key] not in ids:out.append('design_manifest.'+key+': exact existing occurrence ID required')
    groups=rs.get('rigid_groups')
    if not isinstance(groups,dict) or any(not text(g) or not strings(v) for g,v in groups.items()):
        out.append('rotational_support.rigid_groups: object mapping group IDs to occurrence-ID lists required');groups={}
    members=Counter(x for values in groups.values() for x in values)
    for x,count in members.items():
        if x not in ids:out.append('rotational_support.rigid_groups: unknown occurrence '+x)
        if count!=1:out.append('rotational_support.rigid_groups: duplicate membership '+x)
    bearings=rs.get('bearings');cores=set();seen=set();covered=set()
    if not isinstance(bearings,list):out.append('rotational_support.bearings: list required');bearings=[]
    for n,b in enumerate(bearings):
        p=f'rotational_support.bearings[{n}]'
        if not isinstance(b,dict):out.append(p+': object required');continue
        bid=b.get('bearing_id')
        if not text(bid):out.append(p+'.bearing_id: nonempty string required')
        elif bid in seen:out.append(p+'.bearing_id: duplicate '+bid)
        else:seen.add(bid)
        solids=b.get('solids')
        if not strings(solids) or not solids:out.append(p+'.solids: nonempty occurrence-ID list required');solids=[]
        if len(set(solids))!=len(solids) or covered.intersection(solids):out.append(p+'.solids: duplicate physical bearing occurrence')
        covered.update(solids)
        if any(x not in ids for x in solids):out.append(p+'.solids: unknown occurrence')
        rings=[]
        for side in ['inner_ring','outer_ring']:
            ring=b.get(side)
            if not isinstance(ring,dict):out.append(p+'.'+side+': object required');continue
            inst=ring.get('instance');owner=ring.get('owner_group')
            if not text(inst) or inst not in solids:out.append(p+'.'+side+'.instance: member of this bearing solids list required')
            else:rings.append(inst)
            if not text(owner) or owner not in groups:out.append(p+'.'+side+'.owner_group: exact existing rigid-group ID required')
            elif text(inst) and inst not in groups[owner]:out.append(p+'.'+side+': ring occurrence must belong to its declared owner_group')
        if len(rings)==2 and rings[0]==rings[1]:out.append(p+': distinct physical inner and outer rings required')
        cores.update(set(solids)-set(rings))
    for x in sorted(ids-cores):
        if members[x]!=1:out.append('rotational_support.rigid_groups: exactly one owner required for '+x)
    fit_rows=fits.get('records')
    if not isinstance(fit_rows,list):out.append('fit_table.records: list required')
    else:
        from reference_contract import face_pair
        for n,r in enumerate(fit_rows):
            if not isinstance(r,dict):out.append(f'fit_table.records[{n}]: object required');continue
            try:face_pair(r)
            except (ValueError,TypeError):out.append(f'fit_table.records[{n}]: new final submissions require exact hole/shaft face references; interpretation_error is legacy-only')
    return out
