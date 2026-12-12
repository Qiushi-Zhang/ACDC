"""Measured finite ports for the published translation-only bearing law.

Annular ring proxies omit rolling elements by definition. Internal transfer is
between the facing cylindrical ring surfaces, not a fictitious solid bridge.
Complete coaxial cylinders use their measured positive overlapping axial span.
"""
import math
import numpy as np

# Same positional tolerance as baseline/bearing_nominal_cad.py.
GEOMETRY_EPS_MM=1e-5


def record(data,c):
    records=data['documents']['rotational_support']['bearings']
    matches=[b for b in records if b['type'] in ('single_row_deep_groove','double_row_angular_contact','four_point_contact') and
        {b['inner_ring']['instance'],b['outer_ring']['instance']}=={c['a'],c['b']}]
    if len(matches)!=1:raise ValueError('Bearing needs one uniquely bound deep-groove record: '+c['id'])
    if not set(c.get('free_dofs',[]))<={'rx','ry','rz'} or 'rz' not in c.get('free_dofs',[]):
        raise ValueError('Invalid declared bearing freedoms: '+c['id'])
    return matches[0]


def finite_pair(data,c):
    b=record(data,c);axis=np.asarray(b['axis']['direction'],float);origin=np.asarray(b['axis']['origin_mm'],float)
    if axis.shape!=(3,) or origin.shape!=(3,) or not np.isfinite(origin).all() or not np.allclose(np.abs(axis),[0,0,1],rtol=0,atol=1e-8):
        raise ValueError('Bearing finite-port adapter requires measured common-Z rings')
    if not np.allclose(c['frame']['origin_mm'][:2],origin[:2],rtol=0,atol=GEOMETRY_EPS_MM):raise ValueError('Bearing connection center differs from bearing record')
    measured=[]
    for key in ('inner_ring','outer_ring'):
        name=b[key]['instance'];part=data['parts'][name]
        if 'BEARING' not in part['roles']:raise ValueError('Bearing record lacks physical ring occurrence')
        faces=[]
        for f in part['faces']:
            if f['type']!='Cylinder':continue
            if not np.allclose(np.abs(f['Axis']),[0,0,1],rtol=0,atol=1e-8):raise ValueError('Non-coaxial bearing surface')
            if np.linalg.norm(np.asarray(f['Center'])[:2]-origin[:2])>GEOMETRY_EPS_MM:raise ValueError('Bearing geometry and axis differ')
            span=abs(f.get('angular_span_rad',0))
            if abs(span-2*math.pi)>1e-7:raise ValueError('Partial bearing cylinder requires a measured union adapter')
            lo,hi=f['bbox_mm'][0][2],f['bbox_mm'][1][2];radius=f['Radius']
            if not radius>0 or hi-lo<=1e-7:raise ValueError('Degenerate bearing port')
            area=2*math.pi*radius*(hi-lo)
            if abs(f['cad_face']['area_mm2']-area)>1e-6*max(1,area):raise ValueError('Bearing surface area is not a complete cylinder')
            faces.append((radius,f,lo,hi))
        if len(faces)!=2:raise ValueError('Expected two uniquely measured cylindrical surfaces per annular bearing ring')
        faces.sort(key=lambda x:x[0]);chosen=faces[-1] if key=='inner_ring' else faces[0]
        if any(abs(x[2]-chosen[2])>1e-7 or abs(x[3]-chosen[3])>1e-7 for x in faces):raise ValueError('Stepped bearing ring needs an explicit finite-port adapter')
        measured.append((name,chosen))
    (_,inner),(_,outer)=measured
    if inner[0]>=outer[0]-GEOMETRY_EPS_MM:raise ValueError('No protected inter-ring separation')
    center=(inner[2]+inner[3])/2
    if abs(center-(outer[2]+outer[3])/2)>GEOMETRY_EPS_MM:raise ValueError('Offset bearing rings need an explicit adapter')
    lo,hi=max(inner[2],outer[2]),min(inner[3],outer[3])
    if hi-lo<=GEOMETRY_EPS_MM:raise ValueError('Bearing rings have no finite axial overlap')
    point=np.r_[origin[:2],center]
    # An axis origin is not a bearing-center declaration. The published law
    # acts at the independently measured ring midpoint.
    patches={n:dict(body=n,faces=[f['face']],axial_range_mm=[lo,hi],axis=[0,0,1],
        expected_area_mm2=2*math.pi*r*(hi-lo)) for n,(r,f,_,_) in measured}
    return [patches[c['a']],patches[c['b']]],point.tolist()


def coverage(data,couplings,sign=1):
    """Every semantic connection must have explicit generated transfer evidence."""
    struct=data['documents']['structural_interfaces'];byid={c['id']:c for c in couplings}
    if len(byid)!=len(couplings):raise ValueError('Duplicate FEM coupling identity')
    from gear_interfaces import bindings,coverage as gear_coverage
    gears=bindings(data,sign);gear_ids=gear_coverage(data,couplings,sign)
    rows=[];bearings=[]
    for c in struct['connections']:
        kind=c['mechanism'];ids=[]
        if kind=='gear_mesh':ids=[gears[c['id']]['id']]
        elif kind=='supplied_motor':ids=['motor_internal']
        elif kind=='surface_contact':
            states=[r for r in data.get('declared_contact_states',[]) if r['connection']==c['id']]
            if len(states)!=len(c['mating_faces']):raise ValueError('Incomplete declared contact measurements')
            ids=[n for r in states for n in r['couplings']]
            if any(n not in byid for n in ids):raise ValueError('Missing measured contact coupling')
            rows.append(dict(connection=c['id'],mechanism=kind,couplings=ids,contact_states=states));continue
        elif kind=='thread_engagement':
            screws=[s for s in struct['installed_screws'] if {s['id'],s['thread']['receiver_face'].rsplit(':Face',1)[0]}=={c['a'],c['b']}]
            if len(screws)!=1:raise ValueError('Unbound explicit thread connection')
            ids=['thread_'+screws[0]['id']]
        elif kind=='bolted':
            if not c['hardware']:raise ValueError('Bolted connection has no resolved hardware: '+c['id'])
            screws=[s for s in struct['installed_screws'] if s['id'] in c['hardware']]
            accounted={n for s in screws for n in (s['id'],s['insert_id'])}
            if not screws or not set(c['hardware'])<=accounted:
                raise ValueError('Bolted hardware is not completely bound to installed screws: '+c['id'])
            for s in screws:ids.extend(['thread_'+s['id'],'head_'+s['id']])
        elif kind in ('keyed_snap_fit','split_ring_groove'):
            ids=[r['id'] for r in data.get('seated_retainer_contacts',[]) if r['connection']==c['id']]
        else:
            patches=c.get('patches',[])
            if len(patches)%2:raise ValueError('Unpaired FEM connection patches: '+c['id'])
            count=len(patches)//2
            if not patches and kind in ('rolling_bearing','purchased_deep_groove_ball_bearing_internal'):count=1
            ids=[c['id']+'_'+str(i) for i in range(count)]
            if any(n in byid and {p['body'] for p in byid[n]['patches']}!={c['a'],c['b']} for n in ids):
                raise ValueError('FEM transfer body binding differs: '+c['id'])
        if not ids or any(n not in byid or not byid[n]['directions'] for n in ids):
            raise ValueError('Accepted connection has no complete FEM transfer: '+c['id'])
        if kind in ('rolling_bearing','purchased_deep_groove_ball_bearing_internal'):
            b=record(data,c);bearings.append(b['bearing_id'])
            typed=data['documents']['design_manifest'].get('submission_version')=='mechascent-typed-170-v1'
            expected_kind='ideal_ball_bearing_revolute' if typed else 'ideal_deep_groove_internal_translation'
            if any(byid[n]['kind']!=expected_kind or len(byid[n]['directions'])!=(5 if typed else 3) for n in ids):raise ValueError('Bearing transfer law/coverage differs')
        rows.append(dict(connection=c['id'],mechanism=kind,couplings=ids))
    expected=[b['bearing_id'] for b in data['documents']['rotational_support']['bearings']]
    if sorted(bearings)!=sorted(expected) or len(bearings)!=len(set(bearings)):
        raise ValueError('Declared bearing inventory differs from FEM transfer inventory')
    return dict(status='COMPLETE',connections=rows,bearing_ids=sorted(bearings),gear_contact_ids=gear_ids,
        scope='Semantic connection transfer coverage; geometry/law/elastic validity checked separately')
