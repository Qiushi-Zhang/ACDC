"""Exact unilateral contact on rectangular trimmed cylindrical surface patches.

No transverse locks are inferred from a partial arc. At each axial endpoint
normal velocity is c+a*cos(u)+b*sin(u). Check endpoints and all analytic angular
maxima inside each measured interval. Its coefficients are affine axially, so
these extrema cover the entire patch. Opening, axial slide and spin stay free.
"""
import math
import numpy as np

MODEL='trimmed-cylinder-unilateral-v1'

def extremum(patch,x):
    best=None
    for band in patch['bands']:
        lo,hi=band['angle_interval_rad']
        if not 0<hi-lo<=2*math.pi+1e-7:raise ValueError('Invalid cylinder angular interval')
        for station in band['stations']:
            c,a,b=np.asarray(station['rows'],float)
            av,bv=float(a@x),float(b@x);peak=math.atan2(bv,av)
            angles=[lo,hi]
            for k in range(math.floor((lo-peak)/(2*math.pi))-1,math.ceil((hi-peak)/(2*math.pi))+2):
                u=peak+2*math.pi*k
                if lo<=u<=hi:angles.append(u)
            for u in angles:
                row=c+a*math.cos(u)+b*math.sin(u);value=float(row@x)
                if not math.isfinite(value):raise ValueError('Nonfinite cylindrical velocity')
                if best is None or value>best[0]:best=(value,row,[station['axial_parameter_mm'],u])
    if best is None:raise ValueError('Empty cylindrical contact')
    return best

def measure(net,a,b,af,bf,refs):
    import FreeCAD as A
    import Part
    from bearing_nominal_cad import patch_pair
    from cylindrical_contact import CylindricalGap
    if any(type(f.Surface).__name__!='Cylinder' for f in (af,bf)):raise CylindricalGap('Two cylinder faces required')
    ax=np.asarray(list(af.Surface.Axis),float);ax/=np.linalg.norm(ax)
    other=np.asarray(list(bf.Surface.Axis),float);origin=np.asarray(list(af.Surface.Center),float)
    if (np.linalg.norm(np.cross(ax,other))>1e-7 or np.linalg.norm(np.cross(np.asarray(list(bf.Surface.Center))-origin,ax))>1e-7
        or abs(af.Surface.Radius-bf.Surface.Radius)>1e-7):raise CylindricalGap('Different cylinder axis or radius')
    patch=patch_pair(af,bf);common=af.common(bf)
    if not common.isValid() or not common.Faces:raise CylindricalGap('Invalid/empty common cylindrical patch')
    bands=[]
    for f in common.Faces:
        if type(f.Surface).__name__!='Cylinder':raise CylindricalGap('Noncylindrical common face')
        u0,u1,v0,v1=map(float,f.ParameterRange);surface=f.Surface;r=float(surface.Radius)
        if not 0<u1-u0<=2*math.pi+1e-7 or v1-v0<=1e-7 or r<=1e-7:raise CylindricalGap('Degenerate cylindrical patch')
        reference=surface.toShape(u0,u1,v0,v1)
        area=r*(u1-u0)*(v1-v0);tol=max(1e-6,area*1e-7)
        delta=[reference.cut(f),f.cut(reference)]
        if (not reference.isValid() or any(not d.isValid() for d in delta) or sum(d.Area for d in delta)>tol
            or abs(f.Area-area)>tol):raise CylindricalGap('Nonrectangular cylindrical trim needs a different boundary oracle')
        # Establish the original outward normal sign once on each connected patch.
        mid=surface.value((u0+u1)/2,(v0+v1)/2)
        axis=np.asarray(list(surface.Axis),float);center=np.asarray(list(surface.Center),float)
        radial=np.asarray(list(mid))-center;radial-=axis*(radial@axis);radial/=np.linalg.norm(radial)
        na=np.asarray(list(af.normalAt(*af.Surface.parameter(mid))),float)
        sign=1. if na@radial>0 else -1.
        if np.linalg.norm(na-sign*radial)>1e-7:raise CylindricalGap('Cylinder outward normal mismatch')
        # Exact rectangular coverage proves membership; samples only bind the
        # analytic orientation to both original faces, not approximate coverage.
        for u in (u0,(u0+u1)/2,u1):
            for v in (v0,v1):
                point=surface.value(u,v);vertex=Part.Vertex(point)
                if max(g.distToShape(vertex)[0] for g in (af,bf))>1e-7:raise CylindricalGap('Patch endpoint not on original faces')
                normals=[np.asarray(list(g.normalAt(*g.Surface.parameter(point))),float) for g in (af,bf)]
                d=np.asarray(list(point))-center;d-=axis*(d@axis);d/=np.linalg.norm(d)
                if np.linalg.norm(normals[0]-sign*d)>1e-7 or np.linalg.norm(normals[1]+sign*d)>1e-7:raise CylindricalGap('Opposed cylinder normals unavailable')
        stations=[]
        for v in (v0,v1):
            rows=[]
            for u in (0.,math.pi/2,math.pi,3*math.pi/2):
                point=np.asarray(list(surface.value(u,v)));d=point-center;d-=axis*(d@axis);d/=np.linalg.norm(d)
                rows.append(net.row(a,b,sign*d,point))
            c=(rows[0]+rows[2])/2;co=(rows[0]-rows[2])/2;si=rows[1]-c
            if np.linalg.norm(rows[3]-(c-si))>1e-9:raise CylindricalGap('Cylinder harmonic identity failed')
            stations.append(dict(axial_parameter_mm=v,rows=[c.tolist(),co.tolist(),si.tolist()]))
        bands.append(dict(angle_interval_rad=[u0,u1],axial_interval_mm=[v0,v1],radius_mm=r,area_mm2=f.Area,missing_area_mm2=sum(d.Area for d in delta),stations=stations))
    return dict(model=MODEL,instances=[a,b],faces=refs,area_mm2=common.Area,bands=bands,patch=patch,
        axis=ax.tolist(),point_mm=origin.tolist(),rule='Exact maximum over every measured rectangular trim; approach<=0; no friction or additional bilateral locks')
