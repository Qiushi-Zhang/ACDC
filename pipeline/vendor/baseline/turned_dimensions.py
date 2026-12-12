"""Actual axis-relative envelope dimensions for bounded turned hardware.

This measures rotationally symmetric analytic bodies only. It does not establish
thread form, bearing function, catalog identity, fit, retention or capacity.
"""
import math
from common import finding


def measure(shape):
    import FreeCAD as A
    from translation_contacts import interval
    cylinders=[f for f in shape.Faces if type(f.Surface).__name__=='Cylinder']
    if not cylinders:
        return finding(False,'Turned-body measurement needs an actual cylindrical axis')
    reference=max(cylinders,key=lambda f:f.Area).Surface
    axis=reference.Axis;center=reference.Center
    bore=[];witnesses=[]
    for index,face in enumerate(shape.Faces,1):
        surface=face.Surface;kind=type(surface).__name__
        if kind=='Plane':
            if abs(abs(surface.Axis.dot(axis))-1)>1e-7:
                return finding(False,'Turned-body measurement does not cover non-axial planar cuts')
            continue
        if kind not in ('Cylinder','Cone','Toroid'):
            return finding(False,'Turned-body measurement does not cover surface '+kind)
        if (abs(abs(surface.Axis.dot(axis))-1)>1e-7 or
                (surface.Center-center).cross(axis).Length>1e-6):
            return finding(False,'Turned-body surfaces do not share one measured axis')
        if abs(abs(face.ParameterRange[1]-face.ParameterRange[0])-2*math.pi)>1e-7:
            return finding(False,'Turned-body measurement requires complete circumferential faces')
        if kind=='Cylinder':
            lo,hi=interval(face,axis)
            if hi-lo<=1e-7 or abs(face.Area-2*math.pi*surface.Radius*(hi-lo))>1e-5:
                return finding(False,'Turned-body cylinder is interrupted or incompletely measured')
            if face.Orientation=='Reversed':bore.append(2*surface.Radius)
        witnesses.append(index)
    # Transform a COPY of the complete analytic solid, including curved extrema.
    # World-axis boxes or vertex-only projections cannot measure arbitrary poses.
    local=shape.copy();local.transformShape(A.Rotation(axis,A.Vector(0,0,1)).toMatrix())
    bounds=local.optimalBoundingBox(False,False)
    diameters=[bounds.XLength,bounds.YLength];width=bounds.ZLength
    if (not all(math.isfinite(v) and v>1e-7 for v in [*diameters,width]) or
            abs(diameters[0]-diameters[1])>1e-5):
        return finding(False,'Complete turned-body axial/radial extents are inconsistent')
    return dict(**finding(True,'Whole analytic body measured relative to its cylindrical axis'),
        dimensions_mm=dict(od=max(diameters),width=width,bore=min(bore) if bore else None),
        axis=list(axis),axis_origin_mm=list(center),curved_faces=witnesses,
        scope='Exterior envelope and smallest full cylindrical bore only; no source, functional or strength certificate')
