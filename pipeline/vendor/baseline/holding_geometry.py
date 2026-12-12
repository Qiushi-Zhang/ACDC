"""Measure actual opposing planar contacts for the rigid holding adapter."""
from itertools import combinations
from common import finding
from cad import volume_centroid
from contact_geometry import measure
from holding_constraints import analyze


def audit(shapes, grounded):
    if len(shapes)>48:return finding(False,'Holding contact network exceeds the bounded 48-body adapter')
    contacts=[];pairs=[];unsupported=[]
    for a,b in combinations(sorted(shapes),2):
        sa,sb=shapes[a],shapes[b]
        # distToShape is a measured rejection, not a face-proximity certificate.
        if sa.distToShape(sb)[0]>1e-7:continue
        if sa.common(sb).Volume>1e-6:
            return finding(False,'Holding rigid-contact model is inapplicable to overlapping interiors',bodies=[a,b])
        indices=[(i,j) for i,fa in enumerate(sa.Faces,1) for j,fb in enumerate(sb.Faces,1)
                 if type(fa.Surface).__name__=='Plane' and type(fb.Surface).__name__=='Plane']
        result=measure(sa,sb,indices,list(volume_centroid(sa)),max(1,sa.BoundBox.DiagonalLength))
        pairs.append({'a':a,'b':b,'patches':result['patches']})
        contacts.extend(dict(a=a,b=b,point_mm=w['point_mm'],normal=w['normal']) for w in result['witnesses'])
        if not result['witnesses']:unsupported.append({'a':a,'b':b,'reason':'No positive-area opposing planar contact certificate'})
    origins={i:list(volume_centroid(s)) for i,s in shapes.items()}
    scale=max([1.]+[s.BoundBox.DiagonalLength for s in shapes.values()])
    result=analyze(origins,contacts,grounded,scale)
    result.update(contact_pairs=pairs,unsupported_pairs=unsupported,measured_contact_count=len(contacts))
    return result
