"""Identify an actual chamfer adjoining the selected full cylindrical surface.

The final pair-overlap interval is not the entry location for a far bearing in a
shared bore. Only topologically adjacent coaxial, correctly oriented relief is
recognized here. This is local geometry, not a press/obstacle/process certificate.
"""
import math

def entries(shapes,a,b,hole,shaft,axis):
    from translation_contacts import interval
    result=[]
    for owner,selected in [(a,hole),(b,shaft)]:
        shape=shapes[owner];cylinder=shape.Faces[selected['face']-1]
        lo,hi=interval(cylinder,axis);origin=cylinder.Surface.Center;radius=cylinder.Surface.Radius
        for i,face in enumerate(shape.Faces,1):
            cone=face.Surface
            if type(cone).__name__!='Cone' or abs(cone.Axis.dot(axis))<1-1e-7:continue
            if face.Orientation!=cylinder.Orientation or (cone.Apex-origin).cross(axis).Length>1e-4:continue
            if not any(e.isSame(other) for e in face.Edges for other in cylinder.Edges):continue
            low,high=interval(face,axis)
            # Cone must lie beyond an endpoint of the entire selected cylinder.
            if abs(low-hi)<1e-5 and high>hi+1e-7:at,away=hi,high
            elif abs(high-lo)<1e-5 and low<lo-1e-7:at,away=lo,low
            else:continue
            apex=cone.Apex.dot(axis);slope=abs(math.tan(cone.SemiAngle))
            adjacent_radius=abs(at-apex)*slope;outer_radius=abs(away-apex)*slope
            if abs(adjacent_radius-radius)>1e-4:continue
            relief=outer_radius-radius if owner==a else radius-outer_radius
            if relief<=1e-7:continue
            axial=high-low
            # Reject partial conical patches; a local cut is not an annular entry.
            area=math.pi*(adjacent_radius+outer_radius)*math.hypot(axial,relief)
            if abs(face.Area-area)>max(1e-6,area*1e-6):continue
            result.append(dict(owner=owner,face=i,axial_mm=axial,radial_mm=relief,
                               cylinder_face=selected['face'],cylinder_interval_mm=[lo,hi],
                               entry_interval_mm=[low,high],method='adjacent-full-cylinder-annular-relief'))
    return result
