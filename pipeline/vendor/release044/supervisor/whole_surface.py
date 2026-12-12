"""Complete original tetrahedral boundaries and finite-triangle distance.

This covers whole discrete mesh boundaries, not just nominal contact patches.
It is geometric evidence only: no gap is offset, no initial contact assumed,
and positive boundary distance does not exclude containment of one solid.
Mesh/CAD approximation and loaded contact laws remain separate obligations.
"""
import time
import numpy as np
from scipy.spatial import cKDTree


def boundary(xyz,tets,supplied_triangles=None):
    x=np.asarray(xyz,float);t=np.asarray(tets)
    if (x.ndim!=2 or x.shape[1]!=3 or not np.isfinite(x).all() or
        t.ndim!=2 or t.shape[1]!=4 or not len(t) or t.dtype.kind not in 'iu' or
        t.min()<0 or t.max()>=len(x)):raise ValueError('Invalid volume mesh')
    if np.any(np.diff(np.sort(t,axis=1),axis=1)==0):raise ValueError('Repeated tetrahedron node')
    faces=t[:,np.array([[1,2,3],[0,2,3],[0,1,3],[0,1,2]])].reshape(-1,3)
    owners=np.repeat(np.arange(len(t)),4)
    canonical,first,count=np.unique(np.sort(faces,axis=1),axis=0,return_index=True,return_counts=True)
    if count.max()>2:raise ValueError('Nonmanifold volume adjacency')
    indexes=first[count==1];f=faces[indexes].copy();o=owners[indexes]
    if not len(f):raise ValueError('Empty volume boundary')
    if supplied_triangles is not None:
        s=np.asarray(supplied_triangles)
        if s.ndim!=2 or s.shape[1]!=3 or s.dtype.kind not in 'iu':raise ValueError('Invalid supplied surface mesh')
        ss=np.unique(np.sort(s,axis=1),axis=0)
        if len(ss)!=len(s) or not np.array_equal(ss,canonical[count==1]):
            raise ValueError('Supplied surface omits or adds volume boundary faces')
    v=x[f];norm=np.cross(v[:,1]-v[:,0],v[:,2]-v[:,0])
    inward=np.einsum('ij,ij->i',norm,x[t[o]].mean(axis=1)-v.mean(axis=1))
    if np.any(abs(inward)<1e-14*np.linalg.norm(norm,axis=1)):
        raise ValueError('Degenerate boundary volume orientation')
    flip=inward>0;f[flip]=f[flip][:,[0,2,1]];v=x[f]
    edges=f[:,np.array([[0,1],[1,2],[2,0]])].reshape(-1,2)
    _,inverse,counts=np.unique(np.sort(edges,axis=1),axis=0,return_inverse=True,return_counts=True)
    if not np.all(counts==2):raise ValueError('Boundary is not a closed two-manifold')
    orientation=np.zeros(len(counts),int);np.add.at(orientation,inverse,np.where(edges[:,0]<edges[:,1],1,-1))
    if np.any(orientation):raise ValueError('Inconsistent boundary orientation')
    # Translation-independent divergence volume and independent tetra volumes.
    origin=x.mean(axis=0);w=v-origin
    surface_volume=float(np.einsum('ij,ij->i',w[:,0],np.cross(w[:,1],w[:,2])).sum()/6)
    p=x[t];volume=float(abs(np.linalg.det(np.swapaxes(p[:,1:]-p[:,:1],1,2))).sum()/6)
    if not np.isclose(surface_volume,volume,rtol=1e-10,atol=1e-10):
        raise ValueError('Boundary/volume orientation or overlap mismatch')
    return dict(nodes=f,owner_tets=o,vertices=v,all_boundary_faces_accounted=True,
                surface_volume_mm3=surface_volume,tetra_volume_mm3=volume,
                closed_oriented_two_manifold=True)


def _point_segment(p,a,b):
    d=b-a;den=np.einsum('ij,ij->i',d,d)
    if np.any(den<=1e-26):raise ValueError('Degenerate edge')
    s=np.clip(np.einsum('ij,ij->i',p-a,d)/den,0,1)
    return np.sum((p-a-s[:,None]*d)**2,axis=1)


def _plane_barycentric(p,v):
    a=v[:,1]-v[:,0];b=v[:,2]-v[:,0];d=p-v[:,0]
    aa=np.sum(a*a,axis=1);bb=np.sum(b*b,axis=1);ab=np.sum(a*b,axis=1)
    da=np.sum(d*a,axis=1);db=np.sum(d*b,axis=1);den=aa*bb-ab*ab
    if np.any(den<=1e-24*aa*bb):raise ValueError('Degenerate triangle')
    s=(bb*da-ab*db)/den;t=(aa*db-ab*da)/den
    return np.stack((1-s-t,s,t),axis=1)


def _point_triangle(p,v):
    bary=_plane_barycentric(p,v);projection=np.einsum('ij,ijk->ik',bary,v)
    dist=np.sum((p-projection)**2,axis=1)
    dist[bary.min(axis=1)<0]=np.inf
    for i,j in ((0,1),(1,2),(2,0)):dist=np.minimum(dist,_point_segment(p,v[:,i],v[:,j]))
    return dist


def _segments(a,b,c,d):
    u=b-a;v=d-c;w=a-c
    aa=np.sum(u*u,axis=1);bb=np.sum(u*v,axis=1);cc=np.sum(v*v,axis=1)
    dd=np.sum(u*w,axis=1);ee=np.sum(v*w,axis=1);den=aa*cc-bb*bb
    safe=den>1e-14*aa*cc;div=np.where(safe,den,1.)
    s=(bb*ee-cc*dd)/div;t=(aa*ee-bb*dd)/div
    interior=safe&(s>=0)&(s<=1)&(t>=0)&(t<=1)
    distance=np.sum((w+s[:,None]*u-t[:,None]*v)**2,axis=1)
    distance[~interior]=np.inf
    for p,q,r in ((a,c,d),(b,c,d),(c,a,b),(d,a,b)):
        distance=np.minimum(distance,_point_segment(p,q,r))
    return distance


def _pierces(a,b,v):
    n=np.cross(v[:,1]-v[:,0],v[:,2]-v[:,0]);direction=b-a
    den=np.sum(n*direction,axis=1);num=np.sum(n*(v[:,0]-a),axis=1)
    safe=abs(den)>1e-14*np.linalg.norm(n,axis=1)*np.linalg.norm(direction,axis=1)
    fraction=num/np.where(safe,den,1.)
    p=a+fraction[:,None]*direction;bary=_plane_barycentric(p,v)
    return safe&(fraction>=0)&(fraction<=1)&(bary.min(axis=1)>=-1e-12)


def triangle_distances(a,b):
    """Minimum Euclidean distances for matching pairs of closed triangles.

    Explicitly includes interior edge/face intersections; vertex-only and
    edge/edge-only shortcuts would miss transverse interpenetrations.
    """
    a=np.asarray(a,float);b=np.asarray(b,float)
    if a.shape!=b.shape or a.ndim!=3 or a.shape[1:]!=(3,3) or not np.isfinite(np.r_[a.ravel(),b.ravel()]).all():
        raise ValueError('Matching finite triangle arrays required')
    result=np.full(len(a),np.inf);edges=((0,1),(1,2),(2,0))
    for i in range(3):
        result=np.minimum(result,_point_triangle(a[:,i],b));result=np.minimum(result,_point_triangle(b[:,i],a))
    for i,j in edges:
        result[_pierces(a[:,i],a[:,j],b)|_pierces(b[:,i],b[:,j],a)]=0.
        for k,l in edges:result=np.minimum(result,_segments(a[:,i],a[:,j],b[:,k],b[:,l]))
    return np.sqrt(np.maximum(result,0))


def distance(a,b,deadline,*,max_pairs=2000000,margin_mm=1e-9):
    a=np.asarray(a,float);b=np.asarray(b,float)
    if any(v.ndim!=3 or v.shape[1:]!=(3,3) or not len(v) or not np.isfinite(v).all() for v in (a,b)):
        raise ValueError('Nonempty finite triangle surfaces required')
    if margin_mm<=0 or not np.isfinite(margin_mm):raise ValueError('Explicit positive pruning margin required')
    centers_a=a.mean(axis=1);centers_b=b.mean(axis=1)
    radius_a=np.linalg.norm(a-centers_a[:,None],axis=2).max(axis=1)
    radius_b=np.linalg.norm(b-centers_b[:,None],axis=2).max(axis=1)
    upper=float(cKDTree(b.reshape(-1,3)).query(a.reshape(-1,3))[0].min())
    tree=cKDTree(centers_b);best=upper;witness=None;tested=0;broad=0
    for start in range(0,len(a),256):
        if time.monotonic()>=deadline:raise TimeoutError('Whole surface search deadline')
        lists=tree.query_ball_point(centers_a[start:start+256],radius_a[start:start+256]+radius_b.max()+upper+margin_mm)
        ia=np.repeat(np.arange(start,start+len(lists)),[len(v) for v in lists])
        if not len(ia):continue
        ib=np.concatenate(lists).astype(int);broad+=len(ia)
        lower=np.linalg.norm(centers_a[ia]-centers_b[ib],axis=1)-radius_a[ia]-radius_b[ib]
        keep=lower<=upper+margin_mm;ia=ia[keep];ib=ib[keep]
        if tested+len(ia)>max_pairs:raise ValueError('Whole surface candidate limit exceeded; no coverage claim')
        for offset in range(0,len(ia),4096):
            if time.monotonic()>=deadline:raise TimeoutError('Whole surface narrow phase deadline')
            aa=ia[offset:offset+4096];bb=ib[offset:offset+4096];values=triangle_distances(a[aa],b[bb]);tested+=len(values)
            i=int(np.argmin(values))
            if witness is None or values[i]<best:best=float(values[i]);witness=[int(aa[i]),int(bb[i])]
    if witness is None:raise ArithmeticError('No finite closest-pair witness')
    return dict(minimum_boundary_distance_mm=best,closest_triangle_pair=witness,
                triangles=[len(a),len(b)],tested_triangle_pairs=tested,broad_phase_pairs=broad,
                total_triangle_pairs=len(a)*len(b),initial_vertex_upper_bound_mm=upper,
                conservative_sphere_pruning=True,pruning_margin_mm=margin_mm,
                all_boundary_triangle_pairs_covered=True,solid_containment_checked=False,
                CAD_exact_distance_certified=False,loaded_assembly_solved=False)
