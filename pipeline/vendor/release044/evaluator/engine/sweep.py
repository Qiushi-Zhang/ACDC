"""Pipeline158 shared whole-body translation backend; nominal contact without waivers."""
import json,time,math
import FreeCAD as A
from outcomes import answer,unavailable,reraise_protected
from assembly_geometry import working
from prismatic_cover import certify,material

import body_distance as base
shifted=base.shifted
separated_bounds=base.separated_bounds
VOLUME_EPS=base.VOLUME_EPS
OUT=None
ROWS=[]
_cache={}


def pair(shape,obstacle,path):
    begun=time.monotonic();key=(int(shape.hashCode()),int(obstacle.hashCode()),tuple(tuple(p) for p in path))
    for a,b,r in _cache.get(key,[]):
        if a.isSame(shape) and b.isSame(obstacle):return json.loads(json.dumps(r))
    rows=[];error=None
    try:
        if len(path)<2 or any(len(p)!=3 or not all(math.isfinite(x) for x in p) for p in path):
            raise ValueError('Invalid path')
        for start,end in zip(path,path[1:]):
            broad=separated_bounds(shape,obstacle,start,end)
            if broad:rows.append(dict(clear=True,method='whole-body-swept-bounds',**broad));continue
            rows.append(certify(shape,obstacle,start,end))
        if all(r['clear'] for r in rows):
            r=answer('YES','part_motion',dict(method='whole-body-nominal-contact158',segments=rows,
                continuous_coverage_complete=True,assumption='Ideal nominal rigid assembly; touching allowed, material overlap limited only by existing1e-7mm3 metric',
                no_retention_or_FEM_inference=True))
        else:
            r=base.pair(shape,working(obstacle),path)
            r['evidence']['enclosure_attempts']=rows
    except Exception as exc:
        reraise_protected(exc)
        error=type(exc).__name__+': '+str(exc)
        # A failed sufficient enclosure cannot manufacture a failure or pass.
        r=base.pair(shape,working(obstacle),path);r['evidence']['enclosure_error']=error
    r['evidence']['elapsed_seconds']=time.monotonic()-begun
    _cache.setdefault(key,[]).append((shape,obstacle,r))
    ROWS.append(dict(index=len(ROWS),path=path,result=r))
    if OUT is not None:
        with (OUT/'pair_log.jsonl').open('a') as f:f.write(json.dumps(ROWS[-1])+'\n')
    return json.loads(json.dumps(r))

def operation(shapes,op,before,*,assembly_context=None,completed=None):
    members=op['instances'];internal=[];group_error=None
    if len(members)>1:
        # Other callers ask geometric motion queries (e.g. escape witnesses),
        # not assembly-history acceptance. Only the assembly route passes this
        # explicit context; no mutable global trace can leak between callers.
        if assembly_context is not None:
            ctx,state=assembly_context
            trace={s['operation']:s for s in state['evidence']['steps']}
            step=trace.get(op['id'])
            if step is None or step['poses_before']!=before:group_error='Group trace/poses do not match this operation'
            plan=ctx['documents']['assembly_plan.json'];introduced=set(members)-set(before)
            purchased=state['evidence']['initial_layout']['evidence'].get('verified_purchased_units',[])
            if introduced and not any(u['id'] in purchased and set(u['members'])==introduced for u in plan['assembly_units']):
                group_error='New multi-body group lacks purchased-unit or prior-assembly evidence'
            if not introduced:
                required=[o['id'] for o in plan['operations'][:next(i for i,o in enumerate(plan['operations']) if o['id']==op['id'])]]
                if any((completed or {}).get(k)!='YES' for k in required):
                    group_error='Earlier assembly motion is not completely verified'
        for i,n in enumerate(members):
            for other in members[i+1:]:
                # A common rigid transform leaves this intersection invariant.
                overlap=material(working(shapes[n]).common(working(shapes[other])))
                internal.append(dict(a=n,b=other,material_overlap_mm3=overlap,
                    continuous_reason='Both bodies receive the same transform; relative geometry is unchanged',
                    operating_joint_preserved=True))
    results=[]
    for n in members:
        for other,offset in sorted(before.items()):
            if other in members:continue
            from assembly_geometry import broad,posed,STATS
            path=op['translation_path'];bounds=[broad(shapes[n],shapes[other],a,b,offset) for a,b in zip(path,path[1:])]
            STATS['pair_candidates']+=1
            if len(path)>=2 and all(bounds):
                STATS['bounds_rejections']+=1
                r=answer('YES','part_motion',dict(method='bound-before-CAD205',segments=bounds,continuous_coverage_complete=True))
            else:
                if OUT is not None:
                    from exec_worker import write
                    write(OUT/'active_pair.json',dict(operation=op['id'],member=n,obstacle=other,path=path))
                r=pair(shapes[n],posed(shapes[other],offset),path)
            r.update(member=n,obstacle=other);results.append(r)
    evidence=dict(pairs=results,handling_component=members,internal_invariant_checks=internal,
                  grouping_scope='Common rigid movement only; original solids and operating freedoms retained',
                  assembly_history_checked=assembly_context is not None,
                  prior_group_error=group_error)
    if group_error:r=unavailable('PIPELINE_GAP','part_motion',evidence)
    elif any(x['material_overlap_mm3']>VOLUME_EPS for x in internal):r=answer('NO','part_motion',evidence)
    elif any(x['verdict']=='NO' for x in results):r=answer('NO','part_motion',dict(evidence,coverage_complete=all(x['verdict'] is not None for x in results)))
    elif any(x['verdict'] is None for x in results):r=unavailable('PIPELINE_GAP','part_motion',evidence)
    else:r=answer('NO' if any(x['verdict']=='NO' for x in results) else 'YES','part_motion',evidence)
    from assembly_geometry import verify_cached
    verify_cached()
    return r
