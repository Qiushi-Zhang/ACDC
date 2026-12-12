"""Sufficient complete conical/quarter-toroidal screw-tip certificate.

Only nominal exterior extent; not thread, socket, material or purchase identity.
"""
import math
EPS=1e-7
AREA_EPS=1e-6

def parameters(kind, radius, small_radius, height, area, major=None, minor=None):
    values=[radius,small_radius,height,area]+([] if major is None else [major,minor])
    if not all(isinstance(v,(int,float)) and math.isfinite(v) for v in values):return None
    if radius<=EPS or small_radius<=EPS or small_radius>=radius-EPS or height<=EPS:return None
    if kind=='Cone':expected=math.pi*(radius+small_radius)*math.hypot(height,radius-small_radius)
    elif kind=='Toroid':
        if major is None or minor is None or major<=EPS or minor<=EPS:return None
        if max(abs(major-small_radius),abs(major+minor-radius),abs(height-minor))>EPS:return None
        expected=2*math.pi*minor*(major*math.pi/2+minor)
    else:return None
    if abs(area-expected)>AREA_EPS:return None
    return dict(kind=kind,radius_mm=radius,end_radius_mm=small_radius,height_mm=height,area_mm2=area,expected_area_mm2=expected)

def certify(shape, shank, head_sign, tip, axis, origin, circular_boundaries):
    from translation_contacts import interval
    surface=tip.Surface;kind=type(surface).__name__
    if kind not in ('Cone','Toroid') or tip.Orientation!='Forward':return None
    def coaxial(s):return abs(abs(s.Axis.dot(axis))-1)<=EPS and (s.Center-origin).cross(axis).Length<=EPS
    if not coaxial(surface):return None
    # Toroidal seam arcs are meridians, not the two axial boundary circles.
    edges=[e for e in tip.Edges if type(e.Curve).__name__=='Circle' and coaxial(e.Curve)]
    circles=circular_boundaries(edges)
    if len(circles)!=2:return None
    small,big=sorted(circles,key=lambda c:c.Radius)
    radius=shank.Surface.Radius;lo,hi=interval(shank,axis);join=lo if head_sign>0 else hi
    a=big.Center.dot(axis);end=small.Center.dot(axis);height=(join-end)*head_sign
    if abs(big.Radius-radius)>EPS or abs(a-join)>EPS:return None
    args={} if kind=='Cone' else dict(major=float(surface.MajorRadius),minor=float(surface.MinorRadius))
    result=parameters(kind,radius,small.Radius,height,float(tip.Area),**args)
    if result is None:return None
    tlo,thi=interval(tip,axis)
    if max(abs(tlo-min(join,end)),abs(thi-max(join,end)))>EPS:return None
    if kind=='Toroid' and abs(surface.Center.dot(axis)-join)>EPS:return None
    # End material must close at the measured narrow circular boundary.
    caps=[]
    for i,f in enumerate(shape.Faces,1):
        if type(f.Surface).__name__!='Plane':continue
        flo,fhi=interval(f,axis)
        if max(abs(flo-end),abs(fhi-end))>EPS:continue
        if abs(abs(f.normalAt(0,0).dot(axis))-1)>EPS:continue
        if abs(f.Area-math.pi*small.Radius**2)>AREA_EPS:continue
        cs=circular_boundaries(f.Edges)
        if len(cs)==1 and coaxial(cs[0]) and abs(cs[0].Radius-small.Radius)<=EPS:caps.append(i)
    if len(caps)!=1:return None
    return dict(result,join_axial_mm=join,end_axial_mm=end,end_face_index=caps[0])
