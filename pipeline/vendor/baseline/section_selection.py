"""Bounded, geometry-event-based section candidates for stepped gear bodies.

An occurrence's bounding-box midpoint can lie in a recess or counterbore.
Check common planes for all members of a stage, never unrelated per-part planes.
This certifies sampled tooth sections, not continuous contact or mesh quality.
"""
import math


def candidate_intervals(bounds, events, tolerance=1e-6, limit=64):
    if not bounds:
        raise ValueError('No gear axial bounds')
    lo=max(x[0] for x in bounds);hi=min(x[1] for x in bounds)
    if not math.isfinite(lo+hi) or hi-lo<=tolerance:
        raise ValueError('No positive common axial gear span')
    values=sorted([lo,hi]+[float(z) for z in events if math.isfinite(z) and lo<z<hi])
    unique=[]
    for z in values:
        if not unique or z-unique[-1]>tolerance:unique.append(z)
    intervals=[(a,b) for a,b in zip(unique,unique[1:]) if b-a>tolerance]
    if len(intervals)>limit:
        raise ValueError('Axial section event count exceeds supported bounded search')
    return sorted(intervals,key=lambda ab:(-(ab[1]-ab[0]),ab[0]))


def acceptable(row, teeth, pitch):
    return (row.get('teeth')==teeth and
            row.get('rmin',float('inf'))<pitch<row.get('rmax',-float('inf')))


def select_common(intervals, specifications, measure):
    attempts=[];first=None;valid=[]
    def sample(lo,hi):
        z=(lo+hi)/2;rows=[];reasons=[]
        for spec in specifications:
            try:row=measure(spec,z)
            except ValueError as exc:row={'error':str(exc)}
            rows.append(dict(instance_id=spec['instance_id'],role=spec['role'],
                             expected_teeth=spec['teeth'],**row))
            if not acceptable(row,spec['teeth'],spec['pitch']):
                reasons.append(spec['instance_id'])
        return rows,reasons
    for lo,hi in sorted(intervals):
        rows,reasons=sample(lo,hi)
        if first is None:first=rows
        attempts.append(dict(z_mm=(lo+hi)/2,event_interval_mm=[lo,hi],unverified=reasons))
        if not reasons:valid.append((lo,hi,rows))
    runs=[]
    for lo,hi,rows in valid:
        if runs and abs(runs[-1][1]-lo)<1e-6:runs[-1][1]=hi
        else:runs.append([lo,hi])
    for lo,hi in sorted(runs,key=lambda ab:(-(ab[1]-ab[0]),ab[0])):
        rows,reasons=sample(lo,hi)
        if not reasons:
            return rows,dict(status='PASS',selected_z_mm=(lo+hi)/2,event_interval_mm=[lo,hi],
                             attempts=attempts,scope='Common sampled tooth planes and bounded load window; no continuous gear-contact certificate')
    if valid:
        lo,hi,rows=max(valid,key=lambda row:row[1]-row[0])
        return rows,dict(status='PASS',selected_z_mm=(lo+hi)/2,event_interval_mm=[lo,hi],
                         attempts=attempts,scope='Single common sampled tooth plane; merged window not certified')
    return first or [],dict(status='FAIL',attempts=attempts,
                            reason='No candidate common plane verified all declared tooth sections')
