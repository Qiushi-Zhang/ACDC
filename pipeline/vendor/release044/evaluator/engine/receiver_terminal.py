"""Exact closed conical continuation of a nominal cylindrical receiver.

The selected cylindrical engagement length is never extended. This certificate
only distinguishes a closed drill-tip cavity from a channel to the exterior.
Partial, perforated, detached, or unrecognized terminal geometry remains a gap.
"""
import math
import FreeCAD as A,Part
from bearing_nominal_cad import interval
EPS=1e-5

def conical_terminal(body,selected,axis,center,end,radius):
    axis=A.Vector(*axis);center=A.Vector(*center)
    for index,f in enumerate(body.Faces,1):
        if type(f.Surface).__name__!='Cone' or f.Orientation!='Reversed':continue
        if f.Surface.Axis.cross(axis).Length>1e-7 or (f.Surface.Center-center).cross(axis).Length>EPS:continue
        lo,hi=interval(f,list(axis))
        if abs(lo-end)>EPS or hi-lo<=EPS:continue
        circles=[]
        for e in f.Edges:
            c=e.Curve
            if type(c).__name__!='Circle':continue
            if c.Axis.cross(axis).Length>1e-7 or (c.Center-center).cross(axis).Length>EPS:continue
            circles.append((c.Center.dot(axis),c.Radius))
        rs=[]
        for z in (lo,hi):
            vals=[r for zz,r in circles if abs(zz-z)<=EPS]
            if not vals or max(vals)-min(vals)>EPS:break
            rs.append(vals[0])
        if len(rs)!=2 or rs[0]>radius+EPS or not 0<=rs[1]<rs[0]-EPS:continue
        # An exact drill-tip cone may end at its apex rather than a finite
        # circular cap. Compare the complete lateral surface to a zero-tip
        # cone; a perforated, truncated or incomplete surface cannot supply
        # this certificate merely from a center-line occupancy probe.
        apex=rs[1]<=1e-9
        terminal_radius=0. if apex else rs[1]
        if not apex and rs[1]<=EPS:continue
        start=center+axis*(lo-center.dot(axis));tip=center+axis*(hi-center.dot(axis))
        cone=Part.makeCone(rs[0],terminal_radius,hi-lo,start,axis)
        lateral=next(g for g in cone.Faces if type(g.Surface).__name__=='Cone')
        missing=lateral.cut(f).Area
        if missing>1e-6 or abs(f.Area-lateral.Area)>1e-6:continue
        # Connected to the exact selected bore, not a remote cavity on its axis.
        seam=selected.section(f).Length;shoulder_faces=[]
        if abs(seam-2*math.pi*radius)>1e-5:
            if radius-rs[0]<=EPS:continue
            outer=Part.Face(Part.Wire(Part.makeCircle(radius,start,axis)))
            inner=Part.Face(Part.Wire(Part.makeCircle(rs[0],start,axis)))
            annulus=outer.cut(inner)
            for j,g in enumerate(body.Faces,1):
                if type(g.Surface).__name__!='Plane' or g.normalAt(0,0).dot(axis)>-1+1e-7:continue
                if annulus.cut(g).Area>1e-7:continue
                if abs(selected.section(g).Length-2*math.pi*radius)>1e-5 or abs(f.section(g).Length-2*math.pi*rs[0])>1e-5:continue
                shoulder_faces.append(j)
            if not shoulder_faces:continue
        caps=[]
        if not apex:
            cap=next(g for g in cone.Faces if type(g.Surface).__name__=='Plane' and abs(g.CenterOfMass.dot(axis)-hi)<EPS)
            for j,g in enumerate(body.Faces,1):
                if type(g.Surface).__name__!='Plane' or g.normalAt(0,0).dot(axis)>-1+1e-7:continue
                if cap.cut(g).Area<=1e-7:caps.append(j)
            if not caps:continue
        cavity_overlap=cone.common(body).Volume
        # Verify actual material behind the entire cap, not merely a center point.
        backing_radius=min(rs[0]/4,(hi-lo)/4) if apex else rs[1]
        backing=Part.makeCylinder(backing_radius,10*EPS,tip+axis*EPS,axis)
        backing_missing=backing.cut(body).Volume
        if cavity_overlap>1e-7 or backing_missing>1e-9:continue
        return dict(method='exact_closed_conical_continuation',cone_face=index,cap_faces=caps,
                    interval_mm=[lo,hi],radii_mm=rs,missing_lateral_area_mm2=missing,
                    connected_seam_length_mm=seam,shoulder_faces=shoulder_faces,cavity_overlap_mm3=cavity_overlap,
                    backing_missing_volume_mm3=backing_missing,
                    terminal_kind='closed_apex' if apex else 'planar_cap',backing_radius_mm=backing_radius,
                    engagement_length_extended=False)
    return None
