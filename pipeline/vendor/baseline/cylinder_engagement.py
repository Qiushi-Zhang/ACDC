"""Certify full cylindrical engagement on the COMMON interval of trimmed faces."""
import math
import numpy as np
from cylindrical_seats import bounds

def measure(af,bf,am,bm,tolerance=1e-4):
    import FreeCAD as A
    import Part
    axis=np.asarray(am['Axis'],float);a=np.asarray(am['Center'],float);b=np.asarray(bm['Center'],float)
    if am['type']!='Cylinder' or bm['type']!='Cylinder' or np.linalg.norm(np.cross(a-b,axis))>tolerance:return None
    aa=bounds(am,axis);bb=bounds(bm,axis)
    if aa is None or bb is None:return None
    lo=max(aa[0],bb[0]);hi=min(aa[1],bb[1])
    if hi-lo<=1e-5:return None
    origin=a+axis*(lo-a@axis);shell=Part.makeCylinder(max(am['Radius'],bm['Radius'])+1,hi-lo,A.Vector(*origin),A.Vector(*axis))
    areas=[face.common(shell).Area for face in [af,bf]]
    expected=[2*math.pi*f['Radius']*(hi-lo) for f in [am,bm]]
    if any(abs(x-y)>max(1e-6,y*1e-7) for x,y in zip(areas,expected)):return None
    return dict(axis=axis.tolist(),origin_mm=origin.tolist(),axial_interval_mm=[lo,hi],length_mm=hi-lo,
                engagement_certificate={'method':'actual-trimmed-cylinder-common-interval-area','full_circumference':True,
                                        'actual_areas_mm2':areas,'expected_areas_mm2':expected,'face_ids':[am['face'],bm['face']]})
