"""Logical purchased inserts follow their receiver; no fictitious coil solid.

State semantics only. Geometry/depth, tooling, procurement and strength are
independent obligations. The source plan is never edited.
"""
import copy
from outcomes import answer,unavailable
from assembly_contract import replay

def physical_plan(plan,inserts):
 normalized=copy.deepcopy(plan);byid={r['id']:r for r in inserts}
 for op in normalized['operations']:
  if set(op['instances'])&set(byid):
   op['instances']=[n for n in op['instances'] if n not in byid]
   if op['process_type']=='insert_remove':op['process_type']='translate'
 return normalized

def trace(plan,occurrences,connections,inserts,screws,initial_certificate=None,operating_kinematics=None):
 physical=physical_plan(plan,inserts);result=replay(physical,occurrences,connections,initial_certificate,operating_kinematics)
 if result['verdict']!='YES':return result
 byid={r['id']:r for r in inserts};installed=set();events=[];issues=[]
 steps={s['operation']:s for s in result['evidence']['steps']};screwmap={s['id']:s for s in screws}
 required=set(plan['final_requirements'].get('logical_inserts',[]))
 native={n:r for n,r in byid.items() if r.get('receiver_kind')=='native_thread'}
 if required!=set(byid):issues.append({'reason':'final_requirements.logical_inserts must list every nominal receiver, including native threads', 'missing_receiver_ids':sorted(set(byid)-required),'unknown_receiver_ids':sorted(required-set(byid))})
 for op in plan['operations']:
  logical=set(op['instances'])&set(byid);step=steps[op['id']]
  native_before={n for n,r in native.items() if r['face'].rsplit(':Face',1)[0] in step['present_before']}
  installed.update(native_before)
  for n in logical:
   r=byid[n];owner=r['face'].rsplit(':Face',1)[0]
   if n in native:
    issues.append(dict(operation=op['id'],reason='Native thread cannot be installed/removed as a helical insert',receiver=n));continue
   if owner not in step['present_before']:issues.append(dict(operation=op['id'],reason='Insert receiver is not present',insert=n))
   if len(op['instances'])!=1:issues.append(dict(operation=op['id'],reason='Insert operation identifies one logical insert; receiver motion is a separate operation'))
   if op['process_type']=='insert_install':
    if n in installed:issues.append(dict(operation=op['id'],reason='Insert already installed',insert=n))
    if op['id']!=r['installation_operation']:issues.append(dict(operation=op['id'],reason='Installation reference mismatch',insert=n))
    installed.add(n)
   elif op['process_type']=='insert_remove':
    if n not in installed:issues.append(dict(operation=op['id'],reason='Removing absent insert',insert=n))
    installed.discard(n)
   else:issues.append(dict(operation=op['id'],reason='Logical insert needs insert_install/insert_remove'))
   if op['establishes_connections'] or op['removes_connections']:
    issues.append(dict(operation=op['id'],reason='Logical installation does not independently establish physical rigid connections'))
  if op['process_type']=='fasten':
   for n in set(op['instances'])&set(screwmap):
    if screwmap[n]['insert_id'] not in installed or screwmap[n]['insert_id'] in native and screwmap[n]['insert_id'] not in native_before:issues.append(dict(operation=op['id'],reason='Receiver unavailable before fastening; native threads require receiver_kind=native_thread and their owner present, helical inserts require insert_install',screw=n,receiver=screwmap[n]['insert_id'],declared_receiver_kind=byid[screwmap[n]['insert_id']].get('receiver_kind','helical_insert')))
  installed.update(n for n,r in native.items() if r['face'].rsplit(':Face',1)[0] in step['present'])
  events.append(dict(operation=op['id'],installed_inserts=sorted(installed-set(native)),available_native_threads=sorted(n for n in native if native[n]['face'].rsplit(':Face',1)[0] in step['present'])))
 if installed!=required:issues.append({'reason':'Required logical inserts are absent at final state','missing':sorted(required-installed),'unexpected':sorted(installed-required)})
 if issues:return unavailable('SUBMISSION_ERROR','assembly_state',{'issues':issues,'physical_trace':result,'logical_events':events})
 result['evidence'].update(logical_events=events,logical_insert_count=len(installed-set(native)),native_thread_count=len(native),physical_occurrence_count=len(occurrences),
  logical_representation='Purchased insert bound to receiver; no physical STEP proxy created or counted')
 return result
