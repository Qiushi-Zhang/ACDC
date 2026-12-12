"""Sufficient clearance of a whole swept box against the actual obstacle.

This detects empty space inside a hollow obstacle even when the two AABBs
overlap. Positive box overlap is inconclusive and never a failure witness.
"""
import FreeCAD as A,Part
from relative_window import window
from brep_bounds import bounds
from assembly_geometry import working,fingerprint
from outcomes import IntegrityFailure

def certify(shape,obstacle,start,end,guard):
    from prismatic_cover import material,VOLUME_EPS
    coordinates=lambda b:tuple(getattr(b,n+s) for s in ('Min','Max') for n in 'XYZ')
    source_box=coordinates(bounds(shape))
    # Inverse-window algebra with negated offsets is the forward swept AABB.
    lower_upper=window(source_box,[-x for x in start],[-x for x in end],guard)
    required=window(source_box,[-x for x in start],[-x for x in end],0.)
    lo=lower_upper[:3];hi=lower_upper[3:]
    if any(hi[i]<=lo[i] for i in range(3)):raise ValueError('Degenerate swept box')
    solid=Part.makeBox(*(hi[i]-lo[i] for i in range(3)),A.Vector(*lo))
    if not solid.isValid() or not solid.Solids:raise ValueError('Invalid swept box')
    actual=coordinates(bounds(solid,include_shape_tolerance=False))
    if any(actual[i]>required[i] or actual[i+3]<required[i+3] for i in range(3)):
        raise ValueError('Constructed swept box does not enclose required motion')
    before=fingerprint(obstacle);overlap=material(solid.common(working(obstacle)))
    if fingerprint(obstacle)!=before:raise IntegrityFailure('INTEGRITY_HALT swept-box query changed obstacle')
    return dict(clear=overlap<=VOLUME_EPS,method='conservative-swept-box-against-actual-obstacle',
        source_bounds_mm=source_box,swept_bounds_mm=lower_upper,constructed_box_bounds_mm=actual,
        overlap_mm3=overlap,obstacle_sha256=before,start_mm=list(start),end_mm=list(end),
        proof='The box encloses every translated source pose; its clearance from actual obstacle material is sufficient',
        positive_overlap_is_inconclusive=True)
