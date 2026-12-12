"""Separate test161: exact material union of the published rigid tool sections.

Tool dimensions and paths are unchanged. A compound is not a material union:
the native kernel can omit compound constituents during slab intersections.
This constructor emits one valid solid and retains fail-closed geometry checks.
"""
import math
import FreeCAD as A
import Part


def tool_shape(tip, axis, spec):
    axis = A.Vector(*axis)
    if not all(math.isfinite(v) for v in list(axis)+list(tip)) or axis.Length == 0:
        raise ValueError('Invalid rigid tool pose')
    axis.normalize()
    tip = A.Vector(*tip)
    pieces = []
    offset = 0.0
    for name in ('tip', 'shaft', 'handle'):
        length = spec[name+'_length_mm']
        radius = spec[name+'_radius_mm']
        if not all(math.isfinite(v) and v > 0 for v in (length, radius)):
            raise ValueError('Invalid published rigid tool dimensions')
        pieces.append(Part.makeCylinder(radius, length, tip+axis*offset, axis))
        offset += length
    result = pieces[0]
    for piece in pieces[1:]:
        result = result.fuse(piece)
    result = result.removeSplitter()
    if not result.isValid() or len(result.Solids) != 1 or result.Volume <= 0:
        raise ValueError('Rigid tool material union is not one valid solid')
    # Adjacent sections have disjoint axial interiors. Their volume sum must
    # equal the union; check each constituent separately, avoiding the faulty
    # compound boolean as a validation oracle. Use the existing volume metric.
    from prismatic_cover import material, VOLUME_EPS
    if abs(result.Volume-sum(p.Volume for p in pieces)) > VOLUME_EPS:
        raise ValueError('Rigid tool material union changed volume')
    if any(material(p.cut(result)) > VOLUME_EPS for p in pieces):
        raise ValueError('Rigid tool material union lost a constituent')
    return result
