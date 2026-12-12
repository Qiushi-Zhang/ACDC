"""Bounded continuation is separate from scoring and never manufactures zero."""
import copy
import math

POLICY = 'bounded-attempt-continuation172-v1'
PROTECTED = {'AccountingFault', 'SpendLimit', 'IntegrityFailure', 'Cancelled',
             'KeyboardInterrupt', 'SystemExit'}


class IntegrityFailure(RuntimeError):
    pass


def protected(stage):
    if not isinstance(stage,dict):return False
    return (stage.get('status') == 'CANCELLED' or (isinstance(stage.get('error_type',stage.get('type')),str) and stage.get('error_type',stage.get('type')) in PROTECTED)
        or str(stage.get('reason','')).startswith('INTEGRITY_HALT')
        or any(protected(stage.get(k)) for k in ('failure','attempt_failure')))


def failure_report(role, stage, release, elapsed=0):
    return dict(schema='mechascent-attempt-outcome172-v1',
        status=role.upper()+'_ERROR', score=None, feasible=None, criteria=[],
        coverage={'criterion_decisions_complete': False}, release=release,
        elapsed_seconds=elapsed, paid_calls=None,
        attempt_failure=copy.deepcopy(stage),
        continuation_policy=POLICY,
        interpretation='No complete score. This attempt consumes one configured slot; '
                       'continue to the next slot without retrying or inventing criterion failures.')


def validate_report(report):
    if not isinstance(report, dict): raise ValueError('Evaluator report must be an object')
    if not isinstance(report.get('status'), str): raise ValueError('Missing evaluator status')
    if not isinstance(report.get('criteria'), list): raise ValueError('Missing criterion list')
    required = {'score', 'feasible', 'coverage', 'release', 'elapsed_seconds', 'paid_calls'}
    if not required <= report.keys(): raise ValueError('Incomplete evaluator report envelope')
    ids=[]
    for c in report['criteria']:
        if not isinstance(c, dict) or not isinstance(c.get('id'), str):
            raise ValueError('Malformed criterion row')
        ids.append(c['id'])
    if len(ids)!=len(set(ids)): raise ValueError('Duplicate criterion rows')
    score=report['score']
    if score is not None and (type(score) not in (int,float) or not math.isfinite(score) or not 0<=score<=100):
        raise ValueError('Invalid evaluator score')
    if report['status']=='COMPLETE' and (score is None or any(
            c.get('status')!='DECIDED' or c.get('score_status')=='UNRESOLVED' for c in report['criteria'])):
        raise ValueError('Complete report contains unresolved scores')
    if report['status']=='COMPLETE':
        from .config import ROOT,read
        expected=set(read(ROOT/'designer_packet/criteria.json')['criteria'])
        if set(ids)!=expected:raise ValueError('Complete report lacks the exact criterion population')
    if report['status'] not in ('COMPLETE','REJECTED_INPUT') and score is not None:
        raise ValueError('Error report cannot supply a complete score')
    return report


def campaign_status(records):
    from .submission_policy import can_continue
    return 'COMPLETE' if all(can_continue(r) for r in records) else 'COMPLETE_WITH_ERRORS'
