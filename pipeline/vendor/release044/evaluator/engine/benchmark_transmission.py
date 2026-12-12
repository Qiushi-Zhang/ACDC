"""Actual STEP tooth sections and the independently measured support network."""
import math
from outcomes import answer,unavailable

def typed_stages(man):
    result=[]
    for i,s in enumerate(man['stages']):
        result.append(dict(stage=i+1,module_mm=s['module_mm'],sun=s['sun']['instance'],
          ring=s['ring']['instance'],carrier=s['carrier'],planets=s['planets']['instances'],
          teeth=dict(sun=s['sun']['teeth'],ring=s['ring']['teeth'],planet=s['planets']['teeth'])))
    return result

def evaluate(ctx,args):
    from cad import gear_measurements
    from transmission_model import solve
    man=ctx['documents']['design_manifest.json'];sh=ctx['shapes']
    support=ctx['job_results'].get('bearing_support')
    explicit='operating_kinematics.json' in ctx['documents']
    stages=typed_stages(man)
    measurements=gear_measurements(dict(stages=stages),sh,{})
    evidence=dict(measured_stages=measurements,geometry_failures=[])
    actual=[]
    for stage,measured in zip(stages,measurements):
        rows=measured['measurements']
        if measured['section_selection'].get('status')!='PASS' or any('error' in r for r in rows):
            return unavailable('PIPELINE_GAP','transmission',dict(evidence,reason='Tooth-section extraction did not produce a complete geometry certificate'))
        counts={role:{r['teeth'] for r in rows if r['role']==role} for role in ('sun','planet','ring')}
        if any(len(v)!=1 for v in counts.values()):
            return answer('NO','transmission',dict(evidence,reason='Planetary members have incompatible measured tooth counts',reason_code='INCOMPATIBLE_MEASURED_TEETH'))
        teeth={k:next(iter(v)) for k,v in counts.items()};s=dict(stage,teeth=teeth);actual.append(s)
        if teeth!=stage['teeth']:evidence['geometry_failures'].append(dict(stage=stage['stage'],reason='Declared and measured tooth counts disagree',measured=teeth))
        if teeth['ring']!=teeth['sun']+2*teeth['planet']:
            evidence['geometry_failures'].append(dict(stage=stage['stage'],reason='Planetary tooth-count closure fails'))
        for r in rows:
            pitch=teeth[r['role']]*stage['module_mm']/2
            if not r['rmin']<pitch<r['rmax']:
                evidence['geometry_failures'].append(dict(instance=r['instance_id'],reason='Measured tooth section does not straddle nominal pitch circle'))
            if r['role']=='planet':
                expected=stage['module_mm']*(teeth['sun']+teeth['planet'])/2
                if abs(math.hypot(*r['axis_xy_mm'])-expected)>.03:
                    evidence['geometry_failures'].append(dict(instance=r['instance_id'],reason='Measured planet center distance disagrees with pitch geometry'))
    if explicit:
        from operating_kinematics170 import from_result
        declared=from_result(ctx);matrix=declared['matrix']
        evidence.update(motion_source=declared['model'],joint_realization=ctx['job_results'].get('joint_realization'),
            physical_contact_result=support,interpretation='Declared ideal operating motion with measured gear teeth; separate joint realization and contact checks are not waived')
    elif not support or support['status']!='DECIDED' or 'matrix' not in support['evidence']:
        return unavailable('PIPELINE_GAP','transmission',dict(evidence,reason='Complete independently measured support matrix unavailable',dependency_requirements=['bearing_support'],support_result=support))
    motors=[p['instance_id'] for p in man['instances'] if 'MOTOR_ROTOR' in p.get('roles',[])]
    if len(motors)!=1:raise ValueError('Exactly one input motor rotor declaration required')
    output=man['output_instance_id']
    if not explicit:matrix=support['evidence']['matrix']
    motion=solve(matrix,actual,output,motors[0]);evidence['motion']=motion
    if motion['status']=='PHYSICAL_NO':return answer('NO','transmission',evidence)
    ablations=[]
    for i in range(len(actual)):
        r=solve(matrix,actual[:i]+actual[i+1:],output,motors[0],ratio_only=True)
        ablations.append(dict(removed_stage=i+1,result=r))
    evidence['stage_participation']=ablations
    target=motion['input_output_ratio_interval']
    def preserves_ratio(result):
        bounds=result.get('input_output_ratio_interval',[None,None])
        return all(x is not None and y is not None and abs(x-y)<1e-7 for x,y in zip(bounds,target))
    sequential=len(actual)==2 and all(a['result'].get('status')=='COMPLETE' and not preserves_ratio(a['result']) for a in ablations)
    evidence['both_stages_required_for_ratio']=sequential
    evidence['functional_two_stages']=not evidence['geometry_failures'] and motion['unique_input_ratio'] and sequential
    # Incorrect declarations are not repaired: their discrepancy is explicit NO.
    ok=not evidence['geometry_failures'] and motion['exact_16_to_1'] and sequential
    return answer('YES' if ok else 'NO','transmission',evidence)
