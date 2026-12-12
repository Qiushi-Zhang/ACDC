"""Exact affine extrema on measured planar line/circular-arc boundaries.

Rigid normal velocity is affine on a planar patch. Its maximum is attained on
the boundary. All actual boundary edges (including holes) are retained; no hull
fill, tessellation or sampled-contact approximation enters the oracle.
"""
import math
import numpy as np

def extremum(patch,x):
    if patch.get("model")=="material-edge-modes168-v1":
        from edge_mode_oracle168 import extremum as edge_extremum
        return edge_extremum(patch,x)
    # Legacy serialized field planar_patches also carries explicitly tagged
    # analytic cone patches; every consumer uses this common exact oracle.
    if patch.get('model')=='full-cone-unilateral-v1':
        from cone_patch_oracle import extremum as cone_extremum
        return cone_extremum(patch,x)
    if patch.get('model')=='trimmed-cylinder-unilateral-v1':
        from cylinder_patch_oracle import extremum as cylinder_extremum
        return cylinder_extremum(patch,x)
    center=np.asarray(patch['normal_row'],float)
    derivatives=np.asarray(patch['derivative_rows'],float)
    if derivatives.shape!=(2,len(center)) or not np.isfinite(center).all() or not np.isfinite(derivatives).all():
        raise ValueError('Invalid planar velocity rows')
    g=derivatives@x;best=None
    for edge in patch['edges']:
        if edge['kind']=='line':points=edge['points']
        elif edge['kind']=='circle':
            c=np.asarray(edge['center']);u=np.asarray(edge['u']);v=np.asarray(edge['v'])
            lo,hi=edge['parameters']
            if not 0<hi-lo<=2*math.pi+1e-9:raise ValueError('Invalid circular arc interval')
            angles=[lo,hi];peak=math.atan2(float(g@v),float(g@u))
            for k in range(math.floor((lo-peak)/(2*math.pi))-1,math.ceil((hi-peak)/(2*math.pi))+2):
                t=peak+2*math.pi*k
                if lo<=t<=hi:angles.append(t)
            points=[c+u*math.cos(t)+v*math.sin(t) for t in angles]
        else:raise ValueError('Unsupported planar boundary curve')
        for point in points:
            point=np.asarray(point,float);row=center+point@derivatives
            value=float(row@x)
            if not math.isfinite(value):raise ValueError('Nonfinite planar boundary')
            if best is None or value>best[0]:best=(value,row,point.tolist())
    if best is None:raise ValueError('Empty planar boundary')
    return best

def measure(net,shapes,contact):
    from cad_predicates import face
    from bearing_nominal_network import basis
    a,af=face(shapes,contact['faces'][0]);b,bf=face(shapes,contact['faces'][1])
    common=af.common(bf)
    if common.Area<=1e-6 or not common.Faces or any(type(f.Surface).__name__!='Plane' for f in common.Faces):
        raise ValueError('Positive measured planar contact required')
    normal=np.asarray(contact['normal'],float);point=np.asarray(contact['point_mm'],float);tangents=np.asarray(basis(normal)[:2])
    def local(p):
        d=np.asarray(list(p),float)-point
        if abs(float(d@normal))>1e-7:raise ValueError('Boundary point is not in the contact plane')
        return (tangents@d).tolist()
    edges=[]
    for edge in common.Edges:
        curve=edge.Curve;lo,hi=edge.ParameterRange
        kind=type(curve).__name__
        if kind in ('Line','LineSegment'):
            edges.append(dict(kind='line',points=[local(edge.valueAt(lo)),local(edge.valueAt(hi))]))
        elif kind=='Circle':
            c=np.asarray(local(curve.Center));p0=np.asarray(local(curve.value(0.)));p1=np.asarray(local(curve.value(math.pi/2)))
            u=p0-c;v=p1-c
            if abs(float(u@v))>1e-7 or abs(np.linalg.norm(u)-curve.Radius)>1e-7 or abs(np.linalg.norm(v)-curve.Radius)>1e-7:
                raise ValueError('Circular boundary parameterization not verified')
            for t in [lo,hi]:
                if np.linalg.norm(c+u*math.cos(t)+v*math.sin(t)-local(edge.valueAt(t)))>1e-7:
                    raise ValueError('Circular arc endpoints do not bind original edge')
            edges.append(dict(kind='circle',center=c.tolist(),u=u.tolist(),v=v.tolist(),parameters=[lo,hi]))
        else:raise ValueError('Unsupported exact planar boundary: '+kind)
    row=net.row(a,b,normal,point)
    return dict(model='affine-planar-line-arc-v1',faces=contact['faces'],area_mm2=common.Area,
        point_mm=point.tolist(),normal=normal.tolist(),tangents=tangents.tolist(),
        normal_row=row.tolist(),derivative_rows=[(net.row(a,b,normal,point+t)-row).tolist() for t in tangents],edges=edges,
        rule='Complete original boundary affine maximum; line endpoints and exact circular-arc extrema')
