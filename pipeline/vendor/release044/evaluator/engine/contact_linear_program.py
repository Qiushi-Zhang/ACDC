"""Bounded LP outer approximation with independently checked full contacts.

Every added row is a real original boundary point. Infeasibility of necessary
rows proves infeasibility of the full contact set. A feasible point is accepted
only after complete analytic boundary extrema pass. An unbounded LP alone is
insufficient: independently certify a homogeneous full-contact recession ray.
"""
import time
import numpy as np
from scipy.optimize import linprog
from planar_patch_oracle import extremum

def solve_linear(c,A,b,U,patches,*,tolerance=1e-7,max_rounds=64,max_seconds=30):
    c=np.asarray(c,float);A=np.asarray(A,float).reshape(-1,len(c));b=np.asarray(b,float)
    rows=[np.asarray(r,float) for r in U];cuts=[];start=time.monotonic();rounds=0;recovery=[]
    def run(objective,eq,rhs,allow_ray):
        nonlocal rounds
        while rounds<max_rounds and time.monotonic()-start<max_seconds:
            rounds+=1;ub=np.asarray(rows).reshape(-1,len(c))
            kw=dict(A_eq=eq,b_eq=rhs,A_ub=ub if len(ub) else None,b_ub=np.zeros(len(ub)) if len(ub) else None,
                bounds=[(None,None)]*len(c),options={'primal_feasibility_tolerance':1e-9,'dual_feasibility_tolerance':1e-9})
            result=linprog(objective,method='highs',**kw)
            def residual(r):
                if r.status!=0 or r.x is None or not np.isfinite(r.x).all():return float('inf')
                return max(float(np.max(np.abs(eq@r.x-rhs))) if len(eq) else 0.,float(max([0.]+list(ub@r.x))))
            if result.status not in (0,2,3) or result.status==0 and residual(result)>tolerance:
                kw['options']['presolve']=False;result=linprog(objective,method='highs-ds',**kw)
            if result.status not in (0,2,3) or result.status==0 and residual(result)>tolerance:
                # A positive power-of-two row scaling preserves every equation
                # and inequality. Some kernels otherwise lose small coefficients.
                # Recover only an optimal witness verified in ORIGINAL units;
                # scaled infeasible/unbounded statuses are never new conclusions.
                for scale in (16.,1024.,1048576.):
                    if time.monotonic()-start>=max_seconds:break
                    scaled=dict(kw,A_eq=eq*scale,b_eq=rhs*scale,
                        A_ub=ub*scale if len(ub) else None,
                        options=dict(kw['options'],presolve=True))
                    if not all(np.isfinite(scaled[k]).all() for k in ('A_eq','b_eq')):continue
                    if scaled['A_ub'] is not None and not np.isfinite(scaled['A_ub']).all():continue
                    proposed=linprog(objective,method='highs',**scaled)
                    error=residual(proposed)
                    recovery.append(dict(round=rounds,scale=scale,status=int(proposed.status),
                        original_residual=error if np.isfinite(error) else None))
                    if proposed.status==0 and error<=tolerance:
                        result=proposed;break
            if result.status==2:return result
            if result.status==3:
                if not allow_ray or not np.any(objective):raise ArithmeticError('Unexpected unbounded feasibility problem')
                # Same homogeneous nonpenetration conditions apply to a ray.
                ray=run(np.zeros(len(c)),np.vstack([eq,-objective]),np.r_[np.zeros(len(rhs)),1.],False)
                if ray.status==2:continue  # New genuine rows invalidate the former LP ray; reoptimize.
                base=run(np.zeros(len(c)),eq,rhs,False)
                if base.status!=0:return base
                result.contact_recession=ray.x.tolist();result.contact_base=base.x.tolist()
                return result
            if result.status!=0 or residual(result)>tolerance:
                raise ArithmeticError('Contact LP failed original numerical validity checks')
            violations=[extremum(p,result.x) for p in patches]
            bad=[(v,r,p) for v,r,p in violations if v>tolerance]
            if not bad:
                result.contact_maximum=max([0.]+[v for v,_,_ in violations]);return result
            for value,row,point in bad:
                if any(np.array_equal(row,r) for r in rows):raise ArithmeticError('Repeated unsatisfied physical contact row')
                rows.append(row);cuts.append(dict(row=row.tolist(),boundary_point_local=point,proposal_violation=value))
        raise ArithmeticError('Complete-contact LP refinement cap; no accepted result')
    result=run(c,A,b,True);result.contact_cuts=cuts;result.contact_rounds=rounds
    result.contact_lp_recovery=recovery
    return result


def solve(c,A,b,U,patches,*,tolerance=1e-7,max_rounds=64,max_seconds=30):
    from edge_mode_oracle168 import MODEL
    edges=[p for p in patches if p.get('model')==MODEL]
    ordinary=[p for p in patches if p.get('model')!=MODEL]
    if not edges:return solve_linear(c,A,b,U,ordinary,tolerance=tolerance,max_rounds=max_rounds,max_seconds=max_seconds)
    from edge_mode_solver168 import solve as edge_solve
    return edge_solve(c,A,b,U,ordinary,edges,solve_linear,tolerance=tolerance,max_rounds=max_rounds,max_seconds=max_seconds)
