"""Bounded sparse active-set equilibrium for supplied finite contact rows.

The full material KKT operator and every bilateral equation are retained.
Contact sets may change BETWEEN exact Newton branches: tensile rows release,
violated inactive rows activate. No penalties, pins or initial-gap offsets are
introduced. Final geometry, complementarity and full residual are mandatory.
This does not prove complete contact coverage, stability or physical gauges.
"""
from .contact_admissibility import valid_material_geometry
import time
import numpy as np
from scipy import sparse
from .sparse_joint_newton import solve as branch_solve
from .finite_contact import complementarity
from .finite_body_solver import ConvergenceError


def material_row(contact,u,*,trial):
    """Expose one exact supported full-material contact row in sparse KKT protocol."""
    r=contact.evaluate(u,trial=trial);H=r['hessian']
    def hp(direction,multipliers):
        d=np.asarray(direction,float);m=np.asarray(multipliers,float)
        if d.shape!=r['columns'].shape or m.shape!=(1,) or not np.isfinite(np.r_[d,m]).all():raise ValueError('Finite material contact Hessian direction required')
        return m[0]*(H@d)
    return dict(id=r['id'],columns=r['columns'],jacobian=r['gradient'][None],values_mm=np.array([r['gap_mm']]),hessian_product=hp,
                **{k:r[k] for k in ('algebraic_trial_only','contact_geometry_kind','finite_face_verified','finite_edges_verified','source_cone_verified','target_cone_verified','adjacent_volume_verified') if k in r})


def solve(energy,bilateral,contacts,initial,prescribed,loads,deadline,*,
          final_contacts,max_active_changes=20,force_tolerance_N=1e-8,
          gap_tolerance_mm=1e-9,rank_strategy='reject',max_dofs=1000000,
          max_newton_iterations=35,release_validator=None):
    if release_validator is not None:
        from .material_release import MaterialReleaseValidator
        if type(release_validator) is not MaterialReleaseValidator:raise ValueError('Bound material release validator required')
    u=np.asarray(initial,float).copy()
    if u.ndim!=1 or not np.isfinite(u).all() or not callable(final_contacts) or max_active_changes<1:raise ValueError('Finite initial state and mandatory final geometry callback required')
    history=[];expected_contact=None;expected_bilateral=None;seen=set()
    def check():
        if time.monotonic()>=deadline:raise TimeoutError('Sparse unilateral deadline')
    def rows(x,final=False):
        nonlocal expected_contact,expected_bilateral
        check();B=list(bilateral(x));C=list((final_contacts if final else contacts)(x));keys=[]
        for part in (B,C):
            identity=[]
            for i,r in enumerate(part):
                c=np.asarray(r['columns']);J=np.asarray(r['jacobian']);g=np.asarray(r['values_mm'])
                if c.ndim!=1 or c.dtype.kind not in 'iu' or not len(c) or len(set(c))!=len(c) or np.any(c<0) or np.any(c>=len(x)) or g.ndim!=1 or not len(g) or J.shape!=(len(g),len(c)) or not np.isfinite(np.r_[J.ravel(),g]).all() or not callable(r['hessian_product']):raise ValueError('Complete bounded finite constraint packet required')
                identity.append((r.get('id',i),tuple(c),len(g)))
            if len({r[0] for r in identity})!=len(identity):raise ValueError('Duplicate constraint identity')
            keys.append(identity)
        if any(len(r['values_mm'])!=1 for r in C):raise ValueError('Each unilateral packet must identify exactly one inequality')
        if expected_bilateral is None:expected_bilateral=keys[0];expected_contact=keys[1]
        elif keys!=(expected_bilateral,expected_contact) and keys!=[expected_bilateral,expected_contact]:raise ValueError('Original bilateral or candidate contact identity changed')
        return B,C
    B,C=rows(u);g=np.array([r['values_mm'][0] for r in C]);active=set(np.flatnonzero(g<=gap_tolerance_mm).tolist())
    for change in range(max_active_changes):
        check();key=tuple(sorted(active))
        if key in seen:raise ConvergenceError('Sparse unilateral active-set cycle; no repeated no-progress branch')
        seen.add(key)
        def branch(x):
            B,C=rows(x);return B+[C[i] for i in key]
        result=branch_solve(energy,branch,u,prescribed,loads,deadline,max_iterations=max_newton_iterations,
            force_tolerance_N=force_tolerance_N,gap_tolerance_mm=gap_tolerance_mm,max_dofs=max_dofs,rank_strategy=rank_strategy)
        u=result['displacement'];B,C=rows(u);ng=sum(len(r['values_mm']) for r in B)
        lam=np.zeros(len(C));lam[list(key)]=result['multipliers_N'][ng:]
        gaps=np.array([r['values_mm'][0] for r in C]);tensile=[i for i in key if lam[i]<-force_tolerance_N]
        penetrated=[i for i in range(len(C)) if i not in active and gaps[i]<-gap_tolerance_mm]
        history.append(dict(change=change,active_rows=list(key),tensile_rows=tensile,violated_inactive_rows=penetrated,
                            free_force_residual_N=result['free_force_residual_N'],max_active_gap_mm=result['max_constraint_gap_mm'],newton_trace=result['trace']))
        if tensile:
            active.remove(min(tensile,key=lambda i:lam[i]));continue
        if penetrated:
            # Plane penetration alone cannot activate an out-of-patch branch.
            # Validate exact finite geometry before proposing it as contact.
            _,validated=rows(u,final=True);i=min(penetrated,key=lambda k:gaps[k]);active.add(i);continue
        certificate=complementarity(gaps,lam,gap_tolerance_mm=gap_tolerance_mm,force_tolerance_N=force_tolerance_N) if len(C) else dict(valid=True)
        if not certificate['valid']:raise ConvergenceError('Sparse unilateral complementarity failed')
        _,valid=rows(u,final=True)
        releases=[]
        for i,(old,new) in enumerate(zip(C,valid)):
            if release_validator is not None and gaps[i]>gap_tolerance_mm:
                releases.append(release_validator.validate(u,new,lam[i],deadline,gap_tolerance_mm))
            elif not valid_material_geometry(new):raise ConvergenceError('Final finite material contact geometry incomplete')
            if not np.array_equal(old['columns'],new['columns']) or not np.allclose(old['values_mm'],new['values_mm'],rtol=0,atol=1e-12) or not np.allclose(old['jacobian'],new['jacobian'],rtol=0,atol=1e-12):raise ConvergenceError('Final material contact row changed')
            # Full contact row is small; compare its entire Hessian operator,
            # rather than trusting a single random directional check.
            n=len(old['columns'])
            if n>64:raise ValueError('Final contact curvature audit exceeds bounded local scope')
            for e in np.eye(n):
                if not np.allclose(old['hessian_product'](e,np.ones(1)),new['hessian_product'](e,np.ones(1)),rtol=0,atol=1e-11):raise ConvergenceError('Final contact curvature changed')
        # Recompute the whole independent force residual from the accepted bulk,
        # all original bilateral reactions and nonnegative contact reactions.
        applied=loads(u)['generalized_force_N'] if callable(loads) else np.asarray(loads,float)
        bulk=energy(u,False);residual=np.asarray(bulk['internal_force_N'],float)-applied;cursor=0
        for r in B:
            n=len(r['values_mm']);residual[r['columns']]-=r['jacobian'].T@result['multipliers_N'][cursor:cursor+n];cursor+=n
        for value,r in zip(lam,valid):residual[r['columns']]-=value*r['jacobian'][0]
        fixed=np.array(sorted(prescribed),int);free=np.setdiff1d(np.arange(len(u)),fixed);fn=float(np.linalg.norm(residual[free]))
        if fn>force_tolerance_N:raise ConvergenceError('Independent complete sparse unilateral force balance failed')
        check()
        return dict(displacement=u,normal_forces_N=lam,bilateral_forces_N=result['multipliers_N'][:ng],gaps_mm=gaps,
                    reaction_N=result['reaction_N'],free_force_residual_N=fn,active_set_history=history,complementarity=certificate,
                    supplied_contact_geometry_verified=True,supplied_active_set_equilibrium=True,physical_constraints_added=0,
                    released_material_rows=releases,
                    complete_contact_manifold_certified=False,stable_equilibrium_certified=False,physical_gauges_certified=False,
                    strength_verdict=None,scope='Full-coordinate sparse equilibrium of supplied smooth unilateral candidate rows only')
    raise ConvergenceError('Sparse unilateral active-set change cap')
