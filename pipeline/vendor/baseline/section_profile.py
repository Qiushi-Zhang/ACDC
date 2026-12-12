"""Radial envelopes of actual section segments; interior loops are not gear teeth."""
import numpy as np
from scipy.signal import find_peaks

def radial_profile(polylines,xy,internal=False,samples=4096):
    angle=np.arange(samples)*2*np.pi/samples
    return angle,radial_at_angles(polylines,xy,angle,internal)

def radial_at_angles(polylines,xy,angle,internal=False):
    """Intersect the actual section segments at requested directions, without interpolation."""
    angle=np.asarray(angle,dtype=float)
    if angle.ndim!=1 or not len(angle) or not np.isfinite(angle).all():
        raise ValueError("Expected finite angular directions")
    samples=len(angle)
    edges=[]
    for poly in polylines:
        p=np.asarray(poly,dtype=float)[:,:2]-np.asarray(xy)
        if len(p)>1:edges.extend(zip(p[:-1],p[1:]))
    if not edges:raise ValueError('No section segments')
    e=np.asarray(edges);a=e[:,0];v=e[:,1]-a
    radii=np.empty(samples)
    for start in range(0,samples,128):
        q=angle[start:start+128];d=np.column_stack([np.cos(q),np.sin(q)])
        den=d[:,None,0]*v[None,:,1]-d[:,None,1]*v[None,:,0]
        with np.errstate(divide='ignore',invalid='ignore'):
            t=(a[:,0]*v[:,1]-a[:,1]*v[:,0])[None,:]/den
            u=(a[None,:,0]*d[:,None,1]-a[None,:,1]*d[:,None,0])/den
        valid=(abs(den)>1e-12)&(t>1e-9)&(u>=-1e-9)&(u<=1+1e-9)
        radii[start:start+len(q)]=(np.min(np.where(valid,t,np.inf),axis=1) if internal else np.max(np.where(valid,t,-np.inf),axis=1))
    if not np.isfinite(radii).all():raise ValueError('Incomplete radial section coverage')
    return radii

def tooth_count(radii,module):
    # Connected tooth-tip bands avoid double-counting equal-height ends of a
    # discretized arc. Peak prominence counts both ends of such flat plateaus.
    radii=np.asarray(radii,dtype=float)
    if not np.isfinite(radii).all() or np.ptp(radii)<module:return 0
    high=radii>float(np.max(radii))-.5*module
    return int(np.sum(high & ~np.roll(high,1)))
