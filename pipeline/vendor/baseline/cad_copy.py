"""Independent CAD copies with a lossless fallback for kernel copy failures.

No healing, fuzzy tolerance, body labels, or geometry-specific exemptions.
A serialized fallback is accepted only if validity and exact serialized BRep
bytes survive a round trip. This preserves indexed topology/geometry records.
"""
import Part


def clone(shape):
    if shape.isNull() or not shape.isValid():
        raise ValueError('Cannot copy invalid original CAD geometry')
    result = shape.copy()
    copy_valid = result.isValid()
    if copy_valid:
        return result
    original = shape.exportBrepToString()
    result = Part.Shape()
    result.importBrepFromString(original)
    # Restore the original Python shape subtype (e.g. Solid.CenterOfMass).
    # Serialization alone returns a generic Shape despite its solid topology.
    if type(shape) is not Part.Shape:
        result = result.getElement(shape.ShapeType + '1')
    if (not result.isValid() or result.exportBrepToString() != original
            or shape.exportBrepToString() != original):
        import json
        detail = dict(original_valid=shape.isValid(), kernel_copy_valid=copy_valid,
                      roundtrip_valid=result.isValid(), serialized_equal=result.exportBrepToString()==original,
                      original_unchanged=shape.exportBrepToString()==original, shape_type=shape.ShapeType)
        raise RuntimeError('CAD copy failed validity or exact BRep preservation: '+json.dumps(detail,sort_keys=True))
    return result


def immutable_mesh(shape, **settings):
    """Tessellate a separate shape; prohibit mutation of shared source BRep.

    Meshing adds triangulation caches to its argument. Those caches can change
    serialization/copy behavior even when the solid remains geometrically valid.
    They must never leak into another independent engineering check.
    """
    import MeshPart
    before = shape.exportBrepToString()
    target = clone(shape)
    mesh = MeshPart.meshFromShape(Shape=target, **settings)
    if shape.exportBrepToString() != before:
        raise RuntimeError('Mesher mutated shared original CAD geometry')
    return mesh
