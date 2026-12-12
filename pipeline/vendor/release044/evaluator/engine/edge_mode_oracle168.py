"""Complete analytic line/arc contact-mode oracle, no CAD sampling.

Each locus permits ANY separating normal at each point. Different material
component pairs are separate mandatory records. Max(min(normal velocities))
is therefore the exact first-order violation for that record, not an average
normal or intersection of all possible supporting planes.
"""
import math
import numpy as np

MODEL='material-edge-modes168-v1'

def rows(p,t):
    c=np.asarray(p['mode_coefficients'],float)
    if p['kind']=='circle':weights=np.array([1.,math.cos(t),math.sin(t)])
    elif p['kind']=='line':weights=np.array([1.,t])
    elif p['kind']=='point':weights=np.ones(1)
    else:raise ValueError('Unimplemented edge parameterization')
    result=np.einsum('kjn,j->kn',c,weights)
    if not np.isfinite(result).all():raise ArithmeticError('Nonfinite edge rows')
    return result

def parameters(p,functions):
    """All extrema and ordering changes of a finite affine/harmonic family."""
    lo,hi=p['parameters'];f=np.asarray(functions,float);out=[float(lo),float(hi)]
    if p['kind']=='point':return [0.]
    if hi<=lo:raise ValueError('Empty edge interval')
    def include(t):
        if lo-1e-12<=t<=hi+1e-12:out.append(float(min(hi,max(lo,t))))
    if p['kind']=='circle':
        if hi-lo>2*math.pi+1e-8:raise ValueError('Arc exceeds one circle')
        for a,b,c in f:
            peak=math.atan2(c,b)
            for k in range(math.floor((lo-peak)/math.pi)-1,math.ceil((hi-peak)/math.pi)+2):include(peak+k*math.pi)
        for i,g in enumerate(f):
            for h in f[i+1:]:
                a,b,c=g-h;r=math.hypot(b,c)
                if r<=1e-14:continue
                q=-a/r
                if q < -1-1e-12 or q > 1+1e-12:continue
                phase=math.atan2(c,b);angle=math.acos(max(-1.,min(1.,q)))
                for base in (phase-angle,phase+angle):
                    for k in range(math.floor((lo-base)/(2*math.pi))-1,math.ceil((hi-base)/(2*math.pi))+2):include(base+2*math.pi*k)
    elif p['kind']=='line':
        for i,g in enumerate(f):
            for h in f[i+1:]:
                a,b=g-h
                if abs(b)>1e-14:include(-a/b)
    else:raise ValueError('Unknown edge kind')
    return sorted(set(out))

def extremum(p,x,ray=None):
    c=np.asarray(p['mode_coefficients'],float);x=np.asarray(x,float)
    values=np.einsum('kjn,n->kj',c,x)
    other=np.einsum('kjn,n->kj',c,np.asarray(ray,float)) if ray is not None else None
    family=values if other is None else np.concatenate([values,other])
    best=None
    for t in parameters(p,family):
        r=rows(p,t);v=r@x
        # If each locus has some common nonpositive mode for base and ray,
        # that mode stays nonpositive at every nonnegative distance on the ray.
        if ray is not None:v=np.maximum(v,r@ray)
        score=float(np.min(v))
        if best is None or score>best[0]:best=(score,r,float(t))
    return best
