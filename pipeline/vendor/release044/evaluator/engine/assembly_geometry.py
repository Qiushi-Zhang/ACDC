"""Bound conservative boxes and bounded verified pose reuse, process local."""
from collections import OrderedDict
import hashlib
import body_distance as base
from assembly_bounds import separated
from outcomes import IntegrityFailure
_cache=OrderedDict()
STATS={'pose_builds':0,'pose_hits':0,'bounds_rejections':0,'pair_candidates':0}

def fingerprint(s):return hashlib.sha256(s.exportBrepToString().encode()).hexdigest()
def numeric_box(s):
    b=base.box(s)
    return tuple(getattr(b,a+x) for x in ('Min','Max') for a in 'XYZ')
def broad(shape,obstacle,start,end,offset):
    return separated(numeric_box(shape),numeric_box(obstacle),start,end,offset,base.DISTANCE_GUARD_MM)
def posed(shape,offset):
    key=(int(shape.hashCode()),tuple(offset))
    if key in _cache:
        source,source_hash,result,result_hash=_cache[key]
        if source.isSame(shape):
            if fingerprint(source)!=source_hash or fingerprint(result)!=result_hash:raise IntegrityFailure('INTEGRITY_HALT cached CAD mutation')
            _cache.move_to_end(key);STATS['pose_hits']+=1;return result
    before=fingerprint(shape);result=base.shifted(shape,offset)
    if fingerprint(shape)!=before:raise IntegrityFailure('INTEGRITY_HALT pose construction changed source')
    _cache[key]=(shape,before,result,fingerprint(result));STATS['pose_builds']+=1
    if len(_cache)>128:_cache.popitem(last=False)
    return result

def verify_cached():
    for source,a,result,b in _cache.values():
        if fingerprint(source)!=a or fingerprint(result)!=b:raise IntegrityFailure('INTEGRITY_HALT cached CAD mutation')


def working(shape):
    """Kernel queries receive detached working geometry, never cache objects."""
    from cad_copy import clone
    before=fingerprint(shape);result=clone(shape)
    if fingerprint(shape)!=before:raise IntegrityFailure('INTEGRITY_HALT working-copy construction changed cache')
    return result
