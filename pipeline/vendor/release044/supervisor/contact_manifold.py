"""Closed original vertex/finite-patch candidates, including already active pairs.

This enumerates the vertex/patch family at a supplied discrete configuration.
Every returned row passes the existing physical finite-patch and source-cone
validator. It is not all-family contact coverage, pressure discretization,
nonpenetration, an equilibrium certificate, or an admissible finite path.
"""
import time
import numpy as np
from scipy.spatial import cKDTree
from .whole_surface import _point_triangle
from .contact_features import FeatureSurface


def closed_vertex_patches(current,names,make_contact,q,*,coupling,deadline,known=(),gap_tolerance_mm=1e-9,max_pairs=2000000):
    if len(current)!=2 or len(names)!=2 or names[0]==names[1] or any(not isinstance(s,FeatureSurface) for s in current):raise ValueError('Two complete original surfaces and distinct body IDs required')
    if not np.isfinite([gap_tolerance_mm,deadline]).all() or gap_tolerance_mm<=0 or not isinstance(max_pairs,int) or max_pairs<=0:raise ValueError('Explicit bounded physical search required')
    seen=set();rejected=[];contacts=[];bindings=[];counts=dict(broad_pairs=0,closed_vertex_triangle_pairs=0,duplicate_patch_seeds=0)
    def key(b,c):return (b['source_body'],b['target_body'],b['source_vertex'],tuple(c.patch['faces'].tolist()))
    for b in known:
        if b['coupling']==coupling:seen.add(key(b,make_contact(b)))
    for sense in (0,1):
        a,b=current[sense],current[1-sense];faces=b.positions[b.faces];centers=faces.mean(axis=1);radius=np.linalg.norm(faces-centers[:,None],axis=2).max(axis=1);tree=cKDTree(centers);vertices=np.unique(a.faces)
        for start in range(0,len(vertices),256):
            if time.monotonic()>=deadline:raise TimeoutError('Closed feature search deadline')
            ids=vertices[start:start+256];lists=tree.query_ball_point(a.positions[ids],radius.max()+gap_tolerance_mm);vi=np.repeat(ids,[len(v) for v in lists])
            if not len(vi):continue
            fi=np.concatenate(lists).astype(int);keep=np.linalg.norm(a.positions[vi]-centers[fi],axis=1)<=radius[fi]+gap_tolerance_mm;vi,fi=vi[keep],fi[keep];counts['broad_pairs']+=len(vi)
            if counts['broad_pairs']>max_pairs:raise ValueError('Closed feature pair cap')
            dist2=_point_triangle(a.positions[vi],faces[fi]);keep=dist2<=gap_tolerance_mm**2
            for vertex,face in zip(vi[keep],fi[keep]):
                counts['closed_vertex_triangle_pairs']+=1
                binding=dict(coupling=coupling,source_body=names[sense],target_body=names[1-sense],source_vertex=int(vertex),target_face=int(face))
                try:
                    c=make_contact(binding);k=key(binding,c)
                    if k in seen:counts['duplicate_patch_seeds']+=1;continue
                    seen.add(k);r=c.evaluate(q)
                    if not r.get('finite_patch_verified') or not r.get('source_cone_verified') or r.get('algebraic_trial_only'):raise ValueError('Physical finite-patch and source-cone proofs required')
                    if abs(float(r['values_mm'][0]))>gap_tolerance_mm:raise ValueError('Physical contact row is not closed')
                    contacts.append(c);bindings.append(binding)
                except ValueError as e:rejected.append(dict(binding=binding,reason=str(e)))
    return contacts,bindings,dict(**counts,candidate_rows=len(contacts),rejected=rejected,closed_vertex_family_enumerated=True,all_feature_families_classified=False,nonpenetration_certified=False,continuous_path_certified=False,material_equilibrium=False)
