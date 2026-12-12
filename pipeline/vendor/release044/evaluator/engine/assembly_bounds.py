"""Conservative fixed-orientation translation broad phase; no CAD dependency."""
import math

def separated(a,b,start,end,offset=(0.,0.,0.),guard=1e-6):
    values=[*a,*b,*start,*end,*offset,guard]
    if len(a)!=6 or len(b)!=6 or any(len(v)!=3 for v in (start,end,offset)) or not all(math.isfinite(x) for x in values):
        raise ValueError('Invalid conservative box or translation')
    if guard<0 or any(v[i]>v[i+3] for v in (a,b) for i in range(3)):
        raise ValueError('Invalid conservative box bounds')
    for i,axis in enumerate('XYZ'):
        lo=a[i]+min(start[i],end[i]);hi=a[i+3]+max(start[i],end[i])
        blo=b[i]+offset[i];bhi=b[i+3]+offset[i]
        gap=max(blo-hi,lo-bhi)
        if gap>guard:return dict(axis=axis,gap_mm=gap,moving_swept_interval_mm=[lo,hi],obstacle_interval_mm=[blo,bhi])
    return None
