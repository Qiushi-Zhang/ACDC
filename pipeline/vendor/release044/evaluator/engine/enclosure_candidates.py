"""Cheap necessary conditions for OPTIONAL circular enclosure candidates.

These filters never certify geometry. A surviving candidate still requires the
unchanged valid-solid and exact source-containment Boolean checks. Rejection
only skips an optimization; the already certified prism remains available.
"""
import math

def plausible_circle_enclosure(box,x,y,rlo,rhi,lo,hi,guard):
    values=(*box,x,y,rlo,rhi,lo,hi,guard)
    if not all(math.isfinite(v) for v in values) or guard<0:return False
    if min(rlo,rhi)<0 or hi<=lo:return False
    radius=max(rlo,rhi)
    limits=(x-radius,y-radius,lo,x+radius,y+radius,hi)
    # An enclosing cone/cylinder cannot have a smaller coordinate bounding box
    # than its source. The guard makes this optional rejection conservative.
    return all(limits[i]<=box[i]+guard for i in range(3)) and all(limits[i]>=box[i]-guard for i in range(3,6))


def prioritized_enclosures(proposals,limit):
    """Bound optional optimization only; no geometry predicate lives here."""
    if type(limit) is not int or limit<1:raise ValueError('Invalid optional search limit')
    for p in proposals:
        if not math.isfinite(p['proposal_volume']) or p['proposal_volume']<=0:
            raise ValueError('Invalid optional proposal volume')
    return sorted(proposals,key=lambda p:(p['proposal_volume'],p['x'],p['y'],p['rlo'],p['rhi'],p['lo'],p['hi'],tuple(p['edge_indices'])))[:limit]
