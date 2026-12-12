"""Bounded finite-energy minimization with unilateral normal contact.

Development small-assembly reference solver, not the production strength model.
Every supplied contact is searched again on current geometry. Positive gaps
are retained; contact forces cannot be tensile. SLSQP's internal metric is an
optimization device, never a physical spring, penalty or added restraint.
Independent KKT, complementarity and reduced-Hessian checks gate the result.
No full-surface coverage, global minimum, strength or convergence certification
is implied. Nonsmooth contact association and unexplained null modes fail closed.
"""
from .contact_admissibility import valid_material_geometry
import time
import numpy as np
from scipy import sparse
from scipy.linalg import null_space
from scipy.optimize import minimize, lsq_linear
from .finite_body_solver import ConvergenceError
from .finite_contact import complementarity
from .constrained_newton import solve as refine_branch


def _rows(rows, size):
    gaps=[];jac=[];hess=[];identities=[]
    for row in rows:
        c=np.asarray(row['columns']);j=np.asarray(row['gradient'],float)
        h=np.asarray(row['hessian'],float);g=float(row['gap_mm'])
        if (c.ndim!=1 or not len(c) or c.dtype.kind not in 'iu' or
            len(set(c))!=len(c) or c.min()<0 or c.max()>=size or
            j.shape!=c.shape or h.shape!=(len(c),len(c)) or
            not np.isfinite(np.r_[g,j,h.ravel()]).all()):
            raise ValueError('Invalid current constraint mapping')
        if not np.allclose(h,h.T,rtol=0,atol=1e-9):
            raise ValueError('Constraint Hessian is not symmetric')
        z=np.zeros(size);z[c]=j;jac.append(z);gaps.append(g)
        hess.append((c,h));identities.append(row.get('id',len(identities)))
    if len(set(identities))!=len(identities):raise ValueError('Duplicate constraint identity')
    return np.array(gaps),np.array(jac).reshape(-1,size),hess,identities


def solve(energy,contacts,initial,prescribed,loads,deadline,*,equalities=None,
          max_iterations=250,max_free_dofs=512,force_tolerance_N=1e-7,
          gap_tolerance_mm=1e-8,stationarity_ftol=1e-13,final_contacts=None):
    """Find a local, stable, isolated equilibrium using only explicit supports.

    Inputs use the same energy/constraint protocol as constrained_newton.
    Bilateral equality multipliers may have either sign; contact multipliers
    must be nonnegative. Fixed values are actual prescribed data, not inferred
    restraints. The explicit dense-system cap prevents accidental full-scale
    use of this validation solver on the large MechAscent assembly.
    """
    u=np.asarray(initial,float).copy();loads=np.asarray(loads,float)
    if u.ndim!=1 or loads.shape!=u.shape or not np.isfinite(np.r_[u,loads]).all():
        raise ValueError('Finite initial displacement and loads required')
    if (max_iterations<1 or max_free_dofs<1 or
        not np.isfinite([deadline,force_tolerance_N,gap_tolerance_mm,stationarity_ftol]).all() or
        min(force_tolerance_N,gap_tolerance_mm,stationarity_ftol)<=0):
        raise ValueError('Invalid bounded solver contract')
    if any(not isinstance(k,(int,np.integer)) or k<0 or k>=len(u) or not np.isfinite(v)
           for k,v in prescribed.items()):raise ValueError('Invalid prescribed data')
    fixed=np.array(sorted(prescribed),int);free=np.setdiff1d(np.arange(len(u)),fixed)
    if not len(free) or len(free)>max_free_dofs:raise ValueError('Outside small-system solver scope')
    u[fixed]=[prescribed[k] for k in fixed];equalities=equalities or (lambda x:[])
    expected=None;cache=None;evaluations=0;trace=[]
    def evaluate(y):
        nonlocal cache,expected,evaluations
        if time.monotonic()>=deadline:raise TimeoutError('Unilateral solver hard deadline')
        if cache is not None and np.array_equal(cache[0],y):return cache[1]
        x=u.copy();x[free]=y;bulk=energy(x,False)
        force=np.asarray(bulk['internal_force_N'],float)-loads
        value=float(bulk['energy_Nmm']-loads@x)
        if force.shape!=u.shape or not np.isfinite(np.r_[force,value]).all():raise ValueError('Nonfinite bulk')
        c=_rows(contacts(x),len(x));e=_rows(equalities(x),len(x));identity=(c[3],e[3])
        if expected is None:expected=identity
        elif identity!=expected:raise ValueError('Constraint identity or order changed')
        evaluations+=1;result=(value,force,x,c,e);cache=(np.array(y,copy=True),result);return result
    def callback(y):
        v,f,x,c,e=evaluate(y)
        trace.append(dict(iteration=len(trace),potential_Nmm=v,
                          minimum_gap_mm=float(c[0].min()) if len(c[0]) else None,
                          maximum_equality_gap_mm=float(abs(e[0]).max()) if len(e[0]) else 0.))
    first=evaluate(u[free]);conditions=[]
    if len(first[3][0]):conditions.append(dict(type='ineq',fun=lambda y:evaluate(y)[3][0],jac=lambda y:evaluate(y)[3][1][:,free]))
    if len(first[4][0]):conditions.append(dict(type='eq',fun=lambda y:evaluate(y)[4][0],jac=lambda y:evaluate(y)[4][1][:,free]))
    optimum=minimize(lambda y:evaluate(y)[0],u[free],jac=lambda y:evaluate(y)[1][free],
        constraints=conditions,method='SLSQP',callback=callback,
        options=dict(maxiter=max_iterations,ftol=stationarity_ftol,disp=False))
    value,force,x,c,e=evaluate(optimum.x)
    # SLSQP can report a line-search stall at an already feasible proposal.
    # Status 8 is NOT convergence; only a proposal for the independently bounded
    # exact KKT refinement and every audit below. Other failures remain errors.
    stalled_feasible=(not optimum.success and int(optimum.status)==8 and
        np.min(c[0],initial=0)>=-gap_tolerance_mm and
        np.max(abs(e[0]),initial=0)<=gap_tolerance_mm)
    if not optimum.success and not stalled_feasible:
        raise ConvergenceError('Unilateral optimizer failed: '+str(optimum.message))
    if len(e[0]) and abs(e[0]).max()>gap_tolerance_mm:raise ConvergenceError('Bilateral constraint residual')
    active=np.flatnonzero(c[0]<=gap_tolerance_mm)
    # SLSQP's energy stopping rule is not a force-balance certificate. Refine
    # its proposed active branch with the exact variational tangent; then
    # independently audit ALL contacts, including ones left inactive. A wrong
    # proposal is rejected, never accepted merely because refinement converges.
    def chosen_constraints(z):
        all_c=contacts(z);all_e=equalities(z)
        if (_rows(all_c,len(z))[3],_rows(all_e,len(z))[3])!=expected:
            raise ValueError('Constraint identity changed during refinement')
        return [all_c[i] for i in active]+all_e
    refinement=refine_branch(energy,chosen_constraints,x,prescribed,loads,deadline,
                             force_tolerance_N=force_tolerance_N*.1,
                             gap_tolerance_mm=gap_tolerance_mm*.1)
    value,force,x,c,e=evaluate(refinement['displacement'][free])
    A=np.vstack((c[1][active],e[1]))[:,free].T
    if A.shape[1]:
        lower=np.r_[np.zeros(len(active)),np.full(len(e[0]),-np.inf)]
        recovery=lsq_linear(A,force[free],bounds=(lower,np.inf),tol=1e-14,max_iter=250)
        if not recovery.success:raise ConvergenceError('Independent reaction recovery failed')
        recovered=recovery.x
    else:recovered=np.zeros(0)
    normal=np.zeros(len(c[0]));normal[active]=recovered[:len(active)];bilateral=recovered[len(active):]
    residual=force-c[1].T@normal-e[1].T@bilateral
    fn=float(np.linalg.norm(residual[free]))
    certificate=(complementarity(c[0],normal,gap_tolerance_mm=gap_tolerance_mm,force_tolerance_N=force_tolerance_N)
                 if len(c[0]) else dict(valid=True,valid_rows=np.zeros(0,bool)))
    if not certificate['valid'] or fn>force_tolerance_N:
        raise ConvergenceError(f'Independent unilateral equilibrium audit failed: residual {fn:g}')
    # Algebraic trial extensions may compute derivatives outside actual finite
    # material surfaces. Such rows can NEVER reach acceptance without the final
    # geometry validator replaying the SAME row and complete differential.
    trial_rows=contacts(x)
    need_validation=any(r.get('algebraic_trial_only',False) for r in trial_rows)
    if need_validation and final_contacts is None:
        raise ConvergenceError('Algebraic contact trials require final material geometry validation')
    final_geometry_verified=False
    if final_contacts is not None:
        validated=final_contacts(x);vc=_rows(validated,len(x))
        if vc[3]!=c[3]:raise ConvergenceError('Final contact identity changed')
        if not np.allclose(vc[0],c[0],rtol=0,atol=1e-12) or not np.allclose(vc[1],c[1],rtol=0,atol=1e-12):
            raise ConvergenceError('Final contact differential changed')
        for old,new,(ci,hi),(cj,hj) in zip(trial_rows,validated,c[2],vc[2]):
            if not np.array_equal(ci,cj) or not np.allclose(hi,hj,rtol=0,atol=1e-12):
                raise ConvergenceError('Final contact curvature changed')
            if new.get('algebraic_trial_only',False):raise ConvergenceError('Final contact remains an algebraic trial')
            if old.get('algebraic_trial_only',False) and not valid_material_geometry(new):
                raise ConvergenceError('Final material geometry certificate incomplete')
        final_geometry_verified=True
    # Tangent is independently recomputed at the final state, including current
    # contact curvature and multiplier terms. Zero-force contacts do not act as
    # bilateral restraints in this conservative sufficient stability check.
    bulk=energy(x,True);K=bulk['tangent_N_per_mm']
    K=K.toarray() if sparse.issparse(K) else np.array(K,copy=True)
    for multiplier,(columns,hessian) in zip(np.r_[normal,bilateral],c[2]+e[2]):
        K[np.ix_(columns,columns)]-=multiplier*hessian
    tangent_rows=np.vstack((c[1][normal>force_tolerance_N],e[1]))[:,free]
    Z=null_space(tangent_rows) if len(tangent_rows) else np.eye(len(free))
    reduced=Z.T@K[np.ix_(free,free)]@Z
    if not np.isfinite(reduced).all() or not np.allclose(reduced,reduced.T,rtol=1e-9,atol=1e-9):
        raise ConvergenceError('Reduced energy tangent invalid')
    eigen=np.linalg.eigvalsh((reduced+reduced.T)/2) if reduced.size else np.zeros(0)
    threshold=1e-10*max(1.,float(np.max(abs(eigen))) if len(eigen) else 1.)
    if len(eigen) and eigen.min()<=threshold:
        raise ConvergenceError('Unstable or unresolved zero-energy motion; no extra restraint inserted')
    reaction=np.zeros_like(x);reaction[fixed]=residual[fixed]
    return dict(displacement=x,normal_forces_N=normal,bilateral_forces_N=bilateral,
        gaps_mm=c[0],equality_gaps_mm=e[0],reaction_N=reaction,bulk=bulk,trace=trace,
        evaluations=evaluations,optimizer_iterations=int(optimum.nit),free_force_residual_N=fn,
        optimizer_success=bool(optimum.success),optimizer_status=int(optimum.status),
        optimizer_message=str(optimum.message),stalled_feasible_proposal_refined=bool(stalled_feasible),
        complementarity=certificate,stable_isolated_equilibrium=True,
        reduced_tangent_eigenvalues=eigen,physical_constraints_added=0,
        initial_gaps_mm=first[3][0],initial_gap_offsets_applied=False,
        supplied_contact_geometry_verified=final_geometry_verified,
        complete_surface_coverage_certified=False,strength_verdict=None,
        scope='Small finite-energy assembly equilibrium with supplied smooth contacts only')
