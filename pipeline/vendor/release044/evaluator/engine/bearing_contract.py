"""Structural admission for the nominal bearing support model; no CAD claims."""
import math
TYPES={'radial','single_row_deep_groove','double_row_angular_contact','four_point_contact','crossed_roller'}
def validate_support(docs,parts,cons,hashes,err,capabilities):
 r=docs['rotational_support.json'];path='rotational_support.json'
 if r['assembly_step_sha256']!=hashes['assembly.step']:err(path,'Bearing references are not bound to the exact STEP')
 def unit(axis,p):
  if abs(sum(x*x for x in axis)-1)>1e-7:err(p,'Unit direction required')
 rings=[];seen=set()
 for b in r['bearings']:
  if b['bearing_id'] in seen:err(path,'Duplicate bearing identity')
  seen.add(b['bearing_id']);unit(b['axis']['direction'],path+'/axis')
  if b['type'] not in TYPES:capabilities.append(dict(path=path,reason='Bearing type needs a published nominal adapter',bearing_type=b['type']))
  for key in ['inner_ring','outer_ring']:
   a=b[key];ring=a['instance'];owner=a['owner'];rings.append(ring)
   if ring not in parts or 'BEARING' not in parts[ring].get('roles',[]):err(path,'Ring must be a physical BEARING occurrence')
   if owner not in parts or owner==ring:err(path,'Ring requires a distinct physical owner')
   c=cons.get(a['seat_connection'])
   if not c or {c['a'],c['b']}!={ring,owner} or c['mechanism']!='interference_fit' or len(c['mating_faces'])!=1:
    err(path,'Ring requires one exact cylindrical fitted seat connection to its owner')
  if b['inner_ring']['owner']==b['outer_ring']['owner']:err(path,'Bearing owners must be distinct')
 if len(rings)!=len(set(rings)):err(path,'A physical ring may belong to only one bearing')
 if any(b[k]['owner'] in rings for b in r['bearings'] for k in ['inner_ring','outer_ring']):
  capabilities.append(dict(path=path,reason='Ring-on-ring ownership needs a separate adapter'))
 ids=[]
 for q in r['rotating']:
  ids.append(q['id']);unit(q['axis']['direction'],path+'/rotating/axis')
  if q['instance']==q['reference'] or q['reference'] not in parts:err(path,'Motion reference must be a distinct known occurrence')
 if len(ids)!=len(set(ids)):err(path,'Duplicate motion identity')
 classified=rings+r['stationary']+[q['instance'] for q in r['rotating']]+r['hardware']
 if len(classified)!=len(set(classified)) or set(classified)!=set(parts):err(path,'Exactly one motion role required for every STEP occurrence')
 if not set(r['grounded'])<=set(r['stationary']):err(path,'Ground fixtures must be a subset of stationary occurrences')
 if set(r['hardware'])!={n for n,p in parts.items() if 'FASTENER' in p.get('roles',[])}:err(path,'Only fully declared FASTENER occurrences may be classified as hardware')
 declared_rings={n for n,p in parts.items() if 'BEARING' in p.get('roles',[])}
 if set(rings)!=declared_rings:err(path,'Every BEARING occurrence requires exactly one ring record')
 for c in cons.values():
  supplied=[u for u in docs.get('_nominal_extensions',{}).get('motor_supports',[]) if {u['rotor'],u['stator']}=={c['a'],c['b']}]
  supplied_ok=c['mechanism']=='supplied_motor' and len(supplied)==1 and c.get('free_dofs')==['rz']
  if not supplied_ok and c['mechanism'] not in ('interference_fit','bolted','rolling_bearing','gear_mesh','surface_contact','thread_engagement') and c['id'] not in {x['connection'] for x in docs.get('_nominal_extensions',{}).get('compliant_connections',[])}:
   capabilities.append(dict(path=path,reason='Support impact of connection needs a measured adapter',connection=c['id'],mechanism=c['mechanism']))
  if c['mechanism']=='rolling_bearing' and not any({c['a'],c['b']}=={b['inner_ring']['instance'],b['outer_ring']['instance']} for b in r['bearings']):err(path,'Rolling relation must bind exactly the rings of a declared bearing')
