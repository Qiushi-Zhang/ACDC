"""Current-geometry finite facet contact primitives, development only.

No penalty, preload, bonded constraint or force is fabricated. Contact points
may migrate between material triangles. Edge/vertex projections remain explicit
nonsmooth branches and cannot be used as smooth face constraints. The caller
must establish outward orientation, finite surface coverage and complementarity.
This module does not establish an assembly equilibrium or a strength verdict.
"""
import numpy as np


def _geometry(point, triangle):
    p=np.asarray(point,float);v=np.asarray(triangle,float)
    if p.shape!=(3,) or v.shape!=(3,3) or not np.isfinite(np.r_[p,v.ravel()]).all():
        raise ValueError('Finite point and triangle coordinates required')
    e=(v[1:]-v[0]).T;cross=np.cross(e[:,0],e[:,1]);area2=np.linalg.norm(cross)
    scale=float(np.max(np.linalg.norm(v[:,None]-v[None,:],axis=2)))
    if scale==0 or area2<=1e-12*scale**2:raise ValueError('Degenerate current contact facet')
    n=cross/area2;G=e.T@e
    beta12=np.linalg.solve(G,e.T@(p-v[0]));beta=np.r_[1-beta12.sum(),beta12]
    return p,v,e,n,area2,G,beta


def face_gap(point,triangle,*,interior_margin=1e-10):
    """Signed gap, exact gradient and Hessian on a unique face interior.

    Coordinates are [slave point, master vertex0, vertex1, vertex2]. Normal
    orientation follows master ordering. Positive gap is separation only after
    the caller has independently bound that ordering to an outward surface.
    Master normal, projected barycentric location and reactions all update.
    """
    if not np.isfinite(interior_margin) or interior_margin<0:raise ValueError('Invalid interior margin')
    result=plane_gap_trial(point,triangle)
    if result['barycentric'].min()<=interior_margin:raise ValueError('Projection is on an edge, vertex or outside the finite face')
    return dict(result,branch='FACE_INTERIOR',finite_face_verified=True)


def plane_gap_trial(point,triangle):
    """Algebraic supporting-plane differential, never contact admissibility.

    Nonlinear trial iterates can leave a finite triangle or a source normal
    cone. This extension computes derivatives there but explicitly certifies
    neither a finite face nor a physically admissible contact. Callers must
    independently accept the final finite-surface and normal-cone branch.
    """
    p,v,e,n,area2,G,beta=_geometry(point,triangle)
    gap=float(n@(p-v[0]));jac=np.outer(np.r_[1.,-beta],n).ravel()
    eye=np.eye(12).reshape(4,3,12);dp,da,db,dc=eye
    de=np.stack((db-da,dc-da),axis=1)
    dv=np.cross((db-da).T,e[:,1])+np.cross(e[:,0],(dc-da).T)
    dn=(np.eye(3)-np.outer(n,n))@dv.T/area2
    dG=np.einsum('ikj,il->klj',de,e)+np.einsum('ik,ilj->klj',e,de)
    drhs=np.einsum('ikj,i->kj',de,p-v[0])+e.T@(dp-da)
    db12=np.linalg.solve(G,drhs-np.einsum('klj,l->kj',dG,beta[1:]))
    dbeta=np.vstack((-db12.sum(axis=0),db12))
    h=np.empty((4,3,12));h[0]=dn
    for i in range(3):h[i+1]=-beta[i]*dn-n[:,None]*dbeta[i]
    H=h.reshape(12,12)
    if np.max(abs(H-H.T))>1e-8*max(1.,np.linalg.norm(H)):
        raise ArithmeticError('Contact Hessian lacks variational symmetry')
    return dict(gap_mm=gap,normal=n,barycentric=beta,projected_point=beta@v,
                gradient=jac,hessian=H,branch='SUPPORTING_PLANE_TRIAL_ONLY',finite_face_verified=False)


def closest_point(point,triangle):
    """Exact Euclidean closest point on a closed planar triangle."""
    p,v,e,n,area2,G,beta=_geometry(point,triangle)
    candidates=[]
    if beta.min()>=0:candidates.append((beta@v,beta))
    for i,j in ((0,1),(1,2),(2,0)):
        d=v[j]-v[i];t=np.clip((p-v[i])@d/(d@d),0.,1.)
        b=np.zeros(3);b[i]=1-t;b[j]=t;candidates.append((b@v,b))
    q,b=min(candidates,key=lambda row:float(np.sum((row[0]-p)**2)))
    zeros=int(np.count_nonzero(b<=1e-10))
    return dict(point=q,barycentric=b,distance_mm=float(np.linalg.norm(p-q)),normal=n,
                branch='FACE_INTERIOR' if not zeros else ('EDGE' if zeros==1 else 'VERTEX'))


def project_surface(point,triangles,*,tie_tolerance_mm=1e-10):
    """Search the entire supplied finite patch; no fixed facet association.

    Surface extent is exactly the supplied facets. No extrapolated infinite
    plane or hidden padding is used. Ambiguous/nonsmooth minima are explicit.
    """
    triangles=np.asarray(triangles,float)
    if triangles.ndim!=3 or triangles.shape[1:]!=(3,3) or not len(triangles):
        raise ValueError('A nonempty finite triangular surface is required')
    if not np.isfinite(tie_tolerance_mm) or tie_tolerance_mm<0:raise ValueError('Invalid tie tolerance')
    rows=[closest_point(point,v) for v in triangles];best=min(r['distance_mm'] for r in rows)
    indices=[i for i,r in enumerate(rows) if r['distance_mm']<=best+tie_tolerance_mm]
    i=indices[0];row=rows[i].copy();row['facet_index']=i;row['tied_facets']=indices
    row['smooth_unique']=len(indices)==1 and row['branch']=='FACE_INTERIOR'
    row['scope']='Finite supplied facets only; no contact law, surface coverage or strength certification'
    return row


def complementarity(gaps,compressive_forces,*,gap_tolerance_mm,force_tolerance_N):
    """Audit independently supplied unilateral normal contact reactions.

    Multipliers are forces, not pressures. Numerical tolerances must be supplied
    explicitly by a validated solver contract. Rejected reactions are never
    clipped or silently made compressive.
    """
    g=np.asarray(gaps,float);f=np.asarray(compressive_forces,float)
    if g.shape!=f.shape or g.ndim!=1 or not len(g) or not np.isfinite(np.r_[g,f]).all():raise ValueError('Finite contact gaps and forces required')
    if min(gap_tolerance_mm,force_tolerance_N)<=0 or not np.isfinite([gap_tolerance_mm,force_tolerance_N]).all():raise ValueError('Explicit positive tolerances required')
    feasible=g>=-gap_tolerance_mm;compressive=f>=-force_tolerance_N
    inactive=(f<=force_tolerance_N);closed=(np.abs(g)<=gap_tolerance_mm)
    valid=feasible&compressive&(inactive|closed)
    return dict(valid=bool(valid.all()),valid_rows=valid,penetration_rows=np.flatnonzero(~feasible),
                tensile_rows=np.flatnonzero(~compressive),force_across_open_gap_rows=np.flatnonzero(~(inactive|closed)))
