"""Sparse variational KKT Newton with exact interface Hessian products.

The interface Hessian is applied without storing a dense patch-node matrix.
A sparse bulk-tangent KKT factorization is ONLY a numerical preconditioner;
the actual Newton residual includes every exact interface curvature term.
This solver handles an explicitly selected smooth active branch. Contact
selection/complementarity, finite engagement and physical strength are NOT
certified. Rank defects fail by default. An explicit consistent least-norm
strategy retains every exact equation and rejects incompatible residuals;
it does not certify physical gauges or uniqueness. No pins/stiffness are added.
"""
import time
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import LinearOperator,gmres,splu
from .finite_body_solver import ConvergenceError
from .singular_kkt import consistent_step


def solve(energy,constraints,initial,prescribed,loads,deadline,*,max_iterations=35,
          force_tolerance_N=1e-8,gap_tolerance_mm=1e-9,krylov_rtol=1e-10,
          krylov_cycles=20,restart=80,max_dofs=1000000,
          rank_strategy='reject',singular_max_iterations=2000):
    u=np.asarray(initial,float).copy();load_callback=loads if callable(loads) else None
    if not load_callback:loads=np.asarray(loads,float)
    if u.ndim!=1 or len(u)>max_dofs or not np.isfinite(u).all():raise ValueError('Invalid bounded finite state')
    if not load_callback and (u.shape!=loads.shape or not np.isfinite(loads).all()):raise ValueError('Invalid bounded finite load')
    if min(max_iterations,krylov_cycles,restart)<1 or min(force_tolerance_N,gap_tolerance_mm,krylov_rtol)<=0:
        raise ValueError('Invalid solver limits')
    if rank_strategy not in ('reject','consistent_least_norm') or singular_max_iterations<1:
        raise ValueError('Explicit bounded rank strategy required')
    if any(not isinstance(k,(int,np.integer)) or k<0 or k>=len(u) or not np.isfinite(v) for k,v in prescribed.items()):raise ValueError('Invalid explicit supports')
    fixed=np.array(sorted(prescribed),int);free=np.setdiff1d(np.arange(len(u)),fixed)
    if not len(free):raise ValueError('No free material degrees of freedom')
    u[fixed]=[prescribed[k] for k in fixed];structure=None
    def check_deadline():
        if time.monotonic()>=deadline:raise TimeoutError('Sparse nonlinear solve deadline')
    def external(x):
        check_deadline()
        if not load_callback:return loads,None
        value=load_callback(x);f=np.asarray(value['generalized_force_N'],float);K=value['jacobian_N_per_mm']
        if f.shape!=x.shape or not np.isfinite(f).all() or not sparse.issparse(K) or K.shape!=(len(x),len(x)) or not np.isfinite(K.data).all():
            raise ValueError('Finite external virtual work and exact sparse load tangent required')
        check_deadline();return f,K.tocsr()
    def evaluate(x,multipliers,tangent):
        nonlocal structure
        check_deadline();bulk=energy(x,tangent);groups=constraints(x);rows=[];cols=[];values=[];gaps=[];cursor=0;bound=[];identity=[]
        for index,group in enumerate(groups):
            c=np.asarray(group['columns']);J=np.asarray(group['jacobian'],float);g=np.asarray(group['values_mm'],float)
            if (c.ndim!=1 or not len(c) or c.dtype.kind not in 'iu' or c.min()<0 or c.max()>=len(x) or len(set(c))!=len(c)
                or g.ndim!=1 or not len(g) or J.shape!=(len(g),len(c)) or not np.isfinite(np.r_[g,J.ravel()]).all()
                or not callable(group['hessian_product'])):raise ValueError('Invalid grouped constraint')
            rows.extend(np.repeat(np.arange(cursor,cursor+len(g)),len(c)));cols.extend(np.tile(c,len(g)));values.extend(J.ravel());gaps.extend(g)
            bound.append((c,slice(cursor,cursor+len(g)),group['hessian_product']))
            identity.append((group.get('id',index),tuple(c.tolist()),len(g)));cursor+=len(g)
        if structure is None:structure=identity
        elif identity!=structure:raise ValueError('Constraint identity changed inside Newton branch')
        if len(multipliers)!=cursor:raise ValueError('Multiplier count differs')
        J=sparse.coo_matrix((values,(rows,cols)),shape=(cursor,len(x))).tocsr()
        applied,load_tangent=external(x)
        force=np.asarray(bulk['internal_force_N'],float)-applied-J.T@multipliers
        if force.shape!=x.shape or not np.isfinite(force).all():raise ValueError('Invalid finite residual')
        return bulk,J,np.asarray(gaps),force,bound,load_tangent
    first=constraints(u);count=sum(len(r['values_mm']) for r in first);lam=np.zeros(count);trace=[];scale=max(1.,float(np.linalg.norm(external(u)[0])))
    for iteration in range(max_iterations):
        bulk,J,g,force,bound,load_tangent=evaluate(u,lam,True);fn=float(np.linalg.norm(force[free]));gn=float(max(abs(g),default=0))
        trace.append(dict(iteration=iteration,free_force_residual_N=fn,max_gap_mm=gn))
        if fn<=force_tolerance_N and gn<=gap_tolerance_mm:
            reaction=np.zeros_like(u);reaction[fixed]=force[fixed]
            return dict(displacement=u,multipliers_N=lam,reaction_N=reaction,bulk=bulk,trace=trace,
                free_force_residual_N=fn,max_constraint_gap_mm=gn,active_branch_equilibrium=True,
                interface_hessian_storage='matrix-free exact directional products',
                physical_constraints_added=0,complementarity_certified=False,strength_verdict=None,
                exact_external_load_tangent_included=bool(load_callback),rank_strategy=rank_strategy,
                physical_gauge_certified=False,unique_physical_solution_certified=False)
        K=bulk['tangent_N_per_mm'];matrix_free=isinstance(K,LinearOperator)
        if matrix_free:
            if rank_strategy!='consistent_least_norm':raise ValueError('Matrix-free bulk requires explicit consistent least-norm strategy')
            diagonal=np.asarray(bulk.get('tangent_diagonal_N_per_mm'),float)
            if K.shape!=(len(u),len(u)) or diagonal.shape!=u.shape or not np.isfinite(diagonal).all():raise ValueError('Finite complete operator and exact diagonal required')
            def kp(dx,transpose=False):
                full=np.zeros_like(u);full[free]=dx
                value=K.rmatvec(full) if transpose else K@full
                if load_tangent is not None:value-=load_tangent.T@full if transpose else load_tangent@full
                return value[free]
            k=None
        else:
            if not sparse.issparse(K) or K.shape!=(len(u),len(u)) or not np.isfinite(K.data).all():raise ValueError('Finite sparse bulk tangent required')
            K=K.tocsr()
            if load_tangent is not None:K=K-load_tangent
            k=K[free][:,free]
            def kp(dx,transpose=False):return k.T@dx if transpose else k@dx
        j=J[:,free].tocsr();size=len(free)+count
        preconditioner=None
        def product(vector,transpose=False):
            check_deadline();dx=vector[:len(free)];dl=vector[len(free):];full=np.zeros_like(u);full[free]=dx
            hessian=np.zeros_like(u)
            for c,sl,hvp in bound:
                if np.any(lam[sl]):
                    local=np.asarray(hvp(full[c],lam[sl]),float)
                    if local.shape!=c.shape or not np.isfinite(local).all():raise ValueError('Invalid exact Hessian product')
                    hessian[c]+=local
            return np.r_[kp(dx,transpose)-hessian[free]-j.T@dl,-j@dx]
        operator=LinearOperator((size,size),matvec=product,rmatvec=lambda v:product(v,True),dtype=float)
        rhs=np.r_[-force[free],g];history=[]
        def krylov_callback(residual):check_deadline();history.append(float(residual))
        if rank_strategy=='consistent_least_norm':
            # Numerical equilibration of the bulk KKT approximation supplies
            # positive units for the exact matrix-free operator. No equations,
            # constraints or interface curvature are omitted from that operator.
            units=np.ones(size)
            if matrix_free:
                # Equilibrate a sparse NUMERICAL magnitude surrogate jointly.
                # Inverting each bulk-minus-load diagonal alone amplifies tiny
                # roundoff on zero-stiffness rigid drivers, even when original
                # joints/off-diagonal load terms supply order-one coefficients.
                # Keep every coefficient, including those tiny diagonals. This
                # surrogate contains only the bulk DIAGONAL plus original J and
                # the full current load tangent; no full bulk K is assembled.
                # Its sole output is positive invertible coordinate units.
                # The actual exact operator, transpose, curvature, supports,
                # loads and ORIGINAL residual gate remain authoritative.
                magnitude=sparse.diags(abs(diagonal[free]),format='csr')
                if load_tangent is not None:magnitude=magnitude+abs(load_tangent[free][:,free])
                balanced=sparse.bmat([[magnitude,abs(j.T)],[abs(j),sparse.csr_matrix((count,count))]],format='csr')
                for _ in range(8):
                    check_deadline();norm=np.asarray(balanced.max(axis=1).toarray()).ravel()
                    factor=np.ones(size);nonzero=norm>0;factor[nonzero]=1/np.sqrt(norm[nonzero])
                    units*=factor;balanced=balanced.multiply(factor[:,None]).multiply(factor[None,:]).tocsr()
                    if not np.isfinite(units).all() or np.any(units<=0) or not np.isfinite(balanced.data).all():
                        raise ConvergenceError('Numerical coordinate equilibration overflow; original equations unchanged')
                trace[-1]['bulk_tangent_storage']='exact matrix-free operator'
                trace[-1]['coordinate_equilibration']='bulk diagonal, complete original J and full current load tangent; eight numerical congruences'
            else:
                approximate=sparse.bmat([[k,-j.T],[-j,sparse.csr_matrix((count,count))]],format='csr')
                balanced=abs(approximate)
                for _ in range(8):
                    norm=np.asarray(balanced.max(axis=1).toarray()).ravel()
                    factor=np.ones(size);nonzero=norm>0;factor[nonzero]=1/np.sqrt(norm[nonzero])
                    units*=factor;balanced=balanced.multiply(factor[:,None]).multiply(factor[None,:]).tocsr()
            change,step_info=consistent_step(operator,rhs,deadline,rtol=krylov_rtol,max_iterations=singular_max_iterations,coordinate_scale=units)
            info=0;trace[-1]['consistent_step']=step_info
        else:
            preconditioner=sparse.bmat([[k,-j.T],[-j,sparse.csr_matrix((count,count))]],format='csc')
            check_deadline()
            try:factor=splu(preconditioner)
            except RuntimeError as exc:raise ConvergenceError('Unresolved rank/redundancy; no numerical support added') from exc
            check_deadline();M=LinearOperator((size,size),matvec=factor.solve,dtype=float)
            change,info=gmres(operator,rhs,M=M,rtol=krylov_rtol,atol=1e-13,
                              restart=restart,maxiter=krylov_cycles,callback=krylov_callback,callback_type='pr_norm')
        residual=float(np.linalg.norm(product(change)-rhs))
        if info!=0 or not np.isfinite(change).all() or residual>max(1e-11,krylov_rtol*np.linalg.norm(rhs)*2):
            raise ConvergenceError('Exact KKT Krylov residual failed')
        trace[-1].update(krylov_iterations=len(history),exact_linear_residual=residual,
                         sparse_preconditioner_nnz=int(preconditioner.nnz) if preconditioner is not None else None)
        merit=float(np.linalg.norm(np.r_[force[free]/scale,g]));accepted=False
        for half in range(20):
            alpha=2.**-half;x=u.copy();x[free]+=alpha*change[:len(free)];trial_lam=lam+alpha*change[len(free):]
            try:_,_,tg,tf,_,_=evaluate(x,trial_lam,False)
            except (ValueError,ArithmeticError):continue
            if np.linalg.norm(np.r_[tf[free]/scale,tg])<=(1-1e-4*alpha)*merit:
                u=x;lam=trial_lam;accepted=True;trace[-1]['line_step']=alpha;break
        if not accepted:raise ConvergenceError('Sparse exact-interface line search exhausted')
    raise ConvergenceError('Sparse exact-interface iteration cap')
