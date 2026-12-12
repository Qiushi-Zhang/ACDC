"""Exact rational interval enclosures of finite rigid transforms.

Rodrigues functions use alternating power series in squared angle, with exact
remainder bounds, for angles <=1 rad. Original binary coordinates and pose are
inputs; no mesh vertex, pose coefficient or contact gap is snapped. This is a
numerical diagnostic, not a material law, CAD accuracy bound or motion proof.
"""
from fractions import Fraction as F
from itertools import combinations
from math import isfinite
import time
from .exact_tet_overlap import _certificate


def outward(interval,bits=256):
    denominator=1<<bits;lo,hi=interval
    floor=lambda x:x.numerator//x.denominator
    return (F(floor(lo*denominator),denominator),F(-floor(-hi*denominator),denominator))


def point(v):
    a=F.from_float(float(v));return (a,a)
def add(a,b):return (a[0]+b[0],a[1]+b[1])
def neg(a):return (-a[1],-a[0])
def sub(a,b):return add(a,neg(b))
def mul(a,b):
    v=[x*y for x in a for y in b];return (min(v),max(v))
def scale(a,b):return mul(a,(b,b))
def dot(a,b):
    v=(F(0),F(0))
    for x,y in zip(a,b):v=add(v,mul(x,y))
    return v
def cross(a,b):return [sub(mul(a[1],b[2]),mul(a[2],b[1])),sub(mul(a[2],b[0]),mul(a[0],b[2])),sub(mul(a[0],b[1]),mul(a[1],b[0]))]
def vsub(a,b):return [sub(x,y) for x,y in zip(a,b)]


def _series(t,offset,terms):
    # sinc: offset1, cosc:offset2. Successive terms decrease for t<=1.
    term=F(1) if offset==1 else F(1,2);s=term
    for k in range(1,terms):
        term=-term*t/F((2*k+offset-1)*(2*k+offset));s+=term
    k=terms;next_term=-term*t/F((2*k+offset-1)*(2*k+offset))
    return (min(s,s+next_term),max(s,s+next_term))


def transform(vertices,center,pose,*,terms=24):
    if not isinstance(terms,int) or not 4<=terms<=40:raise ValueError('Bounded rational series required')
    if len(center)!=3 or len(pose)!=6 or any(len(p)!=3 for p in vertices):raise ValueError('Original points/center/six-coordinate pose required')
    if not all(isfinite(float(v)) for row in list(vertices)+[list(center),list(pose)] for v in row):raise ValueError('Finite binary coordinates required')
    c=[point(v) for v in center];translation=[point(v) for v in pose[:3]];phi=[scale(point(v),F(1,10)) for v in pose[3:]];t=sum(v[0]**2 for v in phi)
    if t>1:raise ValueError('Rational transform angle exceeds explicit one-radian domain')
    sinc=_series(t,1,terms);cosc=_series(t,2,terms);out=[]
    for vertex in vertices:
        v=vsub([point(x) for x in vertex],c);pv=cross(phi,v);ppv=cross(phi,pv)
        out.append([add(add(add(add(v[i],mul(sinc,pv[i])),mul(cosc,ppv[i])),c[i]),translation[i]) for i in range(3)])
    return [[outward(v) for v in p] for p in out]


def positive_cube(tets,center,radius):
    """Prove an entire positive cube lies strictly in every uncertain tet."""
    if radius<=0:raise ValueError('Positive exact cube radius required')
    x=[(v,v) for v in center];checks=[]
    for tet in tets:
        if len(tet)!=4:raise ValueError('Complete interval tetrahedron required')
        for opposite in range(4):
            p=[tet[i] for i in range(4) if i!=opposite];n=cross(vsub(p[1],p[0]),vsub(p[2],p[0]));orientation=dot(n,vsub(tet[opposite],p[0]))
            if orientation[0]>0:n=[neg(v) for v in n]
            elif orientation[1]>=0:raise ValueError('Uncertain or degenerate tetrahedral orientation')
            gap=dot(n,vsub(x,p[0]));upper=gap[1]+radius*sum(max(abs(a),abs(b)) for a,b in n)
            checks.append(upper)
    return dict(verified=all(v<0 for v in checks),exact_face_upper_bounds=[str(v) for v in checks],radius_exact=str(radius),center_exact=[str(v) for v in center])


def separating_axis(a,b):
    """Strict interval support separation along rational candidate axes."""
    mid=lambda p:[(x+y)/2 for x,y in p]
    A=list(map(mid,a));B=list(map(mid,b));axes=[]
    cr=lambda u,v:[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]]
    minus=lambda p,q:[x-y for x,y in zip(p,q)]
    for t in (A,B):
        for ids in combinations(range(4),3):axes.append(cr(minus(t[ids[1]],t[ids[0]]),minus(t[ids[2]],t[ids[0]])))
    for i,j in combinations(range(4),2):
        for k,l in combinations(range(4),2):axes.append(cr(minus(A[i],A[j]),minus(B[k],B[l])))
    for axis in axes:
        if not any(axis):continue
        n=[(v,v) for v in axis];pa=[dot(n,p) for p in a];pb=[dot(n,p) for p in b];gaps=[min(x[0] for x in pb)-max(x[1] for x in pa),min(x[0] for x in pa)-max(x[1] for x in pb)]
        for sign,gap in enumerate(gaps):
            if gap>0:return dict(verified=True,axis_exact=[str(v) for v in axis],separation_exact=str(gap),orientation=sign)
    return dict(verified=False)


def diagnose(a,b,deadline):
    if time.monotonic()>=deadline:raise TimeoutError('Rational rigid diagnosis deadline')
    midpoint=lambda t:[[(lo+hi)/2 for lo,hi in p] for p in t]
    # Exact LP refers to rational midpoints, not the underlying transcendental
    # coordinates. ONLY the interval proof below transfers its conclusion.
    proof=_certificate(midpoint(a),midpoint(b),deadline);radius=F(proof['primal_exact'][3]);center=list(map(F,proof['primal_exact'][:3]));cube=None;separation=None
    if radius>0:
        center=[outward((v,v))[0] for v in center];inner_radius=outward((radius/2,radius/2))[0]
        cube=positive_cube([a,b],center,inner_radius) if inner_radius>0 else dict(verified=False,reason='Cube smaller than explicit rational certificate grid')
        status='RIGID_TRANSFORM_INTERVAL_OVERLAP' if cube['verified'] else 'RIGID_TRANSFORM_INTERVAL_INDETERMINATE'
    else:
        separation=separating_axis(a,b);status='RIGID_TRANSFORM_INTERVAL_SEPARATED' if separation['verified'] else 'RIGID_TRANSFORM_INTERVAL_INDETERMINATE'
    return dict(status=status,midpoint_cube_radius_mm=float(radius),coordinate_interval_max_width_mm=max(float(hi-lo) for t in (a,b) for p in t for lo,hi in p),positive_cube=cube,separating_axis=separation,original_rounded_mesh_only=True,CAD_geometry_certified=False,pose_is_not_equilibrium=True)
