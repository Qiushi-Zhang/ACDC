"""Pipeline158 CAD fallback, derived from separate155: rigid whole-body queries; no CAD-face extrusion.

Internal fallback for whole-body enclosure certification. YES requires a whole-path separation
certificate, NO an actual CAD material-overlap witness. Mesh contact is never
automatically a failure. Uncertified touching intervals remain PIPELINE_GAP.
The finite sampling budget is an accuracy/coverage limit, not allowed overlap.
"""
import math, time, json
from collections import deque
from pathlib import Path
import FreeCAD as A, Part
import numpy as np
from cad_copy import clone
from brep_bounds import bounds
from outcomes import answer, unavailable, reraise_protected

VOLUME_EPS = 1e-7  # unchanged149 material-overlap threshold, mm^3
DISTANCE_GUARD_MM = 1e-6  # conservative guard; never permits penetration
MAX_POSES = 257
MIN_INTERVAL_MM = .02
OUT = None
ROWS = []
_bounds = {}
_cache = {}

def key(shape):
    # Native hash is only a bucket; isSame prevents hash-collision reuse.
    return int(shape.hashCode())

def shifted(shape, offset):
    s = clone(shape)
    s.translate(A.Vector(*offset))
    return s

def box(shape):
    k=key(shape)
    for s,b in _bounds.get(k,[]):
        if shape.isSame(s): return b
    b=bounds(shape)
    _bounds.setdefault(k,[]).append((shape,b))
    return b

def separated_bounds(shape, obstacle, start, end):
    a,b=box(shape),box(obstacle)
    for i,axis in enumerate(('X','Y','Z')):
        lo=getattr(a,axis+'Min')+min(start[i],end[i])
        hi=getattr(a,axis+'Max')+max(start[i],end[i])
        gap=max(getattr(b,axis+'Min')-hi,lo-getattr(b,axis+'Max'))
        if gap>DISTANCE_GUARD_MM:
            return dict(axis=axis,gap_mm=gap,moving_swept_interval_mm=[lo,hi],
                        obstacle_interval_mm=[getattr(b,axis+'Min'),getattr(b,axis+'Max')])
    return None

def pose(shape, obstacle, offset):
    """Containment and penetration use whole CAD solids, not triangle crossing."""
    moving=shifted(shape,offset)
    intersection=moving.common(obstacle)
    if not intersection.isNull() and not intersection.isValid():
        raise ValueError('Invalid whole-body CAD intersection')
    volume=float(intersection.Volume)
    distance=float(moving.distToShape(obstacle)[0])
    if not math.isfinite(volume) or volume < -VOLUME_EPS or not math.isfinite(distance) or distance<0:
        raise ValueError('Invalid whole-body measurement')
    return dict(offset_mm=list(offset),cad_overlap_mm3=volume,cad_distance_mm=distance)

def _pair(shape, obstacle, path):
    if len(path)<2 or any(len(p)!=3 or not all(math.isfinite(x) for x in p) for p in path):
        return unavailable('SUBMISSION_ERROR','part_motion',{'reason':'Invalid translation path'})
    segments=[];unresolved=False
    for seg,(start,end) in enumerate(zip(path,path[1:])):
        separation=separated_bounds(shape,obstacle,start,end)
        if separation:
            segments.append(dict(segment=seg,continuous=True,method='whole-BRep-swept-AABB',**separation));continue
        delta=np.asarray(end,dtype=float)-start;length=float(np.linalg.norm(delta))
        samples={};certified=[];pending=[]
        def sample(t):
            if t not in samples:
                samples[t]=dict(t=t,**pose(shape,obstacle,(np.asarray(start)+delta*t).tolist()))
            return samples[t]
        # Endpoints independent of mesh detector; covers wholly contained solids.
        for t in [0.,1.]:
            p=sample(t)
            if p['cad_overlap_mm3']>VOLUME_EPS:
                return answer('NO','part_motion',dict(method='whole-body-CAD-material-intersection',segment=seg,
                    witness=p,segments_before=segments,volume_tolerance_mm3=VOLUME_EPS,
                    continuous_coverage_complete=False,scope='Sufficient failure witness; not all path poses checked'))
        if length==0:
            segments.append(dict(segment=seg,continuous=True,method='stationary-whole-CAD',poses=list(samples.values())));continue
        queue=deque([(0.,1.)])
        while queue:
            lo,hi=queue.popleft();mid=(lo+hi)/2
            span=length*(hi-lo)
            # A sample clears a radius of distance minus guard in translation
            # space. Two endpoint intervals whose radii overlap cover the span.
            endpoint_clearance=[max(0.,samples[t]['cad_distance_mm']-DISTANCE_GUARD_MM)
                                for t in (lo,hi)]
            if sum(endpoint_clearance)>span:
                certified.append(dict(interval=[lo,hi],endpoint_clearance_mm=endpoint_clearance,
                                      maximum_displacement_mm=span,method='overlapping-CAD-distance-bounds'))
                continue
            if mid not in samples and len(samples)>=MAX_POSES:
                pending.append([lo,hi]);continue
            p=sample(mid)
            if p['cad_overlap_mm3']>VOLUME_EPS:
                return answer('NO','part_motion',dict(method='whole-body-CAD-material-intersection',segment=seg,
                    witness=p,poses=list(samples.values()),segments_before=segments,
                    volume_tolerance_mm3=VOLUME_EPS,continuous_coverage_complete=False,
                    scope='Sufficient failure witness; not all path poses checked'))
            # The distance between translated closed bodies is 1-Lipschitz in
            # translation. Midpoint clearance > half interval displacement
            # proves the WHOLE interval separated, subject to CAD arithmetic.
            half=length*(hi-lo)/2
            if p['cad_distance_mm']>half+DISTANCE_GUARD_MM:
                certified.append(dict(interval=[lo,hi],mid_distance_mm=p['cad_distance_mm'],
                                      maximum_displacement_mm=half,method='whole-CAD-distance-Lipschitz'))
            elif span<=MIN_INTERVAL_MM:
                pending.append([lo,hi])
            else:queue.extend([(lo,mid),(mid,hi)])
        unresolved |= bool(pending)
        segments.append(dict(segment=seg,continuous=not pending,poses=sorted(samples.values(),key=lambda p:p['t']),
                             certified_intervals=certified,uncertified_intervals=pending))
    evidence=dict(method='whole-body-CAD-adaptive-translation',segments=segments,
                  continuous_coverage_complete=not unresolved,volume_tolerance_mm3=VOLUME_EPS,
                  distance_guard_mm=DISTANCE_GUARD_MM,max_poses_per_segment=MAX_POSES,
                  reason='Sampled poses do not certify touching/sliding intervals' if unresolved else 'Every interval has a separation certificate',
                  mesh_role='No mesh diagnostic dependency; CAD predicates exclusively determine outcomes',
                  scope='Rigid fixed-orientation translations; no elastic press-fit or force/strength prediction')
    return unavailable('PIPELINE_GAP','part_motion',evidence) if unresolved else answer('YES','part_motion',evidence)

def pair(shape,obstacle,path):
    begun=time.monotonic()
    # Repeated calls by staging/tools use the same immutable pair/path result.
    bucket=(key(shape),key(obstacle),tuple(tuple(p) for p in path),MAX_POSES)
    for a,b,r in _cache.get(bucket,[]):
        if shape.isSame(a) and obstacle.isSame(b):return json.loads(json.dumps(r))
    try:r=_pair(shape,obstacle,path)
    except Exception as exc:
        reraise_protected(exc)
        r=unavailable('EXECUTION_ERROR','part_motion',{'reason':str(exc),'type':type(exc).__name__})
    r['evidence']['elapsed_seconds']=time.monotonic()-begun
    _cache.setdefault(bucket,[]).append((shape,obstacle,r))
    ROWS.append(dict(index=len(ROWS),path=path,result=r))
    if OUT is not None:
        with (OUT/'pair_log.jsonl').open('a') as f:f.write(json.dumps(ROWS[-1])+'\n')
    return json.loads(json.dumps(r))
