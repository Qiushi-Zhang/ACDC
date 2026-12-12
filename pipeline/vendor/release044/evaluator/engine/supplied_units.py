"""Typed extension aliases select nominal models, never physical verdicts.
Exact input bytes remain immutable; every in-memory interpretation is reported.
"""
import math,re
NATIVE='Pre-existing native threaded receiver (no insert lifecycle) with the same nominal engagement/bottoming checks as an installed insert'
MOTOR='Supplied-motor internal revolute support between motor_stator and motor_rotor'
MOTOR_GENERIC='Supplied-motor internal revolute support'
BEARING_ALIAS='purchased_deep_groove_ball_bearing_internal'
def resolve(docs,hashes,benchmark_motor=False):
 out=dict(issues=[],capabilities=[],native_threads=[],motor_supports=[],aliases=[],models=[])
 def issue(path,reason):out['issues'].append(dict(path=path,reason=reason))
 def gap(path,reason):out['capabilities'].append(dict(path=path,reason=reason))
 man=docs['design_manifest.json'];si=docs['structural_interfaces.json'];support=docs.get('rotational_support.json',{});plan=docs.get('assembly_plan.json',{})
 parts={p['instance_id']:p for p in man['instances']};inserts=si.get('nominal_inserts',[]);motor=man.get('motor',{});motor_ids=set(motor.get('instances',[]))
 # The full benchmark fixes this unit in task.txt; its published full schema
 # requires motor.instances, not a duplicate motor.model declaration.
 model=motor.get('model')
 if model is None and benchmark_motor:
  model='MAD5008EEE240KV'
  out['model_binding']=dict(model=model,source='published_full_benchmark_task',submitted_model_field=False)
 model_key=re.sub('[^a-z0-9]','',model.lower()) if isinstance(model,str) else ''
 # A model identifier may place its maker in the separate manufacturer field.
 # Only this exact published maker/model pair aliases the supplied motor.
 maker=motor.get('manufacturer')
 maker_key=re.sub('[^a-z0-9]','',maker.lower()) if isinstance(maker,str) else ''
 if model_key=='5008eee240kv' and maker_key in ('mad','madcomponents'):
  out['model_binding']=dict(model='MAD5008EEE240KV',source='explicit_manufacturer_and_model',submitted_model=model,submitted_manufacturer=maker)
  model_key='mad5008eee240kv'
 def supplied(n):
  return n in parts and n in motor_ids and {'MOTOR','SUPPLIED'}<=set(parts[n].get('roles',[])) and model_key=='mad5008eee240kv'
 def native(record,path):
  owner=record['face'].rsplit(':Face',1)[0]
  if not supplied(owner):gap(path,'Native thread needs benchmark supplied-motor identity; other units need an adapter');return
  ops=[o for o in plan.get('operations',[]) if o['id']==record['installation_operation']]
  if plan and (len(ops)!=1 or owner not in ops[0]['instances'] or ops[0]['process_type'] not in ('translate','place')):issue(path,'Native receiver availability must bind supplied-owner placement');return
  record['receiver_kind']='native_thread';out['native_threads'].append(dict(id=record['id'],owner=owner,face=record['face'],model='native-thread-v1',source_path=path))
 def motor_support(q,path,ids):
  a,b=q['instance'],q['reference']
  if model_key!='mad5008eee240kv':gap(path,'Motor identity needs a published model adapter');return
  if not supplied(a) or not supplied(b) or a==b or 'MOTOR_ROTOR' not in parts[a].get('roles',[]) or 'MOTOR_STATOR' not in parts[b].get('roles',[]):issue(path,'Distinct supplied rotor/stator roles required');return
  if not {a,b}<=set(ids):issue(path,'Extension omits rotor/stator');return
  units=[u for u in plan.get('assembly_units',[]) if u['kind']=='purchased' and set(u['members'])=={a,b}]
  if len(units)!=1:gap(path,'Motor support needs exactly one purchased rotor/stator unit');return
  axis=q['axis'];d=axis['direction'];o=axis['origin_mm']
  if abs(d[0])+abs(d[1])+abs(abs(d[2])-1)>1e-7 or math.hypot(o[0],o[1])>1e-5:issue(path,'Supplied motor must use benchmark global Z axis');return
  out['motor_supports'].append(dict(unit=units[0]['id'],rotor=a,stator=b,axis=axis,source_path=path,model='supplied-motor-revolute-v1'))
 ext=docs.get('contract_extensions.json')
 if ext is not None:
  if not isinstance(ext,dict) or ext.get('assembly_step_sha256')!=hashes['assembly.step'] or not isinstance(ext.get('extensions'),list) or not ext['extensions']:issue('contract_extensions.json','Nonempty extensions and exact STEP hash required');return out
  seen=set()
  for e in ext['extensions']:
   required={'id','document','json_pointer','reason','instance_ids','face_refs','physical_definition','nominal_model_requested'}
   if not isinstance(e,dict) or not required<=e.keys():issue('contract_extensions.json','Incomplete extension record');continue
   path=str(e['document'])+str(e['json_pointer'])
   if not isinstance(e['id'],str) or not e['id'] or e['id'] in seen:issue(path,'Unique extension identity required');continue
   seen.add(e['id'])
   if not isinstance(e['instance_ids'],list) or not e['instance_ids'] or any(not isinstance(n,str) or n not in parts for n in e['instance_ids']):issue(path,'Unknown extension occurrence');continue
   if not isinstance(e['face_refs'],list) or any(not isinstance(f,str) or not re.fullmatch(r'.+:Face[1-9][0-9]*',f) or f.rsplit(':Face',1)[0] not in parts for f in e['face_refs']):issue(path,'Invalid face binding');continue
   if not isinstance(e['physical_definition'],dict) or not e['physical_definition'] or not isinstance(e['reason'],str) or not e['reason'].strip():issue(path,'Physical definition and reason required');continue
   requested=e['nominal_model_requested'];pointer=e['json_pointer']
   match=re.fullmatch(r'/nominal_inserts/(0|[1-9][0-9]*)/installation_operation',pointer) if isinstance(pointer,str) else None
   if requested==NATIVE and e['document']=='structural_interfaces.json' and match:
    i=int(match[1])
    if i>=len(inserts):issue(path,'Pointer outside receiver array');continue
    r=inserts[i];owner=r['face'].rsplit(':Face',1)[0]
    if e['instance_ids']!=[owner] or e['face_refs']!=[r['face']]:issue(path,'Native extension must bind exact owner and face');continue
    native(r,path)
   elif requested in (MOTOR,MOTOR_GENERIC) and e['document']=='rotational_support.json':
    match=re.fullmatch(r'/rotating/(0|[1-9][0-9]*)',pointer) if isinstance(pointer,str) else None
    if not match or int(match[1])>=len(support.get('rotating',[])):issue(path,'Pointer outside motion inventory');continue
    motor_support(support['rotating'][int(match[1])],path,e['instance_ids'])
   elif requested in ('nominal-reversible-installation-v1','Compliant PLA snap and positive groove/form-closure with reversible elastic installation') and e['document']=='structural_interfaces.json':
    match=re.fullmatch(r'/connections/(0|[1-9][0-9]*)/mechanism',pointer) if isinstance(pointer,str) else None
    connections=si.get('connections',[])
    if not match or int(match[1])>=len(connections):issue(path,'Pointer outside compliant connection inventory');continue
    c=connections[int(match[1])]
    if c['mechanism'] not in ('keyed_snap_fit','split_ring_groove'):gap(path,'Geometric deformation adapter not registered for this mechanism');continue
    if set(e['instance_ids'])!={c['a'],c['b']} or set(e['face_refs'])!={f for pair in c['mating_faces'] for f in pair}:issue(path,'Compliant extension must bind exact endpoints and mating features');continue
    out.setdefault('compliant_connections',[]).append(dict(connection=c['id'],model='nominal-reversible-installation-v1',source_path=path))
   elif requested in (__import__('coupled_ring').MODEL,__import__('coupled_ring').LEGACY):
    from coupled_ring import bind,UnsupportedBinding
    try:binding=bind(e,docs)
    except UnsupportedBinding as exc:gap(path,str(exc));continue
    except ValueError as exc:issue(path,str(exc));continue
    bindings=out.setdefault('coupled_ring_installations',[])
    if any(b['operation']==binding['operation'] or b['recovery']==binding['recovery'] for b in bindings):
     gap(path,'Multiple coordinated rings in one operation need a joint certificate');continue
    bindings.append(binding)
   else:gap(path,'Unrecognized explicit model request; no engineering grade granted')
 # Selecting the published ring family only enables CAD measurement; it grants no locks.
 for c in si.get('connections',[]):
  if c.get('mechanism')=='split_ring_groove' and c['id'] not in {x['connection'] for x in out.get('compliant_connections',[])}:
   out.setdefault('compliant_connections',[]).append(dict(connection=c['id'],model='nominal-reversible-installation-v1',source_path='structural_interfaces.json/connections/'+c['id']))
 for i,r in enumerate(inserts):
  kind=r.get('receiver_kind','helical_insert')
  if kind not in ('native_thread','helical_insert'):gap('structural_interfaces.json/nominal_inserts/'+str(i),'Unknown receiver kind')
  if kind=='native_thread' and not any(x['id']==r['id'] for x in out['native_threads']):native(r,'structural_interfaces.json/nominal_inserts/'+str(i))
 # Canonical full-format declarations select the same existing model as the
 # optional extension. Require one exact rotor-relative-to-stator query and
 # purchased unit; never infer an attachment from proximity or a part name.
 for c in si.get('connections',[]):
  if c.get('mechanism')!='supplied_motor':continue
  path='structural_interfaces.json/connections/'+c['id']
  endpoints={c['a'],c['b']}
  if c.get('free_dofs')!=['rz']:
   gap(path,'Canonical supplied motor requires only rz freedom');continue
  queries=[q for q in support.get('rotating',[]) if {q['instance'],q['reference']}==endpoints]
  if len(queries)!=1:
   gap(path,'Canonical supplied motor needs exactly one bound rotor/stator motion query');continue
  q=queries[0];frame=c.get('frame',{});axis=frame.get('axis',[]);origin=frame.get('origin_mm',[])
  if len(axis)!=3 or len(origin)!=3 or abs(axis[0])+abs(axis[1])+abs(abs(axis[2])-1)>1e-7 or math.hypot(origin[0],origin[1])>1e-5:
   issue(path,'Supplied motor connection frame must use benchmark global Z axis');continue
  existing=[u for u in out['motor_supports'] if {u['rotor'],u['stator']}==endpoints]
  if not existing:motor_support(q,path,list(endpoints))
  elif len(existing)!=1 or existing[0]['rotor']!=q['instance'] or existing[0]['stator']!=q['reference'] or existing[0]['axis']!=q['axis']:
   issue(path,'Canonical motor query conflicts with resolved extension')
 for c in si.get('connections',[]):
  if c['mechanism']=='supplied_motor_internal_revolute':
   candidates=[u for u in out['motor_supports'] if {u['rotor'],u['stator']}=={c['a'],c['b']}]
   if len(candidates)==1 and c.get('free_dofs')==['rz']:
    out['aliases'].append(dict(connection=c['id'],submitted=c['mechanism'],canonical='supplied_motor',unit=candidates[0]['unit']))
    c['mechanism']='supplied_motor'
   else:gap('structural_interfaces.json/connections/'+c['id'],'Motor alias requires exact resolved supplied-unit endpoints and only rz freedom')
   continue
  if c['mechanism']!=BEARING_ALIAS:continue
  candidates=[b for b in support.get('bearings',[]) if b['type']=='single_row_deep_groove' and {b['inner_ring']['instance'],b['outer_ring']['instance']}=={c['a'],c['b']}]
  if len(candidates)!=1:issue('structural_interfaces.json/connections/'+c['id'],'Alias requires one matching declared deep-groove bearing');continue
  out['aliases'].append(dict(connection=c['id'],submitted=BEARING_ALIAS,canonical='rolling_bearing',bearing=candidates[0]['bearing_id']));c['mechanism']='rolling_bearing'
 if out['native_threads']:out['models'].append('native-thread-v1')
 if out['motor_supports']:out['models'].append('supplied-motor-revolute-v1')
 return out
