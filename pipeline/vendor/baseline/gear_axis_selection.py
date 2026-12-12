"""Resolve planet axes from B-rep candidates and the actual tooth envelope.

Face ordering never selects an axis. A unique candidate must recover the declared
periodic tooth section; ambiguity and absent evidence remain explicit gaps.
This does not certify involute contact or repair a submitted gear definition.
"""
import math
from section_selection import acceptable

MAX_CANDIDATES = 32
# Four times the existing .004 mm section tessellation deflection. This is an
# axis-identification residual bound, not a fit/contact/strength tolerance.
PERIODICITY_LIMIT_MM = .016


def candidates(points):
    result=[]
    for point in sorted(tuple(float(v) for v in p) for p in points):
        if len(point)!=2 or not all(math.isfinite(v) for v in point):
            raise ValueError('Nonfinite gear-axis candidate')
        if not any(math.hypot(point[0]-p[0],point[1]-p[1])<=1e-6 for p in result):
            result.append(list(point))
    if not result or len(result)>MAX_CANDIDATES:
        raise ValueError('Gear-axis candidate count outside bounded support')
    return result


def select(spec,z,measure):
    accepted=[];attempts=[]
    for xy in candidates(spec['axis_candidates']):
        try:
            row=measure(xy,z)
            periodic=row.get('axis_periodicity_error_mm',float('inf'))
            valid=acceptable(row,spec['teeth'],spec['pitch']) and math.isfinite(periodic) and periodic<=PERIODICITY_LIMIT_MM
            attempts.append(dict(axis_xy_mm=xy,teeth=row.get('teeth'),periodicity_error_mm=periodic,accepted=valid))
            if valid:accepted.append((xy,row))
        except ValueError as exc:
            attempts.append(dict(axis_xy_mm=xy,error=str(exc),accepted=False))
    if len(accepted)!=1:
        raise ValueError('No uniquely verified planet tooth axis: '+str(attempts))
    xy,row=accepted[0]
    return dict(row,axis_selection=dict(method='unique-brep-axis-with-periodic-tooth-envelope-v1',
        axis_xy_mm=xy,candidate_count=len(attempts),attempts=attempts,
        periodicity_limit_mm=PERIODICITY_LIMIT_MM))
