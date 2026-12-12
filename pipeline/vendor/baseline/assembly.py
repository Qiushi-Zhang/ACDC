"""Stateful bounded translation verification and order-independent access defects.
No future parts are obstacles. Rejections of a path never prove impossibility.
"""
import sys,math,time
from pathlib import Path
import FreeCAD as A
import Part
from common import read,write,finding,ROOT
from cad import common_bbox,box
from assembly_state import AssemblyState
from translation_contacts import prepare as contact_bounds, certify_segment

def shifted(s,v):s=s.copy();s.translate(A.Vector(*v));return s
def separated_sweep(s,o,a,b):
    lo,hi=box(s);ol,oh=box(o)
    return any(max(hi[k]+a[k],hi[k]+b[k])<ol[k]-1e-6 or min(lo[k]+a[k],lo[k]+b[k])>oh[k]+1e-6 for k in range(3))
def path_check(s,o,path,max_nodes=128):
    if len(path)<2:return finding(False,'At least two translation poses are required')
    count=0;start=time.monotonic();stack=[(a,b,0)for a,b in zip(path,path[1:])];bounds=None;plane_certificates=[]
    while stack:
        a,b,depth=stack.pop()
        if separated_sweep(s,o,a,b):continue
        if bounds is None:bounds=contact_bounds(s,o)
        certificate=certify_segment(bounds,a,b)
        if certificate:
            plane_certificates.append(dict(start_mm=a,end_mm=b,**certificate));continue
        mid=[(x+y)/2 for x,y in zip(a,b)];radius=math.dist(a,b)/2;ss=shifted(s,mid);count+=1
        d=ss.distToShape(o)[0]
        if d>radius+1e-6:continue
        if d<1e-7:
            vol=ss.common(o).Volume
            if vol>1e-6:return finding(False,'Swept-path interference witness',True,translation_mm=mid,common_volume_mm3=vol,allowable_common_volume_mm3=1e-6,nodes=count)
        if count>=max_nodes or depth>=16 or time.monotonic()-start>8:return finding(False,'Continuous path not certified within fixed search resolution',nodes=count)
        stack.extend([(a,mid,depth+1),(mid,b,depth+1)])
    return finding(True,'Continuous translation distance/support-plane bounds',nodes=count,contact_plane_certificates=plane_certificates)
def check_motion(parts,ids,before,path,path_valid,press_certificates=None):
    if not path_valid or not ids or any(i not in parts for i in ids):
        return [finding(False,'Occurrence/path continuity is not established; no geometric collision verdict is inferred')]
    moving=Part.makeCompound([parts[i] for i in ids]);pairs=[]
    for other,offset in sorted(before.items()):
        if other in ids:continue
        if offset is None:
            pairs.append(dict(obstacle=other,moving_instances=list(ids),**finding(False,'Intermediate obstacle pose is unknown; final-pose geometry cannot substitute')));continue
        matched=[r for r in (press_certificates or []) if ids==[r.get('male')] and other==r.get('receiver') and r.get('status')=='PASS']
        if len(matched)==1:
            pairs.append(dict(obstacle=other,**finding(True,'Measured conditional elastic-corridor path; actuation and holding remain A4/A5 obligations'),
                              press_installation=matched[0]));continue
        obstacle=shifted(parts[other],offset)
        result=path_check(moving,obstacle,path,max_nodes=64)
        pairs.append(dict(obstacle=other,moving_instances=list(ids),obstacle_offset_mm=offset,**result))
        if result['finding_code']=='demonstrated_failure':break
    return pairs

def tool_shape(tip,axis,spec):
    axis=A.Vector(*axis);axis.normalize();tip=A.Vector(*tip);solids=[];offset=0
    for piece in ['tip','shaft','handle']:
        length=spec[piece+'_length_mm'];radius=spec[piece+'_radius_mm'];solids.append(Part.makeCylinder(radius,length,tip+axis*offset,axis));offset+=length
    return Part.makeCompound(solids)
def run(source,run):
    man=read(source/'design_manifest.json');plan=read(source/'assembly_plan.json');parts={}
    for f in (run/'cad/parts').glob('*.brep'):s=Part.Shape();s.read(str(f));parts[f.stem]=s
    inventory={p['instance_id']:p for p in read(run/'cad/inventory.json')['parts']};meta={r['instance_id']:r for r in man['instances']};tools=read(ROOT/'rules/tools.json');fits=read(run/'fit_result.json');installed=set();ops=[];toolrows=[];install_ids=[];unknown=[];duplicates=[]
    from assembly_sequence import trace,required_connections
    interface_file=source/'structural_interfaces.json'
    connections=required_connections(man,read(interface_file) if interface_file.exists() else None)
    sequence=trace(plan,parts,connections);write(run/'assembly_sequence.json',sequence)
    sequence_steps={step['operation']:step for step in sequence['steps']}
    from fixture_inputs import restore as restore_fixtures,materials as fixture_materials
    from fixture_sequence import audit as audit_fixture_lifecycle
    fixtures,fixture_inventory=restore_fixtures(run/'cad')
    from assembly_environment import build as build_environment,stationary_state
    environment,environment_record=build_environment(plan,set(parts)|set(fixtures))
    write(run/'assembly_environment.json',environment_record)
    fixture_lifecycle=audit_fixture_lifecycle(plan,parts,fixtures,sequence,environment) if fixture_inventory['status']=='PASS' else fixture_inventory
    write(run/'fixture_lifecycle.json',fixture_lifecycle)
    from assembly_rigid_groups import select as select_rigid,aggregate as aggregate_rigid
    measured_rigid=read(run/'rigid_connectivity.json') if (run/'rigid_connectivity.json').exists() else {}
    connection_rows=read(interface_file).get('connections',[]) if interface_file.exists() else man.get('edges',[])
    support_states=[]
    fixture_steps={step['operation']:step for step in fixture_lifecycle.get('lifecycle',{}).get('steps',[])}
    for operation in plan['operations']:
        oid=operation['id'];d=sequence_steps[oid];f=fixture_steps.get(oid,{'after':{}})
        poses=dict(d['after'],**f['after'])
        if environment_record['status']!='PASS' or any(offset is None for offset in poses.values()):
            held=finding(False,'Known intermediate poses and an explicit external bench frame are required')
        else:
            design_at_state={i:shifted(parts[i],offset) for i,offset in d['after'].items()}
            grouping=select_rigid(measured_rigid,connection_rows,d.get('completed_joints',[]),d['after'])
            grouped,mass_groups,group_inventory=aggregate_rigid(grouping,design_at_state,{i:r.get('material') for i,r in meta.items()})
            state_shapes=dict(environment,**grouped)
            state_shapes.update({i:shifted(fixtures[i],offset) for i,offset in f['after'].items()})
            held=stationary_state(state_shapes,set(environment),environment_record['gravity_direction'],operation['action'] not in ['fasten','insert_install'],mass_groups)
            held['rigid_group_inventory']=group_inventory;held['rigid_group_evidence']=grouping
        support_states.append(dict(operation=oid,**held))
    write(run/'assembly_support_states.json',{'states':support_states,'scope':'Stationary pose support only. Moving grasps, material applicability and complete A5 remain separate.'})
    from moving_retention import audit as audit_moving_retention
    from purchased_units import audit as audit_purchased_units
    purchased=audit_purchased_units(read(source/'rotational_support.json'),
        read(run/'procurement_result.json') if (run/'procurement_result.json').exists() else {},parts)
    write(run/'purchased_unit_result.json',purchased)
    motion_retention=[dict(operation=op['id'],**audit_moving_retention(
        op,sequence_steps[op['id']],parts,{i:r.get('material') for i,r in meta.items()},measured_rigid,connection_rows,purchased))
        for op in plan['operations'] if op['action'] in ['place','remove','fasten','insert_install']]
    fixture_mats=fixture_materials(fixture_inventory)
    for op in plan['operations']:
        if op['action'] not in ['fixture_install','fixture_remove']:continue
        ds=sequence_steps[op['id']];fs=fixture_steps.get(op['id'],{})
        step=dict(ds,before=dict(ds['before'],**fs.get('before',{})),after=dict(ds['after'],**fs.get('after',{})),path_valid=fs.get('path_valid'))
        normalized=dict(op,action='place' if op['action']=='fixture_install' else 'remove')
        motion_retention.append(dict(operation=op['id'],**audit_moving_retention(normalized,step,dict(parts,**fixtures),
            dict({i:r.get('material') for i,r in meta.items()},**fixture_mats),measured_rigid,connection_rows)))
    write(run/'assembly_motion_retention.json',{'operations':motion_retention,
          'scope':'Internal retention conditional on one externally held body. External grasp is not established by this audit.'})
    from gripper_sequence import handling as audit_handling_grasp
    handling_grasps=[]
    retention_by_operation={row['operation']:row for row in motion_retention}
    for op in plan['operations']:
        if op['action'] not in ['place','remove','fixture_install','fixture_remove']:continue
        step=sequence_steps[op['id']];fixture_step=fixture_steps.get(op['id'],{})
        normalized=op
        if op['action'] in ['fixture_install','fixture_remove']:
            step=dict(step,path_valid=fixture_step.get('path_valid'))
            normalized=dict(op,action='place' if op['action']=='fixture_install' else 'remove')
        boundary_poses={i:[0,0,0] for i in environment}
        if environment_record['status']!='PASS':
            grasp=finding(False,'Handling requires the explicit benchmark gravity frame')
        else:
            grasp=audit_handling_grasp(normalized,step,dict(parts,**fixtures,**environment),
                dict({i:r.get('material') for i,r in meta.items()},**fixture_mats),environment_record['gravity_direction'],
                dict(step['before'],**fixture_step.get('before',{}),**boundary_poses),
                dict(step['after'],**fixture_step.get('after',{}),**boundary_poses),retention_by_operation.get(op['id']))
        handling_grasps.append(dict(operation=op['id'],**grasp))
    write(run/'assembly_handling_grasps.json',{'operations':handling_grasps,
          'scope':'Measured nominal gravity grasp, independently retained members and tool lifecycle. Installation forces and complete A5 remain separate.'})
    from fastener_seating import operations as audit_fastener_seating
    fastener_seating=audit_fastener_seating(plan,sequence,parts,meta,connection_rows,
        read(run/'procurement_result.json') if (run/'procurement_result.json').exists() else {})
    write(run/'fastener_seating_result.json',fastener_seating)
    from thread_installation import operations as audit_thread_installation
    thread_installation=audit_thread_installation(plan,sequence,dict(parts,**fixtures),fastener_seating,environment,fixture_steps)
    write(run/'thread_installation_result.json',thread_installation)
    from press_installation import operations as audit_press_installation
    press_installation=audit_press_installation(plan,sequence,parts,meta,fits)
    write(run/'press_installation_result.json',press_installation)
    from press_reactions import operations as audit_press_reactions
    press_reactions=audit_press_reactions(press_installation,sequence,parts,
        {i:r.get('material') for i,r in meta.items()},environment,environment_record,fixture_steps,fixtures,fixture_materials(fixture_inventory))
    write(run/'press_reactions_result.json',press_reactions)
    from press_actuation import operations as audit_press_actuation
    press_actuation=audit_press_actuation(plan,sequence,press_installation,parts,
        {i:r.get('material') for i,r in meta.items()},environment,environment_record,fixtures,fixture_steps)
    write(run/'press_actuation_result.json',press_actuation)
    from press_release import operations as audit_press_release
    press_release=audit_press_release(press_installation,sequence,parts,
        {i:r.get('material') for i,r in meta.items()},environment,environment_record)
    write(run/'press_release_result.json',press_release)
    from assembly_holding import audit as audit_assembly_holding
    holding=audit_assembly_holding(plan,sequence,parts,meta,environment,environment_record,
        fixtures,fixture_lifecycle,measured_rigid,connection_rows,handling_grasps,motion_retention,press_installation,fixture_mats,
        press_actuation,press_reactions,press_release)
    write(run/'assembly_holding_result.json',holding)
    # Standalone geometry records retain their independent-actuation obligation.
    # The combined report resolves that one obligation only with matching measured
    # actuation evidence; it still must not claim complete installation/holding.
    seating_press=dict(press_installation,operations=[])
    for row in press_installation['operations']:
        matched=[a for a in press_actuation['operations'] if all(a.get(k)==row.get(k) for k in ['operation','interface_id','male','receiver'])
                 and a.get('direct_press_actuation_certified') is True and a.get('status')=='PASS']
        reported=dict(row)
        if len(matched)==1:
            reported['pending']=[p for p in row.get('pending',[]) if p!='Independent press tool geometry/capacity and direct force application']
            reported['actuation_evidence']='press_actuation_result.json'
        seating_press['operations'].append(reported)
    from assembly_seating import audit as audit_seating
    seating_check=audit_seating(parts,connection_rows,plan,sequence,fits,seating_press,
                               press_actuation,press_reactions,press_release,holding)
    seating_check.update(fit_screen=fits,fastener_diagnostics=fastener_seating,
                         thread_installation=thread_installation,press_installation=seating_press,
                         press_actuation=press_actuation)
    state=AssemblyState(parts)
    # Prove an order-independent A3 defect first. AS is a conjunction: a valid
    # invariant counterexample decides its score without pretending to certify
    # every path/fixture. Preserve NOT_RUN diagnostics explicitly.
    invariant=[]
    for op in plan['operations']:
        if op['action']!='insert_install':continue
        for id in op.get('instances',[]):
            if id not in inventory:continue
            bb=inventory[id]['bbox_mm'];xy=inventory[id]['center_mm'][:2];axis=op.get('tool_axis',[0,0,1]);z=bb[0][2]if axis[2]>0 else bb[1][2]
            mandrel=Part.makeCylinder(tools['insert_tool']['tip_radius_mm'],bb[1][2]-bb[0][2],A.Vector(*xy,z),A.Vector(*axis))
            for other in op.get('contacts',[]):
                if other not in parts:continue
                vol=mandrel.common(parts[other]).Volume
                if vol>1e-6:invariant.append({'operation':op['id'],'insert':id,'receiver':other,'common_volume_mm3':vol,'alternative_order_test':'Insert first on isolated receiving part; no other or future parts present','tool_radius_mm':tools['insert_tool']['tip_radius_mm']})
    if invariant:
        accounted=AssemblyState(parts);unknown_actions=[]
        for operation in plan['operations']:
            action=operation['action']
            if action in ['place','fasten','insert_install']:accounted.place(operation,False)
            elif action=='reorient':accounted.reorient(operation)
            elif action=='remove':accounted.remove(operation)
            elif action not in ['fixture_install','fixture_remove']:unknown_actions.append(operation['id'])
        checks={'A1':{k:v for k,v in sequence.items() if k!='steps'},
                'A2':{'status':'NOT_RUN','reason':'Order-independent A3 counterexample already decides AS-01; no path or physical impossibility claim'},
                'A3':finding(False,'Fixed insert tool intersects receiving part at required engagement, even with all other parts removed',True,witnesses=invariant),
                'A4':seating_check,
                'A5':{'status':'NOT_RUN','reason':'No fixture can remove receiving-part/tool geometric interference without changing tool or design'}}
        write(run/'assembly_result.json',dict(method='order-independent-tool-counterexample-v1',**finding(False,'AS-01 definitively fails its A3 necessary condition; insert-first alternative also fails',True),checks=checks,decision_complete=True,full_diagnostic_coverage=False,diagnostic_coverage=20*sum(x['status']=='PASS'for x in checks.values()),limitations=['A2/A5 are not certified; they are explicitly short-circuited after an order-independent necessary-condition failure','This proves failure under the fixed allowed tool envelope, not impossibility with an unspecified custom tool','Insert preparation/stripping/pullout are separate from this geometric operating-envelope check']))
        print('Assembly FAIL: order-independent tool witnesses',len(invariant),flush=True);return
    for op in plan['operations']:
        action=op['action'];ids=op.get('instances',[])
        if action=='reorient':
            state.reorient(op)
            ops.append(dict(id=op['id'],**finding(False,'Reorientation/parking transform and clearance are not certified'),unknown_pose=sorted(state.unknown_pose)));continue
        if action in ['fixture_install','fixture_remove']:
            ops.append(dict(id=op['id'],status='NOT_APPLICABLE_TO_TRANSLATION',note='Fixture obligations checked separately'));continue
        if action not in ['place','fasten','insert_install','remove']:
            unknown.append(op['id']);continue
        step=sequence_steps[op['id']];before=step['before'];path=op.get('translation_path',[])
        pairs=check_motion(dict(parts,**environment),ids,dict(before,**{i:[0,0,0] for i in environment}),path,step.get('path_valid') is True,
            [r for r in press_installation['operations'] if r.get('operation')==op['id']])
        ops.append(dict(id=op['id'],action=action,instances=ids,present_before=sorted(before),
                        **finding(all(x['status']=='PASS' for x in pairs),'Submitted continuous ordered path',
                                  any(x['finding_code']=='demonstrated_failure' for x in pairs)),pair_checks=pairs))
        if action=='remove':state.remove(op)
        else:state.place(op,all(offset is not None for offset in step['after'].values()))
        installed=set(step['after'])
        print('Checked',op['id'],flush=True)
        if action in ['fasten','insert_install']:
            if step.get('path_valid') is not True or any(step['after'].get(i) is None for i in ids):
                toolrows.append(dict(operation=op['id'],**finding(False,'Tool operation has no continuous known target pose')));continue
            spec=tools['insert_tool'] if action=='insert_install' else tools['tools'].get(op.get('tool_id'))
            if not spec:toolrows.append(dict(operation=op['id'],**finding(False,'Tool geometry unavailable')));continue
            axis=op.get('tool_axis',[0,0,1]);tips=op.get('tool_tip_path',[])
            if not tips:toolrows.append(dict(operation=op['id'],**finding(False,'Tool path missing')));continue
            from tool_access import validate_paths,validate_spec
            from screw_tool import working_path
            working=working_path(tips,path) if action=='fasten' else None
            declaration=validate_paths(tips,op.get('tool_withdrawal_tip_path',[]),axis,working)
            if declaration['status']!='PASS' or validate_spec(spec)['status']!='PASS':
                toolrows.append(dict(operation=op['id'],**(declaration if declaration['status']!='PASS' else validate_spec(spec))));continue
            contacts=[];unknown_tool_obstacles=sorted(i for i,p in step['after'].items() if p is None and i not in ids);tool=tool_shape(tips[-1],axis,spec)
            for other in installed-set(ids):
                if step['after'].get(other) is None:continue
                obstacle=shifted(parts[other],step['after'][other])
                if common_bbox(tool,obstacle):
                    vol=tool.common(obstacle).Volume
                    if vol>1e-6:contacts.append({'obstacle':other,'volume_mm3':vol})
            # Insert mandrel must actually enter the cylindrical prepared seat,
            # even when the submitted tip path stops at the outer face.
            if action=='insert_install':
                for id in ids:
                    b=inventory[id]['bbox_mm'];offset=step['after'][id]
                    xy=[inventory[id]['center_mm'][k]+offset[k] for k in [0,1]]
                    z=(b[0][2] if axis[2]>0 else b[1][2])+offset[2]
                    mandrel=Part.makeCylinder(spec['tip_radius_mm'],abs(b[1][2]-b[0][2]),A.Vector(*xy,z),A.Vector(*axis))
                    for other in op.get('contacts',[]):
                        if other not in parts or other not in step['after'] or step['after'][other] is None:continue
                        vol=mandrel.common(shifted(parts[other],step['after'][other])).Volume
                        if vol>1e-6:contacts.append({'obstacle':other,'volume_mm3':vol,'order_independent':True,'reason':'Standard insert-tool envelope overlaps receiving part even on isolated bench installation'})
            from tool_access import clearance
            travel=clearance(dict(parts,**fixtures,**environment),dict(step['after'],**fixture_steps.get(op['id'],{}).get('after',{}),**{i:[0,0,0] for i in environment}),ids,tips,op.get('tool_withdrawal_tip_path',[]),axis,spec,working)
            # A clear foreign-body path does not establish a compatible socket,
            # threaded mandrel or sufficient working engagement/travel.
            engagement=finding(False,'Independent driven-interface compatibility, engagement depth and working travel certificate is missing',targets=ids)
            if action=='fasten' and len(ids)==1 and 'FASTENER' in meta[ids[0]].get('roles',[]):
                from screw_tool import operation as audit_screw_tool
                engagement=audit_screw_tool(shifted(parts[ids[0]],step['after'][ids[0]]),ids[0],tips,
                    op.get('tool_withdrawal_tip_path',[]),axis,spec,
                    read(run/'procurement_result.json') if (run/'procurement_result.json').exists() else {},path)
            toolrows.append(dict(operation=op['id'],tool_id=op.get('tool_id'),**finding(
                not contacts and not unknown_tool_obstacles and travel['status']=='PASS' and engagement['status']=='PASS',
                'Measured tool travel and independent driven-interface engagement',
                bool(contacts) or travel['finding_code']=='demonstrated_failure' or engagement['finding_code']=='demonstrated_failure'),contacts=contacts,unknown_pose_obstacles=unknown_tool_obstacles,travel=travel,engagement=engagement))
    coverage=state.coverage() and not unknown
    from assembly_access import audit as audit_access
    from external_mount_access import operations as audit_external_mounts
    mounting_access=audit_external_mounts(plan,parts,fixtures,fixture_mats,meta,
        read(run/'procurement_result.json') if (run/'procurement_result.json').exists() else {},tools,fits)
    write(run/'mounting_access_result.json',mounting_access)
    from mounting_coverage import audit as audit_mounting_coverage
    mount_coverage=audit_mounting_coverage(man,parts,mounting_access)
    write(run/'mounting_access_coverage.json',mount_coverage)
    access_check=audit_access(man,plan,toolrows,press_installation,press_actuation,mount_coverage)
    access_check['mounting_diagnostics']=mounting_access
    tests={'A1':{k:v for k,v in sequence.items() if k!='steps'},
           'A2':finding(all(o.get('status')in ['PASS','NOT_APPLICABLE_TO_TRANSLATION']for o in ops),'Bounded submitted-sequence certificates; contact and alternative subassembly obligations remain explicit',any(o.get('finding_code')=='demonstrated_failure' for o in ops)),
           'A3':access_check,
           'A4':seating_check,
           'A5':dict(holding,press_reactions=press_reactions,press_release=press_release)}
    # Alternative-order analysis of the decisive tool defect: removing all future
    # parts and installing insert first leaves the receiving-part collision intact.
    bench=[c for t in toolrows for c in t.get('contacts',[])if c.get('order_independent')]
    result=dict(method='continuous-pose-translation-and-tool-envelope-v3',**finding(all(t['status']=='PASS'for t in tests.values()),'Assembly obligations are not all established; a failed submitted path does not prove that alternative procedures fail.' if not all(t['status']=='PASS' for t in tests.values()) else 'All measured assembly obligations are established.',bool(bench) or tests['A4']['finding_code']=='demonstrated_failure'),checks=tests,operations=ops,tool_checks=toolrows,alternative_ordering={'insert_first_isolated_receiver':bench,'reason':'Order-independent receiving-part/tool interference cannot be rescued by a different part order'if bench else'No order-independent tool failure found; additional planner certificate needed'},diagnostic_coverage=20*sum(x['status']=='PASS'for x in tests.values()),limitations=['Finite conservative planner; no claim to exhaust all assembly sequences','Named intended contacts are separate obligations, not collision exemptions','Thread stripping and insert pullout excluded; STI preparation evidence remains necessary'])
    write(run/'assembly_result.json',result)
    print('Assembly',result['status'],'tool collisions',sum(bool(t.get('contacts'))for t in toolrows))
if __name__=='__main__':run(*map(Path,sys.argv[1:3]))
