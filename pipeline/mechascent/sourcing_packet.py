"""Compact sourcing context from original mechanical results, no new measurements."""
import collections,csv,json
from pathlib import Path
from .files import tree,digest
from .agent_sourcing import context

def read(p):return json.loads(Path(p).read_text())

def build(source,raw,measurements,label='submission'):
    path=Path(source);ctx=context(raw)
    docs={p.name:read(p) for p in path.glob('*.json')}
    man={r['instance_id']:r for r in docs['design_manifest.json']['instances']}
    inter=docs['structural_interfaces.json'];inserts={r['id']:r for r in inter['nominal_inserts']}
    screws={r['id']:r for r in inter['installed_screws']}
    for group in docs['external_mounting.json']['groups']:
        screws.update({r['id']:r for r in group['interfaces']['installed_screws']})
    bearings=docs['rotational_support.json']['bearings']
    members={m for u in ctx['sourcing_population'] for m in u['members']}
    schedule=list(csv.DictReader((path/'screw_schedule.csv').open())) if (path/'screw_schedule.csv').exists() else []
    profiles=collections.defaultdict(list); profiledata={}
    for unit in ctx['sourcing_population']:
        mm=unit['members'];kind=unit['kind'];details={'kind':kind,'measured':{},'declared_materials':sorted({man[n]['material'] for n in mm if n in man})}
        if kind=='insert':
            details['nominal_insert_declarations']=[{k:inserts[n].get(k) for k in ['thread','insert_length_mm','receiver_kind','installed_offset_mm']} for n in mm if n in inserts]
        elif kind=='screw' and len(mm)==1:
            m=measurements[mm[0]]['countersunk'];details['measured']={k:m[k] for k in ['status','dimensions_mm','reason'] if k in m}
            details['declared_thread']=screws[mm[0]]['thread']['screw_thread'];details['declared_drive']=screws[mm[0]]['driver']['drive_id']
            details['stock_schedule']=[{k:v for k,v in r.items() if k!='instance_id'} for r in schedule if r.get('instance_id')==mm[0]]
        elif kind=='bearing':
            bs=[r for r in bearings if {r['inner_ring']['instance'],r['outer_ring']['instance']}==set(mm)]
            if len(bs)!=1:raise ValueError('Bearing unit binding')
            z=bs[0];details['declared_bearing_type']=z['type']
            for ring in ['inner_ring','outer_ring']:
                m=measurements[z[ring]['instance']]['turned'];details['measured'][ring]={k:m[k] for k in ['status','dimensions_mm','reason'] if k in m}
        else:
            details['measured']={n:measurements.get(n,{'status':'UNAVAILABLE'}) for n in mm}
        key=digest(dict(item=unit['item_id'],details=details));profiles[key].append(unit);profiledata[key]=details
    packet=dict(design=label,items=ctx['purchase_bom'],profiles=[dict(details=profiledata[k],units=v) for k,v in profiles.items()],
                units=ctx['sourcing_population'],documents=[p.name for p in path.iterdir() if p.suffix in ('.json','.csv','.txt','.md')],
                measurement_members=list(measurements),input_hashes=tree(path),
                evidence_scope='Original evaluator CAD dimensions, submitted declarations separately labeled; no prior supplier verdicts.')
    return packet,measurements
