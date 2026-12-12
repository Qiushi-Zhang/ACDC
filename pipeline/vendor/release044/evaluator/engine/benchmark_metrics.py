"""Nominal aluminum CAD mass and analytic phase-averaged output inertia.

The user-authorized mass convention is isolated from physical FEM materials and
supplier validation. Verified motion remains necessary for operating inertia.
"""
import math
import numpy as np
from outcomes import answer,unavailable

def measured_gear_occurrences(stages):
    """Identify physical gear occurrences from certified stage measurements.

    Manifest roles describe manufacturing/procurement, and need not duplicate
    transmission roles. A compound sun/carrier or shared ring counts once.
    """
    return {row['instance_id'] for stage in stages for row in stage['measurements']
            if row['role'] in ('sun','planet','ring')}

def evaluate_combined(ctx,args,mass_result):
    from support_network import MotionNumericalGap,Network
    from transmission_model import phase_average_inertia
    from cad_predicates import face,interval,cylinder
    from nominal_mass_metric import MODEL, LIMITATIONS
    docs=ctx['documents'];jobs=ctx['job_results'];man=docs['design_manifest.json']
    explicit='operating_kinematics.json' in docs
    required=['inventory','transmission','operating_kinematics'] if explicit else ['inventory','bearing_support','transmission']
    missing=[k for k in required if jobs.get(k,{}).get('status')!='DECIDED']
    if missing:return unavailable('PIPELINE_GAP','metrics',dict(reason='Independent prerequisite certificate unavailable',missing=missing,dependency_requirements=required))
    if mass_result['status']!='DECIDED':
        return unavailable('PIPELINE_GAP','metrics',dict(reason='Nominal mass inventory unavailable',mass_result=mass_result))
    inventory={p['instance_id']:p for p in jobs['inventory']['evidence']['parts']}
    motion=jobs['transmission']['evidence'].get('motion',{})
    if motion.get('status')!='COMPLETE' or not motion.get('unique_angular_rates'):
        from inertia_failure_policy import failure
        failed=failure(jobs['operating_kinematics']['evidence']['matrix'] if explicit else jobs['bearing_support']['evidence'].get('matrix',{}),motion,mass_result)
        if failed:return failed
        return unavailable('PIPELINE_GAP','metrics',dict(reason='No unique output-normalized motion; inertia undefined',motion=motion,dependency_requirements=['transmission']))
    support=jobs.get('bearing_support',{}).get('evidence',{})
    matrix=jobs['operating_kinematics']['evidence']['matrix'] if explicit else support['matrix']
    net=Network({n:p['center_mm'] for n,p in inventory.items()})
    if net.names!=matrix['bodies'] or abs(net.scale-matrix['length_scale_mm'])>1e-8:raise ArithmeticError('Support matrix ordering/scale mismatch')
    net.eq=[np.asarray(r,float) for r in matrix['equalities']];net.ub=[np.asarray(r,float) for r in matrix['unilateral_rows']]
    net.planar_patches=matrix.get('planar_patches',[])
    null=net.null();twists=motion['instantaneous_body_twists'];primaries={};ground=docs['operating_kinematics.json']['root_body'] if explicit else docs['rotational_support.json']['grounded'][0]
    for stage in jobs['transmission']['evidence']['measured_stages']:
        s=stage['declared']
        for n in [s['sun'],s['ring'],s['carrier']]:primaries[n]=dict(axis_xy_mm=[0.,0.],orbit_rate=0.)
        for row in stage['measurements']:
            if row['role']=='planet':primaries[row['instance_id']]=dict(axis_xy_mm=row['axis_xy_mm'],orbit_rate=twists[s['carrier']]['omega_rad_s'][2])
    primary_names=set(primaries)
    meta={r['instance_id']:r for r in man['instances']};grounded=set(docs['rotational_support.json']['grounded'])
    floating={b[k]['instance'] for b in docs['rotational_support.json']['bearings'] for k in ('inner_ring','outer_ring') if b[k]['axial_mode']=='floating'}
    approved_float={q['a'] for q in support.get('ring_ownership',[]) if q['a'] in floating and q.get('verdict')=='YES' and q.get('finite_axial_capture',{}).get('verdict')=='YES'}
    if any(f['component']!='vz' or f['body'] not in approved_float for f in motion.get('free_motion',[])):
        from inertia_failure_policy import failure
        failed=failure(matrix,motion,mass_result,approved_float)
        if failed:return failed
        return unavailable('PIPELINE_GAP','metrics',dict(reason='Unresolved motion affects steady-rotation inertia',free_motion=motion.get('free_motion')))
    def rigid(n,owner):
        if n==owner:return True
        point=net.centers[n]
        for i,direction in enumerate(('tx','ty','tz','rx','ry','rz')):
            if n in approved_float and i==2:continue
            row=net.row(n,owner,np.eye(3)[i%3],point,i>=3)
            for sign in (-1,1):
                try:
                    if net.motion_in_null_space(row,sign,null):return False
                except MotionNumericalGap as exc:
                    raise MotionNumericalGap(f'{n} relative to {owner}, {direction} sign {sign}: {exc}') from exc
        return True
    verified={};ownership=[]
    # First test the designer's hypothesis, then independently enumerate measured
    # rigid owners. This interprets metadata, never changes submitted geometry.
    proposed={r['instance_id']:r.get('motion_owner') for r in docs['inertia_map.json']['records']}
    for n,p in meta.items():
        if 'SUPPLIED' in p['roles']:
            verified[n]=dict(excluded_motor=True);continue
        if rigid(n,ground):verified[n]=dict(owner=ground,axis_xy_mm=[0.,0.],spin_rate=0.,orbit_rate=0.);continue
        candidates=list(dict.fromkeys([proposed.get(n),n]+sorted(primary_names)))
        candidates=[a for a in candidates if a in primary_names and rigid(n,a)]
        models=[]
        for owner in candidates:
            model=dict(primaries[owner],owner=owner,spin_rate=twists[owner]['omega_rad_s'][2])
            omega=twists[n]['omega_rad_s']
            if abs(omega[0])+abs(omega[1])+abs(omega[2]-model['spin_rate'])>1e-7:continue
            models.append(model)
        if not models:return unavailable('PIPELINE_GAP','metrics',dict(reason='No measured rigid motion-owner certificate for occurrence',instance=n))
        verified[n]=models[0];ownership.append(dict(instance=n,owner=models[0]['owner'],method='five DOFs plus independently verified finite axial float' if n in approved_float else 'all-six relative DOFs constrained'))
    properties={r['instance']:r for r in mass_result['contributions'] if 'instance' in r}
    logical=[(r['logical_insert'],r['mass_g'],r['purchase_unit'])
             for r in mass_result['contributions'] if 'logical_insert' in r]
    rows=[];total_mass=131.;total_j=0.;gear_j=0.
    gear_occurrences=measured_gear_occurrences(jobs['transmission']['evidence']['measured_stages'])
    for n,p in meta.items():
        if 'SUPPLIED' in p['roles']:continue
        g=inventory[n];m=properties[n]['mass_g'];rho=m/g['volume_mm3'];v=verified[n]
        j=phase_average_inertia(m,g['inertia_com_mm5'][2][2]*rho,g['center_mm'][:2],v['axis_xy_mm'],[0,0],v['spin_rate'],v['orbit_rate'])
        rows.append(dict(instance=n,mass_g=m,J_output_kg_m2=j,motion=v,polar_inertia_com_g_mm2=g['inertia_com_mm5'][2][2]*rho))
        total_mass+=m;total_j+=j
        if n in gear_occurrences:gear_j+=j
    inserts={r['id']:r for r in docs['structural_interfaces.json']['nominal_inserts']}
    for identity,m,unit_id in logical:
        r=inserts[identity];owner,f=face(ctx['shapes'],r['face']);a=np.asarray(r['insertion_axis'],float);a/=np.linalg.norm(a)
        lo,hi=interval(f,a.tolist());c=cylinder(f);origin=np.asarray(c['center_mm']);length=r['insert_length_mm'];radius=float(r['thread'][1:])/2
        center=origin+a*(lo+r['installed_offset_mm']+length/2-float(origin@a))
        iz=m*((3*radius**2+length**2)/12*(1-a[2]**2)+radius**2/2*a[2]**2)
        v=verified[owner]
        if v.get('excluded_motor'):spin=orbit=0.;axis=[0.,0.]
        else:spin=v['spin_rate'];orbit=v['orbit_rate'];axis=v['axis_xy_mm']
        j=phase_average_inertia(m,iz,center[:2],axis,[0,0],spin,orbit)
        rows.append(dict(logical_insert=identity,purchase_unit=unit_id,owner=owner,mass_g=m,J_output_kg_m2=j,center_mm=center.tolist()))
        total_mass+=m;total_j+=j
    clamp=lambda x:max(0.,min(1.,x))
    return answer('YES','metrics',dict(mass_g=total_mass,J_output_kg_m2=total_j,gears_J_output_kg_m2=gear_j,
       mass_points=4*clamp((281-total_mass)/150),inertia_points=10/(1+total_j/.0001),occurrences=rows,
       ownership_certificates=ownership,motor_mass_g=131.,motor_inertia_excluded=True,
       motion_model=matrix.get('model','geometry-derived'),motion_provenance=matrix.get('provenance','MEASURED_SUPPORT_NETWORK'),
       physical_contact_result=jobs.get('bearing_support'),
       mass_model=MODEL,mass_is_nominal_estimate=True,inertia_is_nominal_estimate=True,
       supplier_mass_evidence_required=False,
       limitations=LIMITATIONS+['Steady rotational energy excludes transient axial drift only for independently verified finite-capture floating bearing rings.']))

def evaluate(ctx,args):
    from nominal_mass_metric import evaluate as mass_metric
    from support_network import MotionNumericalGap
    mass=mass_metric(ctx)
    try:
        original=evaluate_combined(ctx,args,mass)
    except MotionNumericalGap as exc:
        original=unavailable('PIPELINE_GAP','metrics',dict(
            reason=str(exc),reason_code='MOTION_NUMERICAL_GAP'))
    if 'operating_kinematics.json' in ctx['documents'] and original.get('category')=='ENGINEERING':
        realization=ctx['job_results'].get('joint_realization',{})
        declared=original
        if realization.get('status')!='DECIDED':
            original=unavailable('PIPELINE_GAP','metrics',dict(
                reason='Declared inertia calculated, but required joint realization remains unresolved',
                declared_metric=declared,joint_realization=realization,dependency_requirements=['joint_realization']))
        elif realization.get('verdict')=='NO':
            original=answer('NO','metrics',dict(mass_g=mass['mass_g'],mass_points=mass['points'],
                J_output_kg_m2=None,gears_J_output_kg_m2=None,inertia_points=0.,
                inertia_scoring_policy='unrealized-operating-joint-inertia170',physical_inertia=None,
                reason='Verified required joint realization failed; no physical operating inertia certified',
                declared_metric=declared,joint_realization=realization))
    complete=original.get('category')=='ENGINEERING'
    motion=ctx['job_results'].get('transmission',{}).get('evidence',{}).get('motion',{})
    diagnostics=dict(motion_status=motion.get('status'),unique_angular_rates=motion.get('unique_angular_rates'),
                     input_output_ratio_interval=motion.get('input_output_ratio_interval'),
                     unconstrained_components=motion.get('free_motion',[]))
    inertia=dict(status='DECIDED' if complete else 'UNRESOLVED',verdict=original.get('verdict') if complete else None,points=original['evidence'].get('inertia_points') if complete else None,
                 evidence=original['evidence'],motion_diagnostics=diagnostics)
    evidence=dict(mass_result=mass,inertia_result=inertia)
    if complete:
        if mass['status']!='DECIDED' or abs(mass['mass_g']-original['evidence']['mass_g'])>1e-8:raise ArithmeticError('Independent mass producer differs from established complete metric')
        return answer(original['verdict'],'metrics',dict(original['evidence'],**evidence))
    return unavailable('PIPELINE_GAP','metrics',evidence)
