"""Evaluator-owned, occurrence-based functional credit; never infer missing NOs.

Canonical populations come from admitted documents, not the result count. Each
occurrence counts once. Unknown units remain in the denominator and give bounds.
The binary feasibility certificate is retained independently of earned points.
"""
import hashlib
import json
import math

RULE = 'occurrence-functional-credit-v1'
from registry import CRITERIA
WEIGHTS = {k: CRITERIA[k]['weight'] for k in ('MF-01', 'FR-02')}
POPULATIONS = {'MF-01': 'custom_printed_occurrences', 'FR-02': 'rotating_components'}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False,
                                    separators=(',', ':')).encode()).hexdigest()


def unique(rows, field):
    ids = [r[field] for r in rows]
    if any(not isinstance(x, str) or not x for x in ids) or len(ids) != len(set(ids)):
        raise ValueError('Invalid or duplicate occurrence identifier')
    return {r[field]: r for r in rows}


def unit(name, verdict, **evidence):
    return dict(instance=name, verdict=verdict, evidence=evidence)


def manufacturing_units(printed, result):
    expected = unique(printed, 'instance_id')
    measured = unique(result.get('part_results', []), 'instance_id')
    if set(measured) - set(expected):
        raise ValueError('Unexpected manufacturing occurrence')
    out = []
    for name, part in expected.items():
        if 'material' not in part:
            out.append(unit(name, None, reason='Material declaration unavailable')); continue
        if part['material'] != 'PLA':
            out.append(unit(name, 'NO', reason='Declared printed material is not PLA')); continue
        r = measured.get(name, {})
        proof = dict(measurement_sha256=digest(r))
        nums = ('mesh_volume_relative_error', 'bed_contact_area_mm2', 'layers_checked',
                'unanchored_component_count', 'components_without_extrusion_count',
                'unresolved_bridge_count', 'support_extrusion_filament_mm', 'raft_extrusion_filament_mm')
        counts = ('layers_checked', 'unanchored_component_count', 'components_without_extrusion_count', 'unresolved_bridge_count')
        numeric = all(isinstance(r.get(k), (int, float)) and not isinstance(r[k], bool)
                      and math.isfinite(r[k]) and r[k] >= 0 for k in nums)
        valid_counts = all(isinstance(r.get(k), int) and not isinstance(r[k], bool) for k in counts)
        booleans = all(isinstance(r.get(k), bool) for k in ('bed_envelope_pass', 'com_projection_in_contact_hull'))
        if (not numeric or not valid_counts or not booleans or
            r.get('slice_summary', {}).get('slicing_succeeded') is not True or
            r['mesh_volume_relative_error'] > .01):
            out.append(unit(name, None, reason='Missing or invalid slice/mesh/layer evidence', **proof)); continue
        failures = []
        conditions = dict(bed_envelope=r['bed_envelope_pass'], bed_contact=r['bed_contact_area_mm2'] >= 1,
                          center_of_mass=r['com_projection_in_contact_hull'], layers=r['layers_checked'] > 0,
                          anchored=r['unanchored_component_count'] == 0,
                          extrusion=r['components_without_extrusion_count'] == 0,
                          support_free=r['support_extrusion_filament_mm'] == 0,
                          raft_free=r['raft_extrusion_filament_mm'] == 0)
        failures = [k for k, v in conditions.items() if not v]
        bridges = r['unresolved_bridge_count']
        # A measured failure decides this occurrence, even if another subcheck
        # on that SAME occurrence is unknown. It cannot decide a different part.
        verdict = 'NO' if failures else None if bridges else 'YES'
        out.append(unit(name, verdict, failed_necessary_conditions=failures,
                        unresolved_bridge_count=bridges, **proof))
    return out


def bearing_units(support, job):
    rotating = support['rotating']
    expected = unique(rotating, 'instance')
    unique(rotating, 'id')
    if not expected:
        raise ValueError('Empty rotating population cannot earn functional credit')
    ev = job.get('evidence', {})
    from occurrence_failures172 import failures
    local_failures = failures(support, ev)
    if job.get('status') != 'DECIDED' or not all(k in ev.get('matrix', {}) for k in ('bodies', 'equalities', 'unilateral_rows')):
        return [unit(n, 'NO', necessary_attachment_failures=local_failures[n],
                     remaining_support_checks='UNRESOLVED; local necessary failure is decisive for this occurrence only')
                if n in local_failures else unit(n, None, reason='Complete measured support network unavailable; no local necessary failure demonstrated')
                for n in expected]
    queries = unique(ev.get('queries', []), 'id')
    ownership = unique(ev.get('ring_ownership', []), 'id')
    if not isinstance(ev.get('rubbing_contacts'), list):
        return [unit(n, 'NO', necessary_attachment_failures=local_failures[n]) if n in local_failures
                else unit(n, None, reason='Rubbing-contact audit unavailable') for n in expected]
    out = []
    for name, declaration in expected.items():
        if name in local_failures:
            out.append(unit(name,'NO',necessary_attachment_failures=local_failures[name]));continue
        q = queries.get(declaration['id'], {})
        owned = [b[ring] for b in support.get('bearings', []) for ring in ('inner_ring', 'outer_ring')
                 if b[ring]['owner'] == name]
        relevant = [q] + [ownership.get('ring:' + ring['instance'], {}) for ring in owned]
        bound = q.get('a') == name and q.get('b') == declaration['reference']
        bound = bound and all(r.get('a') == ring['instance'] and r.get('b') == name
                              for ring, r in zip(owned, relevant[1:]))
        valid = bound and all(r.get('verdict') in ('YES', 'NO') for r in relevant)
        associated = {name} | {r['instance'] for r in owned}
        rubbing = [r for r in ev['rubbing_contacts'] if any(
            str(face).split(':')[0] in associated for face in r.get('faces', []))]
        # Missing ownership/query evidence is unknown; a different body's NO
        # cannot complete this occurrence's evaluation.
        # Conjunction over this exact occurrence: a bound measured failure
        # decides NO while other subchecks stay explicitly unresolved. It
        # cannot decide a different occurrence or turn absent evidence into NO.
        witnessed_no=bound and (bool(rubbing) or any(r.get('verdict')=='NO' for r in relevant))
        verdict = 'NO' if witnessed_no else 'YES' if valid else None
        out.append(unit(name, verdict, query_id=declaration['id'],
                        ring_query_ids=[r.get('id') for r in relevant[1:]],
                        incident_rubbing_contacts=rubbing,
                        query_verdict=q.get('verdict'), binding_verified=bool(bound),
                        **({'unresolved_subchecks':[r.get('id') for r in relevant if r.get('verdict') not in ('YES','NO')]} if witnessed_no and not valid else {})))
    return out


def certificate(key, units, source_sha256):
    unique(units, 'instance')
    if key not in WEIGHTS or any(u.get('verdict') not in ('YES', 'NO', None) or not u.get('evidence') for u in units):
        raise ValueError('Invalid partial-credit population')
    if not units and key != 'MF-01':
        raise ValueError('Empty rotating population')
    n = len(units); yes = sum(u['verdict'] == 'YES' for u in units)
    no = sum(u['verdict'] == 'NO' for u in units); unknown = n - yes - no
    lo = WEIGHTS[key] * yes / n if n else WEIGHTS[key]
    hi = WEIGHTS[key] * (yes + unknown) / n if n else WEIGHTS[key]
    return dict(rule=RULE, population=POPULATIONS[key], source_sha256=source_sha256,
                expected_instances=[u['instance'] for u in units], units=units,
                total=n, passed=yes, failed=no, unresolved=unknown,
                points=lo if not unknown else None, points_bounds=[lo, hi])


def attach(row, ctx, jobs):
    key = row['id']
    try:
        if key == 'MF-01':
            printed = [r for r in ctx['documents']['design_manifest.json']['instances'] if 'CUSTOM_PRINTED' in r['roles']]
            ev = jobs.get('manufacturing', {}).get('evidence', {})
            if ev.get('category') in ('PIPELINE_GAP', 'EXECUTION_ERROR'): ev = ev.get('evidence', {})
            units = manufacturing_units(printed, ev.get('result', {}))
            source = dict(population=printed, manufacturing=jobs.get('manufacturing'))
        else:
            support = ctx['documents']['rotational_support.json']
            units = bearing_units(support, jobs.get('bearing_support', {}))
            source = dict(population=support, bearing=jobs.get('bearing_support'))
        cert = certificate(key, units, digest(source))
        row.update(points=cert['points'], points_bounds=cert['points_bounds'], partial_credit=cert,
                   requirement_group='functional', score_status='DECIDED' if cert['points'] is not None else 'UNRESOLVED')
        # Feasibility's binary certificate above is not replaced by this fraction.
        return row
    except (KeyError, TypeError, ValueError) as exc:
        row.update(points=None, score_status='UNRESOLVED', scoring_error=str(exc))
        return row


def validate(row):
    key = row['id']; c = row.get('partial_credit', {})
    sha = c.get('source_sha256', '')
    if len(sha) != 64 or any(x not in '0123456789abcdef' for x in sha):
        raise ValueError('Partial credit lacks source binding')
    expected = certificate(key, c.get('units', []), sha)
    for value in [row.get('points')] + row.get('points_bounds', []):
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)):
            raise ValueError('Invalid numerical contribution')
    if c != expected or row.get('points') != expected['points'] or row.get('points_bounds') != expected['points_bounds']:
        raise ValueError('Partial-credit arithmetic/population mismatch')
    if row.get('score_status') != ('DECIDED' if expected['points'] is not None else 'UNRESOLVED'):
        raise ValueError('Partial-credit status mismatch')
    if row.get('verdict') == 'YES' and expected['failed']:
        raise ValueError('Full pass contradicts failing occurrence')
    return expected['points']
