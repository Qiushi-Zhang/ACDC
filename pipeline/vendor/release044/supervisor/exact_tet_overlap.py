"""Bounded exact overlap diagnostic for two supplied rounded tetrahedra.

All input floats are treated as their exact binary rational values. The linear
program maximizes the radius of an axis-aligned cube inside BOTH tetrahedra.
A checked rational primal/dual pair proves its optimum. Positive radius proves
positive-volume overlap of these supplied coordinates, including very thin
slivers. It does not certify overlap of an underlying CAD solid, recover lost
coordinate precision, or authorize ignoring a small positive result.
"""
from fractions import Fraction as F
from itertools import combinations
from math import gcd, lcm
import time
import numpy as np


def _dot(a,b):return sum(x*y for x,y in zip(a,b))
def _sub(a,b):return [x-y for x,y in zip(a,b)]
def _cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]


def _solve(A,b):
    n=len(b);v=[[F(x) for x in row]+[F(rhs)] for row,rhs in zip(A,b)]
    for j in range(n):
        pivot=next((i for i in range(j,n) if v[i][j]),None)
        if pivot is None:return None
        v[j],v[pivot]=v[pivot],v[j];s=v[j][j];v[j]=[x/s for x in v[j]]
        for i in range(n):
            if i!=j:
                s=v[i][j]
                if s:v[i]=[a-s*b for a,b in zip(v[i],v[j])]
    return [row[-1] for row in v]


def _planes(t):
    t=[[v if isinstance(v,F) else F.from_float(float(v)) for v in p] for p in t];rows=[]
    for opposite in range(4):
        p=[t[i] for i in range(4) if i!=opposite];n=_cross(_sub(p[1],p[0]),_sub(p[2],p[0]));b=_dot(n,p[0]);side=_dot(n,t[opposite])-b
        if side==0:raise ValueError('Exact tetrahedron is degenerate')
        if side>0:n=[-x for x in n];b=-b
        row=n+[b];den=lcm(*(x.denominator for x in row));ints=[int(x*den) for x in row];div=gcd(*ints);ints=[x//div for x in ints]
        n=ints[:3];rows.append((n+[sum(abs(x) for x in n)],ints[3]))
    return rows


def certificate(a,b,deadline,*,max_bases=70):
    arrays=[np.asarray(v,float) for v in (a,b)]
    if any(v.shape!=(4,3) or not np.isfinite(v).all() for v in arrays):raise ValueError('Two finite complete tetrahedra required')
    if not isinstance(max_bases,int) or max_bases<1 or max_bases>70:raise ValueError('At most 70 exact bases')
    return _certificate(arrays[0],arrays[1],deadline,max_bases=max_bases)


def _certificate(a,b,deadline,*,max_bases=70):
    rows=_planes(a)+_planes(b);A=[r[0] for r in rows];rhs=[r[1] for r in rows];count=0
    for ids in combinations(range(8),4):
        if time.monotonic()>=deadline:raise TimeoutError('Exact overlap deadline')
        if count>=max_bases:raise ValueError('Exact overlap basis cap')
        count+=1;basis=[A[i] for i in ids];x=_solve(basis,[rhs[i] for i in ids])
        if x is None or any(_dot(r,x)>v for r,v in rows):continue
        dual=_solve(list(map(list,zip(*basis))),[0,0,0,1])
        if dual is None or any(v<0 for v in dual):continue
        weights=[F(0)]*8
        for i,w in zip(ids,dual):weights[i]=w
        # Independently check all original inequalities and every dual equation.
        assert all(_dot(r,x)<=v for r,v in rows)
        assert all(sum(weights[i]*A[i][j] for i in range(8))==int(j==3) for j in range(4))
        upper=sum(weights[i]*rhs[i] for i in range(8));assert upper==x[3]
        radius=x[3]
        return dict(status='EXACT_ROUNDED_TET_OVERLAP' if radius>0 else 'EXACT_ROUNDED_TETS_TOUCH_ONLY' if radius==0 else 'EXACT_ROUNDED_TETS_DISJOINT',
                    cube_center_mm=[float(v) for v in x[:3]],cube_radius_mm=float(radius),
                    primal_exact=[str(v) for v in x],dual_exact=[str(v) for v in weights],
                    constraint_rows_exact=[[str(v) for v in r]+[str(s)] for r,s in rows],
                    primal_dual_objectives_exactly_equal=True,bases_examined=count,
                    supplied_binary_coordinates_only=True,CAD_intersection_certified=False,
                    positive_result_may_not_be_discarded=True,whole_body_separation_certified=False)
    raise ValueError('No exact primal/dual optimum found within all enumerated bases')


def verify(a,b,proof):
    """Independent exact replay of a stored certificate; no basis search."""
    arrays=[np.asarray(v,float) for v in (a,b)]
    if any(v.shape!=(4,3) or not np.isfinite(v).all() for v in arrays):raise ValueError('Two finite tetrahedra required')
    rows=_planes(arrays[0])+_planes(arrays[1]);x=list(map(F,proof['primal_exact']));dual=list(map(F,proof['dual_exact']))
    if len(x)!=4 or len(dual)!=8 or min(dual)<0:raise ValueError('Invalid exact primal/dual dimensions or signs')
    if proof['constraint_rows_exact']!=[[str(v) for v in r]+[str(s)] for r,s in rows]:raise ValueError('Original coordinate binding mismatch')
    if any(_dot(r,x)>v for r,v in rows):raise ValueError('Exact primal is infeasible')
    if any(sum(dual[i]*rows[i][0][j] for i in range(8))!=int(j==3) for j in range(4)):raise ValueError('Exact dual is infeasible')
    if sum(w*r[1] for w,r in zip(dual,rows))!=x[3]:raise ValueError('Exact primal/dual bound mismatch')
    status='EXACT_ROUNDED_TET_OVERLAP' if x[3]>0 else 'EXACT_ROUNDED_TETS_TOUCH_ONLY' if x[3]==0 else 'EXACT_ROUNDED_TETS_DISJOINT'
    if proof['status']!=status or proof['cube_radius_mm']!=float(x[3]) or proof['cube_center_mm']!=[float(v) for v in x[:3]]:raise ValueError('Summary disagrees with exact certificate')
    return dict(verified=True,status=status,radius_mm=float(x[3]),CAD_intersection_certified=False)
