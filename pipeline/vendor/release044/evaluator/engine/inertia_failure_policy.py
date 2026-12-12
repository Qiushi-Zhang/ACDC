"""User-authorized benchmark zero for a verified unrestrained motion mode.

No inertia value is inferred. A homogeneous recession direction independently
satisfies every measured support and gear equation at fixed output rate.
"""
import hashlib,json,math
import numpy as np
from scipy.optimize import linprog

POLICY='unrestrained-motion-inertia-v1'
COMPONENTS=('vx','vy','vz','wx_scaled','wy_scaled','wz_scaled')

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def certificate(matrix,motion,approved_float=()):
    if motion.get('status')!='COMPLETE' or motion.get('model') not in ('measured-network-ideal-planetary-v1','explicit-joint-ideal-planetary170'):return None
    if not math.isfinite(motion.get('residual',float('inf'))) or motion['residual']>1e-7:return None
    candidates=[r for r in motion.get('free_motion',[]) if not(r.get('component')=='vz' and r.get('body') in approved_float)]
    if not candidates:return None
    names=matrix['bodies'];n=6*len(names);scale=float(matrix['length_scale_mm'])
    if len(set(names))!=len(names) or not math.isfinite(scale) or scale<=0:raise ValueError('Invalid support matrix')
    def angular(name):
        row=np.zeros(n);row[6*names.index(name)+5]=1/scale;return row
    rows=[np.asarray(r,float) for r in matrix['equalities']]
    for g in motion['gears']:
        s,r,c=map(angular,[g['sun'],g['ring'],g['carrier']]);ns,nr,np_=map(g['teeth'].__getitem__,('sun','ring','planet'))
        if any(isinstance(v,bool) or not isinstance(v,int) or v<1 for v in (ns,nr,np_)):raise ValueError('Invalid measured teeth')
        rows.append(ns*(s-c)+nr*(r-c))
        rows.extend(np_*(angular(p)-c)+ns*(s-c) for p in g['planets'])
    rows.append(angular(motion['output']))
    A=np.asarray(rows).reshape(-1,n);U=np.asarray(matrix['unilateral_rows'],float).reshape(-1,n)
    if not np.isfinite(A).all() or not np.isfinite(U).all():raise ValueError('Nonfinite measured equations')
    for row in candidates:
        if row.get('body') not in names or row.get('component') not in COMPONENTS:continue
        interval=row.get('range')
        if not isinstance(interval,list) or len(interval)!=2:continue
        i=6*names.index(row['body'])+COMPONENTS.index(row['component'])
        for sign,end in ((-1,interval[0]),(1,interval[1])):
            if end is not None:continue
            c=np.zeros(n);c[i]=sign
            AA=np.vstack([A,c]);b=np.zeros(len(AA));b[-1]=1
            if matrix.get('planar_patches'):
                from contact_linear_program import solve as contact_solve
                result=contact_solve(np.zeros(n),AA,b,U,matrix['planar_patches'])
            else:
                result=linprog(np.zeros(n),A_eq=AA,b_eq=b,A_ub=U if len(U) else None,
                    b_ub=np.zeros(len(U)) if len(U) else None,bounds=[(None,None)]*n,method='highs',
                    options={'primal_feasibility_tolerance':1e-9,'dual_feasibility_tolerance':1e-9})
            if result.status==2:continue
            if result.status!=0:raise ArithmeticError('Motion witness solver failed: '+result.message)
            v=result.x;er=float(np.max(abs(AA@v-b)));ur=float(max(0.,np.max(U@v))) if len(U) else 0.
            if matrix.get('planar_patches'):
                from planar_patch_oracle import extremum
                ur=max(ur,max(extremum(p,v)[0] for p in matrix['planar_patches']))
            if not np.isfinite(v).all() or max(er,ur)>1e-7:raise ArithmeticError('Motion witness residual failed')
            return dict(policy=POLICY,verdict='NO',points=0.,J_output_kg_m2=None,
                reason='Verified unrestrained motion prevents an operating-inertia benchmark value',
                selected_component=row,sign=sign,body_order=names,length_scale_mm=scale,
                direction=v.tolist(),equality_residual=er,unilateral_violation=ur,
                output_rate_change=float(angular(motion['output'])@v),
                measured_support_sha256=digest(matrix),measured_motion_sha256=digest(motion),
                approved_finite_capture_axial_float=sorted(approved_float),
                constraint_model=matrix.get('model','geometry-derived'),interpretation='First-order recession witness under the recorded constraint model; no invented inertia, restraint or finite trajectory')
    return None

def failure(matrix,motion,mass,approved_float=()):
    from outcomes import answer
    proof=certificate(matrix,motion,approved_float)
    if proof is None:return None
    return answer('NO','metrics',dict(mass_g=mass['mass_g'],mass_points=mass['points'],
        J_output_kg_m2=None,gears_J_output_kg_m2=None,inertia_points=0.,
        inertia_scoring_policy=POLICY,unrestrained_motion_certificate=proof))
