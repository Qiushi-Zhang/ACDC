"""Complete near-boundary feature witnesses and local outward-normal certificates.

Development geometry only. Closed, volume-bound surfaces are required. A local
convex-star certificate verifies a candidate normal against all incident faces;
concave or ambiguous stars fail explicitly. No force, active law, pressure
quadrature, finite path, equilibrium or strength is inferred from these points.
"""
from dataclasses import dataclass
import time
import numpy as np
from scipy.optimize import nnls
from scipy.spatial import cKDTree
from .whole_surface import boundary, triangle_distances
from .finite_contact import closest_point


def witnesses(a,b):
    """All endpoint/face and skew-edge closest candidates for two triangles.

    Parallel edge overlaps are represented by their extreme endpoint/segment
    projections. This supplies their affine contact span; it is not a unique
    smooth closest-point map. Transverse intersections are rejected separately.
    """
    a=np.asarray(a,float);b=np.asarray(b,float)
    if a.shape!=(3,3) or b.shape!=(3,3):raise ValueError('Two triangles required')
    out=[]
    for sense,(v,w) in enumerate(((a,b),(b,a))):
        for i,p in enumerate(v):
            r=closest_point(p,w);beta=np.eye(3)[i]
            ba,bb=(beta,r['barycentric']) if sense==0 else (r['barycentric'],beta)
            out.append((ba,bb))
    for i,j in ((0,1),(1,2),(2,0)):
        for k,l in ((0,1),(1,2),(2,0)):
            u=a[j]-a[i];v=b[l]-b[k];w=a[i]-b[k]
            aa=u@u;bb=u@v;cc=v@v;dd=u@w;ee=v@w;den=aa*cc-bb*bb
            if min(aa,cc)<=1e-24:raise ValueError('Degenerate edge')
            if den>1e-14*aa*cc:
                s=(bb*ee-cc*dd)/den;t=(aa*ee-bb*dd)/den
                if 0<=s<=1 and 0<=t<=1:
                    ba=np.zeros(3);bc=np.zeros(3);ba[i]=1-s;ba[j]=s;bc[k]=1-t;bc[l]=t;out.append((ba,bc))
            # All endpoint-to-segment possibilities, including parallel ties.
            for sense,(p0,p1,q0,q1,ii,jj,kk,ll) in enumerate(((a[i],a[j],b[k],b[l],i,j,k,l),(b[k],b[l],a[i],a[j],k,l,i,j))):
                for p,index in ((p0,ii),(p1,jj)):
                    e=q1-q0;s=float(np.clip((p-q0)@e/(e@e),0,1));bp=np.eye(3)[index];bq=np.zeros(3);bq[kk]=1-s;bq[ll]=s
                    out.append((bp,bq) if sense==0 else (bq,bp))
    return [dict(barycentric_a=ba,barycentric_b=bb,point_a_mm=ba@a,point_b_mm=bb@b,
                 distance_mm=float(np.linalg.norm(ba@a-bb@b))) for ba,bb in out]


@dataclass
class FeatureSurface:
    positions: np.ndarray
    faces: np.ndarray
    node_faces: dict

    @classmethod
    def bind(cls,positions,tets,triangles=None):
        x=np.asarray(positions,float);r=boundary(x,tets,triangles);f=r['nodes'];adj={}
        for i,face in enumerate(f):
            for n in face:adj.setdefault(int(n),set()).add(i)
        return cls(x.copy(),f,adj)

    def normal_certificate(self,face_index,barycentric,direction,*,coordinate_tolerance_mm=1e-9,normal_tolerance=1e-7,feature_tolerance=1e-9):
        b=np.asarray(barycentric,float);n=np.asarray(direction,float)
        if b.shape!=(3,) or not np.isfinite(b).all() or b.min()<-feature_tolerance or abs(b.sum()-1)>1e-10:
            raise ValueError('Convex barycentric feature required')
        if n.shape!=(3,) or not np.isfinite(n).all() or abs(np.linalg.norm(n)-1)>1e-8:raise ValueError('Unit candidate outward direction required')
        if min(coordinate_tolerance_mm,normal_tolerance,feature_tolerance)<=0:raise ValueError('Positive explicit tolerances required')
        face=self.faces[face_index];support=face[b>feature_tolerance]
        if not len(support):raise ValueError('Empty feature')
        incident=sorted(set.intersection(*(self.node_faces[int(i)] for i in support)))
        verts=self.positions[self.faces[incident]];p=b@self.positions[face]
        normals=np.cross(verts[:,1]-verts[:,0],verts[:,2]-verts[:,0]);length=np.linalg.norm(normals,axis=1)
        if np.any(length<=1e-14):raise ValueError('Degenerate incident face')
        normals/=length[:,None]
        star=self.positions[np.unique(self.faces[incident])]
        plane_error=float(np.max(abs(np.einsum('ij,ij->i',normals,p-verts[:,0]))))
        # All incident halfspaces must support the entire local star. This is
        # sufficient only for a locally convex polyhedral feature, never an
        # unconditional positive hull at a reentrant edge/vertex.
        support_error=float(np.max(np.einsum('ij,ikj->ik',normals,star[None,:,:]-verts[:,:1,:])))
        coeff,residual=nnls(normals.T,n,maxiter=1000)
        valid=plane_error<=coordinate_tolerance_mm and support_error<=coordinate_tolerance_mm and residual<=normal_tolerance
        return dict(valid=bool(valid),feature=('VERTEX','EDGE','FACE')[len(support)-1],node_ids=support.tolist(),incident_faces=incident,
                    point_mm=p.tolist(),outward_normals=normals.tolist(),nonnegative_coefficients=coeff.tolist(),
                    normal_residual=float(residual),feature_plane_error_mm=plane_error,local_support_error_mm=support_error,
                    local_convex_star_verified=bool(support_error<=coordinate_tolerance_mm and plane_error<=coordinate_tolerance_mm),
                    complete_incident_faces_checked=True,global_solid_separation_certified=False)


def near_features(a,b,deadline,*,maximum_distance_mm,pruning_margin_mm=1e-9,max_pairs=2000000):
    """Every triangle pair within a fixed distance, with local cone witnesses.

    A fixed cutoff is not narrowed when a better witness is found. Sphere
    pruning therefore covers all near pairs and does not discard tied patches.
    Each distinct pair/feature is retained; redundant rows are not new contacts.
    """
    if not isinstance(a,FeatureSurface) or not isinstance(b,FeatureSurface):raise ValueError('Bound complete surfaces required')
    if not np.isfinite(maximum_distance_mm) or maximum_distance_mm<=0 or pruning_margin_mm<=0:raise ValueError('Positive explicit distance bounds required')
    av=a.positions[a.faces];bv=b.positions[b.faces];ca=av.mean(axis=1);cb=bv.mean(axis=1)
    ra=np.linalg.norm(av-ca[:,None],axis=2).max(axis=1);rb=np.linalg.norm(bv-cb[:,None],axis=2).max(axis=1);tree=cKDTree(cb)
    rows=[];tested=0;near_pairs=0;zero=False
    for start in range(0,len(av),256):
        if time.monotonic()>=deadline:raise TimeoutError('Near feature search deadline')
        lists=tree.query_ball_point(ca[start:start+256],ra[start:start+256]+rb.max()+maximum_distance_mm+pruning_margin_mm)
        ia=np.repeat(np.arange(start,start+len(lists)),[len(v) for v in lists])
        if not len(ia):continue
        ib=np.concatenate(lists).astype(int);keep=np.linalg.norm(ca[ia]-cb[ib],axis=1)-ra[ia]-rb[ib]<=maximum_distance_mm+pruning_margin_mm
        ia=ia[keep];ib=ib[keep]
        if tested+len(ia)>max_pairs:raise ValueError('Near feature pair cap; no complete coverage claim')
        for offset in range(0,len(ia),2048):
            if time.monotonic()>=deadline:raise TimeoutError('Near feature narrow phase deadline')
            aa=ia[offset:offset+2048];bb=ib[offset:offset+2048];dist=triangle_distances(av[aa],bv[bb]);tested+=len(aa)
            for i,j,d in zip(aa,bb,dist):
                if d>maximum_distance_mm+pruning_margin_mm:continue
                near_pairs+=1
                if d<=pruning_margin_mm:zero=True;continue
                # Retain the full minimum set for each pair, not just the
                # arbitrary first result returned by a nearest-point oracle.
                seen=set()
                for w in witnesses(av[i],bv[j]):
                    if w['distance_mm']>d+pruning_margin_mm:continue
                    key=(tuple(np.round(w['barycentric_a'],12)),tuple(np.round(w['barycentric_b'],12)))
                    if key in seen:continue
                    seen.add(key);n=(w['point_a_mm']-w['point_b_mm'])/w['distance_mm']
                    ac=a.normal_certificate(i,w['barycentric_a'],-n);bc=b.normal_certificate(j,w['barycentric_b'],n)
                    rows.append(dict(face_a=int(i),face_b=int(j),distance_mm=w['distance_mm'],normal_b_to_a=n.tolist(),
                        barycentric_a=w['barycentric_a'].tolist(),barycentric_b=w['barycentric_b'].tolist(),
                        a=ac,b=bc,normal_cones_verified=ac['valid'] and bc['valid']))
    return dict(witnesses=rows,near_triangle_pairs=near_pairs,tested_triangle_pairs=tested,
                all_boundary_pairs_within_cutoff_covered=True,maximum_distance_mm=maximum_distance_mm,
                intersection_or_zero_gap_present=zero,zero_gap_branches_not_classified=zero,
                loaded_contact_law_verified=False,contact_forces_solved=False)
