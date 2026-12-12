"""Find actual output insert seats without counting unrelated assembly inserts."""
import math

def meets_axial_minimum(interval, minimum):
    """Compare nominal lengths with roundoff allowance, not physical tolerance.

    E.g. 47.9-46 is slightly less than 1.9 in binary floating point. Account
    only for coordinate arithmetic precision; substantive shortfall still fails.
    """
    lo,hi=interval
    if not all(math.isfinite(x) for x in (lo,hi,minimum)) or hi<=lo or minimum<=0:
        return False
    allowance=32*max(math.ulp(lo),math.ulp(hi),math.ulp(minimum))
    return hi-lo>=minimum-allowance

def qualified_output_faces(seat, minimum=1.9):
    return [m['face']['face'] for m in seat['matches']
            if seat['nominal_bore'] and meets_axial_minimum(m['range_mm'],minimum)]

def output_insert_seats(man, inventory):
    parts={p['instance_id']:p for p in inventory['parts']}
    out=parts[man['output_instance_id']]
    declared=man.get('output_insert_seat_ids')
    selected=None
    if declared is not None:
        selected=set()
        for reference in declared:
            owner,number=reference.rsplit(':Face',1)
            if owner!=man['output_instance_id']:raise ValueError('Output insert seat belongs to another part')
            index=int(number)
            if index not in {f['face'] for f in out['faces']}:raise ValueError('Unknown output insert seat face')
            if index in selected:raise ValueError('Duplicate output insert seat face')
            selected.add(index)
    rows=[]
    for meta in man['instances']:
        if 'INSERT' not in meta.get('roles',[]) or meta.get('nominal_thread')!='M2':
            continue
        p=parts[meta['instance_id']]
        cyl=[f for f in p['faces'] if f['type']=='Cylinder' and abs(f['Axis'][2])>.999999]
        if not cyl:continue
        outer=max(cyl,key=lambda f:f['Radius'])
        matches=[]
        for face in out['faces']:
            if selected is not None and face['face'] not in selected:continue
            if face['type']!='Cylinder' or abs(face['Axis'][2])<=.999999:continue
            lo=max(face['bbox_mm'][0][2],outer['bbox_mm'][0][2])
            hi=min(face['bbox_mm'][1][2],outer['bbox_mm'][1][2])
            if hi>lo and math.dist(face['Center'][:2],outer['Center'][:2])<1e-4 and abs(face['Radius']-outer['Radius'])<.1:
                matches.append({'face':face,'range_mm':[lo,hi]})
        if matches:
            rows.append({'insert':p['instance_id'],'nominal_bore':any(abs(f['Radius']-1)<.01 and f['orientation']=='Reversed' for f in cyl),'matches':matches})
    return rows
