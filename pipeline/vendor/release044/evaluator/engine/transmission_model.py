"""Coupled nominal planetary kinematics on the measured rigid-body network.

The caller supplies the explicit ideal joint matrix in170 (or the historical
measured support matrix) and independently measured tooth counts. No designer
speed or ratio claim substitutes for these equations. This is a kinematic model, never a stress solver.
"""
import math
import numpy as np


def solve(matrix, stages, output, motor, tolerance=1e-7, ratio_only=False):
    names=matrix['bodies']; size=6*len(names); scale=float(matrix['length_scale_mm'])
    if len(set(names))!=len(names) or scale<=0:raise ValueError('Invalid measured network')
    index={n:6*i for i,n in enumerate(names)}
    def angular(n):
        row=np.zeros(size);row[index[n]+5]=1/scale;return row
    eq=[np.asarray(r,float) for r in matrix['equalities']]
    ub=[np.asarray(r,float) for r in matrix['unilateral_rows']]
    gears=[]
    for stage in stages:
        s,r,c=map(angular,[stage['sun'],stage['ring'],stage['carrier']])
        ns,nr,np_=stage['teeth']['sun'],stage['teeth']['ring'],stage['teeth']['planet']
        if any(isinstance(v,bool) or not isinstance(v,int) or v<1 for v in (ns,nr,np_)):
            raise ValueError('Positive independently measured tooth counts required')
        rows=[ns*(s-c)+nr*(r-c)]
        rows.extend(np_*(angular(p)-c)+ns*(s-c) for p in stage['planets'])
        eq.extend(rows)
        gears.append(dict(stage=stage['stage'],sun=stage['sun'],ring=stage['ring'],
                          carrier=stage['carrier'],planets=stage['planets'],teeth=stage['teeth']))
    eq.append(angular(output)); rhs=np.zeros(len(eq));rhs[-1]=1.
    A=np.asarray(eq).reshape((-1,size)); U=np.asarray(ub).reshape((-1,size))
    if not np.isfinite(A).all() or not np.isfinite(U).all():raise ValueError('Nonfinite constraints')
    patches=matrix.get('planar_patches',[]);contact_audits=[]
    def optimize(objective):
        # All measured networks use the same residual-checked solver and
        # bounded dual-simplex fallback, including those without curved patches.
        from contact_linear_program import solve as contact_solve
        result=contact_solve(objective,A,rhs,U,patches,tolerance=tolerance)
        contact_audits.append(dict(status=int(result.status),rounds=result.contact_rounds,
            complete_patch_violation=getattr(result,'contact_maximum',None),
            unbounded_ray_verified=hasattr(result,'contact_recession')))
        return result
    base=optimize(np.zeros(size))
    evidence=dict(model='explicit-joint-ideal-planetary170' if matrix.get('model')=='explicit-operating-joints-170-v1' else 'measured-network-ideal-planetary-v1',gears=gears,
                  output=output,motor=motor,normalization='output +1 rad/s about world Z')
    if base.status==2:
        return dict(evidence,status='PHYSICAL_NO',reason='No forward output motion satisfies the bound joint and gear constraints')
    if base.status!=0:raise ArithmeticError('Kinematic feasibility solver failed: '+base.message)
    def checked(x):
        er=float(np.max(np.abs(A@x-rhs))); ur=float(max([0.]+list(U@x)))
        if max(er,ur)>tolerance:raise ArithmeticError('Kinematic residual verification failed')
        return max(er,ur)
    residual=checked(base.x)
    # Optimize each motion component. A single least-squares solution would hide
    # differential/free motion and produce an arbitrary inertia or speed ratio.
    intervals={};freedoms=[]
    for i in ([index[motor]+5] if ratio_only else range(size)):
        objective=np.zeros(size);objective[i]=1
        lo=optimize(objective); hi=optimize(-objective)
        for result in (lo,hi):
            if result.status not in (0,3):raise ArithmeticError('Kinematic range solver failed: '+result.message)
            if result.status==0:residual=max(residual,checked(result.x))
        lower=float(lo.fun) if lo.status==0 else None
        upper=float(-hi.fun) if hi.status==0 else None
        intervals[i]=[lower,upper]
        if lower is None or upper is None or upper-lower>tolerance:
            item=dict(body=names[i//6],component=['vx','vy','vz','wx_scaled','wy_scaled','wz_scaled'][i%6],range=[lower,upper])
            if patches:
                item['range_witnesses']={key:dict(kind='recession',direction=result.contact_recession) if result.status==3 else dict(kind='endpoint',state=result.x.tolist()) for key,result in [('lower',lo),('upper',hi)]}
            freedoms.append(item)
    motor_range=intervals[index[motor]+5]
    motor_range=[v/scale if v is not None else None for v in motor_range]
    twists={n:dict(velocity_com_mm_s=base.x[i:i+3].tolist(),omega_rad_s=(base.x[i+3:i+6]/scale).tolist()) for n,i in index.items()}
    ratio_ok=all(v is not None and abs(v-16)<=tolerance for v in motor_range)
    if patches:evidence['complete_planar_contact_audits']=contact_audits
    return dict(evidence,status='COMPLETE',unique=None if ratio_only else not freedoms,free_motion=freedoms,
                unique_input_ratio=all(v is not None for v in motor_range) and motor_range[1]-motor_range[0]<=tolerance,
                unique_angular_rates=None if ratio_only else not any(r['component'].startswith('w') for r in freedoms),
                input_output_ratio_interval=motor_range,exact_16_to_1=ratio_ok,
                instantaneous_body_twists=twists,residual=residual,
                limitation='Nominal infinitesimal ideal gear equations; no strength or full-cycle tooth-contact simulation')


def phase_average_inertia(mass_g, inertia_com_zz_g_mm2, com_xy, local_axis_xy,
                          output_axis_xy, spin_rate, orbit_rate):
    """Published analytic phase average; all rates independently verified upstream."""
    vals=[mass_g,inertia_com_zz_g_mm2,*com_xy,*local_axis_xy,*output_axis_xy,spin_rate,orbit_rate]
    if not all(math.isfinite(v) for v in vals) or min(mass_g,inertia_com_zz_g_mm2)<0:
        raise ValueError('Finite nonnegative mass and inertia required')
    a=np.asarray(local_axis_xy)-np.asarray(output_axis_xy)
    b=np.asarray(com_xy)-np.asarray(local_axis_xy)
    s,o=spin_rate,orbit_rate
    value=inertia_com_zz_g_mm2*s*s+mass_g*(o*o*float(a@a)+s*s*float(b@b))
    if abs(s-o)<1e-10:value+=2*mass_g*o*s*float(a@b)
    if value < -1e-7:raise ArithmeticError('Negative kinetic energy')
    return max(0.,value)/1e9
