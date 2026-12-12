"""Exact smooth skew-edge contact geometry and parent-FE derivatives.

Complements point/face contact. Endpoints and parallel edges are different
branches and are rejected explicitly. A gap derivative alone does not prove
that the normal belongs to both solids' admissible outward normal cones.
That feature/active-contact test must precede use as a mechanical constraint.
"""
import numpy as np


def _edge_geometry(points,orientation,*,interior_margin,parallel_sine_min,algebraic_trial):
    x=np.asarray(points,float)
    if x.shape!=(4,3) or not np.isfinite(x).all() or orientation not in (-1,1):
        raise ValueError('Four finite edge endpoints and explicit fixed orientation required')
    if not 0<interior_margin<.5 or not 0<parallel_sine_min<1:raise ValueError('Explicit positive branch tolerances required')
    a,b,c,d=x;e=b-a;f=d-c;r=a-c;cross=np.cross(e,f);den=np.linalg.norm(cross)
    ee=float(e@e);ff=float(f@f);ef=float(e@f)
    if min(ee,ff)<=1e-24 or den<=parallel_sine_min*np.sqrt(ee*ff):
        raise ValueError('Parallel/degenerate edge branch is unsupported')
    M=np.array([[ee,-ef],[-ef,ff]]);rhs=np.array([-e@r,f@r]);s,t=np.linalg.solve(M,rhs)
    finite=min(s,t,1-s,1-t)>interior_margin
    if not finite and not algebraic_trial:raise ValueError('Closest point is not in both edge interiors')
    n=orientation*cross/den;gap=float(n@r);weights=np.array([1-s,s,-(1-t),-t]);gradient=(weights[:,None]*n).ravel()
    def product(direction):
        z=np.asarray(direction,float)
        if z.shape!=(12,) or not np.isfinite(z).all():raise ValueError('Finite endpoint perturbation required')
        da,db,dc,dd=z.reshape(4,3);de=db-da;df=dd-dc;dr=da-dc
        dM=np.array([[2*e@de,-(de@f+e@df)],[-(de@f+e@df),2*f@df]])
        drhs=np.array([-de@r-e@dr,df@r+f@dr]);ds,dt=np.linalg.solve(M,drhs-dM@np.array([s,t]))
        dw=np.array([-ds,ds,dt,-dt]);dn=orientation*(np.eye(3)-np.outer(n,n))@(np.cross(de,f)+np.cross(e,df))/den
        return (dw[:,None]*n+weights[:,None]*dn).ravel()
    H=np.column_stack([product(z) for z in np.eye(12)])
    if np.max(abs(H-H.T))>1e-8*max(1.,np.max(abs(H))):raise ArithmeticError('Edge gap Hessian symmetry failed')
    return dict(gap_mm=gap,gradient=gradient,hessian=H,normal=n,edge_parameters=np.array([s,t]),
        closest_points_mm=np.array([a+s*e,c+t*f]),normal_cones_verified=False,
        algebraic_trial_only=algebraic_trial,both_finite_edges_verified=bool(finite and not algebraic_trial),
        continuous_surface_contact_certified=False,no_initial_gap_subtraction=True)


def edge_gap(points,orientation,*,interior_margin=1e-10,parallel_sine_min=1e-6):
    """Original strict finite-interior branch; all physical gates unchanged."""
    return _edge_geometry(points,orientation,interior_margin=interior_margin,
        parallel_sine_min=parallel_sine_min,algebraic_trial=False)


def edge_gap_trial(points,orientation,*,interior_margin=1e-10,parallel_sine_min=1e-6):
    """Smooth supporting-LINE differential for algebraic trial/search only.

    Endpoint parameters may leave the original finite segments. This never
    certifies finite engagement, cones, forces, release or nonpenetration.
    Parallel and degenerate lines still reject. Final physical use MUST call
    edge_gap and both original solid-cone validators without changed margins.
    """
    return _edge_geometry(points,orientation,interior_margin=interior_margin,
        parallel_sine_min=parallel_sine_min,algebraic_trial=True)


def material_edges(current,endpoint_nodes,endpoint_weights,orientation):
    """Compose the four exact affine endpoint interpolants with material DOFs."""
    current=np.asarray(current,float);nodes=np.asarray(endpoint_nodes);weights=np.asarray(endpoint_weights,float)
    if current.ndim!=2 or current.shape[1]!=3 or not np.isfinite(current).all():raise ValueError('Finite material positions required')
    if nodes.ndim!=2 or nodes.shape[0]!=4 or nodes.dtype.kind not in 'iu' or not nodes.size or nodes.min()<0 or nodes.max()>=len(current):
        raise ValueError('Four parent-node rows required')
    if weights.shape!=nodes.shape or not np.isfinite(weights).all() or weights.min()<-1e-12 or np.max(abs(weights.sum(axis=1)-1))>1e-12:
        raise ValueError('Convex endpoint material interpolation required')
    if any(len(set(row))!=len(row) for row in nodes) or np.intersect1d(nodes[:2].ravel(),nodes[2:].ravel()).size:
        raise ValueError('Contact bodies must not share material nodes')
    points=np.einsum('ij,ijk->ik',weights,current[nodes]);r=edge_gap(points,orientation)
    unique=np.unique(nodes);S=np.zeros((4,len(unique)))
    for i in range(4):S[i,np.searchsorted(unique,nodes[i])]=weights[i]
    B=np.kron(S,np.eye(3));r.update(columns=(3*unique[:,None]+np.arange(3)).ravel(),
        gradient=r['gradient']@B,hessian=B.T@r['hessian']@B)
    return r
