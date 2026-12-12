"""Exact exterior countersunk profile, optionally with a cylindrical head rim and certified end treatment.

Nominal dimensions and semantic drive-plane placement only. This does not infer
thread pitch, socket shape, material, strength, or purchased product identity.
"""
import math
from common import finding

EPS=1e-7
AREA_EPS=1e-6

def circular_boundaries(edges):
    """Aggregate split arcs only when exact BRep union covers one full circle."""
    import Part
    groups=[]
    for edge in edges:
        c=edge.Curve
        if type(c).__name__!='Circle':continue
        group=next((g for g in groups if abs(g[0].Radius-c.Radius)<=EPS and
            (g[0].Center-c.Center).Length<=EPS and abs(abs(g[0].Axis.dot(c.Axis))-1)<=EPS),None)
        if group is None:groups.append([c,[edge]])
        else:group[1].append(edge)
    result=[]
    for c,arcs in groups:
        whole=Part.makeCircle(c.Radius,c.Center,c.Axis);union=Part.makeCompound(arcs)
        if abs(sum(e.Length for e in arcs)-2*math.pi*c.Radius)>AREA_EPS:return []
        if whole.cut(union).Length>AREA_EPS or abs(whole.common(union).Length-whole.Length)>AREA_EPS:return []
        result.append(c)
    return result

def measure(shape):
    from translation_contacts import interval
    if len(shape.Solids)!=1 or not shape.isValid():
        return finding(False,'Countersunk exterior requires one valid solid')
    cylinders=[(i,f) for i,f in enumerate(shape.Faces,1) if type(f.Surface).__name__=='Cylinder' and f.Orientation=='Forward']
    cones=[(i,f) for i,f in enumerate(shape.Faces,1) if type(f.Surface).__name__=='Cone' and f.Orientation=='Forward']
    tori=[(i,f) for i,f in enumerate(shape.Faces,1) if type(f.Surface).__name__=='Toroid' and f.Orientation=='Forward']
    if len(cylinders) not in (1,2) or len(cones) not in (1,2) or len(tori)>1 or len(cones)+len(tori)>2:
        return finding(False,'Countersunk exterior requires a shank, unique conical head, optional head rim and one certified tip treatment')
    cylinders.sort(key=lambda x:x[1].Surface.Radius)
    si,shank=cylinders[0]
    # A head expands beyond the shank radius; an end chamfer contracts from it.
    head_candidates=[]
    for i,f in cones:
        cs=circular_boundaries(f.Edges)
        if len(cs)==2 and max(c.Radius for c in cs)>shank.Surface.Radius+EPS and abs(min(c.Radius for c in cs)-shank.Surface.Radius)<=EPS:head_candidates.append((i,f))
    if len(head_candidates)!=1:return finding(False,'Unique conical head expanding from measured shank radius is not certified')
    ci,head=head_candidates[0]
    axis=shank.Surface.Axis;origin=shank.Surface.Center;radius=shank.Surface.Radius
    def coaxial(surface):
        return abs(abs(surface.Axis.dot(axis))-1)<=EPS and (surface.Center-origin).cross(axis).Length<=EPS
    def full_cylinder(f):
        lo,hi=interval(f,axis)
        return coaxial(f.Surface) and hi-lo>EPS and abs(f.Area-2*math.pi*f.Surface.Radius*(hi-lo))<=AREA_EPS
    if not full_cylinder(shank) or not coaxial(head.Surface):
        return finding(False,'Complete coaxial shank and conical head required')
    circles=circular_boundaries(head.Edges)
    if len(circles)!=2 or any(not coaxial(c) for c in circles):
        return finding(False,'Two complete coaxial circular head boundaries required')
    circles.sort(key=lambda c:c.Radius)
    small,big=circles;rmax=big.Radius
    join=small.Center.dot(axis);cone_top=big.Center.dot(axis)
    height=abs(cone_top-join);sign=1 if cone_top>join else -1
    if abs(small.Radius-radius)>EPS or rmax<=radius+EPS or height<=EPS:
        return finding(False,'Conical head must join the measured shank radius and expand outward')
    area=math.pi*(radius+rmax)*math.hypot(height,rmax-radius)
    if abs(head.Area-area)>AREA_EPS:
        return finding(False,'Conical head is not a complete nominal frustum')
    lo,hi=interval(shank,axis)
    if abs((hi if sign>0 else lo)-join)>EPS:
        return finding(False,'Shank and narrow conical end do not meet on opposite axial sides')
    top=cone_top;rim=None
    if len(cylinders)==2:
        ri,rf=cylinders[1];rlo,rhi=interval(rf,axis)
        if not full_cylinder(rf) or abs(rf.Surface.Radius-rmax)>EPS or abs((rlo if sign>0 else rhi)-cone_top)>EPS:
            return finding(False,'Head rim must be a complete coaxial cylinder joined to the wide conical end')
        top=rhi if sign>0 else rlo
        rim=dict(face_index=ri,radius_mm=rmax,interval_mm=[rlo,rhi])
    slo,shi=interval(shape,axis)
    end=lo if sign>0 else hi;tip=None
    treatments=[(i,f) for i,f in cones+tori if i!=ci]
    if treatments:
        from screw_tip_profile import certify
        ti,tf=treatments[0];tip=certify(shape,shank,sign,tf,axis,origin,circular_boundaries)
        if tip is None:return finding(False,'Complete coaxial tip treatment opposite the head is not certified')
        tip['face_index']=ti;end=tip['end_axial_mm']
    expected=sorted([end,top])
    if abs(slo-expected[0])>EPS or abs(shi-expected[1])>EPS:
        return finding(False,'Solid extends beyond the certified shank and head profile')
    # A planar end at the measured rim/cone top anchors the existing semantic
    # screw-drive convention. Interior drive recesses are not inferred.
    caps=[]
    for i,f in enumerate(shape.Faces,1):
        if type(f.Surface).__name__!='Plane':continue
        flo,fhi=interval(f,axis)
        if max(abs(flo-top),abs(fhi-top))>EPS:continue
        if abs(abs(f.normalAt(0,0).dot(axis))-1)>EPS:continue
        if any(coaxial(c) and abs(c.Radius-rmax)<=EPS for c in circular_boundaries(f.Edges)):caps.append(i)
    if len(caps)!=1:return finding(False,'Unique planar head-top boundary is not certified')
    point=origin+axis*(top-origin.dot(axis));direction=axis*sign
    return dict(**finding(True,'Actual axis-relative countersunk screw dimensions including measured head rim'),
        dimensions_mm=dict(diameter=2*radius,length=shi-slo,head_diameter=2*rmax,head_height=abs(top-join)),
        axis=list(axis),shank_interval_mm=[lo,hi],head_interval_mm=sorted([join,top]),
        shank_face_index=si,head_face_index=ci,head_rim=rim,tip_treatment=tip,head_top_face_index=caps[0],
        drive_point_mm=list(point),drive_outward_axis=list(direction),
        scope='Nominal exterior dimensions and semantic drive plane only; pitch, threaded extent, socket and product identity require separate evidence')

def drive_anchor(shape,shank,head):
    """Bind the measured exterior to the submitted shank and head faces."""
    r=measure(shape)
    if r['status']!='PASS':return r
    if not shape.Faces[r['shank_face_index']-1].isSame(shank) or not shape.Faces[r['head_face_index']-1].isSame(head):
        return finding(False,'Declared shank/head faces do not bind the measured countersunk exterior')
    return r
