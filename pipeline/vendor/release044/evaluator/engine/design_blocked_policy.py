"""Explained benchmark zeros from witnessed design-invalid dependencies.

No blanket unknown-to-zero conversion. Raw measurements/results are retained.
An unrecognized gap, exception, absent witness or unsupported evaluator remains
an evaluator error. This projection does not add a physical constraint or field.
"""
import copy
import hashlib
import json

POLICY = 'design-blocked-criterion-zero-v1'


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def no(row):
    return (row.get('status') == 'DECIDED' and row.get('verdict') == 'NO'
            and bool(row.get('evidence')) and not row.get('error')
            and row.get('decision_basis') != 'BENCHMARK_POLICY')


def gap(row):
    value = row.get('evidence', {})
    return value.get('evidence', {}) if (row.get('status') == 'EVALUATOR_ERROR'
        and not row.get('error') and value.get('category') == 'PIPELINE_GAP') else {}


def blocked_jobs(jobs):
    """Only exact, published prerequisite failure paths; no keyword guessing."""
    blocked = {}
    support = jobs.get('bearing_support', {})
    # Complete support queries must still be consumed normally. An early physical
    # refusal has a witnessed original-CAD reason and no manufactured matrix.
    if no(support) and support['evidence'].get('reason') and not support['evidence'].get('matrix'):
        blocked['bearing_support'] = ['bearing_support']
    if no(jobs.get('transmission', {})):
        blocked['transmission'] = ['transmission']
    tr = gap(jobs.get('transmission', {}))
    if (tr.get('reason') == 'Complete independently measured support matrix unavailable'
            and 'bearing_support' in blocked):
        blocked['transmission'] = blocked['bearing_support']
    fem = gap(jobs.get('all_component_static_strength', {}))
    prerequisites = fem.get('prerequisites', [])
    if fem.get('reason') == 'FEM prerequisites were not completely evaluated' and prerequisites:
        roots = []
        for item in prerequisites:
            key = item.get('id')
            if key in blocked:
                roots.extend(blocked[key])
            elif no(jobs.get(key, {})) and item.get('engineering_verdict') == 'NO':
                roots.append(key)
            else:
                break
        else:
            blocked['all_component_static_strength'] = sorted(set(roots))
    inertia = gap(jobs.get('metrics', {})).get('inertia_result', {})
    detail = inertia.get('evidence', {})
    missing = detail.get('missing', [])
    if (inertia.get('status') == 'UNRESOLVED' and detail.get('reason') == 'Independent prerequisite certificate unavailable'
            and missing and all(k in blocked for k in missing)):
        blocked['SO-INERTIA'] = sorted({root for key in missing for root in blocked[key]})
    return blocked


def resolve(rows, jobs):
    """Project only incomplete dependent rows; preserve every decided row."""
    result = copy.deepcopy(rows)
    blocked = blocked_jobs(jobs)
    dependencies = {'HC-02': ['transmission'], 'FR-03': ['transmission'],
                    'FR-04': ['bearing_support'], 'FR-02': ['transmission', 'bearing_support'],
                    'HC-05': ['all_component_static_strength'], 'SO-INERTIA': ['SO-INERTIA']}
    for row in result:
        if row.get('status') == 'DECIDED':
            continue
        needed = dependencies.get(row['id'], [])
        if not needed or not all(k in blocked for k in needed):
            continue
        roots = sorted({root for key in needed for root in blocked[key]})
        # A failure in an independent obligation of this same criterion is not
        # covered by this dependency certificate and must not disappear.
        allowed_missing = {'HC-02': {'transmission'}, 'FR-03': {'output_motion'},
                           'FR-04': {'stationary'}, 'FR-02': {'functional_stages', 'stationary'},
                           'HC-05': {'all_component_static_strength'}}
        if row['id'] in allowed_missing and not set(row.get('evidence', {}).get('incomplete', [])) <= allowed_missing[row['id']]:
            continue
        original = copy.deepcopy(row)
        points = 0.0
        partial = row.get('partial_credit')
        if partial is not None:
            units = partial.get('units', [])
            if (len(units) != partial.get('total') or
                    {u['instance'] for u in units} != set(partial.get('expected_instances', []))):
                raise ValueError('Design-blocked projection cannot change partial-credit population')
            from partial_credit import WEIGHTS
            points = WEIGHTS[row['id']] * sum(u.get('verdict') == 'YES' for u in units) / len(units) if units else 0.0
        proof = dict(policy_id=POLICY, reason_code='WITNESSED_DESIGN_PREREQUISITE_FAILURE',
                     reason='Criterion could not be tested because an independently measured design prerequisite failed.',
                     blocked_dependencies=needed, original_criterion_sha256=digest(original),
                     original_criterion=original,
                     causes=[dict(id=k, result_sha256=digest(jobs[k]), result=copy.deepcopy(jobs[k])) for k in roots],
                     measured=False, unavailable_physical_value=None)
        row.update(status='DECIDED', verdict='NO', points=points, points_bounds=[points, points],
                   score_status='DECIDED', decision_basis='BENCHMARK_POLICY', policy_id=POLICY,
                   physical_verdict=None, zero_reason=proof['reason'], evidence=proof)
        if partial is not None:
            from partial_credit import certificate
            units = copy.deepcopy(partial['units'])
            for unit in units:
                if unit.get('verdict') is None:
                    unit.update(verdict='NO', evidence=dict(policy_id=POLICY,
                        reason='Untestable because current measured design prerequisite failed',
                        measured=False, original_unit=copy.deepcopy(unit), root_jobs=roots))
            cert = certificate(row['id'], units, partial['source_sha256'])
            row.update(partial_credit=cert, points=cert['points'], points_bounds=cert['points_bounds'],
                       measurement_coverage=dict(unmeasured_units=partial.get('unresolved'),
                                                 benchmark_policy_units=partial.get('unresolved')))
        if row['id'] == 'HC-05':
            row.update(physical_strength_verdict=None, fem_execution='NOT_RUN_DESIGN_PREREQUISITE_FAILURE',
                       strength_report=dict(label='FEM unevaluable—benchmark zero', reason=proof['reason'],
                                            physical_strength_verdict=None, stress=None,
                                            fem_execution='NOT_RUN_DESIGN_PREREQUISITE_FAILURE'))
        if row['id'] == 'SO-INERTIA':
            row['physical_inertia'] = None
    return result
