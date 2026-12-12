"""Bounded material-displacement proposals for contact initialization only.

Minimize the squared nodal displacement increment subject to original linearized
bilateral equations and strictly interior *proposal* gaps. Reference coordinates,
contact equations, material laws and final acceptance tolerances never change.
The small positive gap is a numerical initialization target, not a gap offset,
preload, contact law or equilibrium constraint. A proposal still needs the exact
nonlinear geometry, complete-volume, force and other existing acceptance gates.
"""
import time
import numpy as np
from scipy import sparse
from scipy.linalg import eigh
from scipy.optimize import minimize


def propose(state,bilateral,contacts,prescribed,*,deadline,clearance_mm=1e-11,
            gap_tolerance_mm=1e-9,max_increment_mm=1e-8,max_rows=2048,max_iterations=1000):
    u=np.asarray(state,float)
    if u.ndim!=1 or not len(u) or not np.isfinite(u).all():raise ValueError('Complete finite current material state required')
    if not 0<clearance_mm<gap_tolerance_mm or not np.isfinite([clearance_mm,gap_tolerance_mm,max_increment_mm]).all() or max_increment_mm<=0:
        raise ValueError('Explicit interior initialization target below unchanged gap tolerance required')
    def check():
        if time.monotonic()>=deadline:raise TimeoutError('Material feasibility proposal deadline')
    check()
    if any(not isinstance(k,(int,np.integer)) or k<0 or k>=len(u) or not np.isfinite(v) for k,v in prescribed.items()):raise ValueError('Original finite prescribed coordinates required')
    fixed=np.array(sorted(prescribed),int);free=np.setdiff1d(np.arange(len(u)),fixed)
    if fixed.size and not np.array_equal(u[fixed],np.array([prescribed[k] for k in fixed])):
        raise ValueError('Proposal may not silently change original prescribed coordinates')
    groups=[list(bilateral),list(contacts)];count=sum(len(r['values_mm']) for rows in groups for r in rows)
    if count>max_rows or max_rows<1 or max_iterations<1:raise ValueError('Bounded full row inventory required')
    matrices=[];gaps=[];identities=[]
    for group in groups:
        rr=[];cc=[];vv=[];g=[];ids=[];cursor=0
        for index,r in enumerate(group):
            c=np.asarray(r['columns']);J=np.asarray(r['jacobian'],float);z=np.asarray(r['values_mm'],float)
            if c.ndim!=1 or c.dtype.kind not in 'iu' or len(set(c))!=len(c) or np.any(c<0) or np.any(c>=len(u)) or z.ndim!=1 or J.shape!=(len(z),len(c)) or not np.isfinite(np.r_[z,J.ravel()]).all():raise ValueError('Exact finite original row packet required')
            if group is groups[1] and len(z)!=1:raise ValueError('One original inequality per contact identity required')
            rr.extend(np.repeat(np.arange(cursor,cursor+len(z)),len(c)));cc.extend(np.tile(c,len(z)));vv.extend(J.ravel());g.extend(z);ids.append(r.get('id',index));cursor+=len(z)
        if len(set(ids))!=len(ids):raise ValueError('Duplicate original row identity')
        matrices.append(sparse.coo_matrix((vv,(rr,cc)),shape=(cursor,len(u))).tocsr()[:,free]);gaps.append(np.array(g));identities.append(ids)
    B,J=matrices;bg,cg=gaps
    # Scale increments by the explicit proposal target, not the physical model.
    rhs=-bg/clearance_mm;lower=1-cg/clearance_mm
    norms=np.sqrt(np.asarray(B.multiply(B).sum(axis=1)).ravel());safe=np.where(norms>0,norms,1.);Bn=B.multiply((1/safe)[:,None]).tocsr();br=rhs/safe
    check();gram=(Bn@Bn.T).toarray()
    if len(br):
        vals,V=eigh(gram);threshold=np.finfo(float).eps*max(1,len(br))*max(1.,float(vals[-1]))*16;keep=vals>threshold
        inverse=(V[:,keep]/vals[keep])@V[:,keep].T
        first=np.asarray(Bn.T@(inverse@br)).ravel()
        if np.linalg.norm(Bn@first-br)>1e-8*max(1.,np.linalg.norm(br)):raise ValueError('Original bilateral equations inconsistent; no support added')
    else:inverse=np.empty((0,0));first=np.zeros(len(free));keep=np.array([],bool)
    cross=(Bn@J.T).toarray();G=(J@J.T).toarray()-cross.T@inverse@cross
    lower=lower-J@first
    # Dual multipliers solve a geometric closest-point problem. They are NOT
    # normal reaction forces and are never supplied to the physical solver.
    if len(lower):
        def objective(lam):
            check();g=G@lam-lower;return float(lam@(G@lam)/2-lower@lam),g
        opt=minimize(objective,np.zeros(len(lower)),jac=True,method='L-BFGS-B',bounds=[(0,None)]*len(lower),options=dict(gtol=1e-11,ftol=1e-15,maxiter=max_iterations,maxls=40))
        lam=opt.x;projected=np.asarray(J.T@lam).ravel()-np.asarray(Bn.T@(inverse@(cross@lam))).ravel();change=first+projected
        slack=J@change-(1-cg/clearance_mm);res=float(np.max(np.abs(np.minimum(lam,slack))))
        if not np.isfinite(change).all() or min(slack)<-1e-7 or res>1e-7*max(1.,np.max(lam)):
            raise ValueError('Supplied geometry proposal QP failed original inequality/KKT checks')
        info=dict(optimizer_success=bool(opt.success),optimizer_status=int(opt.status),iterations=int(opt.nit),scaled_complementarity_residual=res,minimum_scaled_inequality_slack=float(min(slack)))
    else:change=first;info=dict(iterations=0)
    equality=np.linalg.norm(B@change-rhs)
    if equality>1e-7*max(1.,np.linalg.norm(rhs)):raise ValueError('Original full bilateral proposal residual failed')
    delta=np.zeros_like(u);delta[free]=clearance_mm*change
    if np.max(abs(delta))>max_increment_mm:raise ValueError('Material initialization increment cap exceeded')
    candidate=u+delta
    if not np.array_equal(candidate[fixed],u[fixed]):raise ArithmeticError('Prescribed material state changed')
    check();return dict(candidate=candidate,increment=delta,proposal_clearance_mm=clearance_mm,original_gap_tolerance_mm=gap_tolerance_mm,
        max_increment_mm=float(np.max(abs(delta))),linearized_bilateral_residual_mm=float(clearance_mm*equality),row_identities=identities,
        bilateral_rows=len(bg),contact_rows=len(cg),numerical_bilateral_rank=int(keep.sum()),qp=info,
        reference_coordinates_changed=False,physical_gap_offset_added=False,physical_constraints_added=0,
        original_nonlinear_constraints_verified=False,whole_volume_nonpenetration=False,material_equilibrium=False,physical_strength=None)
