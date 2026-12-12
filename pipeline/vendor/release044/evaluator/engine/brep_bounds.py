"""Original BRep bounds independent of display/meshing triangulation caches.

FreeCAD's BoundBox can shrink to cached triangle extrema. Exclusion predicates
must use the original geometry and include the kernel's existing shape tolerance.
Nominal dimensions may request the original geometric extrema without that
padding. Neither operation changes a shape or its mesh, nor any decision epsilon.
"""
import math

def bounds(shape, *, include_shape_tolerance=True):
    result=shape.optimalBoundingBox(False,include_shape_tolerance)
    values=[getattr(result,k+s) for k in 'XYZ' for s in ('Min','Max')]
    if not all(math.isfinite(x) for x in values) or any(values[2*i]>values[2*i+1] for i in range(3)):
        raise ArithmeticError('Invalid original BRep bounding box')
    return result
