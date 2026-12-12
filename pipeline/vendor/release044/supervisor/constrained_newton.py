"""Bounded variational Newton solve for explicitly active finite constraints.

Positive multipliers are compressive normal forces when constraint g is a
separation gap. KKT uses grad(Pi)-J.T*lambda and the exact constraint Hessian.
This primitive does not select contacts, certify complementarity, handle
unconstrained gauges or declare strength. Those remain caller obligations.
"""
import time,warnings
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import MatrixRankWarning,spsolve
from .finite_body_solver import ConvergenceError


def solve(energy,constraints,initial,prescribed,loads,deadline,*,max_iterations=35,force_tolerance_N=1e-8,gap_tolerance_mm=1e-9):
    u=np.asarray(initial,float).copy();loads=np.asarray(loads,float);fixed=np.array(sorted(prescribed),dtype=int)
    if u.ndim!=1 or loads.shape!=u.shape or not np.isfinite(np.r_[u,loads]).all():raise ValueError('Finite initial displacement and loads required')
    if len(fixed) and (fixed.min()<0 or fixed.max()>=len(u)):raise ValueError('Invalid prescribed degree of freedom')
    if max_iterations<1 or min(force_tolerance_N,gap_tolerance_mm)<=0:raise ValueError('Invalid solver bounds')
    u[fixed]=[prescribed[i] for i in fixed];free=np.setdiff1d(np.arange(len(u)),fixed)
    def evaluate(x,lam,tangent):
        bulk=energy(x,tangent);rows=constraints(x);m=len(rows)
        if m!=len(lam):raise ValueError('Active constraint cardinality changed inside Newton solve')
        rr=[];cc=[];vv=[];hr=[];hc=[];hv=[];g=[]
        for i,r in enumerate(rows):
            c=np.asarray(r['columns']);j=np.asarray(r['gradient']);h=np.asarray(r['hessian'])
            if c.dtype.kind not in 'iu' or c.ndim!=1 or len(set(c))!=len(c) or c.min()<0 or c.max()>=len(x) or j.shape!=c.shape or h.shape!=(len(c),len(c)):raise ValueError('Invalid constraint derivative mapping')
            if not np.isfinite(np.r_[j,h.ravel(),r['gap_mm']]).all():raise ValueError('Nonfinite constraint')
            rr.extend([i]*len(c));cc.extend(c);vv.extend(j);g.append(r['gap_mm'])
            if tangent:
                hr.extend(np.repeat(c,len(c)));hc.extend(np.tile(c,len(c)));hv.extend((-lam[i]*h).ravel())
        J=sparse.coo_matrix((vv,(rr,cc)),shape=(m,len(x))).tocsr();g=np.asarray(g)
        force=bulk['internal_force_N']-loads-J.T@lam
        K=bulk['tangent_N_per_mm']+sparse.coo_matrix((hv,(hr,hc)),shape=(len(x),len(x))).tocsr() if tangent else None
        return bulk,rows,J,g,force,K
    initial_rows=constraints(u);lam=np.zeros(len(initial_rows));trace=[];force_scale=max(1.,float(np.linalg.norm(loads)))
    for it in range(max_iterations):
        if time.monotonic()>=deadline:raise TimeoutError('Constrained Newton deadline')
        bulk,rows,J,g,force,K=evaluate(u,lam,True);fn=float(np.linalg.norm(force[free]));gn=float(np.max(abs(g))) if len(g) else 0.
        trace.append(dict(iteration=it,free_force_residual_N=fn,max_constraint_gap_mm=gn))
        if fn<=force_tolerance_N and gn<=gap_tolerance_mm:
            reactions=np.zeros_like(u);reactions[fixed]=force[fixed]
            return dict(displacement=u,multipliers_N=lam,reaction_N=reactions,constraints=rows,bulk=bulk,trace=trace,
                        free_force_residual_N=fn,max_constraint_gap_mm=gn,active_branch_equilibrium=True,
                        complementarity_certified=False,strength_verdict=None)
        j=J[:,free];k=K[free][:,free]
        system=sparse.bmat([[k,-j.T],[-j,None]],format='csc')
        rhs=np.r_[-force[free],g]
        with warnings.catch_warnings():
            warnings.simplefilter('error',MatrixRankWarning)
            try:change=spsolve(system,rhs)
            except (MatrixRankWarning,RuntimeError) as exc:raise ConvergenceError('Unresolved rank or active constraints') from exc
        if not np.isfinite(change).all():raise ConvergenceError('Nonfinite constrained Newton direction')
        merit=float(np.linalg.norm(np.r_[force[free]/force_scale,g]))
        accepted=False
        for half in range(20):
            if time.monotonic()>=deadline:raise TimeoutError('Constrained line-search deadline')
            alpha=2.**-half;x=u.copy();x[free]+=alpha*change[:len(free)];l=lam+alpha*change[len(free):]
            try:_,_,_,tg,tf,_=evaluate(x,l,False)
            except (ValueError,ArithmeticError):continue
            next_merit=float(np.linalg.norm(np.r_[tf[free]/force_scale,tg]))
            if next_merit<=(1-1e-4*alpha)*merit:u=x;lam=l;accepted=True;trace[-1]['line_step']=alpha;break
        if not accepted:raise ConvergenceError('Constrained line search exhausted; no equilibrium claimed')
    raise ConvergenceError('Constrained Newton iteration cap; no equilibrium claimed')
