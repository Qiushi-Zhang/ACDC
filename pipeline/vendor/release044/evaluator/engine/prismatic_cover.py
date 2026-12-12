"""Sufficient continuous rigid-translation certificates from whole-body covers.

Cross-sections are perpendicular to travel, never tangential boundary-face
extrusions. Each positive-volume slab encloses source material, independently
checked by CAD subtraction. Sweeping those slabs encloses every intermediate
position. Cover overlap is inconclusive; only actual-body overlap is failure.
"""
import math, hashlib
import FreeCAD as A, Part
from brep_bounds import bounds
from cad_copy import clone

VOLUME_EPS = 1e-7
_cache = {}
OUT = None

class CandidateRejected(Exception):
    """An optional approximation failed validation, not the source geometry."""

def candidate_volume(shape):
    if not valid(shape):raise CandidateRejected('Invalid optional candidate Boolean')
    value=float(shape.Volume)
    if not math.isfinite(value) or value < -VOLUME_EPS:
        raise CandidateRejected('Nonfinite or negative optional candidate volume')
    return max(0.,value)

def optional_candidate(build,piece,errors,description):
    """Accept only valid enclosing solids; isolate expected candidate failures.

    A rejected optional optimization must not discard a previously proved cover.
    Programming errors are deliberately not caught here. Source-body checks and
    final whole-body/swept checks still fail closed in their original callers.
    """
    try:
        solid=build()
        if solid is None:return None
        if solid.isNull() or not solid.isValid() or not solid.Solids or candidate_volume(solid)<=0:
            raise CandidateRejected('Optional candidate is not a valid positive-volume solid')
        if candidate_volume(piece.cut(solid))>0:return None
        return solid
    except (Part.OCCError,CandidateRejected) as exc:
        errors.append(dict(candidate=description,error=type(exc).__name__+': '+str(exc)))
        return None

def conical_parameters(rlo,rhi,height):
    """Normalize construction degeneracies only; never alter source material.

    The kernel's own construction tolerance identifies an apex or cylinder
    limit. A normalized candidate is usable only after independent containment.
    This tolerance is not an assembly clearance or overlap allowance.
    """
    if not all(math.isfinite(v) for v in (rlo,rhi,height)):
        raise CandidateRejected('Nonfinite optional cone parameters')
    tolerance=float(Part.Precision.confusion())
    if not math.isfinite(tolerance) or tolerance<=0:
        raise RuntimeError('Invalid CAD kernel construction tolerance')
    if height<=tolerance or min(rlo,rhi)<-tolerance:
        raise CandidateRejected('Degenerate optional cone height or negative radius')
    a=0. if abs(rlo)<=tolerance else rlo
    b=0. if abs(rhi)<=tolerance else rhi
    if max(a,b)<=tolerance:raise CandidateRejected('Optional cone has no usable radius')
    if abs(a-b)<=tolerance:a=b=max(a,b)
    return a,b,tolerance

def moved(shape, offset):
    s=clone(shape);s.translate(A.Vector(*offset));return s

def valid(s):
    return s.isNull() or s.isValid()

def material(s):
    if not valid(s):raise ValueError('Invalid CAD Boolean result')
    v=float(s.Volume)
    if not math.isfinite(v) or v < -VOLUME_EPS:raise ValueError('Invalid CAD volume')
    return max(0.,v)

def aligned(shape, rotation):
    s=clone(shape)
    s.Placement=A.Placement(A.Vector(),rotation).multiply(s.Placement)
    return s

def section_prism(shape,z,lo,hi):
    wires=shape.slice(A.Vector(0,0,1),z)
    if not wires:return None
    f=Part.makeFace(wires,'Part::FaceMakerBullseye')
    if not f.isValid() or f.Area<=0:return None
    f.translate(A.Vector(0,0,lo-z))
    solid=f.extrude(A.Vector(0,0,hi-lo))
    if not solid.isValid() or not solid.Solids or solid.Volume<=0:return None
    return solid

def conical_enclosure(shape,piece,lo,hi,errors=None,maximum_volume=math.inf):
    """Candidates from coaxial circular boundaries, validated by containment.

    The circles only propose a full cone/cylinder, never prove its applicability.
    Full-body subtraction is mandatory, so recesses/holes can be overestimated
    but a hidden protrusion cannot be silently discarded.
    """
    if errors is None:errors=[]
    from enclosure_candidates import plausible_circle_enclosure
    piece_box=bounds(piece,include_shape_tolerance=False)
    extents=tuple(getattr(piece_box,a+b) for b in ('Min','Max') for a in 'XYZ')
    guard=float(Part.Precision.confusion())
    circles=[];seen_circles=set()
    for index,e in enumerate(shape.Edges,1):
        c=e.Curve
        if type(c).__name__=='Circle' and abs(abs(c.Axis.z)-1)<1e-12:
            key=(c.Center.x,c.Center.y,c.Center.z,float(c.Radius))
            if key not in seen_circles:
                circles.append((*key,index));seen_circles.add(key)
    proposals=[];seen_parameters=set()
    for x,y,z,r,edge0 in circles:
        if z>lo+1e-10:continue
        for x1,y1,z1,r1,edge1 in circles:
            if z1<hi-1e-10 or z1<=z or math.hypot(x1-x,y1-y)>1e-10:continue
            rlo=r+(r1-r)*(lo-z)/(z1-z);rhi=r+(r1-r)*(hi-z)/(z1-z)
            if not plausible_circle_enclosure(extents,x,y,rlo,rhi,lo,hi,guard):continue
            proposal_volume=math.pi*(hi-lo)*(rlo*rlo+rlo*rhi+rhi*rhi)/3
            # A larger optional cover cannot replace the already certified one.
            # This only prunes an optimization; never certifies source material.
            if proposal_volume>=maximum_volume:continue
            key=(x,y,rlo,rhi,lo,hi)
            if key in seen_parameters:continue
            seen_parameters.add(key)
            proposals.append(dict(x=x,y=y,rlo=rlo,rhi=rhi,lo=lo,hi=hi,
                edge_indices=[edge0,edge1],proposal_volume=proposal_volume))
    # An optional optimization must not spend the entire operation budget
    # trying many near-equivalent rejected candidates. Deterministically try
    # the smallest four proposals; skipped proposals never provide acceptance.
    # The independently certified section/box enclosure remains the fallback.
    from enclosure_candidates import prioritized_enclosures
    selected=prioritized_enclosures(proposals,4)
    if len(selected)<len(proposals):
        errors.append(dict(candidate=dict(kind='optional-enclosure-search'),
            reason='Optimization search bounded; certified prism retained',
            proposed=len(proposals),attempted_limit=len(selected)))
    for c in selected:
        x,y,rlo,rhi,lo,hi=[c[k] for k in ['x','y','rlo','rhi','lo','hi']]
        description=dict(kind='coaxial-circle-enclosure',edge_indices=c['edge_indices'],
            raw_radii_mm=[repr(rlo),repr(rhi)],lo_mm=lo,hi_mm=hi)
        parameters={}
        def build():
            a,b,tolerance=conical_parameters(rlo,rhi,hi-lo)
            parameters.update(x=x,y=y,rlo=a,rhi=b,raw_radii_mm=[rlo,rhi],
                construction_tolerance_mm=tolerance,edge_indices=c['edge_indices'])
            if a==b:return Part.makeCylinder(a,hi-lo,A.Vector(x,y,lo))
            return Part.makeCone(a,b,hi-lo,A.Vector(x,y,lo))
        solid=optional_candidate(build,piece,errors,description)
        if solid is not None:
            return solid,parameters
    return None


# Reuse only already certified slab construction, never an unverified proposal.
# A second cone-refinement pass previously repeated every slice, union and
# containment construction even when the source bytes were identical.
_base_covers=[]
def _base_fingerprints(entries):
    from assembly_geometry import fingerprint
    return [(fingerprint(profile),fingerprint(prism),fingerprint(piece))
            for lo,hi,profile,prism,piece in entries]

def _remember_base(shape,entries,meta):
    from assembly_geometry import fingerprint
    import copy
    _base_covers.append((fingerprint(shape),entries,_base_fingerprints(entries),copy.deepcopy(meta)))
    if len(_base_covers)>4:_base_covers.pop(0)

def _find_base(shape):
    from assembly_geometry import fingerprint
    from outcomes import IntegrityFailure
    key=fingerprint(shape)
    for source_hash,entries,hashes,meta in reversed(_base_covers):
        if key==source_hash:
            if _base_fingerprints(entries)!=hashes:
                raise IntegrityFailure('INTEGRITY_HALT cached certified slab mutation')
            return entries,meta
    return None

def _refine_base(shape,entries,meta):
    import copy
    slabs=[];evidence=[]
    for (lo,hi,profile,prism,piece),oldrow in zip(entries,meta['slabs']):
        row=copy.deepcopy(oldrow);errors=[]
        cone=conical_enclosure(shape,piece,lo,hi,errors,maximum_volume=float(prism.Volume))
        if cone is not None and cone[0].Volume<prism.Volume:
            solid,params=cone
            slabs.append((lo,hi,params,solid))
            row.update(cover_volume_mm3=solid.Volume,uncovered_mm3=0.,
                       method='verified-conical-enclosure',parameters=params)
        else:
            slabs.append((lo,hi,profile,prism))
        row['candidate_errors']=row.get('candidate_errors',[])+errors
        row['certified_base_reused']=True;evidence.append(row)
    # Recheck the full original body after every replacement. Reuse never
    # relaxes the exact source-containment or final continuous-sweep proof.
    residual=clone(shape)
    for _,_,_,prism in slabs:residual=residual.cut(prism)
    missing=material(residual)
    if missing>0:raise ValueError('Whole source body not covered: '+str(missing))
    _find_base(shape) # detect native mutation of any reused certificate
    return slabs,dict(source_volume_mm3=shape.Volume,whole_uncovered_mm3=missing,
                      slabs=evidence,certified_base_reused=True)


def cover(shape,optimize_cones=False):
    """Build axial slabs; generic rectangular supersets are a safe fallback."""
    if optimize_cones:
        base=_find_base(shape)
        if base is not None:return _refine_base(shape,*base)
    bb=bounds(shape,include_shape_tolerance=False)
    # Native vertices delimit ordinary straight/conical CAD transitions. They
    # are only candidate breakpoints: containment, not this list, proves cover.
    raw=[bb.ZMin,bb.ZMax]+[v.Point.z for v in shape.Vertexes]
    tolerance=4*float(Part.Precision.confusion())
    # Internal breaks are only candidate section boundaries. Collapse nearby
    # levels rather than asking the kernel for a sub-tolerance box. The two
    # outer bounds and subsequent per-slab/full-body containment stay binding.
    levels=axial_levels(raw,bb.ZMin,bb.ZMax,tolerance)
    slabs=[];evidence=[];base_entries=[]
    for lo,hi in zip(levels,levels[1:]):
        if hi<=lo:continue
        cutbox=Part.makeBox(bb.XLength+2,bb.YLength+2,hi-lo,A.Vector(bb.XMin-1,bb.YMin-1,lo))
        piece=shape.common(cutbox)
        if material(piece)==0:continue
        candidates=[];errors=[]
        for z in [lo,(lo+hi)/2,hi]:
            try:
                s=section_prism(shape,z,lo,hi)
                if s is not None:candidates.append(s)
            except Part.OCCError as exc:errors.append(dict(candidate=dict(kind='section-prism',z_mm=z),error=type(exc).__name__+': '+str(exc)))
        envelope=None
        if candidates:
            # At a shoulder the boundary section can contain the wider
            # neighboring slab. Prefer the smallest candidate that actually
            # contains this slab; containment is checked, never presumed.
            candidates.sort(key=lambda s:s.Volume)
            for c in candidates:
                envelope=optional_candidate(lambda:c,piece,errors,dict(kind='section-containment'))
                if envelope is not None:break
            if envelope is None:
                def union_sections():
                    joined=candidates[0]
                    for c in candidates[1:]:joined=joined.fuse(c)
                    return joined
                envelope=optional_candidate(union_sections,piece,errors,dict(kind='section-union'))
            if envelope is not None:
                simplified=optional_candidate(envelope.removeSplitter,piece,errors,dict(kind='section-simplification'))
                if simplified is not None:envelope=simplified
        method='verified-section-union-prism'
        if envelope is None:
            envelope=cutbox;method='rectangular-superset-fallback'
        residual=material(piece.cut(envelope))
        cone=conical_enclosure(shape,piece,lo,hi,errors,maximum_volume=float(envelope.Volume)) if optimize_cones else None
        if cone is not None and cone[0].Volume<envelope.Volume:
            solid,params=cone
            slabs.append((lo,hi,params,solid))
            evidence.append(dict(lo_mm=lo,hi_mm=hi,source_volume_mm3=piece.Volume,
                cover_volume_mm3=solid.Volume,uncovered_mm3=0.,method='verified-conical-enclosure',parameters=params,
                candidate_errors=errors))
            continue
        assert residual==0,'Source slab not covered'
        # Rebuild a single constant-section prism from the chosen envelope.
        # This avoids swept unions of non-prismatic imported shapes.
        profiles=[]
        def rebuild():
            f=Part.makeFace(envelope.slice(A.Vector(0,0,1),(lo+hi)/2),'Part::FaceMakerBullseye')
            f.translate(A.Vector(0,0,lo-(lo+hi)/2))
            profiles.append(f)
            return f.extrude(A.Vector(0,0,hi-lo))
        prism=optional_candidate(rebuild,piece,errors,dict(kind='reconstructed-section-prism',lo_mm=lo,hi_mm=hi))
        if prism is None:
            # Reconstruct the already-defined rectangular superset. Its slice
            # and extrusion use only the measured bounds, and are revalidated.
            envelope=cutbox;profiles=[]
            prism=optional_candidate(rebuild,piece,errors,dict(kind='rectangular-superset',lo_mm=lo,hi_mm=hi))
            method='rectangular-superset-fallback'
        if prism is None:raise ValueError('No verified source-slab enclosure; '+str(errors))
        profile=profiles[-1]
        # optional_candidate has just accepted this exact prism only after
        # valid finite piece.cut(prism) == 0. No intervening geometry operation
        # occurs: reuse that proved zero instead of repeating the same Boolean.
        # The independent full-source subtraction below is still mandatory.
        residual=0.
        slabs.append((lo,hi,profile,prism))
        if not optimize_cones:base_entries.append((lo,hi,profile,prism,piece))
        evidence.append(dict(lo_mm=lo,hi_mm=hi,source_volume_mm3=piece.Volume,
                             cover_volume_mm3=prism.Volume,uncovered_mm3=residual,method=method,candidate_errors=errors))
    # Independent global containment protects against missing axial intervals,
    # zero-volume section omissions and nonstandard surface extrema.
    residual=clone(shape)
    for _,_,_,prism in slabs:residual=residual.cut(prism)
    missing=material(residual)
    if missing>0:raise ValueError('Whole source body not covered: '+str(missing))
    meta=dict(source_volume_mm3=shape.Volume,whole_uncovered_mm3=missing,slabs=evidence)
    if not optimize_cones:_remember_base(shape,base_entries,meta)
    return slabs,meta


def axial_levels(raw,lo,hi,tolerance):
    if not math.isfinite(tolerance) or tolerance<=0 or hi-lo<=tolerance:
        raise ValueError('No usable axial span for prismatic cover')
    levels=[lo]
    for z in sorted(set(float(z) for z in raw if lo<z<hi)):
        if z-levels[-1]>tolerance and hi-z>tolerance:
            levels.append(z)
    return levels+[hi]

# These bounded caches complement the original direction/cover cache.
_prepared=[]
_targets=[]

def prepare_sweep(shape,start,end,optimize_cones=False):
    from assembly_geometry import fingerprint
    from outcomes import IntegrityFailure
    key=(tuple(start),tuple(end),optimize_cones)
    for source,k,value,source_hash,piece_hashes in _prepared:
        if k==key and source.isSame(shape):
            if fingerprint(source)!=source_hash or [fingerprint(v) for group in value['pieces'] for v in group]!=piece_hashes:
                raise IntegrityFailure('INTEGRITY_HALT prepared sweep mutation')
            return value,True
    delta=A.Vector(*end)-A.Vector(*start);axis=delta/delta.Length
    rotation=A.Rotation(axis,A.Vector(0,0,1));key_cover=(int(shape.hashCode()),tuple(axis),optimize_cones)
    cached=None
    for source,slabs,meta in _cache.get(key_cover,[]):
        if shape.isSame(source):cached=(slabs,meta);break
    if cached is None:
        local=aligned(shape,rotation);slabs,meta=cover(local,optimize_cones)
        _cache.setdefault(key_cover,[]).append((shape,slabs,meta))
    else:slabs,meta=cached
    offset=rotation.multVec(A.Vector(*start));groups=[]
    for lo,hi,profile,prism in slabs:
        if isinstance(profile,dict):
            c=profile;r=max(c['rlo'],c['rhi']);z=lo if c['rlo']>=c['rhi'] else hi
            tube=Part.makeCylinder(r,delta.Length,A.Vector(c['x'],c['y'],z)+offset)
            pieces=[moved(prism,offset),moved(prism,offset+A.Vector(0,0,delta.Length)),tube]
        else:
            f=clone(profile);f.translate(offset);pieces=[f.extrude(A.Vector(0,0,hi-lo+delta.Length))]
        if any(not v.isValid() or not v.Solids for v in pieces):raise ValueError('Invalid full-body slab sweep')
        groups.append(pieces)
    value=dict(axis=list(axis),rotation=rotation,cover=meta,pieces=groups)
    _prepared.append((shape,key,value,fingerprint(shape),[fingerprint(v) for group in groups for v in group]))
    if len(_prepared)>4:_prepared.pop(0)
    return value,False

def target_aligned(shape,rotation,axis):
    from assembly_geometry import fingerprint
    from outcomes import IntegrityFailure
    for source,key,result,h in _targets:
        if key==tuple(axis) and source.isSame(shape):
            if fingerprint(result)!=h:raise IntegrityFailure('INTEGRITY_HALT aligned target mutation')
            return result
    result=aligned(shape,rotation);_targets.append((shape,tuple(axis),result,fingerprint(result)))
    if len(_targets)>32:_targets.pop(0)
    return result

def certify(shape,obstacle,start,end,regional=True,reference_swap=True,stationary=True):
    delta=A.Vector(*end)-A.Vector(*start)
    if delta.Length==0:
        from assembly_geometry import working
        overlap=material(moved(shape,start).common(working(obstacle)))
        return dict(clear=overlap<=VOLUME_EPS,method='stationary-body',overlap_mm3=overlap)
    optional_attempts=[]
    from body_distance import DISTANCE_GUARD_MM
    from outcomes import reraise_protected
    try:
        from box_sweep import certify as box_clearance
        simple=box_clearance(shape,obstacle,start,end,DISTANCE_GUARD_MM)
        if simple['clear']:return simple
        optional_attempts.append(simple)
    except (Part.OCCError,ValueError,RuntimeError) as exc:
        reraise_protected(exc)
        optional_attempts.append(dict(method='swept-box',error_type=type(exc).__name__,reason=str(exc)))
    if reference_swap and len(obstacle.Faces)<len(shape.Faces):
        try:
            inverse=certify(obstacle,shape,[-x for x in start],[-x for x in end],regional=True,reference_swap=False,stationary=stationary)
            if inverse['clear']:
                return dict(clear=True,method='equivalent-reverse-relative-translation',
                    original_start_mm=list(start),original_end_mm=list(end),certificate=inverse,
                    proof='Translating both solids by -q preserves intersection material: (G+q) intersect H is equivalent to G intersect (H-q)',
                    original_moving_faces=len(shape.Faces),reference_moving_faces=len(obstacle.Faces),optional_attempts=optional_attempts)
            optional_attempts.append(dict(method='reverse-relative-translation',certificate=inverse))
        except (Part.OCCError,ValueError,RuntimeError) as exc:
            reraise_protected(exc)
            optional_attempts.append(dict(method='reverse-relative-translation',error_type=type(exc).__name__,reason=str(exc)))
    if stationary:
        # An obstacle point can intersect a translated source only inside
        # the whole-path swept source AABB. Restricting stationary material
        # uses the same exact set inclusion as inverse moving restriction.
        # Negated travel converts that window to the existing proved helper.
        from relevant_material import restrict
        try:
            region=restrict(obstacle,shape,[-x for x in start],[-x for x in end],DISTANCE_GUARD_MM)
            if region is not None:
                clipped,proof=region
                if material(clipped)==0:
                    return dict(clear=True,method='empty-swept-source-obstacle-region',stationary_proof=proof)
                local=certify(shape,clipped,start,end,regional=regional,reference_swap=True,stationary=False)
                if local['clear']:
                    return dict(clear=True,method='certified-stationary-relevant-material-sweep',
                        stationary_proof=proof,certificate=local,optional_attempts=optional_attempts,
                        proof='Every possible collision point lies inside the whole-path swept source box; excluding stationary material outside it preserves every intersection')
                optional_attempts.append(dict(method='stationary-regional-sweep',stationary_proof=proof,certificate=local))
        except (Part.OCCError,ValueError,RuntimeError) as exc:
            reraise_protected(exc)
            optional_attempts.append(dict(method='stationary-regional-sweep',error_type=type(exc).__name__,reason=str(exc)))
    if regional:
        from relevant_material import restrict
        from body_distance import DISTANCE_GUARD_MM
        from outcomes import reraise_protected
        try:
            region=restrict(shape,obstacle,start,end,DISTANCE_GUARD_MM)
            if region is not None:
                clipped,proof=region
                if material(clipped)==0:
                    return dict(clear=True,method='empty-inverse-swept-material-region',regional_proof=proof)
                local=certify(clipped,obstacle,start,end,regional=False,reference_swap=False,stationary=False)
                if local['clear']:
                    return dict(clear=True,method='certified-relevant-material-sweep',regional_proof=proof,certificate=local,optional_attempts=optional_attempts)
                optional_attempts.append(dict(method='regional-sweep',regional_proof=proof,certificate=local))
        except (Part.OCCError,ValueError,RuntimeError) as exc:
            reraise_protected(exc)
            # Optional reduction cannot authorize a failure or hide a protected
            # original/cache mutation. The full existing certificate follows.
            optional_attempts.append(dict(method='regional-sweep',error_type=type(exc).__name__,reason=str(exc)))
    from assembly_geometry import working
    for optimize_cones in (False,True):
        try:
            prepared,hit=prepare_sweep(shape,start,end,optimize_cones)
            target=target_aligned(obstacle,prepared['rotation'],prepared['axis'])
            overlaps=[sum(material(working(swept).common(working(target))) for swept in pieces) for pieces in prepared['pieces']]
            # Reusing geometry never authorizes kernel mutation of a certificate.
            prepare_sweep(shape,start,end,optimize_cones)
            target_aligned(obstacle,prepared['rotation'],prepared['axis'])
            result=dict(clear=sum(overlaps)<=VOLUME_EPS,method='contained-whole-body-prismatic-cover',
                optional_attempts=list(optional_attempts),optional_cone_optimization=optimize_cones,
                axis=prepared['axis'],start_mm=list(start),end_mm=list(end),cover=prepared['cover'],prepared_sweep_cache_hit=hit,
                swept_slab_overlap_mm3=overlaps,total_swept_cover_overlap_mm3=sum(overlaps),
                meaning='Zero cover-material overlap certifies every rigid pose; positive cover overlap alone is inconclusive')
            if result['clear'] or optimize_cones:return result
            optional_attempts.append(dict(method='certified-prism-before-optional-cones',
                overlap_mm3=sum(overlaps),positive_overlap_is_inconclusive=True))
        except (Part.OCCError,ValueError,RuntimeError) as exc:
            reraise_protected(exc)
            if optimize_cones:raise
            optional_attempts.append(dict(method='certified-prism-before-optional-cones',
                error_type=type(exc).__name__,reason=str(exc)))
