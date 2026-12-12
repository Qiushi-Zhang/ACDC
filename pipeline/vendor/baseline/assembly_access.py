"""A3 access inventory over evaluator-produced operation measurements.

Passing selected tool paths does not prove all required hardware or external
mounting access. This ledger does not independently recognize unlabeled hardware;
CAD/manifest inventory validation remains a separate launch requirement.
"""
from collections import Counter
from common import finding


def audit(manifest, plan, tool_rows, press_installation, press_actuation, mounting_coverage=None):
    operations=plan.get('operations',[]);checks=[]
    counts=Counter(op.get('id') for op in operations)
    metadata={i['instance_id']:i for i in manifest.get('instances',[])}
    required={i for i,row in metadata.items() if {'FASTENER','INSERT'} & set(row.get('roles',[]))}
    covered=set()
    for op in operations:
        oid=op.get('id');ids=op.get('instances',[])
        if op.get('action') not in ('fasten','insert_install'):
            continue
        matches=[row for row in tool_rows if row.get('operation')==oid]
        valid=bool(oid) and counts[oid]==1 and len(matches)==1
        record=matches[0] if valid else finding(False,'Unique measured tool-access record is missing for this installation operation')
        if valid and record.get('status')=='PASS':covered.update(set(ids)&required)
        checks.append(dict(record,operation=oid,instances=ids))
    for identity in sorted(required-covered):
        candidates=[op for op in operations if identity in op.get('instances',[]) and op.get('action') in ('fasten','insert_install')]
        # Existing failed operation leaves already explain its missing coverage.
        if not candidates:
            checks.append(dict(instance_id=identity,**finding(False,'Required hardware has no measured fastening/insert-installation tool-access operation')))
    for row in press_installation.get('operations',[]):
        context={k:row.get(k) for k in ('operation','interface_id','male','receiver')}
        matches=[a for a in press_actuation.get('operations',[]) if all(a.get(k)==v for k,v in context.items())]
        valid=len(matches)==1 and matches[0].get('direct_press_actuation_certified') is True
        if valid:
            # This independently measured subcertificate includes approach,
            # grasp closing, working travel, opening and withdrawal clearance.
            measured=matches[0].get('handling_grasps')
            result=measured if isinstance(measured,dict) else finding(False,'Measured press-gripper lifecycle record is missing')
        else:result=finding(False,'Matching direct-body press-tool access and working-stroke certificate is missing')
        checks.append(dict(result,**context))
    operation_pass=all(row.get('status')=='PASS' for row in checks) and required<=covered
    operation_check=dict(**finding(operation_pass,'Required submitted installation-tool operations have measured access' if operation_pass else 'Required installation-tool access is incomplete',
        any(r.get('finding_code')=='demonstrated_failure' for r in checks)),operations=checks,
        scope='Submitted hardware inventory and measured press operations only; external mounting and CAD inventory completeness remain independent.')
    # Without independently measured mounting coverage, face labels, insertion
    # of an insert, or an unrelated clear driver path do not establish access.
    mounting=[]
    for kind,faces in [('base',manifest.get('fixture_face_ids',[])),('external output',manifest.get('output_insert_seat_ids',[]))]:
        bodies=sorted({f.split(':')[0] for f in faces if isinstance(f,str) and ':' in f})
        if kind=='external output' and manifest.get('output_instance_id'):bodies=sorted(set(bodies)|{manifest['output_instance_id']})
        mounting.append(dict(id=kind+' mounting',instance_id=bodies[0] if len(bodies)==1 else None,groups=bodies if len(bodies)>1 else [],instances=bodies,face_references=faces,
            **finding(False,'Measured '+kind+' mounting fastener/tool approach, engagement, operating and withdrawal coverage is missing')))
    measured=mounting_coverage if mounting_coverage is not None else dict(**finding(False,'External mounting access is unverified'),interfaces=mounting)
    passed=operation_pass and measured.get('status')=='PASS'
    return dict(**finding(passed,'Required installation and base/output mounting access is measured' if passed else 'Required installation and base/output mounting access is not fully established',
        operation_check['finding_code']=='demonstrated_failure' or measured.get('finding_code')=='demonstrated_failure'),
        checks=dict(installation=operation_check,mounting=measured),
        scope=__doc__)
