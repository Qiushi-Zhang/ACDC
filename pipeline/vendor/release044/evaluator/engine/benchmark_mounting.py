"""Nominal external plate/screw/tool procedure against the assembled product.

External fixtures are separate CAD and never enter the actuator mass/envelope.
Product holes retain the v2 nominal insert convention; no fake coil is required.
"""
import json
from outcomes import answer,unavailable

def evaluate(ctx,args):
    from cad import objects
    from adapters import screw_head,installed_thread,local_clamp,driver
    from initial_layout import submitted_pose
    from sweep import operation,shifted
    from tool_paths import evaluate_trace
    from support_network import Network
    from cad_predicates import face
    docs=ctx['documents'];record=docs['external_mounting.json'];external=objects(ctx['source']/'external_mounting.step')
    product={p['instance_id']:ctx['shapes'][p['instance_id']] for p in docs['design_manifest.json']['instances']}
    if set(external)&set(product):raise ValueError('External fixture IDs overlap product inventory')
    inserts={r['id']:r for r in docs['structural_interfaces.json']['nominal_inserts']}
    results=[];groups=[];installed_external=set()
    for group in record['groups']:
        si=group['interfaces'];plate=group['plate'];screws={r['id']:r for r in si['installed_screws']}
        ids={plate,*screws};shapes=dict(product,**{n:external[n] for n in ids|installed_external})
        local=dict(ctx,shapes=shapes,documents=dict(docs,**{'structural_interfaces.json':dict(si,nominal_inserts=list(inserts.values())),'assembly_plan.json':dict(operations=group['operations'])}))
        checks=[];targets=[]
        for n,s in screws.items():
            insert=inserts[s['insert_id']];targets.append(insert['id'])
            for method,data in [(screw_head,s['head']),(driver,s['driver']),
                 (installed_thread,dict(s['thread'],insert_offset_mm=insert['installed_offset_mm'],insert_length_mm=insert['insert_length_mm']))]:
                checks.append(method(local,data))
        for clamp in si['clamp_stacks']:checks.append(local_clamp(local,clamp))
        # Full annular countersinks center the screws; their independently
        # verified axial clamps keep those conical contacts engaged. Several
        # coincident screws cannot masquerade as a rigid mounting pattern.
        import math
        from bearing_nominal_network import DOFS
        owners={inserts[s['insert_id']]['face'].rsplit(':Face',1)[0] for s in screws.values()}
        net=Network({n:list(shapes[n].Solids[0].CenterOfMass) for n in ids|owners})
        cone_complete=True
        for n,s in screws.items():
            _,head=face(shapes,s['head']['head_face']);_,seat=face(shapes,s['head']['seat_face'])
            if any(abs(abs(f.ParameterRange[1]-f.ParameterRange[0])-2*math.pi)>1e-7 for f in (head,seat)):cone_complete=False;continue
            owner=inserts[s['insert_id']]['face'].rsplit(':Face',1)[0]
            axis=s['thread']['insertion_axis'];point=list(head.Surface.Center)
            net.joint(n,owner,axis,point,DOFS,'nominal installed thread')
            net.joint(plate,n,axis,point,DOFS[:5],'axially clamped full annular countersink')
        if cone_complete and all(r['verdict']=='YES' for r in checks):
            retention=[net.query('mount:'+owner,owner,plate,[0,0,1],net.centers[owner]) for owner in owners]
            checks.append(answer('YES' if all(r['verdict']=='YES' for r in retention) else 'NO','external_mount_attachment',dict(queries=retention)))
        elif not cone_complete:checks.append(unavailable('PIPELINE_GAP','external_mount_attachment',dict(reason='Partial conical seats need a contact adapter')))
        poses={n:[0.,0.,0.] for n in set(product)|installed_external};trace=[];introduced=set()
        for op in group['operations']:
            moving=op['instances'];path=op['translation_path']
            if any(n in introduced or n in product or n not in ids for n in moving):raise ValueError('External mounting procedure introduces each external member once')
            if path[-1]!=[0,0,0]:raise ValueError('External mounting operation must end at assembled pose')
            if op['process_type'] not in ('place','translate','fasten'):return unavailable('PIPELINE_GAP','external_mounting',dict(reason='External process needs additional adapter',operation=op['id']))
            if len(moving)!=1:raise ValueError('External members must be introduced separately')
            n=moving[0]
            if (n in screws)!=(op['process_type']=='fasten'):raise ValueError('Screw introduction requires complete fastening procedure')
            obstacles={k:shifted(shapes[k],p) for k,p in poses.items()}
            checks.append(submitted_pose(shapes[n],path[0],obstacles))
            checks.append(operation(shapes,op,poses))
            before=dict(poses,**{n:path[0]});poses[n]=path[-1];introduced.add(n)
            trace.append(dict(operation=op['id'],poses_before=before,poses_after=dict(poses)))
        if introduced!=ids:raise ValueError('External procedure does not introduce exactly the plate and screws')
        checks.append(evaluate_trace(local,answer('YES','external_trace',dict(steps=trace)),
            required_operations=[op['id'] for op in group['operations'] if set(op['instances']) & set(screws)]))
        expected=(docs['design_manifest.json']['ground_interface']['inserts'] if group['kind']=='base'
                  else [inserts_id for inserts_id,r in inserts.items() if r['face'] in docs['design_manifest.json']['output_insert_seat_ids']])
        if not set(expected)<=set(targets) or len(targets)!=len(set(targets)):
            checks.append(answer('NO','external_mount_coverage',dict(reason='Every designated receiver needs one screw; duplicate receiver use is forbidden, additional independently checked receivers are allowed',expected=expected,actual=targets)))
        groups.append(dict(kind=group['kind'],checks=checks,plate=plate,screws=sorted(screws)))
        results.extend(checks)
        installed_external.update(ids)
    if sorted(g['kind'] for g in record['groups'])!=['base','output']:raise ValueError('One base and one output external mounting group required')
    if installed_external!=set(external):raise ValueError('Unused or untracked external fixture geometry')
    evidence=dict(groups=groups,scope='Separate nominal fixture/mating-load installation, actual screw engagement and full tool paths; ideal external holding; no FEM or clamp-load capacity')
    if any(r['verdict'] is None for r in results):return unavailable('PIPELINE_GAP','external_mounting',evidence)
    return answer('NO' if any(r['verdict']=='NO' for r in results) else 'YES','external_mounting',evidence)
