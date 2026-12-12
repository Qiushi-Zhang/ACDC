"""Validated vertex/finite-patch brackets, independent of gear-pair novelty.

Positive features on already contacting bodies are eligible. Coplanar triangle
seeds are deduplicated by their original connected patch and source vertex.
Other feature families and unbracketed roots remain explicit coverage gaps.
"""
import numpy as np


def vertex_patch_brackets(features,names,make_contact,start,end,*,coupling,known=(),positive_gap_mm=1e-9):
    if len(names)!=2 or names[0]==names[1] or not np.isfinite(positive_gap_mm) or positive_gap_mm<=0:raise ValueError('Two distinct bodies and explicit positive gap threshold required')
    def key(b,c):return (b['source_body'],b['target_body'],int(b['source_vertex']),tuple(c.patch['faces'].tolist()))
    seen=set()
    for b in known:
        if b['coupling']==coupling:seen.add(key(b,make_contact(b)))
    contacts=[];bindings=[];rejected=[];unsupported={};duplicates=0
    for w in features['witnesses']:
        if not w['normal_cones_verified']:continue
        kind=(w['a']['feature'],w['b']['feature'])
        if kind==('VERTEX','FACE'):aa,bb=names;v=w['a']['node_ids'][0];face=w['face_b']
        elif kind==('FACE','VERTEX'):bb,aa=names;v=w['b']['node_ids'][0];face=w['face_a']
        else:unsupported[str(kind)]=unsupported.get(str(kind),0)+1;continue
        b=dict(coupling=coupling,source_body=aa,target_body=bb,source_vertex=int(v),target_face=int(face))
        try:
            c=make_contact(b);identity=key(b,c)
            if identity in seen:duplicates+=1;continue
            seen.add(identity);first=c.evaluate(start);last=c.evaluate(end,trial=True)
            if not first.get('finite_patch_verified') or not first.get('source_cone_verified'):raise ValueError('Original finite patch and source cone must be independently verified')
            low=float(first['values_mm'][0]);high=float(last['values_mm'][0])
            if low>positive_gap_mm and high<0:
                contacts.append(c);bindings.append(b)
        except ValueError as e:rejected.append(dict(binding=b,reason=str(e)))
    return contacts,bindings,dict(near_triangle_pairs=features['near_triangle_pairs'],all_pairs_within_fixed_cutoff_covered=features['all_boundary_pairs_within_cutoff_covered'],bracketed_vertex_patch_rows=len(contacts),duplicate_patch_seeds=duplicates,rejected=rejected,unsupported_features=unsupported,all_feature_families_classified=False,continuous_first_event_certified=False)
