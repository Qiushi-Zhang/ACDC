"""Hash-bound supervisor boundaries; no API, scoring, or CAD operations.

Approval is a documented supervisor judgment, not a claim that all criteria pass.
The launcher must pin the receipt paths and this module before starting a stage.
"""
import hashlib
import json
import math
from pathlib import Path

SCHEMA = 'supervised-evaluation-review206-v1'
PROTECTED = {'AccountingFault', 'SpendLimit', 'IntegrityFailure', 'Cancelled',
             'KeyboardInterrupt', 'SystemExit'}


class GateError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise GateError(message)


def sha(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError as exc:
        raise GateError('Review evidence unavailable: ' + str(path)) from exc


def read(path):
    return json.loads(Path(path).read_text())


def tree(path):
    root = Path(path)
    require(root.is_dir(), 'Missing saved work directory')
    require(not any(p.is_symlink() for p in root.rglob('*')), 'Symlink in saved work')
    return {str(p.relative_to(root)): sha(p) for p in sorted(root.rglob('*')) if p.is_file()}


def configuration_identity(config):
    # Only the explicitly versioned evaluator release may change at a boundary.
    stable = {k: v for k, v in config.items() if k != 'release_sha256'}
    return hashlib.sha256(json.dumps(stable, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def has_protected(value):
    if not isinstance(value, dict):
        return False
    return (value.get('status') == 'CANCELLED'
            or str(value.get('status', '')).startswith('STOPPED_PROTECTED')
            or value.get('error_type', value.get('type')) in PROTECTED
            or str(value.get('reason', '')).startswith('INTEGRITY_HALT')
            or any(has_protected(value.get(k)) for k in ('failure', 'attempt_failure', 'raw_evaluation', 'finalization_error')))


def load_history(paths, experiment, config, criterion_ids, *, for_final_audit=False):
    """Return verified own-run records; reject absent/stale/cross-run approvals."""
    require(type(experiment) is int, 'Experiment identity must be explicit')
    require(isinstance(criterion_ids, dict), 'Authoritative criterion weights required')
    require(math.isclose(math.fsum(v['weight'] for v in criterion_ids.values()),100,abs_tol=1e-10), 'Criterion weights changed')
    total = config['revisions'] + 1
    require(len(paths) == total if for_final_audit else len(paths) < total, 'Final audit needs every scheduled review; dispatch cannot exceed its attempt count')
    records, prior, reviews = [], [], []
    previous = None
    for i, path in enumerate(paths):
        p = Path(path).resolve()
        r = read(p)
        require(r.get('schema') == SCHEMA, 'Wrong review schema')
        require(r.get('experiment') == experiment, 'Cross-experiment history forbidden')
        require(r.get('design') == 'D' + str(i), 'History must cover every preceding slot exactly once')
        require(r.get('total_attempts') == total, 'Attempt count changed')
        require(r.get('configuration_identity') == configuration_identity(config), 'Model, limits or scoring configuration changed')
        require(r.get('previous_review_sha256') == previous, 'Review chain changed')
        require(r.get('decision') == 'RELEASE_FEEDBACK', 'Supervisor has not released feedback')
        for field in ('audit_complete', 'personal_inspection_complete', 'diagnosis_complete'):
            require(r.get(field) is True, 'Incomplete supervisor review: ' + field)
        rows = r.get('criterion_review', [])
        require(isinstance(rows, list) and len(rows) == len(criterion_ids), 'Review must cover every criterion')
        require({x.get('id') for x in rows} == set(criterion_ids), 'Criterion review population changed')
        require(all(isinstance(x.get('finding'), str) and x['finding'].strip() for x in rows), 'Each criterion needs an explicit finding')
        artifacts = r.get('evidence_hashes', {})
        require(isinstance(artifacts, dict) and bool(artifacts), 'Review evidence is missing')
        for target, expected in artifacts.items():
            require(Path(target).is_absolute() and sha(target) == expected, 'Evidence changed: ' + target)
        source = Path(r['work_snapshot']).resolve()
        require(tree(source) == r['input_hashes'], 'Reviewed submission changed')
        report_path = str(Path(r['accepted_report']).resolve())
        require(artifacts.get(report_path) == sha(report_path), 'Accepted report lacks evidence binding')
        report = read(report_path)
        require(not has_protected(report), 'Protected failure cannot release feedback')
        require(report.get('release') == r.get('accepted_release'), 'Accepted evaluator identity changed')
        require(report.get('input_hashes') == r['input_hashes'], 'Report is not bound to this saved work')
        score = report.get('score')
        require(type(score) in (int, float) and math.isfinite(score) and 0 <= score <= 100, 'Missing numeric reported score')
        projection = report.get('score_projection', {})
        contributions = projection.get('criteria', [])
        require(projection.get('id') == 'rss-pre-exp-verified-credit-v1', 'Unexpected scoring policy')
        require(len(contributions) == len(criterion_ids) and {x.get('id') for x in contributions} == set(criterion_ids), 'Reported contribution population incomplete')
        require(all(type(x.get('points')) in (int, float) and math.isfinite(x['points']) and x['points'] >= 0 for x in contributions), 'Invalid reported contribution')
        require(all(x.get('weight') == criterion_ids[x['id']]['weight'] and x['points'] <= criterion_ids[x['id']]['weight'] for x in contributions), 'Contribution exceeds or changes its criterion weight')
        require(math.isclose(math.fsum(x['points'] for x in contributions), score, abs_tol=1e-10), 'Reported total does not sum contributions')
        require(projection.get('normalization') == 'none' and projection.get('maximum_points') == 100, 'Score normalization changed')
        raw_path = projection.get('raw_report_path')
        raw_hash = projection.get('raw_report_sha256')
        if raw_path or raw_hash:
            raw_path = str(Path(raw_path).resolve())
            require(artifacts.get(raw_path) == sha(raw_path), 'Raw score evidence lacks binding')
            raw = read(raw_path)
            digest = hashlib.sha256(json.dumps(raw,sort_keys=True,separators=(',', ':'),allow_nan=False).encode()).hexdigest()
            require(digest == raw_hash and not has_protected(raw), 'Raw score evidence changed or protected')
        engine = report.get('engine_report')
        if engine:
            engine = str(Path(engine).resolve())
            require(artifacts.get(engine) == sha(engine), 'Engineering evidence lacks binding')
        require(r.get('submitted') in (True, False), 'Submitted status absent')
        require(isinstance(r.get('designer_stage'), dict), 'Original designer stage missing')
        require(not has_protected(r['designer_stage']), 'Protected designer failure cannot continue')
        original = str(Path(r['original_report']).resolve())
        require(artifacts.get(original) == sha(original), 'Original result must be retained')
        require(isinstance(r.get('repairs'), list), 'Repair history must be explicit, including no repair')
        for repair in r['repairs']:
            require(all(repair.get(k) for k in ('reason', 'parent_package_sha256', 'new_package_sha256', 'validation_scope')), 'Incomplete repair provenance')
            for field in ('changes', 'validation'):
                target = str(Path(repair[field]).resolve())
                require(artifacts.get(target) == sha(target), 'Repair evidence lacks binding')
        record = dict(design=r['design'], status=report['status'], score=score,
                      feasible=report.get('feasible'), elapsed_seconds=report['elapsed_seconds'],
                      submission=str(source) if r['submitted'] else None,
                      work_snapshot=str(source), submitted=r['submitted'], report=report_path,
                      review_receipt=str(p), evaluator_release=r['accepted_release'])
        for k in ('scoring_policy', 'score_projection', 'diagnostics', 'attempt_failure', 'continuation_policy'):
            if k in report:
                record[k] = report[k]
        records.append(record)
        prior.append((r['design'], source, report))
        reviews.append(r)
        previous = sha(p)
    return records, prior, reviews


def pending_request(experiment, config, label, record, report, previous_review):
    """Create a request only; never manufacture an approval or next-stage launch."""
    require(not has_protected(report), 'Protected result cannot enter ordinary review')
    source = Path(record['work_snapshot']).resolve()
    target = Path(record['report']).resolve()
    return dict(schema='supervisor-review-request206-v1', experiment=experiment,
                design=label, total_attempts=config['revisions'] + 1,
                configuration_identity=configuration_identity(config),
                previous_review_sha256=sha(previous_review) if previous_review else None,
                status='AWAITING_SUPERVISOR_REVIEW', work_snapshot=str(source),
                input_hashes=tree(source), original_report=str(target),
                original_report_sha256=sha(target), evaluator_release=report['release'],
                submitted=record['submitted'], score=report['score'],
                instruction='Inspect every criterion and actual available CAD/evidence. Preserve failures and unknowns. Repair only supported general evaluator flaws in a separate immutable version; reevaluate unchanged work when needed. Release feedback only through a complete hash-bound review receipt.')
