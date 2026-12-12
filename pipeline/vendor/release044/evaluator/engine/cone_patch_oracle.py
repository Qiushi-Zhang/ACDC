"""Complete unilateral normal-velocity oracle on a measured full cone frustum.

At fixed z rigid normal velocity is c+a*cos(theta)+b*sin(theta). Its exact
maximum is c+hypot(a,b). Coefficients are affine in z, so the maximum over the
axial interval occurs at an endpoint. No axial, transverse or spin lock is
assumed. This describes the entire original annulus, not a sampled polygon.
"""
import math
import numpy as np

def extremum(patch,x):
    best=None
    for station in patch['stations']:
        c,a,b=np.asarray(station['rows'],float)
        av=float(a@x);bv=float(b@x);angle=math.atan2(bv,av)
        row=c+a*math.cos(angle)+b*math.sin(angle);value=float(row@x)
        if not math.isfinite(value):raise ValueError('Nonfinite conical velocity')
        if best is None or value>best[0]:best=(value,row,[station['z_mm'],angle])
    if best is None:raise ValueError('Missing conical stations')
    return best

def measure(net,a,b,af,bf,refs):
    from conical_contact import measure as geometry
    from bearing_nominal_network import basis
    import FreeCAD as A
    import Part
    m=geometry(af,bf)
    if 'annular_subset' in m:raise ValueError('Complete contact, not a sufficient sub-band, required for unilateral oracle')
    ax=np.asarray(m['axis'],float);u,v=map(np.asarray,basis(ax)[:2]);origin=np.asarray(list(af.Surface.Center),float)
    lo,hi=m['geometry']['interval_mm'];r0,r1=m['geometry']['radii_mm'];slope=(r1-r0)/(hi-lo);stations=[]
    def point(z,r,t):return origin+ax*(z-origin@ax)+r*(u*math.cos(t)+v*math.sin(t))
    p=point((lo+hi)/2,(r0+r1)/2,0.);normal=np.asarray(list(af.normalAt(*af.Surface.parameter(A.Vector(*p)))),float)
    analytic=(u-slope*ax)/math.sqrt(1+slope*slope);sgn=1 if normal@analytic>0 else -1
    if np.linalg.norm(normal-sgn*analytic)>1e-7:raise ValueError('Cone normal orientation mismatch')
    for z,r in [(lo,r0),(hi,r1)]:
        rows=[]
        for t in [0.,math.pi/2,math.pi,3*math.pi/2]:
            p=point(z,r,t);n=sgn*(u*math.cos(t)+v*math.sin(t)-slope*ax)/math.sqrt(1+slope*slope)
            vertex=Part.Vertex(A.Vector(*p))
            if max(f.distToShape(vertex)[0] for f in (af,bf))>1e-7:raise ValueError('Full annulus point not on original faces')
            normals=[np.asarray(list(f.normalAt(*f.Surface.parameter(A.Vector(*p)))),float) for f in (af,bf)]
            if np.linalg.norm(normals[0]-n)>1e-7 or np.linalg.norm(normals[1]+n)>1e-7:raise ValueError('Opposed cone normals not verified')
            rows.append(net.row(a,b,n,p))
        c=(rows[0]+rows[2])/2;cos=(rows[0]-rows[2])/2;sin=rows[1]-c
        if np.linalg.norm(rows[3]-(c-sin))>1e-9:raise ValueError('Cone first-harmonic identity failed')
        stations.append(dict(z_mm=z,radius_mm=r,rows=[c.tolist(),cos.tolist(),sin.tolist()]))
    return dict(model='full-cone-unilateral-v1',instances=[a,b],faces=refs,geometry=m,stations=stations,
        rule='Complete analytic maximum at both axial stations over all angles; normal approach<=0, no friction, preload or added bilateral locks')
