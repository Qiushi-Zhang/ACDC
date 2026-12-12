"""Sufficient full-circumference radial wall certificate on a measured seat land.

A complete annular shell of required thickness must be contained in the actual
CAD solid. A failed containment check is not alone a failure witness: unusual
seat topology can make this sufficient test inapplicable. B-rep tolerances apply.
"""
import math

def certify(shape,xy,radius,low,high,thickness=.8):
    result=certify_axis(shape,[*xy,low],[0,0,1],radius,high-low,thickness)
    result.update(axis_xy_mm=list(xy),axial_range_mm=[low,high])
    return result


def certify_axis(shape,origin,axis,radius,length,thickness=.8):
    import FreeCAD as A
    import Part
    if not all(math.isfinite(float(v)) for v in [*origin,*axis,radius,length,thickness]) or radius<=0 or length<=0 or thickness<=0 or abs(math.hypot(*axis)-1)>1e-7:
        return {'certified':False,'reason':'Invalid cylindrical seat dimensions'}
    try:
        base=A.Vector(*origin);direction=A.Vector(*axis)
        outer=Part.makeCylinder(radius+thickness,length,base,direction)
        inner=Part.makeCylinder(radius,length,base,direction)
        shell=outer.cut(inner)
        if not shape.isValid() or not shell.isValid() or shell.Volume<=0:
            return {'certified':False,'reason':'Invalid CAD or required shell'}
        outside=shell.cut(shape)
        tol=max(1e-8,float(shell.Volume)*1e-9)
        valid=outside.isNull() or outside.isValid()
        missing=0. if outside.isNull() else float(outside.Volume)
        return {'certified':bool(valid and -tol<=missing<=tol),'method':'full-annular-shell-containment',
                'required_thickness_mm':thickness,'origin_mm':list(origin),'axis':list(axis),'hole_radius_mm':radius,
                'axial_length_mm':length,'required_shell_volume_mm3':float(shell.Volume),
                'outside_volume_mm3':missing,'volume_tolerance_mm3':tol,
                'scope':'Complete radial shell along the selected actual cylindrical engagement land; B-rep tolerance applies. Failure to certify is not alone physical failure.'}
    except Exception as e:
        return {'certified':False,'reason':'B-rep containment unavailable: '+str(e)}
