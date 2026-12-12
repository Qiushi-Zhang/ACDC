"""Bounded nonlinear single-body Dirichlet/dead-load solver for validation.

No assembly interfaces, rotating loads or contact constraints are supplied by
this solver. A failed numerical solve is an error, never a strength verdict.
"""
import time
import warnings
import numpy as np
from scipy.sparse.linalg import MatrixRankWarning,spsolve
from .finite_bulk import assemble


class ConvergenceError(RuntimeError):
    pass


def solve(ref,E,nu,prescribed,loads,deadline,initial_step=.1,max_steps=128,max_iterations=30,
          minimum_step=1e-5,relative_tolerance=1e-9,absolute_tolerance=1e-8):
    prescribed=dict(prescribed);loads=np.asarray(loads,float)
    if loads.shape!=(ref.xyz.size,) or not np.isfinite(loads).all():raise ValueError('Finite nodal dead loads required')
    if not prescribed or any(not isinstance(k,(int,np.integer)) or k<0 or k>=ref.xyz.size or not np.isfinite(v) for k,v in prescribed.items()):
        raise ValueError('Explicit finite Dirichlet data required')
    if not 0<minimum_step<=initial_step<=1 or min(max_steps,max_iterations)<1:raise ValueError('Invalid solver bounds')
    fixed=np.array(sorted(prescribed),dtype=int);target=np.array([prescribed[i] for i in fixed]);free=np.setdiff1d(np.arange(ref.xyz.size),fixed)
    u=np.zeros(ref.xyz.size);factor=0.;increment=initial_step;history=[];accepted=0;attempts=0
    while factor<1-1e-14:
        if time.monotonic()>=deadline:raise TimeoutError('Nonlinear body solver deadline')
        if attempts>=max_steps:raise ConvergenceError('Load-step attempt limit reached')
        attempts+=1;end=min(1.,factor+increment);trial=u.copy();trial[fixed]=end*target
        converged=False;failure=None;trace=[]
        for iteration in range(max_iterations):
            if time.monotonic()>=deadline:raise TimeoutError('Nonlinear body solver deadline')
            try:value=assemble(ref,trial.reshape(-1,3),E,nu,True)
            except (ValueError,ArithmeticError) as exc:failure=type(exc).__name__;break
            residual=value['internal_force_N']-end*loads;norm=float(np.linalg.norm(residual[free]))
            scale=max(1.,float(np.linalg.norm(value['internal_force_N'])),float(np.linalg.norm(end*loads)))
            trace.append(dict(iteration=iteration,free_residual_N=norm,residual_scale_N=scale,
                              minimum_jacobian=value['minimum_jacobian'],energy_Nmm=value['energy_Nmm']))
            if norm<=absolute_tolerance+relative_tolerance*scale:converged=True;break
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter('error',MatrixRankWarning)
                    change=spsolve(value['tangent_N_per_mm'][free][:,free].tocsc(),-residual[free])
                if not np.isfinite(change).all():raise ArithmeticError('Nonfinite Newton direction')
            except (MatrixRankWarning,RuntimeError,ArithmeticError) as exc:failure=type(exc).__name__;break
            accepted_line=False
            for half in range(20):
                if time.monotonic()>=deadline:raise TimeoutError('Nonlinear line-search deadline')
                alpha=2.**-half;next_trial=trial.copy();next_trial[free]+=alpha*change
                try:next_value=assemble(ref,next_trial.reshape(-1,3),E,nu,False)
                except (ValueError,ArithmeticError):continue
                next_norm=np.linalg.norm((next_value['internal_force_N']-end*loads)[free])
                if next_norm<=(1-1e-4*alpha)*norm:
                    trial=next_trial;accepted_line=True;trace[-1]['line_step']=alpha;break
            if not accepted_line:failure='LineSearchFailed';break
        history.append(dict(start=factor,end=end,converged=converged,failure=failure,iterations=trace))
        if converged:
            u=trial;factor=end;accepted+=1;increment=min(initial_step,increment*1.5)
        else:
            increment*=.5
            if increment<minimum_step:raise ConvergenceError('Minimum bounded load step exhausted: '+str(failure))
    final=assemble(ref,u.reshape(-1,3),E,nu,True,True)
    residual=final['internal_force_N']-loads;reaction=np.zeros_like(u);reaction[fixed]=residual[fixed]
    return dict(displacement_mm=u.reshape(-1,3),reaction_N=reaction.reshape(-1,3),
                free_dofs=free,free_residual_N=float(np.linalg.norm(residual[free])),
                accepted_steps=accepted,attempts=attempts,history=history,bulk=final,
                strength_verdict=None,scope='Single-body finite-geometry validation only')
