"""Consistent least-norm Newton steps, without penalty stiffness or pins.

The minimum norm chooses a numerical representative ONLY. It is not evidence
that a null mode is an innocuous physical gauge, nor a uniqueness/stability
certificate. Incompatible loads are rejected by the original exact equations.
"""
import time
import numpy as np
from scipy.linalg import svd
from scipy.sparse.linalg import LinearOperator,lsmr
from .finite_body_solver import ConvergenceError


def consistent_step(operator,rhs,deadline,*,rtol=1e-10,max_iterations=2000,dense_limit=512,coordinate_scale=None):
    rhs=np.asarray(rhs,float);n=len(rhs)
    if operator.shape!=(n,n) or rhs.ndim!=1 or not np.isfinite(rhs).all() or not 0<rtol<1 or max_iterations<1 or dense_limit<0:
        raise ValueError('Finite square exact KKT operator and bounded tolerances required')
    def check():
        if time.monotonic()>=deadline:raise TimeoutError('Consistent singular KKT deadline')
    def product(x):
        check();y=np.asarray(operator@x,float)
        if y.shape!=rhs.shape or not np.isfinite(y).all():raise ValueError('Invalid KKT product')
        return y
    def transpose(x):
        check();y=np.asarray(operator.rmatvec(x),float)
        if y.shape!=rhs.shape or not np.isfinite(y).all():raise ValueError('Exact KKT transpose required')
        return y
    scale=np.ones(n) if coordinate_scale is None else np.asarray(coordinate_scale,float)
    if scale.shape!=(n,) or not np.isfinite(scale).all() or np.any(scale<=0):
        raise ValueError('Positive finite numerical coordinate scale required')
    # Invertible congruence changes numerical units only. Original residuals
    # and the exact transpose are still independently checked below.
    def scaled_product(x):return scale*product(scale*x)
    def scaled_transpose(x):return scale*transpose(scale*x)
    scaled_rhs=scale*rhs
    check();rng=np.random.default_rng(491)
    for _ in range(2):
        a=rng.normal(size=n);b=rng.normal(size=n);v=product(a);w=transpose(b)
        if abs(v@b-a@w)>1e-11*max(1.,np.linalg.norm(v)*np.linalg.norm(b),np.linalg.norm(a)*np.linalg.norm(w)):
            raise ValueError('KKT transpose fails adjoint identity')
    if n<=dense_limit:
        matrix=np.column_stack([scaled_product(e) for e in np.eye(n)]);check()
        U,s,V=svd(matrix,full_matrices=False,lapack_driver='gesvd');check()
        threshold=max(np.finfo(float).tiny,np.finfo(float).eps*max(1,n)*max(s,default=0)*8)
        keep=s>threshold;rank=int(keep.sum());delta=V[keep].T@((U[:,keep].T@scaled_rhs)/s[keep])
        info=dict(method='exact-small-matrix-SVD',rank=rank,nullity=n-rank,rank_threshold=threshold,
                  positive_condition_number=float(s[0]/s[keep][-1]) if rank else None,iterations=1)
    else:
        wrapped=LinearOperator((n,n),matvec=scaled_product,rmatvec=scaled_transpose,dtype=float)
        delta=np.zeros(n);refinements=[];used=0
        # LSMR stops in scaled units. Refine against the ORIGINAL equations,
        # under one total iteration cap, until the original residual meets the
        # same unchanged acceptance bound. Scaling never weakens this gate.
        limit=max(1e-11,rtol*np.linalg.norm(rhs)*2)
        for _ in range(4):
            check();remaining=rhs-product(scale*delta)
            if np.linalg.norm(remaining)<=limit:break
            if used>=max_iterations:break
            result=lsmr(wrapped,scale*remaining,atol=min(rtol*.05,1e-12),btol=min(rtol*.05,1e-12),conlim=1e15,maxiter=max_iterations-used)
            delta+=result[0];used+=int(result[2]);refinements.append(dict(iterations=int(result[2]),stop_code=int(result[1]),original_residual=float(np.linalg.norm(product(scale*delta)-rhs))))
        info=dict(method='exact-operator-LSMR',rank=None,nullity=None,iterations=used,refinements=refinements)
    delta=scale*delta
    info.update(numerical_congruence_scaling=coordinate_scale is not None,minimum_coordinate_scale=float(scale.min()),maximum_coordinate_scale=float(scale.max()),minimum_norm_is_numerical_only=True)
    residual=float(np.linalg.norm(product(delta)-rhs));limit=max(1e-11,rtol*np.linalg.norm(rhs)*2)
    if not np.isfinite(delta).all() or residual>limit:
        raise ConvergenceError(f'Incompatible or unresolved singular KKT equations; no support added; residual={residual:.9g}, limit={limit:.9g}, diagnostics={info}')
    info.update(exact_linear_residual=residual,physical_constraints_added=0,artificial_stiffness_added=False,
                physical_gauge_certified=False,unique_physical_solution_certified=False)
    return delta,info
