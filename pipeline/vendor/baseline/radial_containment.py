"""Sufficient whole-solid axial-cylinder containment, at nominal CAD precision.
A positive-volume or face/edge residual never becomes a containment certificate.
"""
import math

def certify(shape, origin, radius):
    import FreeCAD as A
    import Part
    result=dict(certified=False,method='whole-solid-cylinder-boolean-difference',radius_mm=radius,
                origin_xy_mm=list(origin),cad_radial_margin_mm=1e-6)
    if len(origin)!=2 or not all(math.isfinite(x) for x in [*origin,radius]) or radius<=0:
        return dict(result,reason='Finite axis origin and positive radius required')
    if not shape.Solids or not shape.isValid() or shape.Volume<=0:
        return dict(result,reason='Valid positive-volume solid geometry required')
    try:
        b=shape.optimalBoundingBox(False,False)
        cylinder=Part.makeCylinder(radius,b.ZMax-b.ZMin+2,A.Vector(origin[0],origin[1],b.ZMin-1))
        outside=shape.cut(cylinder)
        empty=(outside.isValid() and not outside.Faces and not outside.Edges and not outside.Vertexes and not outside.Solids and outside.Volume==0)
        return dict(result,certified=bool(empty),outside_volume_mm3=outside.Volume,
                    residual_faces=len(outside.Faces),residual_edges=len(outside.Edges),
                    reason='Empty whole-solid difference' if empty else 'Nonempty whole-solid difference; original bound retained')
    except Exception as exc:
        return dict(result,reason='CAD containment unavailable; original bound retained',error_type=type(exc).__name__)
