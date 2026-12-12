"""Bounded first-order unilateral equilibrium / separating-work certificates.

The complete supplied bilateral matrix is retained. Closed contacts have
nonnegative compressive forces; open contacts have exactly zero force. No
bilateral restraint is inferred from a zero contact gap. A separating direction
is a FIRST-ORDER witness for this supplied contact set, not an admissible finite
trajectory, a physical gauge, a dynamics solution or a material strength result.
"""
import time
import numpy as np
from scipy.linalg import svd
from scipy.optimize import nnls


def certify(bilateral, contact, gaps, external, deadline, *,
            gap_tolerance_mm=1e-9, force_tolerance_N=1e-8,
            rank_relative=1e-10, maximum_dimension=2000):
    """Certify either balanced compressive reactions or positive virtual work.

    All inputs use the caller's actual FREE coordinates, with its original
    translation/rotation work-conjugate scaling. Equilibrium is
    external + bilateral.T @ mu + contact.T @ lambda = 0, lambda >= 0.
    Multipliers are generalized constraint forces, NOT contact pressures.
    SVD/NNLS merely propose a certificate; every original row and inequality is
    independently checked afterwards. Numerical rank truncation cannot itself
    establish a certificate. Ambiguous numerical results raise explicitly.
    """
    B=np.asarray(bilateral,float);C=np.asarray(contact,float)
    g=np.asarray(gaps,float);f=np.asarray(external,float)
    if (f.ndim!=1 or not len(f) or B.ndim!=2 or C.ndim!=2 or
        B.shape[1]!=len(f) or C.shape[1]!=len(f) or g.shape!=(len(C),) or
        not np.isfinite(np.r_[B.ravel(),C.ravel(),g,f]).all()):
        raise ValueError('Finite compatible complete matrices required')
    if (not np.isfinite([deadline,gap_tolerance_mm,force_tolerance_N,rank_relative]).all() or
        min(gap_tolerance_mm,force_tolerance_N)<=0 or not 0<rank_relative<1e-4 or
        maximum_dimension<1 or max(len(f),len(B),len(C))>maximum_dimension):
        raise ValueError('Bounded explicit certificate scope required')
    if np.min(g,initial=0)<-gap_tolerance_mm:
        raise ValueError('Penetrating input is not an admissible contact state')
    def check_time():
        if time.monotonic()>=deadline:raise TimeoutError('Contact force-cone deadline')
    check_time()
    if len(B):
        U,s,V=svd(B,full_matrices=False,lapack_driver='gesvd');check_time()
        rank=int(np.sum(s>rank_relative*max(s,default=0.)))
        U=U[:,:rank];s=s[:rank];V=V[:rank]
    else:rank=0;U=np.zeros((0,0));s=np.zeros(0);V=np.zeros((0,len(f)))
    project=lambda x:x-V.T@(V@x)
    closed=np.flatnonzero(g<=gap_tolerance_mm)
    A=project(C[closed].T);p=project(f)
    # Column normalization changes only the optimizer coordinates. The original
    # contact forces, residual and inequalities below use the original matrix.
    norms=np.linalg.norm(A,axis=0);nonzero=norms>0
    lam=np.zeros(len(C))
    if np.any(nonzero):
        scaled=A[:,nonzero]/norms[nonzero]
        z,_=nnls(scaled,-p,maxiter=max(1000,50*len(closed)))
        check_time();lam[closed[nonzero]]=z/norms[nonzero]
    total=f+C.T@lam
    mu=-(U@((V@total)/s)) if rank else np.zeros(len(B))
    residual=total+B.T@mu
    rn=float(np.linalg.norm(residual))
    if not np.isfinite(np.r_[mu,lam,residual]).all() or np.min(lam,initial=0)<0:
        raise ArithmeticError('Invalid nonnegative reaction proposal')
    open_rows=np.flatnonzero(g>gap_tolerance_mm)
    if np.any(lam[open_rows]!=0):raise ArithmeticError('Force across an open contact')
    answer=dict(bilateral_rank=rank,bilateral_rows=len(B),contact_rows=len(C),
        closed_rows=closed,open_rows=open_rows,bilateral_forces=mu,
        normal_forces_N=lam,equilibrium_residual_N=residual,
        equilibrium_residual_norm_N=rn,rank_relative=rank_relative,
        gap_tolerance_mm=gap_tolerance_mm,force_tolerance_N=force_tolerance_N,
        physical_constraints_added=0,full_contact_manifold_certified=False,
        material_equilibrium=False,continuous_path_certified=False,
        stable_equilibrium_certified=False,strength_verdict=None)
    if rn<=force_tolerance_N:
        check_time()
        return dict(answer,status='BALANCED_SUPPLIED_CONTACT_CONE',
                    separating_direction=None,first_order_work_certificate=None)
    # The least-distance residual should belong to the polar of the negative
    # reaction cone. Normalize, then independently test all original equations.
    v=residual/rn;bg=B@v;cg=C@v;work=float(f@v)
    pairing=float(lam@cg)
    tol=force_tolerance_N
    # Work identity and multiplier pairing are numerical KKT checks; they are
    # NOT used as substitutes for the directly checked sign of each gap rate.
    if (np.linalg.norm(bg)>tol or np.min(cg[closed],initial=0)<-tol or
        work<=tol or abs(work-rn)>tol*max(1.,rn) or
        abs(pairing)>tol*max(1.,float(np.linalg.norm(lam)))):
        raise ArithmeticError('Neither equilibrium nor separating-work certificate verified')
    check_time()
    return dict(answer,status='UNBALANCED_SUPPLIED_CONTACT_CONE',
        separating_direction=v,first_order_work_certificate=dict(
            bilateral_rate_residual=float(np.linalg.norm(bg)),
            contact_gap_rates=cg,external_virtual_work=work,
            reaction_rate_pairing=pairing,
            opening_closed_rows=closed[cg[closed]>tol],
            tangent_closed_rows=closed[np.abs(cg[closed])<=tol],
            finite_motion_or_release_certified=False))
