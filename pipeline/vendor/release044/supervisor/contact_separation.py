"""Sufficient separating-plane certificate for finite triangular surfaces.

Optimization only proposes a plane. Independent support evaluation on every
original vertex proves the bound on every barycentric surface point. Failure
to find a certificate means no certificate, never contact or interpenetration.
The stored nominal gap is never subtracted to manufacture initial contact.
"""
import numpy as np
from scipy.optimize import minimize
from scipy.spatial import ConvexHull


def _vertices(triangles):
    t=np.asarray(triangles,float)
    if t.ndim!=3 or t.shape[1:]!=(3,3) or not len(t) or not np.isfinite(t).all():raise ValueError('Finite triangles required')
    return np.unique(t.reshape(-1,3),axis=0)


def _extreme(v):
    center=v.mean(axis=0);_,s,V=np.linalg.svd(v-center,full_matrices=False)
    if len(v)<3 or s[1]<=1e-12*max(1.,s[0]):raise ValueError('Surface has no finite area')
    rank=3 if s[2]>1e-10*s[0] else 2
    coords=(v-center)@V[:rank].T
    return v[ConvexHull(coords).vertices]


def verify(triangles_a,triangles_b,normal,roundoff_margin_mm=1e-9):
    a=_vertices(triangles_a);b=_vertices(triangles_b);n=np.asarray(normal,float)
    if n.shape!=(3,) or not np.isfinite(n).all() or abs(np.linalg.norm(n)-1)>1e-10:raise ValueError('Unit separating normal required')
    if not np.isfinite(roundoff_margin_mm) or roundoff_margin_mm<=0:raise ValueError('Explicit numerical margin required')
    lo=float(np.min(a@n));hi=float(np.max(b@n));raw=lo-hi;lower=raw-roundoff_margin_mm
    return dict(separated=lower>0,normal=n.tolist(),minimum_a_projection_mm=lo,maximum_b_projection_mm=hi,
                certified_distance_lower_bound_mm=lower if lower>0 else None,raw_separation_mm=raw,
                roundoff_margin_mm=roundoff_margin_mm,original_vertices_checked=[len(a),len(b)],
                scope='All points on supplied finite facets by convex barycentric interpolation; not all assembly surfaces')


def propose(triangles_a,triangles_b):
    a=_extreme(_vertices(triangles_a));b=_extreme(_vertices(triangles_b))
    m=len(a);n=len(b);M=np.c_[a.T,-b.T]
    w=np.r_[np.full(m,1/m),np.full(n,1/n)]
    C=np.zeros((2,m+n));C[0,:m]=1;C[1,m:]=1
    fit=minimize(lambda x:.5*np.sum((M@x)**2),w,jac=lambda x:M.T@(M@x),method='SLSQP',
                 bounds=[(0.,1.)]*(m+n),constraints=[dict(type='eq',fun=lambda x:C@x-1,jac=lambda x:C)],
                 options=dict(ftol=1e-13,maxiter=300))
    d=M@fit.x;norm=float(np.linalg.norm(d))
    if norm<1e-12:return dict(separated=False,reason='No nonzero candidate separating vector',optimizer_success=bool(fit.success))
    certificate=verify(triangles_a,triangles_b,d/norm)
    certificate['optimizer_success']=bool(fit.success)
    certificate['optimizer_message']=str(fit.message)
    certificate['optimizer_is_not_certificate']=True
    return certificate
