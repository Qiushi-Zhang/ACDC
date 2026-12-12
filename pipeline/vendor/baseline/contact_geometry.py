"""Measured contact witnesses for an explicitly scoped nominal CAD adapter.

Actual positive-area opposing planes, cylinders and cones supply measured
witnesses. Other surfaces remain unsupported; proximity alone supplies no row.
"""
import numpy as np
from contact_constraints import analyze

def measure(a,b,face_pairs,origin,scale=1.):
    if a.common(b).Volume>1e-6:
        return {'status':'MODEL_INAPPLICABLE','reason':'Overlapping solid interiors; zero-gap rigid contact model inapplicable','witnesses':[]}
    witnesses=[];patches=[];unresolved=[]
    for ai,bi in face_pairs:
        if not(1<=ai<=len(a.Faces)and 1<=bi<=len(b.Faces)):raise ValueError('Unknown face reference')
        af,bf=a.Faces[ai-1],b.Faces[bi-1]
        kind=type(af.Surface).__name__
        if kind not in ['Plane','Cylinder','Cone'] or kind!=type(bf.Surface).__name__:
            unresolved.append({'faces':[ai,bi],'reason':'Surface type requires another verified contact adapter'});continue
        common=af.common(bf)
        if common.Area<=1e-6:continue
        points=[v.Point for v in common.Vertexes]
        if kind=='Plane':points.extend(f.CenterOfMass for f in common.Faces)
        else:
            # These are exact surface points, independently checked against
            # BOTH trimmed faces. A finite subset can prove first-order closure;
            # lack of closure remains inconclusive about unsampled contacts.
            for face in common.Faces:
                u0,u1,v0,v1=face.ParameterRange
                points.extend(face.valueAt(float(u),float(v)) for u in np.linspace(u0,u1,9)[:-1]
                              for v in [v0+(v1-v0)*.25,v0+(v1-v0)*.75])
        count=0
        for p in points:
            # Common polygon supplies independent exact CAD contact locations.
            # Never synthesize points in a hole or outside the clipped face.
            if af.distToShape(__import__('Part').Vertex(p))[0]>1e-6 or bf.distToShape(__import__('Part').Vertex(p))[0]>1e-6:continue
            an=af.normalAt(*af.Surface.parameter(p));bn=bf.normalAt(*bf.Surface.parameter(p))
            if an.dot(bn)>-1+1e-7:continue
            witnesses.append({'point_mm':list(p),'normal':list(an),'faces':[ai,bi]});count+=1
        patches.append({'faces':[ai,bi],'area_mm2':common.Area,'witness_count':count})
    result=analyze(witnesses,origin,scale)
    result.update(witnesses=witnesses,patches=patches,unsupported=unresolved)
    return result
