"""Exact published identifiers and narrowly scoped submission-policy zeros.

Only evaluator-owned closed registries establish a naming violation. Suggestions
are diagnostic, never repairs. Unknown geometry, execution errors and arbitrary
designer-defined occurrence names are not naming violations.
"""
import copy
import difflib
import hashlib
import json
import math
from pathlib import Path

POLICY_ID = 'registered-naming-criterion-zero-v1'
CATEGORY = 'SUBMISSION_NAMING_ERROR'
ROOT = Path(__file__).resolve().parents[1]
LIBRARY = 'reference/baseline_mechanism_v2/tools.json'
FIELDS = ('tip_radius_mm', 'tip_length_mm', 'shaft_radius_mm',
          'shaft_length_mm', 'handle_radius_mm', 'handle_length_mm')


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                    allow_nan=False).encode()).hexdigest()


def library():
    data = json.loads((ROOT / LIBRARY).read_text())['tools']
    if not isinstance(data, dict) or not data:
        raise ValueError('Evaluator tool registry is absent or invalid')
    for key, spec in data.items():
        if not isinstance(key, str) or not key or not isinstance(spec, dict):
            raise ValueError('Malformed evaluator tool registry')
        if any(type(spec.get(k)) not in (int, float) or not math.isfinite(spec[k])
               or spec[k] <= 0 for k in FIELDS):
            raise ValueError('Malformed evaluator tool dimensions')
    return data


def identifier_issue(value, allowed, field):
    """Reusable exact-membership check for an explicitly closed vocabulary."""
    if not allowed or len(set(allowed)) != len(allowed) or any(
            not isinstance(k, str) or not k for k in allowed):
        raise ValueError('Invalid evaluator-owned identifier vocabulary')
    if isinstance(value, str) and value in allowed:
        return None
    return dict(reason_code='IDENTIFIER_NOT_IN_PUBLISHED_REGISTRY', field=field,
                received=value, allowed_values=sorted(allowed),
                suggestions=difflib.get_close_matches(value, sorted(allowed), n=3)
                if isinstance(value, str) else [],
                corrective_action='Use an exact published identifier matching the selected hardware; suggestions are not automatic substitutions.',
                physical_verdict=None)


def driver_issues(driver, tools):
    if not isinstance(driver, dict):
        raise ValueError('Driver record must pass structural admission first')
    result = []
    for field in ('drive_id', 'tool_id'):
        issue = identifier_issue(driver.get(field), list(tools), field)
        if issue:
            result.append(dict(issue, registry='tools.json#/tools',
                               registry_sha256=digest(tools)))
    return result


def driver_result(driver, tools):
    issues = driver_issues(driver, tools)
    if not issues:
        return None
    return dict(category=CATEGORY, verdict=None, predicate='driver_compatibility',
                evidence=dict(policy_id=POLICY_ID, naming_errors=issues,
                              reason='Submitted drive/tool identifier violates the exact published tool-library vocabulary.',
                              physical_verdict=None))


def inspect_documents(docs):
    tools = library()
    findings = []
    locations = [('structural_interfaces.json', None,
                  docs.get('structural_interfaces.json', {}).get('installed_screws', []),
                  '/installed_screws')]
    for i, group in enumerate(docs.get('external_mounting.json', {}).get('groups', [])):
        if group['kind'] not in ('base', 'output'):
            raise ValueError('External group kind must pass admission first')
        locations.append(('external_mounting.json', group['kind'],
                          group['interfaces']['installed_screws'],
                          f'/groups/{i}/interfaces/installed_screws'))
    for filename, group, records, prefix in locations:
        for i, screw in enumerate(records):
            for issue in driver_issues(screw['driver'], tools):
                findings.append(dict(issue, file=filename,
                    pointer=f'{prefix}/{i}/driver/{issue["field"]}',
                    occurrence=screw['id'], group=group,
                    obligation='external_mounting' if group else 'driver:' + screw['id']))
    return findings


def evidence_payload(row):
    value = row.get('evidence', {})
    if isinstance(value, dict) and 'category' in value and 'predicate' in value:
        return value.get('evidence', {})
    return value


def _receipts(value):
    result = []
    if isinstance(value, dict):
        if value.get('category') == CATEGORY and value.get('verdict') is None:
            ev = value.get('evidence', {})
            if ev.get('policy_id') == POLICY_ID:
                result += ev.get('naming_errors', [])
        for child in value.values():
            result += _receipts(child)
    elif isinstance(value, list):
        for child in value:
            result += _receipts(child)
    return result


def _matched(finding, job):
    if job.get('error') or job.get('id') != finding['obligation'] or job.get('method') != ('external_mounting' if finding['group'] else 'driver'):
        return False
    value = job.get('evidence', {})
    if finding['group']:
        groups = evidence_payload(job).get('groups', [])
        groups = [g for g in groups if g.get('kind') == finding['group']]
        if len(groups) != 1:
            return False
        value = groups[0].get('checks', [])
    keys = ('reason_code', 'field', 'received', 'allowed_values', 'registry', 'registry_sha256')
    return any(all(r.get(k) == finding[k] for k in keys) for r in _receipts(value))


def resolve(rows, ctx, jobs):
    """Project only unresolved binary criteria with current bound naming proof.

Retain independent decisions, partial credit, original errors and null physical
measurements. A missing receipt/exception is not inferred to be a naming error.
"""
    findings = inspect_documents(ctx['documents'])
    if not findings:
        return rows
    from fem_adapter import verify_bindings
    verify_bindings(ctx)
    if LIBRARY not in ctx['code_binding'] or 'engine/naming_policy.py' not in ctx['code_binding']:
        raise ValueError('Naming policy lacks current evaluator/registry binding')
    for name in {f['file'] for f in findings}:
        if name not in ctx['compiled']['input_hashes'] or json.loads((Path(ctx['source']) / name).read_text()) != ctx['documents'][name]:
            raise ValueError('Naming facts differ from admitted original document')
    findings = [f for f in findings if _matched(f, jobs.get(f['obligation'], {}))]
    result = copy.deepcopy(rows)
    for row in result:
        if row.get('status') == 'DECIDED' or row.get('partial_credit') or row.get('sourcing_credit'):
            continue
        key = row['id']; causes = []
        for f in findings:
            targets = {'AS-01'}
            if f['group'] == 'base':
                targets.add('FR-04')
            elif f['group'] == 'output':
                targets.update(('HC-04', 'FR-03'))
            if key in targets:
                causes.append(f)
        strength = jobs.get('all_component_static_strength', {})
        sev = evidence_payload(strength)
        if key == 'HC-05' and not strength.get('error') and strength.get('method') == 'all_component_static_strength' and (
                sev.get('reason_code') == 'UNRESOLVED_INSTALLED_STATE_PREREQUISITES' and
                sev.get('fem_execution') == 'NOT_RUN_UNRESOLVED_PREREQUISITES' and
                'external_mounting' in sev.get('dependency_requirements', [])):
            causes = [f for f in findings if f['group']]
        if not causes:
            continue
        original = copy.deepcopy(row)
        proof = dict(policy_id=POLICY_ID, reason_code='SUBMISSION_NAMING_VIOLATION_BLOCKS_CRITERION',
            reason='A required submitted identifier violates the published vocabulary; this criterion receives an explained submission-policy zero.',
            naming_errors=copy.deepcopy(causes), original_criterion=original,
            original_criterion_sha256=digest(original), measured=False, physical_verdict=None,
            input_hashes=copy.deepcopy(ctx['compiled']['input_hashes']),
            code_binding_sha256=digest(ctx['code_binding']),
            roots=[dict(id=k, result_sha256=digest(jobs[k]), result=copy.deepcopy(jobs[k]))
                   for k in sorted({f['obligation'] for f in causes})])
        row.update(status='DECIDED', verdict='NO', points=0., points_bounds=[0., 0.],
                   score_status='DECIDED', decision_basis='BENCHMARK_POLICY', policy_id=POLICY_ID,
                   physical_verdict=None, evidence=proof, zero_reason=proof['reason'],
                   measurement_coverage=dict(complete=False, original_status=original['status']))
        if key == 'HC-05':
            proof['blocked_strength_result'] = copy.deepcopy(strength)
            row.update(physical_strength_verdict=None, stress_measurement=None,
                       fem_execution='NOT_RUN_SUBMISSION_NAMING_ERROR',
                       strength_report=dict(policy_id=POLICY_ID, reason_code=proof['reason_code'],
                           reason=proof['reason'], points=0., stress_measurement=None,
                           physical_strength_verdict=None, fem_execution='NOT_RUN_SUBMISSION_NAMING_ERROR'))
    return result
