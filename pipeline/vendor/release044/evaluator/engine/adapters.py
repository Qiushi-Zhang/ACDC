"""CAD adapters for compiled contract records. Inputs are never verdicts."""
import json,math
from pathlib import Path
import bootstrap
bootstrap.activate()
import FreeCAD as A
import cad_predicates as cad
from nominal import EPS,thread_engagement,driver_compatibility
from outcomes import answer,unavailable

def envelope(ctx,args):
 from preserved_checks import envelope as check
 man=ctx['documents']['design_manifest.json'];ids={p['instance_id'] for p in man['instances']}
 result=check({n:s for n,s in ctx['shapes'].items() if n in ids},man)
 from product_dimensions import measure
 try:result['evidence']['product_dimensions']=measure(ctx)
 except Exception as exc:result['evidence']['dimension_measurement_error']=dict(type=type(exc).__name__,reason=str(exc))
 return result

def output_inserts(ctx,args):
 man=ctx['documents']['design_manifest.json'];si=ctx['documents']['structural_interfaces.json']
 faces=man['output_insert_seat_ids'];owner=man['output_instance_id'];records={r['face']:r for r in si.get('nominal_inserts',[])}
 if len(faces)!=4 or len(set(faces))!=4:return answer('NO','output_inserts',{'reason':'Exactly four distinct output mounting inserts required','declared_faces':faces})
 checks=[]
 for ref in faces:
  if ref.rsplit(':Face',1)[0]!=owner:return answer('NO','output_inserts',{'reason':'Mounting seat is not part of the output','face':ref})
  r=records[ref]
  if r['thread']!='M2':checks.append(answer('NO','output_insert',{'reason':'Output mounting requires M2','insert':r['id']}));continue
  checks.append(nominal_receiver(ctx,r))
 if any(r['verdict'] is None for r in checks):return unavailable('EXECUTION_ERROR','output_inserts',{'checks':checks})
 return answer('NO' if any(r['verdict']=='NO' for r in checks) else 'YES','output_inserts',{'checks':checks,'count':4,
  'scope':'Four measured nominal M2 receivers. No product screw required in external load attachment; output motion, external tool reach and load transfer are separate.'})

def interference(ctx,args):return cad.fit(ctx['shapes'],args['faces'])
def nominal_receiver(ctx,args):
 r=cad.receiver(ctx['shapes'],args)
 if r['verdict']!='YES':return r
 offset=args['installed_offset_mm'];length=args['insert_length_mm'];depth=r['evidence']['depth_mm']
 r['evidence'].update(installed_offset_mm=offset,installed_extent_from_entrance_mm=[offset,offset+length])
 if offset<0 or offset+length>depth+EPS:
  r['verdict']='NO';r['evidence']['reason']='Installed insert interval extends outside the measured receiver'
 return r
def local_clamp(ctx,args):return cad.clamp_stack(ctx['shapes'],args)

def installed_thread(ctx,args):
 sn,sf=cad.face(ctx['shapes'],args['screw_face']);rn,rf=cad.face(ctx['shapes'],args['receiver_face'])
 measured,error=cad.measured_seat(sf,rf,'installed_thread')
 if error:return error
 if sf.Orientation!='Forward' or rf.Orientation!='Reversed':return answer('NO','installed_thread',{'reason':'Thread face ownership/orientation reversed'})
 axis=A.Vector(*args['insertion_axis']);axis.normalize()
 if axis.cross(A.Vector(*measured['axis'])).Length>1e-7:return answer('NO','installed_thread',{'reason':'Insertion axis differs from measured thread axis'})
 d={'M2':2.,'M3':3.}.get(args['screw_thread'])
 if d is None or any(abs(measured[k]-d)>EPS for k in ('hole_diameter_mm','shaft_diameter_mm')):
  return answer('NO','installed_thread',{'reason':'Nominal thread envelope disagrees with measured surfaces','measurement':measured})
 si=cad.interval(sf,list(axis));ri=cad.interval(rf,list(axis))
 # A cylindrical thread face ends at steps, cavities and open exits as well as
 # blind bottoms. Its interval is engagement evidence, not a material boundary.
 # Match nominal_receiver's remote-termination policy and test original solids.
 overlap_volume=float(ctx['shapes'][sn].common(ctx['shapes'][rn]).Volume)
 if not math.isfinite(overlap_volume) or overlap_volume < -1e-7:
  raise ValueError('Invalid installed-thread material intersection volume')
 if overlap_volume>1e-7:
  return answer('NO','installed_thread',{'reason':'Actual screw intersects receiver material','intersection_volume_mm3':overlap_volume,'through_declaration':args['through']})
 insert_interval=[ri[0]+args['insert_offset_mm'],ri[0]+args['insert_offset_mm']+args['insert_length_mm']]
 material_evidence=dict(intersection_volume_mm3=overlap_volume,
  termination={'status':'DECLARED_NOT_GEOMETRICALLY_CERTIFIED','declared_through':args['through'],
   'scope':'Thread-face endpoint is not a solid bottom; actual installed material penetration checked by BRep intersection.'},
  measured_intervals={'screw':si,'receiver':ri,'installed_insert':insert_interval})
 if insert_interval[0]<ri[0]-EPS or insert_interval[1]>ri[1]+EPS:
  return answer('NO','installed_thread',dict(material_evidence,
   reason='Declared installed insert/thread interval extends outside measured receiver',
   insert_interval_mm=insert_interval,receiver_interval_mm=ri,
   measured_receiver_depth_mm=ri[1]-ri[0],minimum_engagement_mm=d))
 # Bottom clearance is unavailable unless independently certified. Actual solid
 # collision above remains mandatory even if the designer declares through=true.
 result=thread_engagement(args['screw_thread'],args['receiver_thread'],si,insert_interval,None)
 result['predicate']='installed_thread';result['evidence'].update(material_evidence,
  screw_face=args['screw_face'],receiver_face=args['receiver_face'])
 return result

def screw_head(ctx,args):
 _,shank=cad.face(ctx['shapes'],args['shank_face']);_,head=cad.face(ctx['shapes'],args['head_face']);_,seat=cad.face(ctx['shapes'],args['seat_face'])
 if type(shank.Surface).__name__!='Cylinder' or type(head.Surface).__name__!='Cone' or type(seat.Surface).__name__!='Cone':
  return answer('NO','screw_head',{'reason':'Required shank and countersunk head/seat surfaces absent at declared features'})
 if shank.Orientation!='Forward' or head.Orientation!='Forward' or seat.Orientation!='Reversed':
  return answer('NO','screw_head',{'reason':'Screw/head/seat surface orientations disagree'})
 d={'M2':2.,'M3':3.}.get(args['thread'])
 if d is None or abs(2*shank.Surface.Radius-d)>EPS:return answer('NO','screw_head',{'reason':'Shank differs from permitted nominal thread'})
 try:patch=cad.patch_pair(head,seat)
 except ValueError as exc:
  if str(exc) not in {'No measured common mating patch','Mating patch normals do not oppose each other'}:raise
  return answer('NO','screw_head',{'reason':str(exc)})
 sa=shank.Surface.Axis;ha=head.Surface.Axis
 if sa.cross(ha).Length>1e-7 or (head.Surface.Center-shank.Surface.Center).cross(sa).Length>EPS:
  return answer('NO','screw_head',{'reason':'Head and shank axes are not coaxial'})
 return answer('YES','screw_head',{'thread':args['thread'],'contact':patch,
  'scope':'Nominal countersunk seating and shank only. Exact sourced head dimensions and drive identity are separate procurement obligations.'})

def driver(ctx,args):
 library=json.loads((Path(__file__).resolve().parents[1]/'reference/baseline_mechanism_v2/tools.json').read_text())['tools']
 return driver_compatibility(args['drive_id'],args['tool_id'],args['envelope'],library)

def assembly_state(ctx,args):
 from logical_inventory import trace
 si=ctx['documents']['structural_interfaces.json'];plan=ctx['documents']['assembly_plan.json']
 physical=[p['instance_id'] for p in ctx['documents']['design_manifest.json']['instances']]
 connections={c['id']:{'id':c['id'],'a':c['a'],'b':c['b'],'members':list(dict.fromkeys([c['a'],c['b']]+[n for n in c['hardware'] if n in physical])),'mechanism':c['mechanism'],'free_dofs':c['free_dofs']} for c in si['connections']}
 from initial_layout import certify
 certificate=certify(ctx)
 if certificate['verdict']=='NO':return answer('NO','assembly_state',{'initial_layout':certificate})
 if certificate['verdict']!='YES':return unavailable(certificate['category'],'assembly_state',{'initial_layout':certificate})
 return trace(plan,physical,connections,si.get('nominal_inserts',[]),si.get('installed_screws',[]),certificate,ctx['documents'].get('operating_kinematics.json'))


def _assembly_step(ctx,state,plan,contacts,coupled,operations,op,before,completed,recovered):
 from sweep import operation
 import sweep
 from pathlib import Path
 sweep.OUT=Path(ctx['output'])/'assembly_pairs205';sweep.OUT.mkdir(exist_ok=True)
 shapes=ctx['shapes']
 elastic=[]
 for key in op['contact_interface_ids']:
  c=contacts.get(key,{})
  if c.get('mechanism')!='interference_fit':continue
  for refs in c['mating_faces']:
   _,a=cad.face(shapes,refs[0]);_,b=cad.face(shapes,refs[1])
   if type(a.Surface).__name__!='Cylinder' or type(b.Surface).__name__!='Cylinder' or {a.Orientation,b.Orientation}!={'Forward','Reversed'}:
    elastic.append(dict(connection=key,faces=refs,reason='Unrecognized contact geometry needs its process model'));continue
   hole,shaft=(a,b) if a.Orientation=='Reversed' else (b,a)
   gap=2*(hole.Surface.Radius-shaft.Surface.Radius)
   if gap < -EPS:elastic.append(dict(connection=key,faces=refs,diametral_clearance_mm=gap,reason='Actual negative clearance needs elastic installation model'))
 if elastic:r=unavailable('PIPELINE_GAP','part_motion',{'contacts':elastic,'reason':'Elastic/contact process adapter required'})
 else:
  from initial_layout import incoming
  staging=incoming(shapes,op,before)
  if staging['verdict']=='NO':r=answer('NO','part_motion',{'staging':staging})
  elif staging['verdict']!='YES':r=unavailable(staging['category'],'part_motion',{'staging':staging})
  else:
   compliant=[contacts[key] for key in op['establishes_connections'] if key in contacts and key in {x['connection'] for x in ctx['documents'].get('_nominal_extensions',{}).get('compliant_connections',[])}]
   if op['id'] in coupled:
    from coupled_ring import install
    binding=coupled[op['id']];c=contacts[binding['connection']]
    target=op['translation_path'][-1] if binding['ring'] in op['instances'] else before.get(binding['ring'])
    if operations[binding['recovery']]['translation_path'][0]!=target:
     r=unavailable('SUBMISSION_ERROR','part_motion',{'reason':'Recovery offset differs from coordinated end state'})
    else:r=install(shapes,op,before,c,binding)
    recovered[binding['recovery']]=r
   elif op['id'] in recovered:
    import copy
    r=copy.deepcopy(recovered[op['id']]);r['evidence']['recovery_record']=op['id']
   elif len(compliant)>1:r=unavailable('PIPELINE_GAP','part_motion',{'reason':'Simultaneous compliant connections need a joint deformation certificate'})
   elif compliant:
    from reversible_installation import install_split_ring,install_snap
    c=compliant[0];r=(install_split_ring if c['mechanism']=='split_ring_groove' else install_snap)(shapes,op,before,c)
   else:r=operation(shapes,op,before,assembly_context=(ctx,state),completed=completed)
   r['evidence']['incoming_staging']=staging
 from retainer_installation_policy import apply
 r=apply(r,op,contacts,shapes)
 from assembly_geometry import verify_cached,STATS
 verify_cached()
 r['evidence']['geometry_work205']=dict(STATS)
 return r,recovered

def assembly_translation(ctx,args):
 from sweep import operation
 state=assembly_state(ctx,{})
 if state['verdict']=='NO':return answer('NO','assembly_translation',{'reason':'Verified initial-state material collision invalidates the submitted assembly trajectory','state':state,'remaining_path_checks_run':False,'failure_location':'submitted_initial_state'})
 if state['verdict']!='YES':return unavailable(state.get('category','PIPELINE_GAP'),'assembly_translation',{'reason':'State trace is unresolved; path checks not run','state':state})
 from logical_inventory import physical_plan
 si=ctx['documents']['structural_interfaces.json']
 plan=physical_plan(ctx['documents']['assembly_plan.json'],si.get('nominal_inserts',[]));shapes=ctx['shapes'];before={n:s['offset_mm'] for n,s in plan['initial_states'].items() if s['presence']=='present'}
 if not set(plan['resources'])<=set(shapes):return unavailable('EXECUTION_ERROR','assembly_translation',{'reason':'Fixture CAD was not loaded'})
 results=[];completed={}
 contacts={c['id']:c for c in si['connections']}
 coupled={b['operation']:b for b in ctx['documents'].get('_nominal_extensions',{}).get('coupled_ring_installations',[])}
 recovered={}
 operations={o['id']:o for o in plan['operations']}
 import time,json
 from exec_worker import Worker,LocalTimeout
 from outcomes import reraise_protected
 from pathlib import Path
 deadline=time.monotonic()+600.
 receipt=Path(ctx['output'])/'assembly_operations205.jsonl'
 from mechascent.files import tree,digest
 from mechascent.release import verify
 initial=dict(source=str(ctx['source']),output=str(ctx['output']),input_hashes=tree(ctx['source']),release=verify(),documents_sha256=digest(ctx['documents']),state=state,plan=plan)
 with Worker('assembly_exec_context','factory',initial,Path(ctx['output'])/'assembly_worker205d') as worker:
  for op in plan['operations']:
   begun=time.monotonic();limit=min(60.,max(0.,deadline-begun))
   with receipt.open('a') as f:f.write(json.dumps(dict(event='start',operation=op['id'],elapsed_seconds=600.-(deadline-begun),budget_seconds=limit))+'\n')
   try:r,recovered=worker.call((op,before,completed,recovered),limit)
   except Exception as exc:
    reraise_protected(exc)
    from assembly_timeout_detail import capture
    diagnostic=capture(ctx['output'],op,before,limit)
    r=unavailable('EXECUTION_ERROR','part_motion',dict(reason=str(exc),error_type=type(exc).__name__,
      operation=op['id'],local_budget_seconds=limit,continuous_coverage_complete=False,query_progress=diagnostic,
      guidance='Inspect the named operation, path and staging; supply a valid simpler supported motion if appropriate. No collision or pass inferred from timeout.'))
   r['operation']=op['id'];results.append(r);completed[op['id']]=r['verdict']
   with receipt.open('a') as f:f.write(json.dumps(dict(event='complete',operation=op['id'],elapsed_seconds=time.monotonic()-begun,result=r))+'\n')
   # Continue conditionally from declared final poses; the final conjunction
   # retains every earlier unknown/failure and never claims those steps succeeded.
   for n in op['instances']:
    if op['process_type'] in ('remove','fixture_remove'):before.pop(n,None)
    else:before[n]=op['translation_path'][-1]
 from assembly_outcome import summarize
 return summarize([op['id'] for op in plan['operations']],results)
