"""User-authorized experiment outcome for deterministically rejected submissions.

The original worker result, criterion coverage and measurements remain intact.
Only an explicit REJECTED_INPUT result earns this policy zero; exceptions and
unresolved evaluator outcomes cannot be converted into design failures.
"""
import copy

from .files import digest

POLICY = 'rejected-submission-zero-continue-v1'


def apply(report, worker_result):
    if report.get('status') != 'REJECTED_INPUT':
        return report
    if worker_result.get('status') != 'REJECTED_INPUT':
        raise ValueError('Submission rejection does not match the worker result')
    issues = worker_result.get('issues')
    # State admission includes the original replay trace beside its issue list;
    # keep the full trace in the worker artifact, not in every designer prompt.
    if isinstance(issues, dict) and 'issues' in issues:
        issues = issues['issues']
    if not isinstance(issues, list) or not issues:
        raise ValueError('Rejected submission requires explicit rejection reasons')
    if not all(isinstance(item, (str, dict)) and item for item in issues):
        raise ValueError('Invalid submission rejection reasons')
    result = copy.deepcopy(report)
    result.update(score=0, feasible=False)
    result['submission_rejection'] = dict(
        issues=copy.deepcopy(issues), worker_result_sha256=digest(worker_result),
        raw_worker_status=worker_result['status'],
        raw_worker_score=worker_result.get('score'),
    )
    result['scoring_policy'] = dict(
        id=POLICY, score_basis='submission_rejection', score=0,
        reason='Submission rejected by deterministic admission checks; '
               'award 0 experiment points and return the reasons to the next iteration.',
        criterion_measurements=False, continue_hillclimbing=True,
    )
    return result


def policy_zero(report):
    policy = report.get('scoring_policy', {})
    return (report.get('status') == 'REJECTED_INPUT'
            and type(report.get('score')) in (int, float) and report['score'] == 0
            and report.get('feasible') is False
            and policy.get('id') == POLICY
            and policy.get('criterion_measurements') is False
            and policy.get('continue_hillclimbing') is True
            and bool(report.get('submission_rejection', {}).get('issues')))


def can_continue(report):
    return report.get('status') == 'COMPLETE' or policy_zero(report)
