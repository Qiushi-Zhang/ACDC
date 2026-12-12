"""Saved single-extruder profile coordinates, shared by scoring and feedback."""
import math


def extruder_offset(settings):
    raw = settings['extruder_offset']
    if not isinstance(raw, list) or len(raw) != 1 or not isinstance(raw[0], str):
        raise ValueError('Only one explicit single-extruder offset is supported')
    values = [float(x) for x in raw[0].split('x')]
    if len(values) != 2 or not all(math.isfinite(x) for x in values):
        raise ValueError('Invalid extruder offset')
    return values


def plate_points(points, offset):
    # Shift tessellated points, not parser state or relative arc-center offsets.
    return [[p[0] + offset[0], p[1] + offset[1]] for p in points]
