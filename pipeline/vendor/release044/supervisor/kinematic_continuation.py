"""Bounded predictor/projection for an explicit smooth kinematic branch.

All supplied rows stay in every residual. Numerical nullspaces are not physical
gauges; a driving load projection selects a diagnostic direction only, not
inertia, equilibrium or dynamics. Accepted states require independent final
branch validation. No continuous collision or stability proof is implied.
"""
import time
import numpy as np
from scipy.linalg import svd


def decompose(A,deadline,rank_relative=1e-10):
    A=np.asarray(A,float)
    if A.ndim!=2 or not np.isfinite(A).all() or max(A.shape,default=0)>2000 or min(A.shape,default=0)<1 or not 0<rank_relative<1e-4:raise ValueError('Bounded finite explicit branch matrix required')
    if time.monotonic()>=deadline:raise TimeoutError('Kinematic branch deadline')
    U,s,V=svd(A,full_matrices=False,lapack_driver='gesvd')
    if time.monotonic()>=deadline:raise TimeoutError('Kinematic branch deadline')
    k=int(np.sum(s>rank_relative*max(s,default=0.)))
    return U[:,:k],s[:k],V[:k],dict(rank=k,rows=A.shape[0],free_coordinates=A.shape[1],dual_nullity=A.shape[0]-k,kinematic_nullity=A.shape[1]-k,threshold=rank_relative*max(s,default=0.))


def tangent(matrix,q,free,drive,deadline):
    q=np.asarray(q,float);free=np.asarray(free,int);A,g=matrix(q);f=np.asarray(drive(q),float)
    if f.shape!=q.shape or not np.isfinite(f).all():raise ValueError('Bounded finite driving direction required')
    U,s,V,info=decompose(A[:,free],deadline);v=np.zeros_like(q);v[free]=f[free]-V.T@(V@f[free]);res=float(np.linalg.norm(A@v))
    if res>1e-8*max(1.,np.linalg.norm(v)):raise ValueError('Full branch tangent not certified')
    info.update(full_tangent_residual=res,drive_projection_norm=float(np.linalg.norm(v)),physical_equilibrium=False,physical_gauges_certified=False)
    return v,info


def step(matrix,validate,q,free,direction,length,deadline,*,gap_tolerance=1e-10,max_iterations=12,max_correction_fraction=.25):
    q=np.asarray(q,float);free=np.asarray(free,int);v=np.asarray(direction,float)
    if q.ndim!=1 or v.shape!=q.shape or not np.isfinite(np.r_[q,v,length,gap_tolerance,max_correction_fraction]).all() or not 0<length or not 0<gap_tolerance or not 0<max_correction_fraction<1 or max_iterations<1 or len(set(free))!=len(free) or np.any(free<0) or np.any(free>=len(q)):raise ValueError('Finite bounded kinematic step required')
    fixed=np.setdiff1d(np.arange(len(q)),free)
    if np.max(abs(v[fixed]),initial=0)>1e-14 or np.linalg.norm(v)==0:raise ValueError('Step must preserve original fixed coordinates')
    J0,g0=matrix(q)
    if np.max(abs(g0),initial=0)>gap_tolerance or np.linalg.norm(J0@v)>1e-8*max(1.,np.linalg.norm(v)):raise ValueError('Initial state/direction is outside exact branch')
    validate(q);unit=v/np.linalg.norm(v);prediction=q+length*unit;trial=prediction.copy();history=[]
    for iteration in range(max_iterations+1):
        if time.monotonic()>=deadline:raise TimeoutError('Kinematic branch deadline')
        J,g=matrix(trial);res=float(np.max(abs(g),initial=0));history.append(res)
        if res<=gap_tolerance:
            validation=validate(trial)
            if np.linalg.norm(trial-prediction)>max_correction_fraction*length:raise ValueError('Correction left bounded local branch')
            if not np.array_equal(trial[fixed],q[fixed]):raise AssertionError('Original anchored coordinates moved')
            return trial,dict(iterations=iteration,residual_mm=res,correction_norm=float(np.linalg.norm(trial-prediction)),requested_chord_length=length,actual_chord_length=float(np.linalg.norm(trial-q)),residual_history=history,validation=validation,continuous_path_certified=False,loaded_equilibrium=False)
        if iteration==max_iterations:break
        U,s,V,info=decompose(J[:,free],deadline);delta=-(V.T@((U.T@g)/s));linear_error=float(np.linalg.norm(J[:,free]@delta+g))
        # Nonlinear redundant constraints can be inconsistent at trial states.
        # A least-squares correction is only a trial; no rows are discarded and
        # final acceptance still requires every original nonlinear equation.
        if not np.isfinite(delta).all():raise ValueError('Nonfinite constraint correction')
        accepted=False
        for backtrack in range(12):
            candidate=trial.copy();candidate[free]+=delta*(.5**backtrack)
            if np.linalg.norm(candidate-prediction)>max_correction_fraction*length:continue
            _,cg=matrix(candidate)
            if np.linalg.norm(cg)<np.linalg.norm(g):trial=candidate;accepted=True;break
        if not accepted:raise ValueError('Full-row branch projection did not decrease residual')
    raise ValueError('Full original branch equations did not converge')
