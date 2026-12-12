"""Continuous clearance of a fixed-axis tool at actual assembly poses.

This certifies foreign-body clearance only. The driven occurrence is handled by
an independent engagement/compatibility certificate, never by a contact waiver.
No role (including supplied motors) exempts a foreign body from collision checks.
"""
import math
from common import finding


def vector(value):
    return (isinstance(value, (list, tuple)) and len(value) == 3
            and all(isinstance(x, (float, int)) and not isinstance(x, bool)
                    and math.isfinite(x) for x in value))


def validate_spec(spec):
    if not isinstance(spec,dict):
        return finding(False,'Tool envelope specification must be an object')
    for piece in ['tip','shaft','handle']:
        for dimension in ['radius','length']:
            value=spec.get(piece+'_'+dimension+'_mm')
            if not isinstance(value,(int,float)) or isinstance(value,bool) or not math.isfinite(value) or value<=0:
                return finding(False,'Tool envelope dimensions must be finite and positive')
    return finding(True,'Finite positive tool envelope dimensions')


def validate_paths(entry, withdrawal, axis, working=None):
    if not vector(axis) or math.hypot(*axis) < 1e-12:
        return finding(False, 'Tool axis must be a finite nonzero vector')
    for name, path in [('entry', entry), ('withdrawal', withdrawal)]:
        if not isinstance(path, (list, tuple)) or len(path) < 2 or not all(map(vector, path)):
            return finding(False, 'Tool '+name+' requires at least two finite tip positions')
    if working is not None:
        if not isinstance(working,(list,tuple)) or len(working)<2 or not all(map(vector,working)):
            return finding(False,'Tool working path requires at least two finite tip positions')
        if math.dist(entry[-1],working[0])>1e-7 or math.dist(working[-1],withdrawal[0])>1e-7:
            return finding(False,'Entry, working stroke and withdrawal must be connected')
    elif math.dist(entry[-1], withdrawal[0]) > 1e-7:
        return finding(False, 'Tool withdrawal must start at the operating tip position')
    return finding(True, 'Continuous fixed-axis tool path declaration')


def clearance(parts, present, target_ids, entry, withdrawal, axis, spec, working=None):
    # Deferred imports keep declaration validation usable outside the CAD runtime.
    from assembly import tool_shape, shifted, path_check
    valid = validate_paths(entry, withdrawal, axis, working)
    if valid['status'] != 'PASS':
        return valid
    targets = set(target_ids)
    if not targets or any(i not in present or i not in parts for i in targets):
        return finding(False, 'Tool target must be a present measured occurrence')
    if any(i not in parts or offset is None or not vector(offset) for i, offset in present.items()):
        return finding(False, 'Tool obstacle/target pose is unknown; final pose cannot substitute')
    valid_spec=validate_spec(spec)
    if valid_spec['status']!='PASS':return valid_spec
    shape = tool_shape([0, 0, 0], axis, spec)
    # A tool cannot be declared to start/end trapped inside an assembly cavity.
    # Conservative outside-AABB condition is a coverage limit, not impossibility.
    all_shapes = [shifted(parts[i], offset) for i, offset in present.items()]
    if working is not None:
        # Targets undergo the same common translation as the working tool.
        # Include every path vertex; linear segments stay within their support bounds.
        all_shapes.extend(shifted(parts[i],[present[i][k]+p[k]-working[-1][k] for k in range(3)])
                          for i in targets for p in working)
    def outside(point):
        from translation_contacts import exterior_stage
        return exterior_stage(shape,point,all_shapes)
    staging={'entry':outside(entry[0]),'withdrawal':outside(withdrawal[-1])}
    if not all(staging.values()):
        return finding(False, 'Tool entry and withdrawal must reach exterior staging space; whole-geometry support-slab certificate unavailable')
    checks = []
    obstacles = sorted(set(present)-targets)
    phases = [('entry', entry), *([('working',working)] if working is not None else []), ('withdrawal', withdrawal)]
    for obstacle_index,other in enumerate(obstacles):
        obstacle = shifted(parts[other], present[other])
        for phase_index,(phase, path) in enumerate(phases):
            result = path_check(shape, obstacle, path, max_nodes=96)
            checks.append(dict(obstacle=other, phase=phase, **result))
            if result['finding_code']=='demonstrated_failure':
                return dict(**finding(False,'Measured installation-tool path collision',True),
                            target_ids=sorted(targets),pair_checks=checks,staging=staging,
                            short_circuit=True,
                            remaining_pair_phases_not_run=(len(obstacles)-obstacle_index-1)*len(phases)+len(phases)-phase_index-1,
                            limitation='Other tool paths not run after this measured counterexample; no full clearance certification.')
    return dict(**finding(all(c['status']=='PASS' for c in checks),
                         'Continuous foreign-body tool entry, working stroke and withdrawal clearance' if working is not None else 'Continuous foreign-body tool entry and withdrawal clearance',
                         any(c['finding_code']=='demonstrated_failure' for c in checks)),
                target_ids=sorted(targets), pair_checks=checks,staging=staging,
                limitation='Driven-body engagement, socket/thread compatibility and holding reactions require independent verification; working travel is checked only when supplied')
