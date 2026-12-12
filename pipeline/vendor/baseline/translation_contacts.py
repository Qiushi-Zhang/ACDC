"""Sufficient continuous nonpenetration certificates, including nominal touch.

Whole BRep bounds are used, never just vertices or animation samples. A shared
supporting plane can certify a translating pair even when its distance is zero.
Failure to find a plane is inconclusive. This does not certify fit installation,
retention, friction, thread engagement, tool compatibility or physical stability.
"""
import math
import FreeCAD as A

CAD_TOLERANCE_MM = 1e-7


def directions(a, b):
    result = [A.Vector(1, 0, 0), A.Vector(0, 1, 0), A.Vector(0, 0, 1)]
    yield from result
    for shape in (a, b):
        for face in shape.Faces:
            if type(face.Surface).__name__ != 'Plane':
                continue
            normal = face.normalAt(*face.Surface.parameter(face.CenterOfMass))
            normal.normalize()
            if not any(abs(normal.dot(n)) > 1 - 1e-12 for n in result):
                result.append(normal)
                yield normal


def interval(shape, normal):
    # Rotate the entire analytic BRep before obtaining its conservative bounds.
    # Projecting only the vertices would miss curved extrema.
    rotated = shape.copy()
    rotated.transformShape(A.Rotation(normal, A.Vector(0, 0, 1)).toMatrix())
    bounds = rotated.BoundBox
    values = (bounds.ZMin, bounds.ZMax)
    if not all(math.isfinite(v) for v in values):
        raise ValueError('Nonfinite CAD support bound')
    return values


class SupportBounds:
    """Reusable lazy bounds: stop after the first sufficient support plane.

    Preserve every candidate and its order. Later segments can continue the same
    iterator; previously measured bounds are reused without any approximation.
    """
    def __init__(self, moving, obstacle):
        self.cache = []
        self.remaining = ((list(n), interval(moving, n), interval(obstacle, n))
                          for n in directions(moving, obstacle))

    def __iter__(self):
        yield from self.cache
        for row in self.remaining:
            self.cache.append(row)
            yield row


def prepare(moving, obstacle):
    return SupportBounds(moving, obstacle)


def exterior_stage(shape, offset, obstacles):
    """Strictly outside a common enclosing slab of all present bodies.

Whole-BRep projections along measured face normals make this sufficient staging
test independent of the arbitrary world axes. A cavity is not exterior staging.
"""
    import Part
    if not obstacles:return None
    combined=Part.makeCompound(list(obstacles))
    for normal in directions(shape,combined):
        lo,hi=interval(shape,normal);other_lo,other_hi=interval(combined,normal)
        distance=normal.dot(A.Vector(*offset));lo+=distance;hi+=distance
        gap=max(other_lo-hi,lo-other_hi)
        if gap>CAD_TOLERANCE_MM:
            return dict(method='whole-BRep-exterior-support-slab',normal=list(normal),gap_mm=gap,
                        tool_interval_mm=[lo,hi],all_obstacle_interval_mm=[other_lo,other_hi])
    return None


def certify_segment(bounds, start, end):
    if any(len(v) != 3 or not all(math.isfinite(x) for x in v)
           for v in (start, end)):
        raise ValueError('Finite translation 3-vectors required')
    for normal, (lo, hi), (other_lo, other_hi) in bounds:
        offsets = [sum(x*y for x, y in zip(normal, v)) for v in (start, end)]
        swept_lo, swept_hi = lo + min(offsets), hi + max(offsets)
        gap = max(other_lo - swept_hi, swept_lo - other_hi)
        if gap >= -CAD_TOLERANCE_MM:
            return {'status': 'PASS', 'normal': normal, 'minimum_gap_mm': gap,
                    'moving_swept_interval_mm': [swept_lo, swept_hi],
                    'obstacle_interval_mm': [other_lo, other_hi],
                    'numerical_tolerance_mm': CAD_TOLERANCE_MM,
                    'method': 'whole-BRep-support-plane-linear-translation'}
    return None
