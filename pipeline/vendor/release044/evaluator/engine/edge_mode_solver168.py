"""Finite branch/refine solver for unions of local contact half-spaces.

A split uses all certified separating normal rays at an actual locus point.
Branches cover the complete feasible set. A branch cannot contribute its row
to the global unilateral matrix. Full-locus extrema certify every witness.
Resource exhaustion is unknown, never an engineering failure.
"""
import time
import numpy as np
from scipy.optimize import OptimizeResult
from edge_mode_oracle168 import extremum

def solve(c,A,b,U,ordinary,edges,linear_solve,*,tolerance=1e-7,max_rounds=64,max_seconds=30):
    c=np.asarray(c,float);n=len(c);A=np.asarray(A,float).reshape(-1,n);b=np.asarray(b,float)
    common=[np.asarray(r,float) for r in U];stack=[[]];begun=time.monotonic()
    rounds=0;cuts=[];best=None;branches=0
    def finish(result,maximum=0.):
        result.contact_rounds=rounds;result.contact_cuts=cuts
        result.contact_maximum=maximum;result.edge_mode_branches=branches
        result.edge_loci_verified=len(edges)
        return result
    while stack:
        remaining=max_seconds-(time.monotonic()-begun)
        if remaining<=0 or rounds>=max_rounds:raise ArithmeticError('Edge contact branch/refinement cap; no accepted result')
        branch=stack.pop();branches+=1
        result=linear_solve(c,A,b,common+branch,ordinary,tolerance=tolerance,max_rounds=max_rounds-rounds,max_seconds=remaining)
        rounds+=result.contact_rounds;cuts.extend(result.contact_cuts)
        # Ordinary patch rows are globally necessary; mode-branch rows are not.
        for item in result.contact_cuts:
            row=np.asarray(item['row'],float)
            if not any(np.array_equal(row,r) for r in common):common.append(row)
        if result.status==2:continue
        if result.status==0 and best is not None and result.fun>=best.fun:continue
        if result.status==3:
            base=np.asarray(result.contact_base,float);ray=np.asarray(result.contact_recession,float)
            checks=[extremum(p,base,ray) for p in edges]
        elif result.status==0:checks=[extremum(p,result.x) for p in edges]
        else:raise ArithmeticError('Edge branch LP undecided')
        index=max(range(len(checks)),key=lambda i:checks[i][0]);value,alternatives,t=checks[index]
        if value<=tolerance:
            if result.status==3:return finish(result,value)
            result.edge_mode_witness=dict(complete_loci=len(edges),maximum_violation=value)
            best=result
            if not np.any(c):return finish(best,value)
            continue
        # All alternative rows are valid disjuncts at this complete-locus point.
        # Preserve every one, never replace the union by simultaneous locks.
        pushed=0
        for row in alternatives:
            if any(np.array_equal(row,r) for r in common+branch):
                raise ArithmeticError('Repeated violated edge mode; numerical witness invalid')
            stack.append(branch+[row]);pushed+=1
        if not pushed:raise ArithmeticError('No certified separating mode')
    if best is not None:return finish(best,getattr(best,'edge_mode_witness',{}).get('maximum_violation',0.))
    return finish(OptimizeResult(status=2,message='All complete edge-mode branches infeasible',success=False))
