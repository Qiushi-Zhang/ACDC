"""Sufficient whole-path reduction, using all material capable of collision.

For translations q(t), if x+q(t) belongs to the obstacle then x belongs to
the union of obstacle AABBs shifted by -q(t). The outward box of that union
therefore contains every possible colliding point of the moving solid.
No contact relation, sampled pose, or tessellation supplies acceptance here.
"""
import FreeCAD as A,Part
from relative_window import window
from brep_bounds import bounds
from assembly_geometry import working,fingerprint
from outcomes import IntegrityFailure

def restrict(shape,obstacle,start,end,guard):
    a=bounds(shape);b=bounds(obstacle)
    coordinates=lambda q:tuple(getattr(q,n+s) for s in ('Min','Max') for n in 'XYZ')
    source_box=coordinates(a);obstacle_box=coordinates(b)
    region=window(obstacle_box,start,end,guard)
    if not any(region[i]>source_box[i] or region[i+3]<source_box[i+3] for i in range(3)):
        return None
    lo=region[:3];hi=region[3:]
    if any(hi[i]<=lo[i] for i in range(3)):return None
    before=fingerprint(shape);obstacle_before=fingerprint(obstacle)
    box=Part.makeBox(*(hi[i]-lo[i] for i in range(3)),A.Vector(*lo))
    if not box.isValid() or not box.Solids:raise ValueError('Invalid relevant-material box')
    # Validate the constructed box's actual bounds against the unexpanded
    # inverse-swept bounds, rather than trusting construction arithmetic.
    actual=coordinates(bounds(box,include_shape_tolerance=False))
    required=window(obstacle_box,start,end,0.)
    if any(actual[i]>required[i] or actual[i+3]<required[i+3] for i in range(3)):
        raise ValueError('Constructed relevant-material box does not enclose path window')
    clipped=working(shape).common(box)
    if not clipped.isNull() and not clipped.isValid():raise ValueError('Invalid relevant-material intersection')
    if fingerprint(shape)!=before or fingerprint(obstacle)!=obstacle_before:
        raise IntegrityFailure('INTEGRITY_HALT regional query changed original CAD')
    evidence=dict(method='inverse-swept-obstacle-AABB-material-restriction',source_sha256=before,
        obstacle_sha256=obstacle_before,source_bounds_mm=source_box,obstacle_bounds_mm=obstacle_box,
        inverse_swept_bounds_mm=region,constructed_box_bounds_mm=actual,
        original_volume_mm3=float(shape.Volume),relevant_volume_mm3=float(clipped.Volume),
        clipping_brep_sha256=fingerprint(clipped),start_mm=list(start),end_mm=list(end),
        proof='Every possible collision point lies in the inverse-swept obstacle box; excluded source material cannot reach the obstacle anywhere on this segment',
        original_geometry_unchanged=True)
    return clipped,evidence
