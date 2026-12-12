"""Conjoin measured gravity-handling and bounded direct-pair press obligations.

No declaration supplies a support or grip. Initial pickup and final release are
measured independently of continuous loaded handling. Single temporary tools may
use the gravity route. Direct press pairs require their separate measured
actuation, reactions and release; other driven operations cannot inherit it.
"""
from common import finding


def audit(plan,sequence,parts,metadata,environment,environment_record,fixtures,
          fixture_lifecycle,rigid,connections,handling_grasps,motion_retention,press_installation,fixture_materials=None,
          press_actuation=None,press_reactions=None,press_release=None):
    from assembly import shifted
    from assembly_environment import stationary_state
    from assembly_rigid_groups import select,aggregate
    steps={s['operation']:s for s in sequence.get('steps',[])}
    grasps={s['operation']:s for s in handling_grasps}
    retention={s['operation']:s for s in motion_retention}
    press_ops={r['operation'] for r in press_installation.get('operations',[])}
    checks={'environment':environment_record,'fixture_lifecycle':fixture_lifecycle}
    fixture_materials=fixture_materials or {}
    if set(fixtures)-set(fixture_materials):
        checks['fixture_materials']=finding(False,'Temporary fixture nominal material is missing',bodies=sorted(set(fixtures)-set(fixture_materials)))
    fixture_steps={s['operation']:s for s in fixture_lifecycle.get('lifecycle',{}).get('steps',[])}
    materials={i:r.get('material') for i,r in metadata.items()}
    materials.update(fixture_materials);all_parts=dict(parts,**fixtures)
    def support(poses,completed,moving_ids,held,retained):
        if environment_record.get('status')!='PASS' or not environment:
            return finding(False,'Measured external bench and gravity frame required at pickup/release')
        if any(i not in all_parts or offset is None for i,offset in poses.items()):
            return finding(False,'Actual pickup/release occurrence poses are unknown')
        current={i:shifted(all_parts[i],offset) for i,offset in poses.items()}
        selected=select(rigid,connections,completed,poses)
        if len(moving_ids)>1:
            from assembly_sequence import same
            if (held not in moving_ids or retained.get('status')!='PASS' or retained.get('member_ids')!=sorted(moving_ids)
                or retained.get('held_instance')!=held or not set(moving_ids)<=set(poses)
                or any(not same(poses[held],poses[i]) for i in moving_ids)):
                return finding(False,'Exact retained-unit membership and common measured pose required for multibody rest')
            # This certificate comes from the evaluator's pre-motion retention
            # stage, never from assembly-plan declarations. Fixed common geometry
            # may be aggregated for gravity rest only. Purchased bearing rings
            # retain their operating relative-spin DOF; no operational weld is made.
            merge=set(moving_ids)
            changed=True
            while changed:
                prior=set(merge)
                for group in selected['groups']:
                    if merge.intersection(group):merge.update(group)
                changed=prior!=merge
            selected=dict(selected,groups=[g for g in selected['groups'] if not merge.intersection(g)]+[sorted(merge)],
                retained_unit_rest={'member_ids':sorted(moving_ids),'held_instance':held,
                    'scope':'Nominal invariant geometry and total mass for this stationary gravity check only; no operating rigid coupling'})
        grouped,masses,inventory=aggregate(selected,current,materials)
        result=stationary_state(dict(environment,**grouped),set(environment),
            environment_record['gravity_direction'],True,masses)
        result.update(rest_group_inventory=inventory,rest_group_evidence=selected)
        return result
    operations=[]
    for op in plan.get('operations',[]):
        oid=op['id'];step=steps.get(oid,{});ids=op.get('instances',[])
        tooling=op.get('action') in ['fixture_install','fixture_remove'];fs=fixture_steps.get(oid,{})
        valid_path=fs.get('path_valid') if tooling else step.get('path_valid')
        context=dict(operation=oid,instances=ids)
        if len(ids)==1:context['instance_id']=ids[0]
        if op.get('action') not in ['place','fixture_install','fixture_remove']:
            result=finding(False,'This holding route covers gravity placement and single-tool handling; design removals and driven operations need their own holding model')
        elif tooling and (len(ids)!=1 or not set(ids)<=set(fixtures)):
            result=finding(False,'Temporary-tool handling requires one known fixture solid; multibody tools need independent retention')
        elif not ids or len(set(ids))!=len(ids) or not set(ids)<=set(all_parts) or valid_path is not True:
            result=finding(False,'Unique known moved bodies and validated continuous pose history are required')
        elif oid in press_ops:
            # This narrow conjunction checks a directly bench-supported pair.
            # Additional stacks/tools require their own driven holding model.
            from press_holding import audit as press_holding
            path=op['translation_path'];initial=dict(step['before']);initial.update({i:path[0] for i in ids})
            target=op.get('grasped_instance',ids[0] if len(ids)==1 else None)
            moved=retention.get(oid,finding(False,'Measured moving-body retention result is absent'))
            pickup=support(initial,step.get('completed_joints_before',[]),ids,target,moved)
            result=press_holding(op,step,fs,environment_record,pickup,moved,
                press_installation,press_actuation,press_reactions,press_release)
        elif any({'FASTENER','INSERT'} & set(metadata.get(i,{}).get('roles',[])) for i in ids):
            result=finding(False,'Gravity handling cannot substitute for installation-force or torque holding')
        else:
            target=op.get('grasped_instance',ids[0] if len(ids)==1 else None);path=op['translation_path']
            initial=dict(step['before'],**fs.get('before',{}));initial.update({i:path[0] for i in ids})
            final=dict(step['after'],**fs.get('after',{}));final.update({i:path[-1] for i in ids})
            moved=retention.get(oid,finding(False,'Measured moving-body retention result is absent'))
            obligations={
                'pickup_support':support(initial,step.get('completed_joints_before',[]),ids,target,moved),
                'handling_grasp':grasps.get(oid,finding(False,'Measured handling-grasp result is absent')),
                'moving_retention':moved,
                'release_support':support(final,step.get('completed_joints',[]),ids,target,moved)}
            if obligations['handling_grasp'].get('status')=='PASS' and obligations['handling_grasp'].get('handling_grasp_certified') is not True:
                obligations['handling_grasp']=dict(obligations['handling_grasp'],status='FAIL',finding_code='missing_evidence')
            result=dict(**finding(all(r.get('status')=='PASS' for r in obligations.values()),
                'Measured pickup support, continuous bounded grasp, internal retention and release support',
                any(r.get('finding_code')=='demonstrated_failure' for r in obligations.values())),checks=obligations)
        operations.append(dict(context,**result))
    if not operations:checks['coverage']=finding(False,'No measured assembly holding operations are available')
    if sequence.get('status')!='PASS':checks['sequence']=sequence
    passed=bool(operations) and all(r.get('status')=='PASS' for r in [*checks.values(),*operations])
    return dict(**finding(passed,'All supported nominal gravity-handling obligations are independently measured' if passed else 'Assembly holding is not established for every operation',
                          any(r.get('finding_code')=='demonstrated_failure' for r in [*checks.values(),*operations])),
        method='measured-placement-and-direct-press-holding-v2-draft',checks=checks,operations=operations,
        full_supported_holding_certified=passed,
        scope='Prospective gravity placement/tool handling and directly bench-supported centered axial press pairs, measured rest and bounded ideal gripper. Other driven loads, fixtures in the press state, stacks, fixture strength and removed-design-body handling require separate coverage.')
