"""Sufficient transverse-boundary crossing witnesses for positive overlap.

A strict interior edge/face piercing of two closed volume-bound surfaces proves
that their interiors overlap locally. Absence of this witness proves NOTHING:
containment, coplanar crossing, endpoints and numerical ambiguity need other
tools. A zero boundary distance alone must never certify nonpenetration.
"""
import time
import numpy as np
from scipy.spatial import cKDTree
from .whole_surface import _plane_barycentric


def transverse_witness(a,b,deadline,*,max_pairs=2000000,margin_mm=1e-9,strict_fraction=1e-8):
    a=np.asarray(a,float);b=np.asarray(b,float)
    if any(v.ndim!=3 or v.shape[1:]!=(3,3) or not len(v) or not np.isfinite(v).all() for v in (a,b)):raise ValueError('Finite boundary triangles required')
    if not np.isfinite(margin_mm) or margin_mm<=0 or not 0<strict_fraction<.1 or max_pairs<1:raise ValueError('Bounded positive search tolerances required')
    ca=a.mean(axis=1);cb=b.mean(axis=1);ra=np.linalg.norm(a-ca[:,None],axis=2).max(axis=1);rb=np.linalg.norm(b-cb[:,None],axis=2).max(axis=1);tree=cKDTree(cb);tested=0
    for start in range(0,len(a),256):
        if time.monotonic()>=deadline:raise TimeoutError('Transverse crossing search deadline')
        lists=tree.query_ball_point(ca[start:start+256],ra[start:start+256]+rb.max()+margin_mm);ia=np.repeat(np.arange(start,start+len(lists)),[len(v) for v in lists])
        if not len(ia):continue
        ib=np.concatenate(lists).astype(int);keep=np.linalg.norm(ca[ia]-cb[ib],axis=1)<=ra[ia]+rb[ib]+margin_mm;ia=ia[keep];ib=ib[keep]
        if tested+len(ia)>max_pairs:raise ValueError('Transverse crossing candidate cap')
        for offset in range(0,len(ia),4096):
            if time.monotonic()>=deadline:raise TimeoutError('Transverse crossing narrow-phase deadline')
            aa=ia[offset:offset+4096];bb=ib[offset:offset+4096];tested+=len(aa)
            for source,target,sourceid,targetid,side in ((a[aa],b[bb],aa,bb,'A_edge_B_face'),(b[bb],a[aa],bb,aa,'B_edge_A_face')):
                n=np.cross(target[:,1]-target[:,0],target[:,2]-target[:,0]);size=np.linalg.norm(n,axis=1)
                if np.any(size<=1e-14):raise ValueError('Degenerate boundary facet')
                n/=size[:,None]
                for i,j in ((0,1),(1,2),(2,0)):
                    p=source[:,i];q=source[:,j];d0=np.einsum('ij,ij->i',n,p-target[:,0]);d1=np.einsum('ij,ij->i',n,q-target[:,0]);den=d0-d1;safe=abs(den)>margin_mm
                    fraction=d0/np.where(safe,den,1.);point=p+fraction[:,None]*(q-p);bary=_plane_barycentric(point,target)
                    hit=safe&(d0*d1<0)&(np.minimum(abs(d0),abs(d1))>margin_mm)&(fraction>strict_fraction)&(fraction<1-strict_fraction)&(bary.min(axis=1)>strict_fraction)
                    ids=np.flatnonzero(hit)
                    if len(ids):
                        k=int(ids[0]);return dict(status='STRICT_TRANSVERSE_BOUNDARY_CROSSING',side=side,source_triangle=int(sourceid[k]),target_triangle=int(targetid[k]),source_edge=[i,j],edge_fraction=float(fraction[k]),face_barycentric=bary[k].tolist(),point_mm=point[k].tolist(),signed_endpoint_distances_mm=[float(d0[k]),float(d1[k])],tested_triangle_pairs=tested,closed_volume_bound_surfaces_required=True,nonpenetration_certified=False)
    return dict(status='NO_STRICT_TRANSVERSE_WITNESS_FOUND',tested_triangle_pairs=tested,closed_volume_bound_surfaces_required=True,nonpenetration_certified=False,containment_checked=False)
