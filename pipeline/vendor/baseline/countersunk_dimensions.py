"""Axis-relative measurements for a bounded smooth countersunk screw model.

No thread or purchased-product identity is inferred from the shape. Unsupported
representations remain unmeasured instead of using a world-axis bounding box.
"""
import math
from common import finding


def measure(shape):
    from translation_contacts import interval
    cylinders=[f for f in shape.Faces if type(f.Surface).__name__=='Cylinder' and f.Orientation=='Forward']
    cones=[f for f in shape.Faces if type(f.Surface).__name__=='Cone' and f.Orientation=='Forward']
    if len(cylinders)!=1 or len(cones)!=1:
        return finding(False,'Countersunk screw measurement requires one full external shank cylinder and one conical head')
    shank,head=cylinders[0],cones[0];axis=shank.Surface.Axis;radius=shank.Surface.Radius
    lo,hi=interval(shank,axis)
    if hi-lo<=1e-7 or abs(shank.Area-2*math.pi*radius*(hi-lo))>1e-6:
        return finding(False,'External screw shank is not a complete nominal cylindrical land')
    if abs(abs(head.Surface.Axis.dot(axis))-1)>1e-7 or (head.Surface.Center-shank.Surface.Center).cross(axis).Length>1e-7:
        return finding(False,'External screw head and shank are not coaxial')
    circles=[e.Curve for e in head.Edges if type(e.Curve).__name__=='Circle']
    if not circles or any(abs(abs(c.Axis.dot(axis))-1)>1e-7 or (c.Center-shank.Surface.Center).cross(axis).Length>1e-7 for c in circles):
        return finding(False,'Circular conical head boundaries are unavailable')
    hlo,hhi=interval(head,axis);slo,shi=interval(shape,axis)
    diameter=2*max(c.Radius for c in circles)
    if diameter<=2*radius or hhi-hlo<=1e-7:
        return finding(False,'Positive countersunk head extent is unavailable')
    return dict(**finding(True,'Actual axis-relative countersunk screw dimensions'),
        dimensions_mm=dict(diameter=2*radius,length=shi-slo,head_diameter=diameter,head_height=hhi-hlo),
        axis=list(axis),shank_interval_mm=[lo,hi],head_interval_mm=[hlo,hhi],
        scope='Nominal exterior dimensions only; pitch, threaded extent, socket and product identity require separate evidence')
