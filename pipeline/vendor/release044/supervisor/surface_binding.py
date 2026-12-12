"""Bind clipped contact facets to original C3D4 boundary topology."""
import numpy as np


def orient_boundary(xyz,tets,vertices,barycentric,parents):
    xyz=np.asarray(xyz,float);tets=np.asarray(tets);v=np.asarray(vertices,float).copy()
    b=np.asarray(barycentric,float).copy();parents=np.asarray(parents)
    if xyz.ndim!=2 or xyz.shape[1]!=3 or tets.ndim!=2 or tets.shape[1]!=4 or tets.dtype.kind not in 'iu':raise ValueError('Invalid volume mesh')
    if v.ndim!=3 or v.shape[1:]!=(3,3) or not len(v) or b.shape!=v.shape or parents.shape!=(len(v),3) or parents.dtype.kind not in 'iu':raise ValueError('Invalid finite surface interpolation')
    if not np.isfinite(xyz).all() or not np.isfinite(v).all() or not np.isfinite(b).all() or b.min() < -1e-12 or not np.allclose(b.sum(axis=2),1,rtol=0,atol=1e-12):raise ValueError('Invalid finite shape functions')
    if parents.min()<0 or parents.max()>=len(xyz) or tets.min()<0 or tets.max()>=len(xyz):raise ValueError('Node reference outside volume mesh')
    reconstructed=np.einsum('fij,fjk->fik',b,xyz[parents])
    if not np.allclose(reconstructed,v,rtol=0,atol=1e-9):raise ValueError('Surface differs from parent material geometry')
    cache={};owners=[];flipped=0
    for i,nodes in enumerate(parents):
        key=tuple(sorted(nodes.tolist()))
        if len(set(key))!=3:raise ValueError('Repeated face node')
        if key not in cache:
            matches=np.flatnonzero(np.isin(tets,nodes).sum(axis=1)==3)
            if len(matches)!=1:raise ValueError('Contact face lacks unique volume boundary owner')
            cache[key]=int(matches[0])
        owner=cache[key];owners.append(owner)
        normal=np.cross(v[i,1]-v[i,0],v[i,2]-v[i,0]);size=np.linalg.norm(normal)
        if size<=1e-14:raise ValueError('Degenerate clipped facet')
        inward=float(normal@(xyz[tets[owner]].mean(axis=0)-v[i].mean(axis=0)))
        if abs(inward)<=1e-14*size:raise ValueError('Uncertain outward orientation')
        if inward>0:v[i]=v[i,[0,2,1]];b[i]=b[i,[0,2,1]];flipped+=1
    return dict(vertices=v,barycentric=b,parents=parents.copy(),owner_tets=np.array(owners),flipped_facets=flipped,
                outward_orientation='Bound to unique original adjacent volume element')


def current_facets(binding,current_nodes):
    current=np.asarray(current_nodes,float);parents=binding['parents']
    if current.ndim!=2 or current.shape[1]!=3 or not np.isfinite(current).all() or parents.max()>=len(current):raise ValueError('Invalid current nodes')
    return np.einsum('fij,fjk->fik',binding['barycentric'],current[parents])
