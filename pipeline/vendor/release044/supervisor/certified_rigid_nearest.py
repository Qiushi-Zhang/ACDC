"""Strict nearest-triangle certificates for original rounded rigid meshes.

A floating distance tie can be resolved only by outward rational enclosures
and a STRICT distance ordering against every original triangle. Exact ties or
uncertain orderings stay unresolved. No normal/patch/physical tolerance changes,
reference snapping, CAD accuracy claim or contact/trajectory acceptance.
"""
from fractions import Fraction as F
import time
import numpy as np
from . import rational_rigid as r
from .volume_separation import digest


def _div(a,b):
    if b[0]<=0<=b[1]:raise ValueError('Uncertain or degenerate denominator')
    return r.mul(a,(1/b[1],1/b[0]))


def _square(a):
    return (F(0) if a[0]<=0<=a[1] else min(a[0]**2,a[1]**2),max(a[0]**2,a[1]**2))


def _norm2(v):
    z=(F(0),F(0))
    for a in v:z=r.add(z,_square(a))
    return z


def relative_rigid_point(point,source_center,source_pose,target_center,target_pose,*,terms=24):
    """Enclose the exact Rodrigues transforms of the supplied binary inputs."""
    world=r.transform([point],source_center,source_pose,terms=terms)[0]
    if len(target_center)!=3 or len(target_pose)!=6 or not np.isfinite(np.r_[target_center,target_pose]).all():
        raise ValueError('Finite original target center and pose required')
    center=[r.point(v) for v in target_center];translation=[r.point(v) for v in target_pose[:3]]
    v=[r.sub(r.sub(x,c),t) for x,c,t in zip(world,center,translation)]
    phi=[r.scale(r.point(a),F(-1,10)) for a in target_pose[3:]];angle2=sum(a[0]**2 for a in phi)
    if angle2>1:raise ValueError('Certified relative transform exceeds one-radian domain')
    sinc=r._series(angle2,1,terms);cosc=r._series(angle2,2,terms);pv=r.cross(phi,v);ppv=r.cross(phi,pv)
    return tuple(r.outward(r.add(r.add(r.add(v[i],r.mul(sinc,pv[i])),r.mul(cosc,ppv[i])),center[i])) for i in range(3))


def triangle_distance2(point,triangle):
    """Enclose the true minimum squared distance, including edge/vertex cases.

    Potential features contribute lower bounds. Only proven-feasible features
    contribute upper bounds. Uncertain barycentric signs never discard a
    possible closest feature and never supply a fictitious feasible upper bound.
    """
    a,b,c=[[r.point(v) for v in row] for row in triangle]
    lower=[];upper=[];features=[]
    def include(kind,distance,definite):
        distance=(max(F(0),distance[0]),max(F(0),distance[1]));lower.append(distance[0])
        if definite:upper.append(distance[1])
        features.append(dict(kind=kind,definitely_feasible=definite,distance2_bounds=[str(x) for x in distance]))
    for i,v in enumerate((a,b,c)):include('vertex_'+str(i),_norm2(r.vsub(point,v)),True)
    for i,(u,v) in enumerate(((a,b),(b,c),(c,a))):
        edge=r.vsub(v,u);offset=r.vsub(point,u);den=r.dot(edge,edge)
        if den[0]<=0:raise ValueError('Degenerate original target edge')
        t=_div(r.dot(offset,edge),den)
        if t[1]<0 or t[0]>1:continue
        closest=[r.add(x,r.mul(t,e)) for x,e in zip(u,edge)]
        include('edge_'+str(i),_norm2(r.vsub(point,closest)),t[0]>=0 and t[1]<=1)
    e=r.vsub(b,a);f=r.vsub(c,a);offset=r.vsub(point,a)
    ee=r.dot(e,e);ff=r.dot(f,f);ef=r.dot(e,f);ep=r.dot(e,offset);fp=r.dot(f,offset)
    det=r.sub(r.mul(ee,ff),r.mul(ef,ef))
    if det[0]<=0:raise ValueError('Degenerate original target triangle')
    beta=_div(r.sub(r.mul(ff,ep),r.mul(ef,fp)),det)
    gamma=_div(r.sub(r.mul(ee,fp),r.mul(ef,ep)),det)
    alpha=r.sub((F(1),F(1)),r.add(beta,gamma));bary=(alpha,beta,gamma)
    if all(v[1]>=0 for v in bary):
        normal=r.cross(e,f);distance=_div(_square(r.dot(normal,offset)),r.dot(normal,normal))
        include('face',distance,all(v[0]>=0 for v in bary))
    return dict(lower=min(lower),upper=min(upper),features=features,
                face_barycentric_bounds=[[str(x) for x in v] for v in bary])


def certify(point,positions,faces,proposed_face,*,deadline,maximum_facets=200000):
    """Strict proposed-face victory over ALL target triangles, or no selection."""
    positions=np.asarray(positions,float);faces=np.asarray(faces)
    if (not isinstance(maximum_facets,int) or maximum_facets<1 or len(faces)>maximum_facets
        or positions.ndim!=2 or positions.shape[1]!=3 or not np.isfinite(positions).all()
        or faces.ndim!=2 or faces.shape[1]!=3 or faces.dtype.kind not in 'iu' or not len(faces)
        or faces.min()<0 or faces.max()>=len(positions) or not isinstance(proposed_face,(int,np.integer))
        or not 0<=proposed_face<len(faces) or len(point)!=3 or any(len(v)!=2 or v[0]>v[1] for v in point)):
        raise ValueError('Bounded complete original target and interval point required')
    if time.monotonic()>=deadline:raise TimeoutError('Certified target search deadline')
    chosen=triangle_distance2(point,positions[faces[proposed_face]])
    upper=chosen['upper'];aabb_count=0;narrow=[];unresolved=[]
    for i,ids in enumerate(faces):
        if time.monotonic()>=deadline:raise TimeoutError('Certified target search deadline')
        if i==proposed_face:continue
        tri=positions[ids];lower=F(0)
        for axis in range(3):
            lo=F.from_float(float(tri[:,axis].min()));hi=F.from_float(float(tri[:,axis].max()))
            p=point[axis];gap=max(F(0),lo-p[1],p[0]-hi);lower+=gap*gap
        if lower>upper:aabb_count+=1;continue
        distance=triangle_distance2(point,tri);proven=distance['lower']>upper
        narrow.append(dict(face=int(i),strictly_farther=proven,distance2_lower=str(distance['lower']),
            distance2_upper=str(distance['upper']),features=distance['features'],face_barycentric_bounds=distance['face_barycentric_bounds']))
        if not proven:unresolved.append(int(i))
    return dict(status='CERTIFIED_STRICT_ORIGINAL_TRIANGLE_NEAREST' if not unresolved else 'UNRESOLVED_STRICT_NEAREST_ORDER',
        selected_target_face=int(proposed_face) if not unresolved else None,proposed_target_face=int(proposed_face),
        target_facet_count=len(faces),aabb_strict_separations=aabb_count,narrow_phase=narrow,
        unresolved_competitor_faces=unresolved,chosen_distance2_lower=str(chosen['lower']),chosen_distance2_upper=str(upper),
        chosen_face_barycentric_bounds=chosen['face_barycentric_bounds'],point_bounds=[[str(x) for x in v] for v in point],
        original_positions_sha256=digest(positions),original_faces_sha256=digest(faces),
        every_original_target_facet_accounted_for=(1+aabb_count+len(narrow)==len(faces)),
        geometry_epsilon_used=False,normal_or_patch_tolerance_changed=False,original_rounded_mesh_only=True,
        CAD_geometry_certified=False,finite_contact_law_certified=False,material_equilibrium=False,physical_strength=None)
