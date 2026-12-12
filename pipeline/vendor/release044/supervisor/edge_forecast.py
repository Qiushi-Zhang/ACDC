"""All-near original skew-edge event proposals; never physical acceptance.

Does not discard a non-minimum edge pair because another point of the same
triangles already touches. Endpoint and parallel branches are counted and
excluded. Fixed endpoint distance cutoff is not all-time collision coverage.
Final root acceptance must use both original solid normal cones.
"""
import time
import numpy as np
from scipy.spatial import cKDTree
from .contact_features import FeatureSurface


def boundary_edges(s):
    f=s.faces;edges=np.sort(np.concatenate((f[:,[0,1]],f[:,[1,2]],f[:,[2,0]])),axis=1);unique,counts=np.unique(edges,axis=0,return_counts=True)
    if np.any(counts!=2):raise ValueError('Complete closed volume-bound edge topology required')
    return unique


def skew_edge_forecasts(current,end,names,make_contact,q0,q1,*,coupling,deadline,cutoff_mm,gap_floor_mm=1e-9,max_pairs=2000000):
    if len(current)!=2 or len(end)!=2 or len(names)!=2 or names[0]==names[1] or any(not isinstance(s,FeatureSurface) for s in [*current,*end]):raise ValueError('Two bound original surfaces and distinct names required')
    if not np.isfinite([deadline,cutoff_mm,gap_floor_mm]).all() or min(cutoff_mm,gap_floor_mm)<=0 or not isinstance(max_pairs,int) or max_pairs<=0:raise ValueError('Explicit bounded edge search required')
    edges=[boundary_edges(s) for s in current]
    for s,t in zip(current,end):
        if s.positions.shape!=t.positions.shape or not np.array_equal(s.faces,t.faces):raise ValueError('Original surface identity changed')
    av=current[0].positions[edges[0]];bv=current[1].positions[edges[1]];ca=av.mean(1);cb=bv.mean(1);ra=np.linalg.norm(av[:,1]-av[:,0],axis=1)/2;rb=np.linalg.norm(bv[:,1]-bv[:,0],axis=1)/2;tree=cKDTree(cb)
    counts=dict(broad_pairs=0,parallel_pairs=0,noninterior_pairs=0,near_skew_pairs=0,positive_gap_brackets=0);contacts=[];bindings=[];rejected=[]
    for start in range(0,len(av),256):
        if time.monotonic()>=deadline:raise TimeoutError('Skew-edge forecast deadline')
        lists=tree.query_ball_point(ca[start:start+256],ra[start:start+256]+rb.max()+cutoff_mm+1e-9);ia=np.repeat(np.arange(start,start+len(lists)),[len(v) for v in lists])
        if not len(ia):continue
        ib=np.concatenate(lists).astype(int);keep=np.linalg.norm(ca[ia]-cb[ib],axis=1)<=ra[ia]+rb[ib]+cutoff_mm+1e-9;ia,ib=ia[keep],ib[keep];counts['broad_pairs']+=len(ia)
        if counts['broad_pairs']>max_pairs:raise ValueError('Skew-edge pair cap')
        A=av[ia];B=bv[ib];e=A[:,1]-A[:,0];f=B[:,1]-B[:,0];r=A[:,0]-B[:,0];ee=np.einsum('ij,ij->i',e,e);ff=np.einsum('ij,ij->i',f,f);ef=np.einsum('ij,ij->i',e,f);er=np.einsum('ij,ij->i',e,r);fr=np.einsum('ij,ij->i',f,r);cross=np.cross(e,f);den=np.linalg.norm(cross,axis=1);ok=den>1e-6*np.sqrt(ee*ff);counts['parallel_pairs']+=int((~ok).sum());det=den**2
        s=np.divide(ef*fr-ff*er,det,out=np.zeros_like(det),where=ok);t=np.divide(ee*fr-ef*er,det,out=np.zeros_like(det),where=ok);interior=(np.minimum.reduce([s,t,1-s,1-t])>1e-10);counts['noninterior_pairs']+=int((ok&~interior).sum());ok &= interior
        gap=np.divide(np.einsum('ij,ij->i',cross,r),den,out=np.zeros_like(den),where=ok);near=ok&(abs(gap)<=cutoff_mm+1e-9);counts['near_skew_pairs']+=int(near.sum())
        for k in np.flatnonzero(near & (abs(gap)>gap_floor_mm)):
            binding=dict(kind='rigid_skew_edges',coupling=coupling,source_body=names[0],target_body=names[1],source_nodes=edges[0][ia[k]].tolist(),target_nodes=edges[1][ib[k]].tolist(),orientation=1 if gap[k]>0 else -1)
            try:
                c=make_contact(binding);g0=float(c.evaluate(q0,trial=True)['values_mm'][0]);g1=float(c.evaluate(q1,trial=True)['values_mm'][0])
                if not g0>gap_floor_mm or not g1<0:continue
                counts['positive_gap_brackets']+=1;contacts.append(c);bindings.append(binding)
            except ValueError as e:rejected.append(dict(binding=binding,reason=str(e)))
    return contacts,bindings,dict(**counts,candidate_rows=len(contacts),rejected=rejected,root_physical_validation_required=True,precursor_cone_certified=False,all_feature_families_classified=False,all_time_collision_certified=False)
