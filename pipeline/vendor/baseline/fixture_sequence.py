"""Temporary-tooling identity and translation lifecycle, separate from grounding.

Measured shapes enter through the CAD loader. Parked tooling retains its pose and
remains a physical obstacle. No fixture ID, installation action or successful path
is a certificate of attachment to the external boundary.
"""
import math
from common import finding
from assembly_sequence import vector


def trace(plan, fixture_ids, design_sequence):
    known=set(fixture_ids);poses={};present=set();seen=set();steps=[];issues=[]
    design_steps={s['operation']:s for s in design_sequence['steps']}
    used_ops=set()
    def issue(op,reason,**details):issues.append(dict(operation=op,reason=reason,**details))
    for op in plan.get('operations',[]):
        oid=op.get('id');action=op.get('action');before={i:poses.get(i) for i in sorted(poses)}
        active_before=sorted(present)
        valid=True;moving=[]
        if not oid or oid in used_ops:
            issue(oid,'Fixture lifecycle requires unique nonempty operation IDs');valid=False
        used_ops.add(oid)
        if oid not in design_steps:
            issue(oid,'Design pose state is unavailable for this fixture operation');valid=False
        if action in ['fixture_install','fixture_remove']:
            moving=op.get('instances',[]);path=op.get('translation_path',[])
            if not moving or len(set(moving))!=len(moving) or not set(moving)<=known:
                issue(oid,'Fixture operation must reference unique known tooling occurrences',fixtures=moving);valid=False
            if not isinstance(path,list) or len(path)<2 or not all(vector(p) for p in path):
                issue(oid,'Fixture translation requires at least two finite poses');valid=False
            else:
                for i in moving:
                    if i in poses and (poses[i] is None or math.dist(poses[i],path[0])>1e-6):
                        issue(oid,'Fixture path start differs from its previous pose',fixture=i);valid=False
            if action=='fixture_install' and set(moving)&present:
                issue(oid,'Fixture is already installed; duplicate installation is not a pose change');valid=False
            if action=='fixture_remove' and not set(moving)<=present:
                issue(oid,'Cannot remove a fixture that is not present');valid=False
            for i in set(moving)&known:poses[i]=list(path[-1]) if valid else None
            seen.update(set(moving)&known)
            if action=='fixture_install':present.update(set(moving)&known)
            else:present.difference_update(moving)
        else:
            requested=set(op.get('fixture_ids',[]))
            unavailable=sorted(i for i in requested if i not in present or poses.get(i) is None)
            if unavailable:
                issue(oid,'Requested holding fixture is absent or has unknown pose',fixtures=unavailable);valid=False
        steps.append(dict(operation=oid,action=action,instances=moving,before=before,
                          after={i:poses.get(i) for i in sorted(poses)},path_valid=valid,
                          active_before=active_before,active_after=sorted(present),parked=sorted(set(poses)-present)))
    return dict(**finding(not issues and not present and known<=seen,
                          'All temporary fixtures have continuous installation/removal histories' if not issues and not present and known<=seen else 'Temporary fixture lifecycle is incomplete'),
                steps=steps,missing_evidence=issues,not_removed=sorted(present),never_installed=sorted(known-seen),
                scope='Identity and pose bookkeeping only; measured collision, boundary attachment and holding remain independent')


def audit(plan,design_shapes,fixture_shapes,design_sequence,environment_shapes=None):
    from assembly import check_motion,shifted
    environment_shapes=environment_shapes or {}
    if set(environment_shapes)&(set(design_shapes)|set(fixture_shapes)):
        return finding(False,'External environment identities collide with submitted occurrences')
    if set(design_shapes)&set(fixture_shapes):
        return finding(False,'Fixture and design occurrence IDs must be disjoint')
    lifecycle=trace(plan,fixture_shapes,design_sequence)
    fs={s['operation']:s for s in lifecycle['steps']}
    ds={s['operation']:s for s in design_sequence['steps']}
    shapes=dict(design_shapes,**fixture_shapes,**environment_shapes);checks=[]
    environment_poses={i:[0,0,0] for i in environment_shapes}
    for op in plan.get('operations',[]):
        oid=op.get('id')
        if oid not in ds:continue
        f=fs[oid];d=ds[oid];action=op.get('action');ids=op.get('instances',[])
        path=op.get('translation_path',[])
        if action in ['fixture_install','fixture_remove']:
            before=dict(d['before'],**f['before'],**environment_poses)
            rows=check_motion(shapes,ids,before,path,f['path_valid'])
            # New tooling must arrive from, and removed tooling must reach,
            # exterior staging space with a whole-BRep support-slab certificate.
            if f['path_valid'] and any(i not in ids for i in before):
                point=path[0] if action=='fixture_install' else path[-1]
                # A staging body may rest on the bench. Exterior means outside
                # the other submitted bodies/tooling, not floating clear of its
                # actual support. The full motion still checks bench collisions.
                obstacles=[shifted(shapes[i],v) for i,v in before.items() if i not in ids and i not in environment_shapes and v is not None]
                for i in ids:
                    from translation_contacts import exterior_stage
                    outside=not obstacles or exterior_stage(shapes[i],point,obstacles)
                    if not outside:rows.append(dict(fixture=i,**finding(False,'Fixture exterior staging is not certified by the whole-geometry support-slab adapter')))
        elif action in ['place','fasten','insert_install','remove']:
            rows=check_motion(shapes,ids,dict(f['before'],**environment_poses),path,d.get('path_valid') is True)
        else:
            rows=[finding(False,'Unsupported operation prevents fixture clearance certification')] if f['before'] else []
        checks.append(dict(operation=oid,**finding(all(r['status']=='PASS' for r in rows),'Measured fixture/workpiece motion clearance',any(r['finding_code']=='demonstrated_failure' for r in rows)),pair_checks=rows))
    return dict(**finding(lifecycle['status']=='PASS' and all(c['status']=='PASS' for c in checks),
                          'Temporary-tooling lifecycle and measured path clearance',any(c['finding_code']=='demonstrated_failure' for c in checks)),
                lifecycle=lifecycle,operations=checks,
                scope='Path and lifecycle only: measured rest or attachment, intermediate holding and moving-body retention remain separate obligations')
