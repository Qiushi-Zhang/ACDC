"""Geometrically anchored nominal drive/mandrel paths, independent of prose."""
import json,math
from pathlib import Path
import bootstrap
bootstrap.activate()
import FreeCAD as A
from rigid_tool_union161 import tool_shape
from tool_access import validate_paths
from outcomes import answer,unavailable
from cad_predicates import face,interval,cylinder
from sweep import pair,shifted
from tool_procedure import working_path

def evaluate(ctx,args):
 from adapters import assembly_state
 state=assembly_state(ctx,{})
 return evaluate_trace(ctx,state)

def evaluate_trace(ctx,state,required_operations=None):
 """Internal reuse for an independently constructed external-mount trace.

 The public compiler only routes evaluate(); submitted trace certificates are
 never accepted. Both callers must construct and validate every actual pose.
 """
 if state['verdict']!='YES':return unavailable('PIPELINE_GAP','assembly_tools',{'reason':'Assembly state prevents a valid chronological tool trace; tool checks not run','state':state,'necessary_prerequisite_failed':state['verdict']=='NO','tool_checks_run':False})
 docs=ctx['documents'];si=docs['structural_interfaces.json'];plan=docs['assembly_plan.json'];parts=ctx['shapes']
 library=json.loads((Path(__file__).resolve().parents[1]/'reference/baseline_mechanism_v2/tools.json').read_text())
 inserts={r['id']:r for r in si.get('nominal_inserts',[])};screws={r['id']:r for r in si.get('installed_screws',[])}
 steps={s['operation']:s for s in state['evidence']['steps']};results=[]
 required=set(required_operations) if required_operations is not None else None;visited=[]
 if required is None and 'submission_contract.json' in docs:
  from typed_relations import compile_relations
  binding=compile_relations(docs)
  if binding['errors']:return unavailable('SUBMISSION_ERROR','assembly_tools',{'issues':binding['errors']})
  required=set(binding['required_tool_operations'])
 for op in plan['operations']:
  if required is not None:
   if op['id'] not in required:continue
  elif op['process_type'] not in ('fasten','insert_install','insert_remove'):continue
  visited.append(op['id'])
  if len(op['instances'])!=1:return unavailable('PIPELINE_GAP','assembly_tools',{'reason':'Multi-tool simultaneous operation needs synchronized path adapter','operation':op['id']})
  identity=op['instances'][0];axis=A.Vector(*op['tool_axis']);axis.normalize();entry=op['tool_tip_path'];withdrawal=op['tool_withdrawal_tip_path'];before=steps[op['id']]['poses_before']
  path=op['translation_path'];working=working_path(op)
  valid=validate_paths(entry,withdrawal,list(axis),working)
  if valid['status']!='PASS':return unavailable('SUBMISSION_ERROR','assembly_tools',{'operation':op['id'],'reason':'Discontinuous tool procedure','details':valid})
  targets=set();spec=None
  if identity in screws:
   r=screws[identity]
   from naming_policy import driver_result
   bad_name=driver_result(r['driver'],library['tools'])
   if bad_name:
    bad_name['operation']=op['id'];results.append(bad_name);continue
   spec=library['tools'][r['driver']['tool_id']]
   hn,head=face(parts,r['head']['head_face']);sn,shank=face(parts,r['head']['shank_face'])
   if hn!=identity or sn!=identity:return unavailable('SUBMISSION_ERROR','assembly_tools',{'operation':op['id'],'reason':'Drive faces must belong to the operated screw'})
   from countersunk_dimensions import drive_anchor
   anchor=drive_anchor(parts[identity],shank,head)
   if anchor['status']!='PASS':return unavailable('PIPELINE_GAP','assembly_tools',{'operation':op['id'],'reason':'Screw drive plane requires a certified exterior adapter','measurement':anchor})
   direction=A.Vector(*anchor['drive_outward_axis'])
   expected=A.Vector(*anchor['drive_point_mm'])+A.Vector(*path[0])
   target_end=expected+A.Vector(*path[-1])-A.Vector(*path[0]);targets={identity}
  elif identity in inserts:
   r=inserts[identity];receiver_name,rf=face(parts,r['face']);a=A.Vector(*r['insertion_axis']);a.normalize();lo,hi=interval(rf,list(a));c=cylinder(rf);origin=A.Vector(*c['center_mm']);offset=A.Vector(*before[receiver_name])
   target_end=origin+a*(hi-origin.dot(a))+offset;direction=-a
   if op['process_type']=='insert_remove':
    expected=target_end;target_end=expected+A.Vector(*path[-1])-A.Vector(*path[0])
    if (target_end-offset).dot(a)>lo+1e-5:
     results.append(answer('NO','tool_engagement',{'operation':op['id'],'reason':'Removal stroke does not clear the receiver entrance'}));continue
   else:expected=target_end-A.Vector(*path[-1])+A.Vector(*path[0])
   spec=dict(library['insert_tool'])
   # Receiver remains an obstacle: nominal mandrel must fit the actual hole.
  else:return unavailable('SUBMISSION_ERROR','assembly_tools',{'reason':'Operation target has no installed hardware record','operation':op['id']})
  if axis.dot(direction)<1-1e-7 or (A.Vector(*entry[-1])-expected).Length>1e-5 or (A.Vector(*working[-1])-target_end).Length>1e-5:
   results.append(answer('NO','tool_engagement',{'operation':op['id'],'reason':'Tool path is not anchored to measured drive/receiver or points in wrong direction','expected_entry_endpoint':list(expected),'expected_work_endpoint':list(target_end)}));continue
  tool=tool_shape([0,0,0],list(axis),spec)
  obstacles={n:p for n,p in before.items() if n not in targets}
  # The screw has moved by withdrawal time; its old pose is not an obstacle.
  # Include the target at its actual pose (no staging contact waiver).
  staging={}
  for phase,point,poses in [('entry',entry[0],before),('withdrawal',withdrawal[-1],steps[op['id']]['poses_after'])]:
   installed={n:shifted(parts[n],p) for n,p in poses.items()}
   staging[phase]=endpoint_arrival(tool,point,installed)
   staging[phase]['evidence']['workspace_poses']=poses
  if any(c['category'] not in ('ENGINEERING','PIPELINE_GAP') for c in staging.values()):
   return unavailable('EXECUTION_ERROR','assembly_tools',{'operation':op['id'],'staging':staging,'checks':results})
  if any(c['verdict']=='NO' for c in staging.values()):
   results.append(answer('NO','tool_staging',{'operation':op['id'],'reason':'Submitted tool endpoint intersects installed material','staging':staging}));continue
  if any(c['verdict']!='YES' for c in staging.values()):
   results.append(unavailable('PIPELINE_GAP','tool_staging',{'operation':op['id'],'reason':'Submitted tool endpoint check incomplete','staging':staging}));continue
  results.append(answer('YES','tool_staging',{'operation':op['id'],'staging':staging}))
  for n,offset in obstacles.items():
   obstacle=shifted(parts[n],offset)
   for phase,points in [('approach',entry),('work',working),('withdrawal',withdrawal)]:
    r=pair(tool,obstacle,points);r.update(operation=op['id'],obstacle=n,phase=phase);results.append(r)
 if any(r['category'] not in ('ENGINEERING','PIPELINE_GAP','SUBMISSION_NAMING_ERROR') for r in results):return unavailable('EXECUTION_ERROR','assembly_tools',{'checks':results})
 if any(r['category']=='SUBMISSION_NAMING_ERROR' for r in results):
  return dict(category='SUBMISSION_NAMING_ERROR',verdict=None,predicate='assembly_tools',evidence={'checks':results,'tool_checks_complete':False})
 if any(r['verdict'] is None for r in results) and not any(r['verdict']=='NO' for r in results):return unavailable('PIPELINE_GAP','assembly_tools',{'checks':results})
 if required is not None and (set(visited)!=required or len(visited)!=len(required)):
  return unavailable('EXECUTION_ERROR','assembly_tools',{'reason':'Mandatory tool-operation coverage differs','expected':sorted(required),'visited':visited})
 return answer('NO' if any(r['verdict']=='NO' for r in results) else 'YES','assembly_tools',{'checks':results,'all_operations_checked':True,
  'expected_tool_operations':sorted(required) if required is not None else visited,'checked_tool_operations':visited,
  'scope':'Fixed-axis complete nominal tool paths; screw drive represented semantically, mandrel envelope from published tool library; ideal external holding'})


def endpoint_arrival(tool,point,installed):
 """Check the specified tool endpoint only; no exterior arrival/escape search."""
 from initial_layout import submitted_pose
 result=submitted_pose(tool,point,installed)
 result['predicate']='tool_endpoint'
 return result
