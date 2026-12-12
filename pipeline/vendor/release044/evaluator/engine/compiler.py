"""Compile submitted declarations into mandatory evaluator jobs, before CAD grading.

Keeps the mechanism-v2 document responsibilities. Additional machine-readable
records are in structural_interfaces.json, replacing prose interpretation.
No source edits, inferred attachments, nearby-face repair, or designer code.
"""
import hashlib,json,math,re
from pathlib import Path
from registry import PROFILE,METHODS,SCOPES,BENCHMARK_SCOPES
from schemas import SCHEMAS,validate

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def compile_submission(source,scope='interfaces'):
 if scope not in SCOPES:raise ValueError('Unknown evaluation scope')
 source=Path(source).resolve();issues=[];capabilities=[];jobs=[];docs={};hashes={}
 required=['assembly.step','design_manifest.json','structural_interfaces.json','fit_table.json']
 if scope in ('assembly','pilot')+BENCHMARK_SCOPES:required+=['assembly_plan.json']
 if scope in ('bearing','pilot')+BENCHMARK_SCOPES:required+=['rotational_support.json']
 if scope in BENCHMARK_SCOPES:required+=['assembly.FCStd','bom.csv','purchase_bom.csv','inertia_map.json','purchase_unit_groups.json','print_orientation.json','external_mounting.json','external_mounting.step']
 if (source/'contract_extensions.json').exists():required.append('contract_extensions.json')
 if scope in BENCHMARK_SCOPES and (source/'screw_schedule.csv').exists():required.append('screw_schedule.csv')
 if (source/'submission_contract.json').exists():required += ['submission_contract.json','operating_kinematics.json']
 for name in required:
  p=source/name
  if not p.is_file():issues.append(dict(path=name,reason='Required file absent'));continue
  if not p.resolve().is_relative_to(source):issues.append(dict(path=name,reason='Artifact escapes submission'));continue
  hashes[name]=sha(p)
  if name.endswith('.json'):
   try:
    docs[name]=json.loads(p.read_text(),parse_constant=lambda x:(_ for _ in ()).throw(ValueError('Nonfinite JSON constant')))
    def finite(x):
     if isinstance(x,float) and not math.isfinite(x):return False
     if isinstance(x,list):return all(finite(v) for v in x)
     if isinstance(x,dict):return all(finite(v) for v in x.values())
     return True
    if not isinstance(docs[name],dict) or not finite(docs[name]):raise ValueError('Finite JSON object required')
   except (ValueError,UnicodeError) as e:issues.append(dict(path=name,reason=str(e)))
 if issues:return dict(status='REJECTED_INPUT',issues=issues,jobs=[],input_hashes=hashes)
 for name,doc in docs.items():
  if name in SCHEMAS:issues.extend(validate(doc,SCHEMAS[name],name))
 if scope in BENCHMARK_SCOPES:
  from schemas import FULL_MANIFEST
  issues.extend(validate(docs['design_manifest.json'],FULL_MANIFEST,'design_manifest.json'))
 if issues:return dict(status='REJECTED_INPUT',issues=issues,jobs=[],input_hashes=hashes)
 if 'submission_contract.json' in docs:
  from typed_contract import validate as validate_typed
  from typed_schemas import documents as typed_schemas
  for name,schema in typed_schemas().items():
   if name in docs:issues.extend(validate(docs[name],schema,name))
  if issues:return dict(status='REJECTED_INPUT',issues=issues,jobs=[],input_hashes=hashes)
  issues.extend(validate_typed(docs,hashes))
  if issues:return dict(status='REJECTED_INPUT',issues=issues,jobs=[],input_hashes=hashes)
 from supplied_units import resolve
 interpretation=resolve(docs,hashes,benchmark_motor=scope in BENCHMARK_SCOPES)
 issues.extend(interpretation['issues']);capabilities.extend(interpretation['capabilities'])
 docs['_nominal_extensions']=interpretation
 man=docs['design_manifest.json'];si=docs['structural_interfaces.json'];ft=docs['fit_table.json']
 def err(path,reason):issues.append(dict(path=path,reason=reason))
 def index(rows,key,path):
  out={}
  if not isinstance(rows,list):err(path,'Array required');return out
  for i,r in enumerate(rows):
   if not isinstance(r,dict) or not isinstance(r.get(key),str) or not r[key]:err(f'{path}/{i}',f'Nonempty {key} required');continue
   if r[key] in out:err(f'{path}/{i}/{key}','Duplicate identity')
   out[r[key]]=r
  return out
 parts=index(man.get('instances'),'instance_id','design_manifest.json/instances')
 cons=index(si.get('connections'),'id','structural_interfaces.json/connections')
 fits=index(ft.get('records'),'interface_id','fit_table.json/records')
 if si.get('profile_version')!=PROFILE:err('structural_interfaces.json/profile_version',f'Expected {PROFILE}')
 if si.get('assembly_step_sha256')!=hashes['assembly.step']:err('structural_interfaces.json/assembly_step_sha256','Binding differs from exact STEP')
 def face(ref,path,owner=None):
  if not isinstance(ref,str):err(path,'Face reference required');return
  m=re.fullmatch(r'(.+):Face([1-9][0-9]*)',ref)
  if not m or m[1] not in parts or owner and m[1]!=owner:err(path,'Unknown owner or invalid one-based face binding')
 def vector(v,path):
  if not isinstance(v,list) or len(v)!=3 or any(isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) for x in v) or sum(x*x for x in v)==0:err(path,'Finite nonzero 3-vector required')
 def job(key,method,args,path):
  if method not in METHODS:
   capabilities.append(dict(path=path,method=method,reason='No registered evaluator method'));return
  for field in METHODS[method]['required']:
   if field not in args:err(path+'/'+field,'Required evaluator input absent')
  for field in ('axis','insertion_axis'):
   if field in args:vector(args[field],path+'/'+field)
  if 'through' in args and not isinstance(args['through'],bool):err(path+'/through','Boolean required')
  if 'insert_length_mm' in args and (isinstance(args['insert_length_mm'],bool) or not isinstance(args['insert_length_mm'],(int,float)) or args['insert_length_mm']<=0):err(path+'/insert_length_mm','Positive finite length required')
  if method=='driver':
   envelope=args.get('envelope')
   if not isinstance(envelope,dict):err(path+'/envelope','Tool envelope object required')
   else:
    for piece in ('tip','shaft','handle'):
     for dim in ('radius','length'):
      k=piece+'_'+dim+'_mm';v=envelope.get(k)
      if isinstance(v,bool) or not isinstance(v,(int,float)) or v<=0:err(path+'/envelope/'+k,'Positive finite dimension required')
  jobs.append(dict(id=key,method=method,arguments=args,source_path=path))
 for key,c in cons.items():
  path='structural_interfaces.json/connections/'+key
  for k in ('a','b','mechanism','mating_faces','free_dofs','frame','hardware','fit_ids','assembly_operation_ids'):
   if k not in c:err(path+'/'+k,'Required connection field absent')
  if c.get('a') not in parts or c.get('b') not in parts or c.get('a')==c.get('b'):err(path,'Connection requires distinct known endpoints')
  vector(c['frame']['axis'],path+'/frame/axis')
  if any(not isinstance(c.get(k),list) for k in ['mating_faces','free_dofs','hardware','fit_ids','assembly_operation_ids']):
   err(path,'Connection reference and freedom fields must be arrays');continue
  for j,pair in enumerate(c.get('mating_faces',[])):
   if not isinstance(pair,list) or len(pair)!=2:err(path+'/mating_faces','Face pair required');continue
   for ref in pair:face(ref,path+'/mating_faces')
   if {r.rsplit(':Face',1)[0] for r in pair if isinstance(r,str)}!={c.get('a'),c.get('b')}:err(path+'/mating_faces','Faces must belong to connection endpoints')
  for fid in c.get('fit_ids',[]):
   if fid not in fits:err(path+'/fit_ids','Unknown fit '+str(fid))
   elif not any(set(pair)==set(fits[fid]['face_ids']) for pair in c['mating_faces']):err(path+'/fit_ids','Referenced fit must bind exactly the same mating-face pair')
  if c.get('mechanism')=='interference_fit':
   if not c.get('mating_faces'):err(path+'/mating_faces','Seat needs bound cylindrical faces')
   for i,pair in enumerate(c.get('mating_faces',[])):job('fit:'+key+':'+str(i),'interference_compatibility',{'faces':pair},path)
  elif c.get('mechanism') not in ('bolted','rolling_bearing','supplied_motor','gear_mesh','form_closure','surface_contact','thread_engagement') and key not in {x['connection'] for x in interpretation.get('compliant_connections',[])}:
   capabilities.append(dict(path=path,method=c.get('mechanism'),reason='Connection adapter required; not a physical failure'))
 inserts=index(si.get('nominal_inserts',[]),'id','structural_interfaces.json/nominal_inserts')
 for key,c in cons.items():
  if isinstance(c.get('hardware'),list) and any(n not in parts and n not in inserts for n in c['hardware']):err('structural_interfaces.json/connections/'+key+'/hardware','Unknown physical/logical hardware')
 for key,r in inserts.items():
  path='structural_interfaces.json/nominal_inserts/'+key
  if key in parts:err(path+'/id','Logical insert ID collides with physical occurrence')
  face(r.get('face'),path+'/face');vector(r.get('insertion_axis'),path+'/insertion_axis')
  for k in ['installation_operation','purchase_unit']:
   if not isinstance(r.get(k),str) or not r[k]:err(path+'/'+k,'Required logical insert reference absent')
  if r.get('thread') not in ('M2','M3'):err(path+'/thread','Nominal insert thread must be M2 or M3')
  if not isinstance(r.get('through'),bool):err(path+'/through','Boolean required')
  job('receiver:'+key,'nominal_receiver',r,path)
 screws=index(si.get('installed_screws',[]),'id','structural_interfaces.json/installed_screws')
 for key,r in screws.items():
  path='structural_interfaces.json/installed_screws/'+key
  for k in ('head','thread','driver','insert_id'):
   if k not in r:err(path+'/'+k,'Required installed screw binding absent')
  if r.get('insert_id') not in inserts:err(path+'/insert_id','Installed screw requires known nominal insert')
  if key not in parts or 'FASTENER' not in parts[key].get('roles',[]):err(path+'/id','Expected physical fastener occurrence')
  if all(k in r and isinstance(r[k],dict) for k in ('head','thread','driver')):
   for field in ('shank_face','head_face'):face(r['head'].get(field),path+'/head/'+field,key)
   face(r['head'].get('seat_face'),path+'/head/seat_face')
   face(r['thread'].get('screw_face'),path+'/thread/screw_face',key)
   face(r['thread'].get('receiver_face'),path+'/thread/receiver_face')
   if r['head'].get('screw')!=key:err(path+'/head/screw','Screw ownership mismatch')
   if r['head'].get('thread')!=r['thread'].get('screw_thread'):err(path+'/head/thread','Head/shank and installed-thread records disagree about the same screw')
   if r.get('insert_id') in inserts:
    insert=inserts[r['insert_id']]
    if r['thread'].get('receiver_face')!=insert.get('face') or r['thread'].get('receiver_thread')!=insert.get('thread') or r['thread'].get('through')!=insert.get('through'):err(path+'/thread','Thread binding differs from its logical insert')
    if r['thread'].get('insertion_axis')!=insert.get('insertion_axis'):err(path+'/thread/insertion_axis','Use the same insert approach convention')
   job('head:'+key,'screw_head',r['head'],path+'/head')
   insert=inserts.get(r.get('insert_id'),{})
   job('thread:'+key,'installed_thread',dict(r['thread'],insert_offset_mm=insert.get('installed_offset_mm'),insert_length_mm=insert.get('insert_length_mm')),path+'/thread')
   job('driver:'+key,'driver',r['driver'],path+'/driver')
  else:err(path,'Head/thread/driver objects required')
 expected_screws={n for n,p in parts.items() if 'FASTENER' in p.get('roles',[])}
 if set(screws)!=expected_screws:err('structural_interfaces.json/installed_screws','Every physical fastener needs exactly one installed screw record')
 clamps=index(si.get('clamp_stacks',[]),'id','structural_interfaces.json/clamp_stacks')
 covered=set()
 for key,r in clamps.items():
  path='structural_interfaces.json/clamp_stacks/'+key
  if r.get('connection_id') not in cons or cons[r['connection_id']].get('mechanism')!='bolted':err(path+'/connection_id','Expected bolted connection')
  else:
   c=cons[r['connection_id']];covered.add(c['id'])
   if not {c['a'],c['b']}<=set(r.get('members',[])):err(path+'/members','Claim endpoints must occur in actual clamp chain')
   if r.get('target') not in (c['a'],c['b']):err(path+'/target','Retained target must be an endpoint of the claimed connection')
  if r.get('screw') not in screws:err(path+'/screw','Clamp requires complete installed screw binding')
  elif 'thread' in screws[r['screw']]:
   th=screws[r['screw']]['thread']
   if r.get('thread_faces')!=[th.get('screw_face'),th.get('receiver_face')]:err(path+'/thread_faces','Clamp must use the installed screw/insert thread pair')
   if r['receiver']!=th['receiver_face'].rsplit(':Face',1)[0]:err(path+'/receiver','Clamp receiver differs from installed thread owner')
  if r['members'][0]!=r['screw'] or r['members'][-1]!=r['receiver']:err(path+'/members','Stack must begin at screw and end at receiver')
  if len(r['contact_faces'])!=len(r['members'])-1:err(path+'/contact_faces','One adjacent contact pair per stack member transition required')
  else:
   for i,pair in enumerate(r['contact_faces']):
    if [ref.rsplit(':Face',1)[0] for ref in pair]!=r['members'][i:i+2]:err(path+'/contact_faces/'+str(i),'Contact pair does not bind adjacent stack members in order')
  for n in r.get('members',[]):
   if n not in parts:err(path+'/members','Unknown member '+str(n))
  for pair in r.get('contact_faces',[])+[r.get('thread_faces',[])]:
   if not isinstance(pair,list) or len(pair)!=2:err(path,'Bound contact/thread pair required');continue
   for ref in pair:face(ref,path)
  job('clamp:'+key,'local_clamp',r,path)
 for key,c in cons.items():
  if c.get('mechanism')=='bolted' and key not in covered:err('structural_interfaces.json/connections/'+key,'Bolted connection requires explicit local clamp stack')
 if scope in ('assembly','pilot')+BENCHMARK_SCOPES:
  plan=docs['assembly_plan.json']
  for k in ['initial_states','final_requirements','assembly_units','resources','operations']:
   if k not in plan:err('assembly_plan.json/'+k,'Explicit assembly-state field required')
  ops=index(plan.get('operations'),'id','assembly_plan.json/operations')
  for key,o in ops.items():
   for f in ['process_type','instances','translation_path','depends_on','requires_connections','removes_connections','establishes_connections','contact_interface_ids']:
    if f not in o:err('assembly_plan.json/operations/'+key+'/'+f,'Explicit lifecycle field required')
   if 'completes_joints' in o:err('assembly_plan.json/operations/'+key,'Use establishes_connections only; conflicting lifecycle spellings prohibited')
   if o.get('process_type') in ('fasten','insert_install','insert_remove'):
    for field in ['tool_axis','tool_tip_path','tool_withdrawal_tip_path']:
     if field not in o:err('assembly_plan.json/operations/'+key+'/'+field,'Required complete tool procedure absent')
   if 'tool_axis' in o:vector(o['tool_axis'],'assembly_plan.json/operations/'+key+'/tool_axis')
   for field in ['translation_path','tool_tip_path','tool_withdrawal_tip_path']:
    if field in o:
     points=o[field]
     if not isinstance(points,list) or len(points)<2 or any(not isinstance(v,list) or len(v)!=3 or any(isinstance(x,bool) or not isinstance(x,(int,float)) for x in v) for v in points):err('assembly_plan.json/operations/'+key+'/'+field,'At least two finite 3-vectors required')
  from tool_procedure import continuity_issue
  for key,o in ops.items():
   discontinuity=continuity_issue(o)
   if discontinuity:issues.append(dict(path='assembly_plan.json/operations/'+key,**discontinuity))
  for key,r in inserts.items():
   if r.get('installation_operation') not in ops:err('structural_interfaces.json/nominal_inserts/'+key,'Unknown installation operation')
  for key,c in cons.items():
   for operation_id in c['assembly_operation_ids']:
    if operation_id not in ops:err('structural_interfaces.json/connections/'+key+'/assembly_operation_ids','Unknown assembly operation')
    elif c['mechanism']=='interference_fit' and key not in ops[operation_id]['contact_interface_ids']:err('assembly_plan.json/operations/'+operation_id+'/contact_interface_ids','Interference installation requires its explicit process contact binding')
  for key,o in ops.items():
   for cid in o['establishes_connections']:
    if cid not in cons or key not in cons[cid]['assembly_operation_ids']:err('assembly_plan.json/operations/'+key+'/establishes_connections','Connection does not identify this establishing operation')
  job('assembly_state','assembly_state',{},'assembly_plan.json')
  job('assembly_translation','assembly_translation',{},'assembly_plan.json')
  job('assembly_tools','assembly_tools',{},'assembly_plan.json')
  if plan.get('resources'):
   p=source/'assembly_fixtures.step'
   if not p.is_file() or not p.resolve().is_relative_to(source):err('assembly_fixtures.step','Declared fixture resources require CAD')
   else:hashes['assembly_fixtures.step']=sha(p)
 if scope in ('bearing','pilot')+BENCHMARK_SCOPES:
  from bearing_contract import validate_support
  validate_support(docs,parts,cons,hashes,err,capabilities)
  if 'operating_kinematics.json' in docs:
   job('joint_realization','joint_realization',{},'operating_kinematics.json')
  job('bearing_support','bearing_support',{'support':docs['rotational_support.json']},'rotational_support.json')
 if scope in ('pilot',)+BENCHMARK_SCOPES:
  if man.get('output_instance_id') not in parts:err('design_manifest.json/output_instance_id','Known physical output required')
  seats=man.get('output_insert_seat_ids')
  if not isinstance(seats,list):err('design_manifest.json/output_insert_seat_ids','Output interface declarations required')
  else:
   mapped={r['face'] for r in inserts.values()}
   for ref in seats:
    face(ref,'design_manifest.json/output_insert_seat_ids')
    if ref not in mapped:err('design_manifest.json/output_insert_seat_ids','Every declared output seat requires its logical insert record')
  job('envelope','envelope',{},'design_manifest.json')
  job('output_inserts','output_inserts',{},'design_manifest.json')
 if scope in BENCHMARK_SCOPES:
  from benchmark_contract import validate_full
  validate_full(source,docs,hashes,err)
  if 'operating_kinematics.json' in docs:
   jobs.insert(0,dict(id='operating_kinematics',method='operating_kinematics',arguments={},source_path='operating_kinematics.json'))
  jobs.insert(0,dict(id='inventory',method='inventory',arguments={},source_path='assembly.FCStd'))
  for method in ['transmission','external_mounting']:
   job(method,method,{},'full-benchmark-contract')
  if scope=='benchmark':job('all_component_static_strength','all_component_static_strength',{},'FEM_NOMINAL_0P6.txt')
  for method in ['manufacturing','catalog','metrics']:
   job(method,method,{},'full-benchmark-contract')
 if 'operating_kinematics.json' in docs and not any(j['id']=='operating_kinematics' for j in jobs):
  jobs.insert(0,dict(id='operating_kinematics',method='operating_kinematics',arguments={},source_path='operating_kinematics.json'))
 from naming_policy import inspect_documents
 naming_findings=inspect_documents(docs) if not issues else []
 return dict(naming_findings=naming_findings,status='REJECTED_INPUT' if issues else 'CAPABILITY_ERROR' if capabilities else 'READY',
  profile=PROFILE,scope=scope,issues=issues,capability_errors=capabilities,jobs=jobs,
  documents=docs,input_hashes=hashes,source=str(source),nominal_extension_interpretation=interpretation,
  meaning='READY means required declarations for the selected scope are present; it is not an engineering PASS.')
