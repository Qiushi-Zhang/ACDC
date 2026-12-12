"""Algebraic vertex/plane event forecasts with independent root acceptance.

Searches EVERY nearby boundary vertex/triangle, including non-minimal points
of triangles already touching elsewhere. Pre-contact normal cones need not be
contact-admissible: no force acts there. A forecast is never accepted contact;
its root must pass the original finite-patch and BOTH solid-normal conditions.
Endpoint distance cutoffs do not certify all-time collision coverage.
"""
import time
import numpy as np
from scipy.spatial import cKDTree
from .whole_surface import _point_triangle


def vertex_patch_forecasts(current,end,names,make_contact,*,coupling,cutoff_mm,deadline,known=(),gap_floor_mm=1e-9,max_pairs=2000000):
    if len(current)!=2 or len(end)!=2 or len(names)!=2 or names[0]==names[1] or not np.isfinite([cutoff_mm,gap_floor_mm,deadline]).all() or cutoff_mm<=0 or gap_floor_mm<=0 or not isinstance(max_pairs,int) or max_pairs<=0:raise ValueError('Two original surfaces and bounded positive search cutoff required')
    seen=set();candidates=[];bindings=[];rejected=[];counts=dict(broad_pairs=0,near_pairs=0,algebraic_brackets=0,duplicate_patch_seeds=0)
    def key(b,c):return (b['source_body'],b['target_body'],b['source_vertex'],tuple(c.patch['faces'].tolist()))
    for b in known:
        if b['coupling']==coupling:seen.add(key(b,make_contact(b)))
    for sense in (0,1):
        a,b=current[sense],current[1-sense];ae,be=end[sense],end[1-sense]
        if not np.array_equal(a.faces,ae.faces) or not np.array_equal(b.faces,be.faces) or a.positions.shape!=ae.positions.shape or b.positions.shape!=be.positions.shape:raise ValueError('Original surface identities changed in forecast')
        faces=b.positions[b.faces];endfaces=be.positions[b.faces];centers=faces.mean(axis=1);radii=np.linalg.norm(faces-centers[:,None],axis=2).max(axis=1);tree=cKDTree(centers);vertices=np.unique(a.faces)
        for start in range(0,len(vertices),256):
            if time.monotonic()>=deadline:raise TimeoutError('Feature forecast deadline')
            ids=vertices[start:start+256];lists=tree.query_ball_point(a.positions[ids],radii.max()+cutoff_mm+1e-9);vi=np.repeat(ids,[len(v) for v in lists])
            if not len(vi):continue
            fi=np.concatenate(lists).astype(int);keep=np.linalg.norm(a.positions[vi]-centers[fi],axis=1)<=radii[fi]+cutoff_mm+1e-9;vi=vi[keep];fi=fi[keep];counts['broad_pairs']+=len(vi)
            if counts['broad_pairs']>max_pairs:raise ValueError('Feature forecast pair cap')
            dist=_point_triangle(a.positions[vi],faces[fi]);keep=dist<=(cutoff_mm+1e-9)**2;vi=vi[keep];fi=fi[keep];counts['near_pairs']+=len(vi)
            for vertex,face in zip(vi,fi):
                t=faces[face];te=endfaces[face];n=np.cross(t[1]-t[0],t[2]-t[0]);ne=np.cross(te[1]-te[0],te[2]-te[0]);norm=np.linalg.norm(n);norme=np.linalg.norm(ne)
                if min(norm,norme)<1e-14:raise ValueError('Degenerate finite forecast facet')
                g0=float(n@(a.positions[vertex]-t[0])/norm);g1=float(ne@(ae.positions[vertex]-te[0])/norme)
                if not g0>gap_floor_mm or not g1<0:continue
                counts['algebraic_brackets']+=1;binding=dict(coupling=coupling,source_body=names[sense],target_body=names[1-sense],source_vertex=int(vertex),target_face=int(face))
                try:
                    c=make_contact(binding);identity=key(binding,c)
                    if identity in seen:counts['duplicate_patch_seeds']+=1;continue
                    seen.add(identity);candidates.append(c);bindings.append(binding)
                except ValueError as e:rejected.append(dict(binding=binding,reason=str(e)))
    return candidates,bindings,dict(**counts,candidate_rows=len(candidates),rejected=rejected,precursor_cone_certified=False,root_physical_validation_required=True,all_time_collision_certified=False,all_feature_families_classified=False)
