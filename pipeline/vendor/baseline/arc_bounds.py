"""Radial extrema of a trimmed horizontal circle, in its curve parameters."""
import math

def radial_bounds(center, u, v, radius, first, last, origin=(0.,0.)):
    if not all(math.isfinite(x) for x in [*center,*u,*v,radius,first,last,*origin]):
        raise ValueError('Nonfinite arc parameters')
    if radius<=0 or last<first:raise ValueError('Invalid arc interval/radius')
    if abs(sum(x*x for x in u)-1)>1e-10 or abs(sum(x*x for x in v)-1)>1e-10 or abs(sum(x*y for x,y in zip(u,v)))>1e-10:
        raise ValueError('Requires a horizontal orthonormal circle basis')
    d=[center[i]-origin[i] for i in range(2)]
    a=sum(d[i]*u[i] for i in range(2));b=sum(d[i]*v[i] for i in range(2))
    phase=math.atan2(b,a);angles=[first,last]
    for stationary in [phase,phase+math.pi]:
        k=math.ceil((first-stationary)/(2*math.pi))
        t=stationary+k*2*math.pi
        if first<=t<=last:angles.append(t)
    radii=[math.hypot(*(d[i]+radius*(u[i]*math.cos(t)+v[i]*math.sin(t)) for i in range(2))) for t in angles]
    return min(radii),max(radii)
